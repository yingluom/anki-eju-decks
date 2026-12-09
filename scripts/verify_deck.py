#!/usr/bin/env python3
"""Import a built package with Anki and validate content, media, and update safety."""
from __future__ import annotations

import argparse
import copy
from datetime import datetime, timezone
from html.parser import HTMLParser
from importlib.metadata import version
from pathlib import Path
import platform
import re
import shutil
import sys
import tempfile
import time
import uuid

from anki.collection import Collection, ImportAnkiPackageOptions, ImportAnkiPackageRequest
from anki.decks import DeckId
from anki.import_export_pb2 import IMPORT_ANKI_PACKAGE_UPDATE_CONDITION_IF_NEWER
from anki.scheduler.v3 import CardAnswer
from anki.sound import SoundOrVideoTag

from build_deck import (
    ROOT, BuildError, add_rows, create_model_and_decks, export_collection,
    load_notes, load_schema, read_templates, sha256_file, sound_files,
    stable_guid, validate_media_selection, write_json, release_timestamp,
)
from fetch_media import load_manifest, verify_media_directory


def require(condition: bool, message: str) -> None:
    if not condition:
        raise BuildError(message)


class VisibleText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in {"script", "style"}:
            self.skip += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style"} and self.skip:
            self.skip -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip:
            self.parts.append(data)


def visible_text(text: str) -> str:
    parser = VisibleText()
    parser.feed(text)
    return " ".join("".join(parser.parts).split())


def import_package(col: Collection, package: Path) -> dict:
    col.import_anki_package(
        ImportAnkiPackageRequest(
            package_path=str(package),
            options=ImportAnkiPackageOptions(
                merge_notetypes=False,
                update_notes=IMPORT_ANKI_PACKAGE_UPDATE_CONDITION_IF_NEWER,
                update_notetypes=IMPORT_ANKI_PACKAGE_UPDATE_CONDITION_IF_NEWER,
                with_scheduling=False,
                with_deck_configs=False,
            ),
        )
    )
    # The headless backend does not invalidate Python's note-type cache; the
    # GUI normally handles this. Validate the actually imported templates.
    col.models._clear_cache()
    return {"notes": col.note_count(), "cards": col.card_count()}


def validate_render(card, fields: dict[str, str], media_dir: Path | None = None) -> dict:
    question = card.question()
    answer = card.answer()
    for side, rendered in (("front", question), ("back", answer)):
        require(bool(visible_text(rendered)), f"Blank {side} for {fields['NoteID']}, ordinal {card.ord}")
        require("{{" not in rendered, f"Unresolved template syntax on {side} for {fields['NoteID']}")
        require("ankiweb.net/templates" not in rendered and "Front template has a problem" not in rendered,
                f"Anki reported a template error for {fields['NoteID']}")
    require("<details" in answer and "eju" in answer.lower(), f"EJU source details absent for {fields['NoteID']}")
    if fields["UpstreamNoteID"]:
        require(fields["UpstreamNoteID"] in answer, f"Upstream attribution is absent for {fields['NoteID']}")
    else:
        require("合成" in visible_text(answer), f"Synthetic audio attribution is absent for {fields['NoteID']}")
    if fields["EjuSources"]:
        require(fields["EjuSources"] in answer, f"EJU source HTML did not survive native rendering for {fields['NoteID']}")
    front_tags = card.question_av_tags()
    back_tags = card.answer_av_tags()
    tags = [*front_tags, *back_tags]
    require(all(isinstance(tag, SoundOrVideoTag) for tag in tags), "Unexpected TTS or other AV dependency in native render")
    found_audio = {tag.filename for tag in tags}
    expected_audio = sound_files({"VocabAudio": fields["VocabAudio"]})
    for number in range(1, 5):
        if fields[f"SentKanji{number}"].strip():
            expected_audio.update(sound_files({"audio": fields[f"SentAudio{number}"]}))
    require(expected_audio <= found_audio,
            f"Native card lost audio for {fields['NoteID']}: {sorted(expected_audio-found_audio)}")
    if media_dir is not None:
        require(all((media_dir / name).is_file() for name in found_audio), f"Rendered audio missing on disk for {fields['NoteID']}")
    return {
        "ordinal": card.ord,
        "front_html": question,
        "back_html": answer,
        "front_audio": [tag.filename for tag in front_tags],
        "back_audio": [tag.filename for tag in back_tags],
    }


