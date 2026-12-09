#!/usr/bin/env python3
"""Independently check the published corpus-to-card evidence chain.

Uses only project JSON/CSV artifacts: no tokenizer, original exam text, upstream
dictionary or network. It checks internal consistency and source boundaries,
not the linguistic truth of OCR, word senses or teaching material.
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urldefrag, urlparse


class IntegrityError(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise IntegrityError(message)


def integer(value, label, minimum=0):
    require(not isinstance(value, bool), f"{label}: boolean is not a count")
    try:
        result = int(value)
    except (ValueError, TypeError):
        raise IntegrityError(f"{label}: invalid integer {value!r}") from None
    require(str(result) == str(value), f"{label}: noncanonical integer {value!r}")
    require(result >= minimum, f"{label}: count below {minimum}")
    return result


def list_field(value, label):
    if isinstance(value, str):
        try:
            value = json.loads(value)
        except json.JSONDecodeError:
            raise IntegrityError(f"{label}: expected a JSON array") from None
    require(isinstance(value, list), f"{label}: expected an array")
    return value


def stable_candidate_id(row):
    identity = json.dumps([row["lemma"], row["reading"], row["pos"]],
                          ensure_ascii=False, separators=(",", ":"))
    return "EJU-C-" + hashlib.sha256(identity.encode()).hexdigest()[:24]


def check_references(refs, sources, role, label, source_kind=None):
    require(isinstance(refs, list), f"{label}: references must be a list")
    counts, exams = {}, set()
    for ref in refs:
        sid = ref.get("source_id")
        require(sid in sources, f"{label}: unknown source {sid}")
        source = sources[sid]
        require(source["statistics_role"] == role,
                f"{label}: source {sid} has role {source['statistics_role']}, expected {role}")
        if source_kind is not None:
            require(source["kind"] == source_kind, f"{label}: source {sid} belongs to the wrong origin split")
        require(ref.get("exam_id") == source["exam_id"], f"{label}: exam/source mismatch {sid}")
        require(source["section"] in {"mixed", ref.get("section")}, f"{label}: section/source mismatch {sid}")
        require(isinstance(ref.get("ocr"), bool), f"{label}: OCR provenance flag missing")
        locator = ref.get("locator", "")
        require(bool(locator), f"{label}: empty source locator")
        require(urldefrag(ref.get("url", ""))[0] == urldefrag(source["url"])[0],
                f"{label}: reference URL differs from source")
        if source["kind"] == "jasso_official_public_sample":
            page = re.fullmatch(r"p\.([1-9]\d*)", locator)
            require(page is not None, f"{label}: official source requires PDF page locator")
            require(int(page[1]) <= integer(source["pages"], f"{sid}.pages", 1), f"{label}: page outside PDF")
            require(urldefrag(ref["url"])[1] == "page=" + page[1], f"{label}: URL page/locator mismatch")
        key = (sid, locator)
        require(key not in counts, f"{label}: duplicate source locator {key}")
        counts[key] = integer(ref.get("count"), f"{label}/{sid}/{locator}.count", 1)
        exams.add(source["exam_id"])
    return counts, exams


def check_reference_adjustments(document, metadata, candidates, sources):
    """Check the accepted-evidence delta without reading copyrighted text."""
    entries = document.get("adjustments", [])
    audit_rows = metadata.get("reference_adjustment_audit", [])
    require(isinstance(entries, list) and isinstance(audit_rows, list), "Reference adjustment ledger/audit must be arrays")
    audits = {a["rule_id"]: a for a in audit_rows}
    require(len(audits) == len(audit_rows), "Duplicate reference adjustment audit IDs")
    ledger = {}
    for entry in entries:
        cid = entry.get("candidate_id", entry.get("cid"))
        identity = [cid, entry.get("source_id"), entry.get("locator"), entry.get("surface"), entry.get("remove_count")]
        rid = entry.get("id") or "refadj-" + hashlib.sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()[:16]
        require(rid not in ledger, "Duplicate reference adjustment rule IDs")
        ledger[rid] = (cid, entry)
    require(set(ledger) == set(audits), "Reference adjustment ledger and inventory audit IDs differ")
    if not ledger:
        return 0
    ref_groups, surface_groups, by_candidate = {}, {}, {}
    for rid, (cid, entry) in ledger.items():
        audit = audits[rid]
        require(cid in candidates, f"{rid}: adjustment candidate is missing")
        sid, locator, surface = entry.get("source_id"), entry.get("locator"), entry.get("surface")
        require(sid in sources, f"{rid}: adjustment source is missing")
        require(isinstance(surface, str) and bool(surface), f"{rid}: adjustment surface is missing")
        require(isinstance(entry.get("reason"), str) and bool(entry["reason"].strip()), f"{rid}: adjustment reason is missing")
        require(entry.get("evidence_sha256") == sources[sid]["sha256"], f"{rid}: adjustment source hash mismatch")
        for key, expected in (("candidate_id", cid), ("source_id", sid), ("locator", locator),
                              ("surface", surface), ("reason", entry["reason"]),
                              ("evidence_sha256", sources[sid]["sha256"]),
                              ("exam_id", sources[sid]["exam_id"]), ("status", "applied")):
            require(audit.get(key) == expected, f"{rid}: adjustment audit {key} differs from bound rule/source")
        remove = integer(entry.get("remove_count"), rid + "/remove_count", 1)
        before = integer(entry.get("expected_ref_count"), rid + "/expected_ref_count", 1)
        surface_before = integer(audit.get("surface_count_before"), rid + "/surface_count_before", 1)
        require(audit.get("remove_count") == remove, f"{rid}: adjustment audit removal differs from rule")
        require(audit.get("expected_ref_count") == before == audit.get("ref_count_before"), f"{rid}: adjustment audit reference baseline differs from rule")
        require(audit.get("expected_surface_count") == surface_before, f"{rid}: adjustment audit surface baseline is inconsistent")
        if "expected_surface_count" in entry:
            require(integer(entry["expected_surface_count"], rid + "/expected_surface_count", 1) == surface_before,
                    f"{rid}: adjustment audit surface baseline differs from rule")
        for key in ("lemma", "reading"):
            if key in entry:
                require(entry[key] == candidates[cid][key], f"{rid}: adjustment {key} differs from candidate")
        ref = ref_groups.setdefault((cid, sid, locator), {"before": before, "removed": 0, "audits": []})
        require(ref["before"] == before, f"{rid}: adjustment batch has conflicting reference baselines")
        ref["removed"] += remove
        ref["audits"].append(audit)
        surf = surface_groups.setdefault((cid, surface), {"before": surface_before, "removed": 0, "audits": []})
        require(surf["before"] == surface_before, f"{rid}: adjustment batch has conflicting surface baselines")
        surf["removed"] += remove
        surf["audits"].append(audit)
        by_candidate.setdefault(cid, set()).add(rid)
    prior_exams = {cid: set(row["exams"]) for cid, row in candidates.items()}
    for (cid, sid, locator), group in ref_groups.items():
        row = candidates[cid]
        accepted = {(r["source_id"], r["locator"]): r["count"] for r in row["references"]}
        raw = {(r["source_id"], r["locator"]): r["count"] for r in row["raw_references"]}
        after = group["before"] - group["removed"]
        require(after >= 0 and accepted.get((sid, locator), 0) == after, f"{cid}: adjustment does not reconstruct accepted reference counts")
        require(raw.get((sid, locator), 0) >= group["before"], f"{cid}: adjustment baseline exceeds preserved raw reference evidence")
        require(all(a["ref_count_after"] == after for a in group["audits"]), f"{cid}: adjustment audit reference result differs from inventory")
        prior_exams[cid].add(sources[sid]["exam_id"])
    for (cid, surface), group in surface_groups.items():
        row = candidates[cid]
        after = group["before"] - group["removed"]
        require(after >= 0 and row["surfaces"].get(surface, 0) == after, f"{cid}: adjustment does not reconstruct accepted surface counts")
        require(row["raw_surfaces"].get(surface, 0) >= group["before"], f"{cid}: adjustment baseline exceeds preserved raw surface evidence")
        require(all(a["surface_count_after"] == after for a in group["audits"]), f"{cid}: adjustment audit surface result differs from inventory")
    for cid, ids in by_candidate.items():
        recorded = candidates[cid].get("reference_adjustment_ids", [])
        require(len(recorded) == len(ids) and set(recorded) == ids, f"{cid}: candidate adjustment backlinks differ from ledger")
    removed = sum(group["removed"] for group in ref_groups.values())
    after_tokens = sum(row["token_count"] for row in candidates.values())
    expected = dict(rules=len(ledger), affected_candidates=len(by_candidate), removed_tokens=removed,
                    before_eligible_candidates=sum(len(exams) >= metadata["min_exam_count"] for exams in prior_exams.values()),
                    after_eligible_candidates=metadata["eligible_candidates"],
                    before_accepted_tokens=after_tokens + removed, after_accepted_tokens=after_tokens)
    require(metadata.get("reference_adjustment_summary") == expected, "Reference adjustment summary differs from evidence deltas")
    require(metadata.get("counters", {}).get("reviewed_reference_tokens_excluded") == removed, "Reference adjustment token summary mismatch")
    return len(ledger)


def verify(root):
    root = Path(root)
    fingerprints = {}

    def read_json(relative):
        path = root / relative
        if not path.is_file():
            path = root / (relative + ".gz")
        require(path.is_file(), f"Missing required artifact: {relative} (or .gz)")
        raw = path.read_bytes()
        fingerprints[path.relative_to(root).as_posix()] = hashlib.sha256(raw).hexdigest()
        content = gzip.decompress(raw) if path.suffix == ".gz" else raw
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            raise IntegrityError(f"Invalid JSON in {relative}: {exc}") from None

    rules = read_json("data/selection-rules.json")
    summary = read_json("data/corpus-summary.json")
    inventory = read_json("data/corpus-inventory.json")
    note_document = read_json("deck-source/notes.json")
    provenance = read_json("data/provenance.json")
    official_provenance = read_json("data/official-provenance.json")
    repository_provenance = read_json("data/repository-provenance.json")
    source_document = read_json("data/sources.json")
    pending = read_json("data/unmatched-review.json")
    editorial_document = read_json("data/editorial-decisions.json") if (root / "data/editorial-decisions.json").is_file() else {"exclusions": []}
    adjustment_document = (read_json("data/reference-adjustments.json")
                           if any((root / ("data/reference-adjustments.json" + suffix)).is_file() for suffix in ("", ".gz"))
                           else {"adjustments": []})
    frequency_path = root / "data/frequency.csv"
    require(frequency_path.is_file(), "Missing required artifact: data/frequency.csv")
    fingerprints["data/frequency.csv"] = hashlib.sha256(frequency_path.read_bytes()).hexdigest()
    with frequency_path.open(encoding="utf-8-sig", newline="") as stream:
        frequency = list(csv.DictReader(stream))

    require(rules.get("corpus_policy") == "combined_eju_past_papers", "Main corpus must include official and user-uploaded EJU past papers")
    require(tuple(rules.get(k) for k in ("priority_exam_count", "medium_exam_count", "min_exam_count")) == (8, 5, 3),
            "Current study groups require thresholds 8 / 5 / 3")
    require(summary.get("candidate_basis") == "eju_corpus_first", "Summary must declare EJU corpus-first selection")
    require(summary.get("corpus_policy") == "combined_eju_past_papers", "Summary must declare both source kinds as primary")
    metadata = inventory["metadata"]
    require(metadata.get("candidate_basis") == "corpus_only", "Inventory must be independent of teaching vocabulary")
    require(metadata.get("corpus_policy") == "combined_eju_past_papers", "Combined inventory policy is missing")
    require(metadata.get("upstream_vocabulary_required") is False, "Inventory requires upstream teaching words")
    require(metadata.get("min_exam_count") == 3, "Inventory eligibility threshold differs from rules")
    require(metadata.get("split_mode") == rules.get("inventory_split_mode"), "Tokenizer mode metadata mismatch")

    source_rows = source_document["sources"]
    sources = {s["id"]: s for s in source_rows}
    require(len(sources) == len(source_rows), "Duplicate source IDs")
    for sid, source in sources.items():
        require(re.fullmatch(r"[0-9a-f]{64}", source.get("sha256", "")) is not None, f"{sid}: missing source SHA-256")
        require(source.get("statistics_role") == "primary", f"{sid}: all configured EJU past papers must be primary")
        require(source.get("exam_id") == f"jp-{source['year']}-{source['session']}", f"{sid}: exam/year/session mismatch")
        require(source.get("kind") in {"jasso_official_public_sample", "user_repository_transcription"}, f"{sid}: unknown source origin")
        if source["kind"] == "jasso_official_public_sample":
            parsed = urlparse(source.get("url", ""))
            require(parsed.scheme == "https" and parsed.hostname in {"www.jasso.go.jp", "jasso.go.jp"}
                    and parsed.path.lower().endswith(".pdf"), f"{sid}: primary evidence is not an official JASSO PDF URL")
    primary = sources
    official_sources = {sid: s for sid, s in sources.items() if s["kind"] == "jasso_official_public_sample"}
    repository_sources = {sid: s for sid, s in sources.items() if s["kind"] == "user_repository_transcription"}
    primary_exams = {s["exam_id"] for s in primary.values()}
    official_exams = {s["exam_id"] for s in official_sources.values()}
    repository_exams = {s["exam_id"] for s in repository_sources.values()}
    size = len(primary_exams)
    require(bool(official_exams) and bool(repository_exams), "Both official and user-uploaded EJU past papers are required")
    require(not (official_exams & repository_exams), "Overlapping sitting snapshots require question-level deduplication before release")
    require(set(metadata["exams"]) == primary_exams, "Inventory exam list differs from primary source sessions")
    require(metadata["corpus_exam_count"] == size, "Inventory denominator differs from primary source sessions")
    require(set(metadata["official_exams"]) == official_exams and metadata["official_exam_count"] == len(official_exams), "Official origin sessions mismatch")
    require(set(metadata["repository_exams"]) == repository_exams and metadata["repository_exam_count"] == len(repository_exams), "User-uploaded origin sessions mismatch")

    rows = inventory["candidates"]
    candidates = {r["candidate_id"]: r for r in rows}
    require(len(candidates) == len(rows), "Duplicate corpus candidate IDs")
    for cid, row in candidates.items():
        require(cid == stable_candidate_id(row), f"{cid}: unstable lemma/reading/POS identity")
        refs, exams = check_references(row["references"], sources, "primary", cid)
        raw_refs, raw_exams = check_references(row["raw_references"], sources, "primary", cid + "/raw")
        require(row["exam_count"] == len(exams) and set(row["exams"]) == exams, f"{cid}: exam count/reference mismatch")
        require(row["token_count"] == sum(refs.values()), f"{cid}: token count/reference mismatch")
        require(row["raw_exam_count"] == len(raw_exams) and set(row["raw_exams"]) == raw_exams, f"{cid}: raw exam count mismatch")
        require(row["raw_token_count"] == sum(raw_refs.values()), f"{cid}: raw token count mismatch")
        require(all(count <= raw_refs.get(key, 0) for key, count in refs.items()), f"{cid}: accepted evidence exceeds raw evidence")
        require(sum(row["surfaces"].values()) == row["token_count"], f"{cid}: accepted surface counts mismatch")
        require(sum(row["raw_surfaces"].values()) == row["raw_token_count"], f"{cid}: raw surface counts mismatch")
        require(row["corpus_exam_count"] == size, f"{cid}: denominator includes non-primary sessions")
        lexical = row["token_count"] > 0
        eligible = lexical and len(exams) >= 3
        require(row["lexical_eligible"] is lexical, f"{cid}: lexical eligibility mismatch")
        require(row["frequency_eligible"] is (len(exams) >= 3), f"{cid}: frequency eligibility mismatch")
        require(row["eligible"] is eligible, f"{cid}: eligibility disagrees with combined EJU evidence")
        for origin, ids in (("official", official_sources), ("repository", repository_sources)):
            origin_refs = [r for r in row["references"] if r["source_id"] in ids]
            require(row[origin + "_exam_count"] == len({r["exam_id"] for r in origin_refs}), f"{cid}: {origin} candidate session count mismatch")
            require(row[origin + "_token_count"] == sum(r["count"] for r in origin_refs), f"{cid}: {origin} candidate token count mismatch")
    eligible_rows = sorted((r for r in rows if r["eligible"]), key=lambda r: (-r["exam_count"], -r["token_count"], r["lemma"], r["reading"], r["pos"]))
    require([r["rank"] for r in eligible_rows] == list(range(1, len(eligible_rows) + 1)), "Candidate ranks disagree with combined EJU frequencies")
    require(metadata["total_candidates"] == len(rows), "Inventory total candidate summary mismatch")
    require(metadata["eligible_candidates"] == len(eligible_rows), "Inventory eligible candidate summary mismatch")
    reference_adjustments = check_reference_adjustments(adjustment_document, metadata, candidates, sources)

    notes_list = note_document["notes"]
    notes = {n["fields"]["NoteID"]: n for n in notes_list}
    frequencies = {r["note_id"]: r for r in frequency}
    require(len(notes) == len(notes_list) and len(frequencies) == len(frequency), "Duplicate note/frequency IDs")
    require(bool(notes), "No selected notes")
    require(set(notes) == set(frequencies) == set(provenance) == set(official_provenance) == set(repository_provenance), "Note/frequency/provenance ID sets differ")
    assignments, groups, origins = Counter(), Counter(), Counter()
    for note_id, note in notes.items():
        fields, freq = note["fields"], frequencies[note_id]
        linked = note.get("candidate_ids", [])
        require(bool(linked) and len(linked) == len(set(linked)), f"{note_id}: missing or duplicate candidate links")
        require(list_field(freq["candidate_ids"], note_id + "/candidate_ids") == linked, f"{note_id}: CSV candidate links differ")
        expected_counts, expected_exams = Counter(), set()
        for cid in linked:
            require(cid in candidates, f"{note_id}: unknown candidate {cid}")
            candidate = candidates[cid]
            require(candidate["eligible"], f"{note_id}: ineligible corpus candidate selected")
            require(candidate.get("deck_status") == "included" and candidate.get("note_id") == note_id,
                    f"{note_id}: candidate backlink/status mismatch")
            refs, exams = check_references(candidate["references"], sources, "primary", cid)
            expected_counts.update(refs)
            expected_exams.update(exams)
            assignments[cid] += 1
        actual_counts, actual_exams = check_references(provenance[note_id], sources, "primary", note_id)
        require(actual_counts == expected_counts and actual_exams == expected_exams, f"{note_id}: merged candidate evidence differs from note provenance")
        count, tokens = len(actual_exams), sum(actual_counts.values())
        for key, expected in [("exam_count", count), ("token_count", tokens), ("corpus_exam_count", size)]:
            require(integer(freq.get(key), note_id + "/" + key) == expected, f"{note_id}: frequency {key} disagrees with primary evidence")
        require(set(list_field(freq["exams"], note_id + "/exams")) == actual_exams, f"{note_id}: CSV exam list mismatch")
        for key, expected in [("EjuExamCount", count), ("EjuTokenCount", tokens), ("EjuCorpusSize", size)]:
            require(integer(fields.get(key), note_id + "/" + key) == expected, f"{note_id}: card {key} disagrees with primary evidence")
        group = "01 高频" if count >= 8 else "02 中频" if count >= 5 else "03 低频"
        require(freq["study_group"] == group and note["deck"] == "EJU 高频词::" + group, f"{note_id}: study group is not determined by 8/5/3 combined EJU frequency")
        require("EJU::过去问" in note["tags"] and "EJU::" + group.split()[1] in note["tags"], f"{note_id}: frequency/source tag missing")
        require(not any("jlpt" in t.lower() or re.search(r"(?:^|::)N[1-5](?:::|$)", t) for t in note["tags"]), f"{note_id}: JLPT study tag remains")
        require("jlpt" not in note["deck"].lower(), f"{note_id}: JLPT deck grouping remains")
        require(freq["teaching_source"] == note["teaching_source"], f"{note_id}: teaching source mismatch")
        combined_split = Counter()
        for origin, ledger, kind in (("official", official_provenance, "jasso_official_public_sample"),
                                     ("repository", repository_provenance, "user_repository_transcription")):
            origin_counts, origin_exams = check_references(ledger[note_id], sources, "primary", note_id + "/" + origin, source_kind=kind)
            combined_split.update(origin_counts)
            require(integer(freq[origin + "_exam_count"], note_id + "/" + origin + "_exam_count") == len(origin_exams), f"{note_id}: {origin} exam count mismatch")
            require(integer(freq[origin + "_token_count"], note_id + "/" + origin + "_token_count") == sum(origin_counts.values()), f"{note_id}: {origin} token count mismatch")
        require(combined_split == actual_counts, f"{note_id}: official/repository source splits do not reconstruct main evidence")
        groups[note["deck"]] += 1
        origins[note["teaching_source"]] += 1
    require(all(n == 1 for n in assignments.values()), "One corpus candidate contributes to more than one card note")

    ordered = sorted(frequency, key=lambda r: (-integer(r["exam_count"], "exam_count"), -integer(r["token_count"], "token_count"), r["headword"], r["reading"]))
    require([integer(r["rank"], "rank", 1) for r in ordered] == list(range(1, len(notes) + 1)), "Card ranks do not follow combined EJU frequency")
    for row in ordered:
        require(notes[row["note_id"]]["fields"]["EjuRank"] == str(row["rank"]), f"{row['note_id']}: card rank differs from CSV")

    editorial_entries = editorial_document.get("exclusions", [])
    editorial = {e["candidate_id"]: e for e in editorial_entries}
    require(len(editorial) == len(editorial_entries), "Duplicate editorial decisions")
    active_editorial = {r["candidate_id"] for r in eligible_rows if r.get("deck_status") == "editorial_exclusion"}
    require(not (active_editorial & set(assignments)), "Editorially excluded candidate is also included")
    for cid in active_editorial:
        require(cid in editorial, f"{cid}: editorial exclusion has no recorded decision")
        entry = editorial[cid]
        require(bool(entry.get("reason")) and bool(entry.get("evidence")), f"{cid}: editorial exclusion lacks linguistic reason/evidence")
        require(candidates[cid].get("editorial_reason") == entry["reason"], f"{cid}: editorial reason disagrees with ledger")
        for key in ("lemma", "reading"):
            if key in entry:
                require(entry[key] == candidates[cid][key], f"{cid}: editorial {key} disagrees with candidate identity")
        evidence = entry["evidence"]
        require(isinstance(evidence, list), f"{cid}: editorial evidence must contain structured source locators")
        candidate_locations = {(ref["source_id"], ref["locator"]) for ref in candidates[cid]["references"]}
        for location in evidence:
            require(isinstance(location, dict), f"{cid}: editorial evidence must contain structured source locators")
            sid, locator = location.get("source_id"), location.get("locator")
            require((sid, locator) in candidate_locations, f"{cid}: editorial evidence is not a counted candidate location")
            if "exam_id" in location:
                require(location["exam_id"] == sources[sid]["exam_id"], f"{cid}: editorial evidence sitting differs from source")
            if "source_sha256" in location:
                require(location["source_sha256"] == sources[sid]["sha256"], f"{cid}: editorial evidence source hash differs from manifest")
    gaps = {g["candidate_id"]: g for g in pending}
    require(len(gaps) == len(pending), "Duplicate pending candidates")
    expected_pending = {r["candidate_id"] for r in eligible_rows} - set(assignments) - active_editorial
    require(set(gaps) == expected_pending, "Eligible candidates missing from included notes, evidenced editorial decisions or transparent pending list")
    require(not gaps, "Release gate: every accepted eligible EJU candidate requires teaching material; pending must be zero")

    expected_summary = dict(corpus_exam_count=size, official_exam_count=len(official_exams),
                            repository_exam_count=len(repository_exams), official_pdf_count=len(official_sources),
                            official_pdf_pages=sum(s["pages"] for s in official_sources.values()),
                            raw_candidates=len(rows), eligible_candidates=len(eligible_rows),
                            selected_notes=len(notes), covered_candidates=len(assignments), pending_candidates=len(gaps),
                            editorially_excluded=len(active_editorial), selected_by_group=dict(groups), teaching_sources=dict(origins), threshold=3)
    for key, expected in expected_summary.items():
        require(summary.get(key) == expected, f"Summary {key} differs from evidence chain")
    require(set(summary["exams"]) == primary_exams, "Summary primary session list differs from sources")

    exclusions_path = root / "data/occurrence-exclusions.json"
    if exclusions_path.exists():
        exclusions = read_json("data/occurrence-exclusions.json")["exclusions"]
        audit = {a["rule_id"]: a for a in metadata.get("occurrence_exclusion_audit", [])}
        require(set(audit) == {e["id"] for e in exclusions}, "Reviewed occurrence audit does not cover all rules")
        for entry in exclusions:
            require(entry["source_id"] in official_sources, "Reviewed PDF occurrence exclusion uses non-official source")
            require(entry["evidence_kind"] == "source_pdf_sha256" and entry["evidence_sha256"] == official_sources[entry["source_id"]]["sha256"], "Reviewed occurrence exclusion source hash mismatch")
            require(audit[entry["id"]]["excluded_tokens"] in {0, entry["expected_count"]}, "Reviewed occurrence count disagrees with bound rule")

    return dict(status="passed", verified_at=datetime.now(timezone.utc).isoformat(),
                primary_sessions=size, official_sessions=len(official_exams), repository_sessions=len(repository_exams), primary_pdf_sources=len(official_sources),
                corpus_candidates=len(rows), eligible_candidates=len(eligible_rows), included_candidates=len(assignments),
                notes=len(notes), pending_candidates=len(gaps), editorially_excluded=len(active_editorial), groups=dict(groups), teaching_sources=dict(origins),
                reference_adjustments=reference_adjustments,
                checks=["combined EJU primary evidence", "source URL/hash/page coverage", "candidate identities and raw/accepted counts",
                        "hash-bound reference adjustment deltas and preserved raw evidence",
                        "candidate-to-note evidence aggregation", "official/repository origin ledgers", "combined ranks and 8/5/3 high/medium/low groups",
                        "no JLPT study tags", "evidenced editorial exclusions", "zero pending release gate", "cross-file summary consistency"],
                scope="Published artifact consistency. Original PDF bytes, OCR and lexical senses are not revalidated by this check.",
                artifact_sha256=fingerprints)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--output", type=Path, help="Optional JSON report path; omitted means stdout only")
    args = parser.parse_args()
    try:
        result = verify(args.root)
    except (IntegrityError, KeyError, TypeError, OSError) as exc:
        result = dict(status="failed", error=str(exc))
    text = json.dumps(result, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text, encoding="utf-8")
    print(text, end="")
    raise SystemExit(0 if result["status"] == "passed" else 1)


if __name__ == "__main__":
    main()
