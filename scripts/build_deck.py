#!/usr/bin/env python3
"""Build an EJU .apkg with the official Anki engine, then import and verify it."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import gzip
import hashlib
import html
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import uuid

from anki.collection import Collection, ExportAnkiPackageOptions
from anki.decks import DeckId
from anki.utils import base91

from fetch_media import fetch_media, load_manifest, verify_media_directory

ROOT = Path(__file__).resolve().parents[1]
SOUND_RE = re.compile(r"\[sound:([^\]\r\n]+)\]")
FIELD_RE = re.compile(r"{{\s*([^{}]+?)\s*}}")
HEX40 = re.compile(r"^[0-9a-f]{40}$")


class BuildError(ValueError):
    pass


def release_timestamp(schema: dict) -> int:
    """Return the release instant; explicit offsets also support Tokyo dates.

    Older schemas used UTC midnight of release_date. Same-day revisions need
    an explicit later instant so Anki's IF_NEWER rule can update the note type.
    """
    value = schema.get("release_timestamp")
    if value is None:
        value = schema["release_date"] + "T00:00:00+00:00"
    try:
        instant = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise BuildError("release_timestamp must be an ISO 8601 timestamp") from exc
    if instant.tzinfo is None or instant.utcoffset() is None:
        raise BuildError("release_timestamp must include an explicit timezone")
    return int(instant.timestamp())


def load_schema(path: Path = ROOT / "data/schema.json") -> dict:
    schema = json.loads(path.read_text(encoding="utf-8"))
    version = re.fullmatch(r"v(\d{2}\.\d{2}\.\d{2})(?:\.([1-9][0-9]*))?", str(schema.get("release", "")))
    if version is None:
        raise BuildError("Release must use vYY.MM.DD or vYY.MM.DD.N")
    try:
        expected_date = datetime.strptime(version[1], "%y.%m.%d").date().isoformat()
    except ValueError as exc:
        raise BuildError("Release contains an invalid calendar date") from exc
    if schema.get("release_date") != expected_date:
        raise BuildError("Release version and release_date must agree")
    if version[2] and "release_timestamp" not in schema:
        raise BuildError("Same-day revisions require an explicit release_timestamp")
    release_timestamp(schema)
    stamp = datetime.fromisoformat(schema.get("release_timestamp", expected_date + "T00:00:00+00:00"))
    if stamp.date().isoformat() != expected_date:
        raise BuildError("release_timestamp must fall on release_date in its declared timezone")
    fields = schema.get("fields", [])
    if schema.get("schema_version") != 1 or len(fields) != 42 or len(set(fields)) != 42:
        raise BuildError("Schema v1 must contain the 42 unique, ordered fields")
    if fields[0] != "NoteID" or schema["model"]["sort_field"] not in fields:
        raise BuildError("Invalid identity/sort fields in schema")
    decks = [schema["deck"], *schema.get("subdecks", [])]
    ids = [schema["model"]["id"], *[deck["id"] for deck in decks]]
    if any(not isinstance(value, int) or value <= 0 for value in ids) or len(set(ids)) != len(ids):
        raise BuildError("Model and deck IDs must be positive and distinct")
    if len(schema.get("templates", [])) != 2:
        raise BuildError("The original two card template ordinals must be preserved")
    field_ids = schema.get("field_ids", {})
    if set(field_ids) != set(fields):
        raise BuildError("Every field must have a fixed internal Anki ID")
    internal_ids = list(field_ids.values()) + [template.get("id") for template in schema["templates"]]
    if any(not isinstance(value, int) or value <= 0 for value in internal_ids) or len(set(internal_ids)) != len(internal_ids):
        raise BuildError("Field/template IDs must be fixed positive and unique integers")
    return schema


def stable_guid(note_id: str, schema: dict) -> str:
    digest = hashlib.sha256((schema["guid_namespace"] + note_id).encode("utf-8")).digest()
    return base91(int.from_bytes(digest[:8], "big"))


def load_notes(path: Path, schema: dict) -> dict:
    source = path
    if not source.exists() and source.suffix != ".gz":
        source = source.with_name(source.name + ".gz")
    if source.suffix == ".gz":
        with gzip.open(source, "rt", encoding="utf-8") as stream:
            document = json.load(stream)
    else:
        document = json.loads(source.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or document.get("schema_version") != 1:
        raise BuildError("notes.json must be an object with schema_version: 1")
    if not HEX40.fullmatch(str(document.get("upstream_commit", ""))):
        raise BuildError("notes.json must pin the full upstream commit")
    rows = document.get("notes")
    if not isinstance(rows, list) or not rows:
        raise BuildError("No notes to build")
    expected = set(schema["fields"])
    seen_ids: set[str] = set()
    seen_guids: set[str] = set()
    seen_ranks: set[int] = set()
    valid_decks = {deck["name"] for deck in [schema["deck"], *schema.get("subdecks", [])]}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict) or not isinstance(row.get("fields"), dict):
            raise BuildError(f"Note {index}: fields must be an object")
        fields = row["fields"]
        if set(fields) != expected:
            raise BuildError(f"Note {index}: missing fields={sorted(expected - set(fields))}; unknown fields={sorted(set(fields) - expected)}")
        if any(not isinstance(value, str) or "\x1f" in value or "\x00" in value for value in fields.values()):
            raise BuildError(f"Note {index}: all fields must be strings without Anki separators/NUL")
        note_id = fields["NoteID"]
        if not note_id.startswith("EJU-"):
            raise BuildError(f"Note {index}: NoteID must use the EJU- namespace")
        try:
            identity = uuid.UUID(note_id[4:])
        except ValueError as exc:
            raise BuildError(f"Note {index}: expected stable UUID identifiers") from exc
        if row.get("teaching_source") == "project_authored":
            if identity.version != 5 or fields["UpstreamNoteID"]:
                raise BuildError(f"Note {index}: project-authored entries need a UUID5 identity and an empty UpstreamNoteID")
        else:
            try:
                uuid.UUID(fields["UpstreamNoteID"])
            except ValueError as exc:
                raise BuildError(f"Note {index}: upstream entries require a stable upstream UUID") from exc
        guid = stable_guid(note_id, schema)
        if note_id in seen_ids or guid in seen_guids:
            raise BuildError(f"Duplicate note identity: {note_id}")
        seen_ids.add(note_id)
        seen_guids.add(guid)
        for name in ("VocabKanji", "VocabFurigana", "VocabDefSC", "VocabAudio", "EjuSources"):
            if not fields[name].strip():
                raise BuildError(f"Note {note_id}: empty required content field {name}")
        if row.get("teaching_source") == "project_authored":
            for name in ("VocabDefTC", "SentKanji1", "SentFurigana1", "SentDefSC1", "SentDefTC1", "SentAudio1"):
                if not fields[name].strip():
                    raise BuildError(f"Note {note_id}: project-authored entry is missing {name}")
            if fields["VocabPitch"].strip() and not re.fullmatch(r"[⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫]+", fields["VocabPitch"].strip()):
                raise BuildError(f"Note {note_id}: invalid VocabPitch format {fields['VocabPitch']!r}")
            if "音频::合成" not in row.get("tags", []) and "合成" not in fields["VocabPlus"]:
                raise BuildError(f"Note {note_id}: project-authored audio must be tagged 音频::合成")
        counts = {}
        for name in ("EjuExamCount", "EjuTokenCount", "EjuCorpusSize", "EjuRank"):
            if not re.fullmatch(r"[1-9][0-9]*", fields[name]):
                raise BuildError(f"Note {note_id}: {name} must be a positive integer string")
            counts[name] = int(fields[name])
        if not counts["EjuExamCount"] <= counts["EjuCorpusSize"] or counts["EjuTokenCount"] < counts["EjuExamCount"]:
            raise BuildError(f"Note {note_id}: inconsistent corpus counts")
        if counts["EjuRank"] in seen_ranks:
            raise BuildError(f"Duplicate EjuRank: {counts['EjuRank']}")
        seen_ranks.add(counts["EjuRank"])
        if fields["Alt1"] or fields["Alt2"]:
            raise BuildError(f"Note {note_id}: keep Alt1/Alt2 empty in source; use --reverse for production cards")
        tags = row.get("tags")
        if not isinstance(tags, list) or any(not isinstance(tag, str) or not tag or re.search(r"\s", tag) for tag in tags):
            raise BuildError(f"Note {note_id}: tags must be a list of nonempty, whitespace-free strings")
        if row.get("deck", schema["deck"]["name"]) not in valid_decks:
            raise BuildError(f"Note {note_id}: unknown deck {row.get('deck')!r}")
    return document


def read_templates(schema: dict, template_dir: Path = ROOT / "deck-source/templates") -> dict:
    templates = []
    builtins = {"FrontSide", "Tags", "Type", "Deck", "Subdeck", "Card", "CardFlag"}
    for definition in schema["templates"]:
        template = {"name": definition["name"], "id": definition["id"]}
        for side, key in (("front", "qfmt"), ("back", "afmt")):
            text = (template_dir / definition[side]).read_text(encoding="utf-8")
            for replacement in FIELD_RE.findall(text):
                field = replacement.lstrip("#^/").split(":")[-1].strip()
                if field not in schema["fields"] and field not in builtins:
                    raise BuildError(f"Unknown template field {field!r} in {definition[side]}")
            template[key] = text
        templates.append(template)
    css = (template_dir / schema["css"]).read_text(encoding="utf-8")
    for font in schema["static_media"]:
        if font not in css:
            raise BuildError(f"Schema font is not referenced by the CSS: {font}")
    return {"templates": templates, "css": css}


def sound_files(fields: dict[str, str]) -> set[str]:
    result: set[str] = set()
    for value in fields.values():
        for filename in SOUND_RE.findall(value):
            filename = html.unescape(filename)
            if any(c in filename for c in ("/", "\\", "\x00")) or filename in {".", ".."}:
                raise BuildError(f"Sound references must use local basenames: {filename!r}")
            result.add(filename)
    return result


def validate_media_selection(document: dict, schema: dict, manifest: dict) -> set[str]:
    if document["upstream_commit"] != manifest["upstream"]["commit"]:
        raise BuildError("Notes and media manifest pin different upstream commits")
    required = set(schema["static_media"])
    for row in document["notes"]:
        required.update(sound_files(row["fields"]))
        if not SOUND_RE.search(row["fields"]["VocabAudio"]):
            raise BuildError(f"Missing local word audio for {row['fields']['NoteID']}")
        if row.get("teaching_source") == "project_authored" and not SOUND_RE.search(row["fields"]["SentAudio1"]):
            raise BuildError(f"Missing local project-authored sentence audio for {row['fields']['NoteID']}")
    selected = {entry["filename"] for entry in manifest["files"]}
    if selected != required:
        raise BuildError(f"Media selection mismatch: missing={sorted(required-selected)[:8]}, unreferenced={sorted(selected-required)[:8]}")
    return required


def create_model_and_decks(col: Collection, schema: dict, templates: dict) -> dict:
    release_time = release_timestamp(schema)
    for definition in [schema["deck"], *schema.get("subdecks", [])]:
        deck = col.decks.new_deck_legacy(False)
        deck.update(id=definition["id"], name=definition["name"], mod=release_time)
        col.decks.update(deck, preserve_usn=True)
        if col.decks.id_for_name(definition["name"]) != definition["id"]:
            raise BuildError(f"Anki did not preserve the fixed deck ID: {definition['name']}")
    model = col.models.new(schema["model"]["name"])
    for field_name in schema["fields"]:
        field = col.models.new_field(field_name)
        field["id"] = schema["field_ids"][field_name]
        col.models.add_field(model, field)
    for definition in templates["templates"]:
        template = col.models.new_template(definition["name"])
        template.update(id=definition["id"], qfmt=definition["qfmt"], afmt=definition["afmt"])
        col.models.add_template(model, template)
    model.update(
        id=schema["model"]["id"],
        mod=release_time,
        css=templates["css"],
        sortf=schema["fields"].index(schema["model"]["sort_field"]),
        did=schema["deck"]["id"],
    )
    # add_dict() insists on id=0; this import/sync API retains the project model ID.
    col.models.update(model, preserve_usn=True)
    model = col.models.get(schema["model"]["id"])
    if model is None or [field["name"] for field in model["flds"]] != schema["fields"]:
        raise BuildError("Anki did not retain the declared model and field order")
    if any(field["id"] != schema["field_ids"][field["name"]] for field in model["flds"]):
        raise BuildError("Anki did not retain fixed internal field IDs")
    if [template["id"] for template in model["tmpls"]] != [template["id"] for template in schema["templates"]]:
        raise BuildError("Anki did not retain fixed internal template IDs")
    return model


def add_rows(col: Collection, model: dict, schema: dict, rows: list[dict], reverse: bool) -> None:
    deck_ids = {deck["name"]: deck["id"] for deck in [schema["deck"], *schema.get("subdecks", [])]}
    for row in sorted(rows, key=lambda row: int(row["fields"]["EjuRank"])):
        fields = row["fields"].copy()
        fields["Alt1"] = ""
        fields["Alt2"] = "1" if reverse else ""
        note = col.new_note(model)
        note.guid = stable_guid(fields["NoteID"], schema)
        note.fields = [fields[name] for name in schema["fields"]]
        note.tags = sorted(set(row["tags"]))
        deck_id = deck_ids[row.get("deck", schema["deck"]["name"])]
        col.add_note(note, DeckId(deck_id))


def export_collection(col: Collection, output: Path, with_media: bool = True) -> int:
    return col.export_anki_package(
        out_path=str(output),
        options=ExportAnkiPackageOptions(
            with_scheduling=False, with_deck_configs=False, with_media=with_media, legacy=False
        ),
        limit=None,
    )


def build_package(document: dict, schema: dict, templates: dict, media_dir: Path, manifest: dict, output: Path, reverse: bool = False) -> None:
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="anki-eju-build-") as temporary:
        col = Collection(str(Path(temporary) / "collection.anki2"))
        try:
            model = create_model_and_decks(col, schema, templates)
            collection_media = Path(col.media.dir())
            for entry in manifest["files"]:
                shutil.copyfile(media_dir / entry["filename"], collection_media / entry["filename"])
            add_rows(col, model, schema, document["notes"], reverse)
            expected_cards = len(document["notes"]) * (2 if reverse else 1)
            if col.note_count() != len(document["notes"]) or col.card_count() != expected_cards:
                raise BuildError(f"Unexpected card generation: {col.note_count()} notes / {col.card_count()} cards; expected {expected_cards} cards")
            export_collection(col, output)
        finally:
            col.close()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path: Path, document: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--notes", type=Path, default=ROOT / "deck-source/notes.json")
    parser.add_argument("--schema", type=Path, default=ROOT / "data/schema.json")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/media-manifest.json")
    parser.add_argument("--media-dir", type=Path, help="Use an existing directory; all selected bytes are still hash-checked")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/anki-eju-decks.apkg")
    parser.add_argument("--reverse", action="store_true", help="Enable both original templates without changing source notes")
    parser.add_argument("--validation-output", type=Path, default=ROOT / "build/validation.json")
    parser.add_argument("--render-dir", type=Path, default=ROOT / "build/rendered")
    args = parser.parse_args(argv)
    output = args.output.resolve()
    temporary_output = output.with_name(output.stem + ".building.apkg")
    try:
        schema = load_schema(args.schema.resolve())
        document = load_notes(args.notes.resolve(), schema)
        templates = read_templates(schema)
        manifest = load_manifest(args.manifest.resolve())
        validate_media_selection(document, schema, manifest)
        media_dir = args.media_dir.resolve() if args.media_dir else ROOT / "build/media"
        if args.media_dir is None:
            fetch_media(args.manifest.resolve(), media_dir)
        verify_media_directory(manifest, media_dir)
        print(f"Building {len(document['notes'])} notes with Anki; reverse={args.reverse}", flush=True)
        build_package(document, schema, templates, media_dir, manifest, temporary_output, args.reverse)
        # Imported here to let the standalone verifier reuse the build helpers.
        from verify_deck import verify_package
        report = verify_package(temporary_output, document, schema, templates, manifest, args.reverse, args.render_dir.resolve())
        os.replace(temporary_output, output)
        report["package"] = output.name
        write_json(args.validation_output.resolve(), report)
        checksum_path = output.with_name(output.name + ".sha256")
        checksum_path.write_text(f"{report['sha256']}  {output.name}\n", encoding="utf-8")
        print(f"Verified package: {output}\nNotes: {report['notes']} | Cards: {report['cards']} | Media: {report['media']['files']}\nSHA-256: {report['sha256']}", flush=True)
        return 0
    except Exception as exc:
        temporary_output.unlink(missing_ok=True)
        write_json(args.validation_output.resolve(), {"status": "failed", "package": output.name, "error": str(exc)})
        print(f"Deck build failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