def scheduling_snapshot(col: Collection, card_id: int) -> dict:
    card = col.get_card(card_id)
    attributes = ("id", "nid", "did", "ord", "type", "queue", "due", "ivl", "factor", "reps", "lapses", "left", "odue", "odid", "flags", "original_position", "custom_data", "last_review_time")
    snapshot = {name: getattr(card, name) for name in attributes}
    snapshot["memory_state"] = card.memory_state.SerializeToString().hex() if card.memory_state else None
    snapshot["desired_retention"] = card.desired_retention
    snapshot["decay"] = card.decay
    snapshot["revlog"] = col.db.all("select * from revlog where cid=? order by id", card_id)
    return snapshot


def write_native_renders(render_dir: Path, renders: list[dict], fields: dict[str, str], source_media: Path, schema: dict) -> list[str]:
    render_dir.mkdir(parents=True, exist_ok=True)
    files = []
    media_names = set(schema["static_media"])
    entries = []
    for rendered in sorted(renders, key=lambda item: item["ordinal"]):
        direction = "jp" if rendered["ordinal"] == 0 else "cn"
        entry = {"ordinal": rendered["ordinal"], "direction": direction}
        for side in ("front", "back"):
            name = f"{direction}-{side}.anki.html"
            # These files are exact card.question()/answer() output, including native AV markers.
            (render_dir / name).write_text(rendered[f"{side}_html"], encoding="utf-8")
            files.append(name)
            entry[side] = name
            entry[f"{side}_audio"] = rendered[f"{side}_audio"]
            media_names.update(rendered[f"{side}_audio"])
        entries.append(entry)
    target_media = render_dir / "media"
    target_media.mkdir(exist_ok=True)
    for name in sorted(media_names):
        require((source_media / name).is_file(), f"Preview source asset missing: {name}")
        shutil.copyfile(source_media / name, target_media / name)
    write_json(render_dir / "render-manifest.json", {
        "engine": f"Anki {version('anki')}",
        "note_id": fields["NoteID"],
        "word": fields["VocabKanji"],
        "files": entries,
        "media_directory": "media",
        "scope": "Exact headless Anki HTML. A browser preview must supply #qa, .card, and the [anki:play:...] / replay-button bridge; these files are not proof of native mobile WebView execution.",
    })
    return files


def validate_upgrade_fixture(schema: dict, templates: dict, row: dict, media_dir: Path, render_dir: Path) -> dict:
    """Exercise content/template revisions and retired notes in isolated collections.

    APKG updates preserve existing card decks and do not remove notes absent
    from the new package. Report these limits rather than claiming migration.
    """
    with tempfile.TemporaryDirectory(prefix="anki-eju-upgrade-") as temporary:
        root = Path(temporary)
        source = Collection(str(root / "source.anki2"))
        target = None
        upgraded_source = None
        try:
            old_schema = copy.deepcopy(schema)
            old_schema["release_timestamp"] = datetime.fromtimestamp(
                release_timestamp(schema) - 1, timezone.utc
            ).isoformat()
            old_templates = copy.deepcopy(templates)
            old_templates["templates"][0]["qfmt"] += "<!-- EJU_OLD_TEMPLATE_FIXTURE -->"
            old_row = copy.deepcopy(row)
            old_row["tags"] = sorted(set(old_row["tags"]) | {"JLPT::legacy-upgrade-fixture"})
            retired_row = copy.deepcopy(old_row)
            retired_row["fields"]["NoteID"] = "EJU-" + str(uuid.uuid5(
                uuid.NAMESPACE_URL, row["fields"]["NoteID"] + ":retired-upgrade-fixture"
            ))
            retired_row["fields"]["EjuRank"] = str(int(row["fields"]["EjuRank"]) + 1)
            retired_row["tags"] = ["EJU::retired-upgrade-fixture"]
            model = create_model_and_decks(source, old_schema, old_templates)
            add_rows(source, model, old_schema, [old_row, retired_row], reverse=True)
            require(source.note_count() == 2 and source.card_count() == 4, "Both original templates did not generate in the fixture")
            original = root / "original.apkg"
            export_collection(source, original, with_media=False)
            target = Collection(str(root / "target.anki2"))
            import_package(target, original)
            require(target.note_count() == 2 and target.card_count() == 4, "Two-template fixture failed actual import")
            original_card_identities = target.db.all("select id, nid, ord, did from cards order by id")
            nid = target.db.scalar("select id from notes where guid=?", stable_guid(row["fields"]["NoteID"], schema))
            retired_nid = target.db.scalar("select id from notes where guid=?", stable_guid(retired_row["fields"]["NoteID"], schema))
            note = target.get_note(nid)
            fields = {name: note[name] for name in schema["fields"]}
            renders = [validate_render(target.get_card(cid), fields, media_dir) for cid in target.find_cards(f"nid:{nid}")]
            require({item["ordinal"] for item in renders} == {0, 1}, "Template ordinals changed on import")
            require(not target.get_empty_cards().notes, "The bidirectional fixture has empty cards")
            render_files = write_native_renders(render_dir, renders, fields, media_dir, schema)

            imported_root_id = target.decks.id_for_name(schema["deck"]["name"])
            require(imported_root_id is not None, "The fixture lost its root deck name")
            target.decks.select(DeckId(imported_root_id))
            queued = target.sched.get_queued_cards(fetch_limit=10)
            require(bool(queued.cards), "Anki scheduler did not queue the fixture")
            queued_card = next((item for item in queued.cards if item.card.note_id == nid), None)
            require(queued_card is not None, "Anki did not queue the retained fixture note")
            card = target.get_card(queued_card.card.id)
            card.start_timer()
            answer = target.sched.build_answer(card=card, states=queued_card.states, rating=CardAnswer.GOOD)
            target.sched.answer_card(answer)
            before = scheduling_snapshot(target, card.id)
            require(before["reps"] > 0 and len(before["revlog"]) > 0, "The fixture did not create a real review record")

            old_mtime = source.db.scalar("select max(mod) from notes")
            # Default package imports compare note mtimes in seconds. Make the update genuinely newer.
            while int(time.time()) <= old_mtime:
                time.sleep(0.05)
            marker = " EJU_UPDATE_VERIFICATION_ONLY"
            updated_row = copy.deepcopy(row)
            updated_row["fields"]["VocabDefSC"] += marker
            updated_row["tags"] = [tag for tag in updated_row["tags"] if not tag.startswith("JLPT::")]
            alternate_decks = [item["name"] for item in schema.get("subdecks", []) if item["name"] != row["deck"]]
            require(bool(alternate_decks), "Migration fixture needs a second study group")
            updated_row["deck"] = alternate_decks[0]
            updated_templates = copy.deepcopy(templates)
            updated_templates["templates"][0]["qfmt"] += "<!-- EJU_NEW_TEMPLATE_FIXTURE -->"
            # Rebuild from scratch, matching a future CI release rather than editing the old DB.
            upgraded_source = Collection(str(root / "independently-rebuilt.anki2"))
            upgraded_model = create_model_and_decks(upgraded_source, schema, updated_templates)
            require([field["id"] for field in upgraded_model["flds"]] == [field["id"] for field in model["flds"]], "Independent build changed field IDs")
            require([template["id"] for template in upgraded_model["tmpls"]] == [template["id"] for template in model["tmpls"]], "Independent build changed template IDs")
            add_rows(upgraded_source, upgraded_model, schema, [updated_row], reverse=True)
            updated = root / "updated.apkg"
            export_collection(upgraded_source, updated, with_media=False)
            import_package(target, updated)
            require(target.note_count() == 2 and target.card_count() == 4, "An update duplicated cards or unexpectedly removed the retired fixture note")
            require(target.db.all("select id, nid, ord, did from cards order by id") == original_card_identities,
                    "An update changed an existing card ID, ordinal, or deck membership")
            updated_note = target.get_note(nid)
            require(updated_note["VocabDefSC"].endswith(marker), "Default IF_NEWER import did not apply the changed definition")
            require(updated_note.guid == stable_guid(row["fields"]["NoteID"], schema), "An update changed the fixture GUID")
            require(not any(tag.startswith("JLPT::") for tag in updated_note.tags), "A revision failed to remove legacy JLPT tags")
            updated_model = target.models.get(schema["model"]["id"])
            require(updated_model["tmpls"][0]["qfmt"] == updated_templates["templates"][0]["qfmt"],
                    "Default IF_NEWER import did not update the revised template")
            require(target.get_note(retired_nid).guid == stable_guid(retired_row["fields"]["NoteID"], schema),
                    "The expected retained old note changed identity")
            after = scheduling_snapshot(target, card.id)
            require(after == before, "An update changed review scheduling or the review log")
            require(target.decks.name(after["did"]) == row["deck"], "Import unexpectedly moved an existing card into the new group")
            return {
                "passed": True,
                "notes": 2,
                "cards": 4,
                "updated_notes": 1,
                "retired_notes_retained": 1,
                "native_templates_rendered": [0, 1],
                "empty_cards": 0,
                "real_review_log_entries_preserved": len(before["revlog"]),
                "default_if_newer_content_update": True,
                "default_if_newer_template_update": True,
                "legacy_jlpt_tags_removed": True,
                "independently_rebuilt_packages": True,
                "fixed_field_and_template_ids": True,
                "scheduling_unchanged": True,
                "existing_card_ids_preserved": True,
                "existing_cards_automatically_regrouped": False,
                "omitted_notes_automatically_deleted": False,
                "migration_note": "Existing cards retain their old subdecks and omitted notes remain. Apply the documented tag-based migration when upgrading an old installation.",
                "fixture_isolated_from_release": True,
                "render_files": render_files,
            }
        finally:
            if upgraded_source is not None:
                upgraded_source.close()
            if target is not None:
                target.close()
            source.close()


def check_offline_dependencies(templates: dict, schema: dict) -> dict:
    text = "\n".join(t[side] for t in templates["templates"] for side in ("qfmt", "afmt"))
    external_scripts = re.findall(r"<script\b[^>]*\bsrc\s*=\s*['\"]([^'\"]+)", text, flags=re.I)
    external_css = re.findall(r"@import\s+[^;]+", templates["css"], flags=re.I)
    require(not external_scripts and not external_css, "Core card rendering must not depend on external scripts/styles")
    for template in templates["templates"]:
        require(bool(re.search(r"tts\s*:\s*\{\s*enable\s*:\s*['\"]never['\"]", template["qfmt"])),
                "The default card configuration must keep optional online TTS disabled")
    return {
        "core_external_script_or_stylesheet_dependencies": 0,
        "local_fonts": schema["static_media"],
        "online_tts_disabled_by_default": True,
        "optional_network_features": ["GitHub release checks", "dictionary links", "user-enabled online TTS"],
        "scope": "Static dependency audit and local media verification. JavaScript, audio playback, and mobile WebViews require separate UI testing.",
    }


def verify_package(package: Path, document: dict, schema: dict, templates: dict, manifest: dict, reverse: bool, render_dir: Path) -> dict:
    require(package.is_file(), f"Package is absent: {package}")
    validate_media_selection(document, schema, manifest)
    rows = document["notes"]
    expected_notes = len(rows)
    expected_cards = expected_notes * (2 if reverse else 1)
    expected_rows = {stable_guid(row["fields"]["NoteID"], schema): row for row in rows}
    report = {
        "status": "passed",
        "release": schema["release"],
        "verified_at": datetime.now(timezone.utc).isoformat(),
        "anki_version": version("anki"),
        "python_version": platform.python_version(),
        "package": package.name,
        "sha256": sha256_file(package),
        "bytes": package.stat().st_size,
        "upstream_commit": document["upstream_commit"],
        "reverse": reverse,
        "model_id": schema["model"]["id"],
        "field_count": len(schema["fields"]),
    }
    with tempfile.TemporaryDirectory(prefix="anki-eju-import-") as temporary:
        col = Collection(str(Path(temporary) / "collection.anki2"))
        try:
            counts = import_package(col, package)
            require(counts == {"notes": expected_notes, "cards": expected_cards}, f"Import counts mismatch: {counts}")
            report.update(counts)
            model = col.models.get(schema["model"]["id"])
            require(model is not None, "Package did not retain the fixed model ID")
            require([field["name"] for field in model["flds"]] == schema["fields"], "Imported fields/order differ from schema")
            require(all(field["id"] == schema["field_ids"][field["name"]] for field in model["flds"]), "Imported field IDs differ from schema")
            require(len(model["tmpls"]) == 2, "Imported note type lost an original card template")
            for imported, expected in zip(model["tmpls"], templates["templates"]):
                for key in ("name", "id", "qfmt", "afmt"):
                    require(imported[key] == expected[key], f"Imported template {key} changed")
            require(model["css"] == templates["css"], "Imported CSS changed")
            media_dir = Path(col.media.dir())
            report["media"] = verify_media_directory(manifest, media_dir)
            media_report = col.media.check()
            require(not media_report.missing, f"Anki reports missing media: {list(media_report.missing)[:8]}")
            report["media"].update(missing=[], unused=list(media_report.unused))
            seen_guids = set()
            note_fields = {}
            source_deck_ids = {deck["name"]: deck["id"] for deck in [schema["deck"], *schema.get("subdecks", [])]}
            # Anki intentionally maps imported deck names onto collection-local IDs.
            # Package IDs stay fixed; target IDs must remain stable on repeat import.
            deck_ids = {name: col.decks.id_for_name(name) for name in source_deck_ids}
            deck_counts = {}
            for nid in col.find_notes(""):
                note = col.get_note(nid)
                require(note.guid in expected_rows and note.guid not in seen_guids, "Imported GUIDs are missing, foreign, or duplicated")
                seen_guids.add(note.guid)
                row = expected_rows[note.guid]
                fields = row["fields"].copy()
                fields["Alt2"] = "1" if reverse else ""
                require(note.mid == schema["model"]["id"], "A note was imported into a different model")
                require(note.fields == [fields[name] for name in schema["fields"]], f"Imported fields changed for {fields['NoteID']}")
                require(set(note.tags) == set(row["tags"]), f"Imported tags changed for {fields['NoteID']}")
                note_fields[nid] = fields
                name = row.get("deck", schema["deck"]["name"])
                deck_counts[name] = deck_counts.get(name, 0) + 1
                expected_ordinals = {0, 1} if reverse else {0}
                cards = [col.get_card(cid) for cid in col.find_cards(f"nid:{nid}")]
                require({card.ord for card in cards} == expected_ordinals, f"Card directions differ for {fields['NoteID']}")
                require(all(card.did == deck_ids[name] for card in cards), f"Card subdeck mismatch for {fields['NoteID']}")
            front_audio_count = back_audio_count = 0
            for cid in col.find_cards(""):
                card = col.get_card(cid)
                rendered = validate_render(card, note_fields[card.nid], media_dir)
                front_audio_count += len(rendered["front_audio"])
                back_audio_count += len(rendered["back_audio"])
                require(card.reps == 0, "A released package must not contain fixture review history")
            report["native_rendering"] = {
                "cards_checked": expected_cards,
                "front_av_references": front_audio_count,
                "back_av_references": back_audio_count,
                "source_details_preserved": True,
            }
            report["decks"] = [{"name": name, "source_id": source_deck_ids[name], "imported_id": deck_ids[name], "notes": count} for name, count in sorted(deck_counts.items())]
            require(not col.get_empty_cards().notes, "Anki reports empty cards")
            report["empty_cards"] = 0
            report["duplicate_import"] = import_package(col, package)
            require(report["duplicate_import"] == counts, "Reimporting the same package created duplicate notes/cards")
            require(all(col.decks.id_for_name(name) == deck_id for name, deck_id in deck_ids.items()), "Reimporting changed target deck IDs")
            require(col.db.scalar("select count(*) from revlog") == 0, "Release contains review logs")
            require(col.db.scalar("pragma integrity_check") == "ok", "SQLite integrity check failed")
            integrity_message, integrity_ok = col.fix_integrity()
            require(integrity_ok, f"Anki database check found a problem: {integrity_message}")
            report["database_integrity"] = "ok"
            first_row = min(rows, key=lambda row: int(row["fields"]["EjuRank"]))
            report["upgrade_fixture"] = validate_upgrade_fixture(schema, templates, first_row, media_dir, render_dir)
            report["offline_dependencies"] = check_offline_dependencies(templates, schema)
            report["ui_test_scope"] = "Anki core imports and native template rendering passed. No claim of native desktop/mobile GUI or JavaScript playback testing is made by this report."
        finally:
            col.close()
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, default=ROOT / "dist/anki-eju-decks.apkg")
    parser.add_argument("--notes", type=Path, default=ROOT / "deck-source/notes.json")
    parser.add_argument("--schema", type=Path, default=ROOT / "data/schema.json")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/media-manifest.json")
    parser.add_argument("--reverse", action="store_true")
    parser.add_argument("--output", type=Path, default=ROOT / "build/validation.json")
    parser.add_argument("--render-dir", type=Path, default=ROOT / "build/rendered")
    args = parser.parse_args(argv)
    try:
        schema = load_schema(args.schema.resolve())
        document = load_notes(args.notes.resolve(), schema)
        templates = read_templates(schema)
        manifest = load_manifest(args.manifest.resolve())
        report = verify_package(args.package.resolve(), document, schema, templates, manifest, args.reverse, args.render_dir.resolve())
        write_json(args.output.resolve(), report)
        print(f"PASS: {report['notes']} notes / {report['cards']} cards / {report['media']['files']} media; repeat import and real-review update fixture passed")
        return 0
    except Exception as exc:
        write_json(args.output.resolve(), {"status": "failed", "package": args.package.name, "error": str(exc)})
        print(f"Deck verification failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
