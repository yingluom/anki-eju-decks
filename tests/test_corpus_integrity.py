"""Evidence corruption must fail the independent artifact verifier."""
import copy
import csv
import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_corpus import IntegrityError, stable_candidate_id, verify


def write_json(root, name, value):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def write_frequency(root, rows):
    with (root / "data/frequency.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fixture(root):
    sources, refs = [], []
    for year in (2011, 2012, 2013):
        eid = f"jp-{year}-1"
        sid = eid + "/booklet"
        url = f"https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/{year}.pdf"
        sources.append(dict(id=sid, exam_id=eid, year=year, session=1, section="booklet",
                            kind="jasso_official_public_sample", statistics_role="primary",
                            sha256=f"{year:064x}", pages=1, url=url))
        refs.append(dict(source_id=sid, exam_id=eid, section="booklet", locator="p.1",
                         url=url + "#page=1", ocr=False, count=1))
    extra = dict(id="jp-2020-2/repository", exam_id="jp-2020-2", year=2020, session=2, section="mixed",
                 kind="user_repository_transcription", statistics_role="primary",
                 sha256="d" * 64, url="https://github.com/example/exam/blob/fixed/jp-2020-2.json")
    sources.append(extra)
    repository = [dict(source_id=extra["id"], exam_id=extra["exam_id"], section="reading",
                         locator="reading/q1/body", url=extra["url"], ocr=False, count=7)]
    official_refs = copy.deepcopy(refs)
    refs.extend(repository)
    exams = [r["exam_id"] for r in refs]
    candidate = dict(lemma="研究", reading="ケンキュウ", pos=["名詞", "普通名詞", "サ変可能", "*"],
                     exam_count=4, token_count=10, exams=exams, references=refs,
                     raw_exam_count=4, raw_token_count=10, raw_exams=exams, raw_references=refs,
                     surfaces={"研究": 10}, raw_surfaces={"研究": 10}, corpus_exam_count=4,
                     official_exam_count=3, official_token_count=3, repository_exam_count=1, repository_token_count=7,
                     lexical_eligible=True, frequency_eligible=True, eligible=True, rank=1,
                     deck_status="included", note_id="EJU-test")
    candidate["candidate_id"] = stable_candidate_id(candidate)
    cid = candidate["candidate_id"]
    inventory = dict(metadata=dict(candidate_basis="corpus_only", upstream_vocabulary_required=False,
                                   corpus_policy="combined_eju_past_papers",
                                   min_exam_count=3, split_mode="B", exams=exams, corpus_exam_count=4,
                                   official_exams=exams[:3], repository_exams=exams[3:],
                                   official_exam_count=3, repository_exam_count=1,
                                   total_candidates=1, eligible_candidates=1), candidates=[candidate])
    note = dict(fields=dict(NoteID="EJU-test", EjuExamCount="4", EjuTokenCount="10", EjuCorpusSize="4", EjuRank="1"),
                candidate_ids=[cid], deck="EJU 高频词::03 低频", teaching_source="egg_rolls",
                tags=["EJU::低频", "EJU::过去问"])
    frequencies = [dict(rank=1, note_id="EJU-test", headword="研究", reading="けんきゅう",
                        exam_count=4, official_exam_count=3, token_count=10, official_token_count=3,
                        corpus_exam_count=4, candidate_ids=json.dumps([cid]), exams=json.dumps(exams),
                        study_group="03 低频", teaching_source="egg_rolls",
                        repository_exam_count=1, repository_token_count=7)]
    summary = dict(candidate_basis="eju_corpus_first", corpus_policy="combined_eju_past_papers",
                   corpus_exam_count=4, official_exam_count=3,
                   repository_exam_count=1, official_pdf_count=3, official_pdf_pages=3,
                   raw_candidates=1, eligible_candidates=1,
                   selected_notes=1, covered_candidates=1, pending_candidates=0,
                   editorially_excluded=0, selected_by_group={"EJU 高频词::03 低频": 1}, teaching_sources={"egg_rolls": 1},
                   threshold=3, exams=exams)
    write_json(root, "data/selection-rules.json", dict(corpus_policy="combined_eju_past_papers", priority_exam_count=8,
                                                     medium_exam_count=5, min_exam_count=3, inventory_split_mode="B"))
    write_json(root, "data/corpus-summary.json", summary)
    write_json(root, "data/corpus-inventory.json", inventory)
    write_json(root, "data/sources.json", {"sources": sources})
    write_json(root, "deck-source/notes.json", {"notes": [note]})
    write_json(root, "data/provenance.json", {"EJU-test": refs})
    write_json(root, "data/official-provenance.json", {"EJU-test": official_refs})
    write_json(root, "data/repository-provenance.json", {"EJU-test": repository})
    write_json(root, "data/unmatched-review.json", [])
    write_frequency(root, frequencies)
    return dict(inventory=inventory, frequencies=frequencies, note=note,
                repository=repository, sources=sources, summary=summary)


class CorpusIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.data = fixture(self.root)

    def tearDown(self):
        self.directory.cleanup()

    def test_valid_separated_evidence_without_original_material(self):
        report = verify(self.root)
        self.assertEqual(report["status"], "passed")
        self.assertEqual(report["primary_sessions"], 4)
        self.assertEqual(report["official_sessions"], 3)
        self.assertEqual(report["repository_sessions"], 1)

    def test_changed_card_frequency_is_rejected(self):
        self.data["frequencies"][0]["token_count"] = 300
        write_frequency(self.root, self.data["frequencies"])
        with self.assertRaisesRegex(IntegrityError, "frequency token_count"):
            verify(self.root)

    def test_uploaded_papers_cannot_be_hidden_as_supplementary(self):
        self.data["sources"][-1]["statistics_role"] = "supplemental_only"
        write_json(self.root, "data/sources.json", {"sources": self.data["sources"]})
        with self.assertRaisesRegex(IntegrityError, "must be primary"):
            verify(self.root)

    def test_origin_ledger_cannot_disguise_uploaded_papers_as_jasso(self):
        write_json(self.root, "data/official-provenance.json", {"EJU-test": self.data["repository"]})
        with self.assertRaisesRegex(IntegrityError, "wrong origin split"):
            verify(self.root)

    def test_missing_pending_candidate_is_rejected(self):
        inventory = self.data["inventory"]
        row = copy.deepcopy(inventory["candidates"][0])
        row.update(lemma="温暖化", reading="オンダンカ", surfaces={"温暖化": 10}, raw_surfaces={"温暖化": 10},
                   rank=1, deck_status="pending_review")
        row.pop("note_id")
        row["candidate_id"] = stable_candidate_id(row)
        inventory["candidates"][0]["rank"] = 2
        inventory["candidates"].append(row)
        inventory["metadata"].update(total_candidates=2, eligible_candidates=2)
        write_json(self.root, "data/corpus-inventory.json", inventory)
        with self.assertRaisesRegex(IntegrityError, "transparent pending list"):
            verify(self.root)

    def add_uncovered_candidate(self, status):
        inventory = self.data["inventory"]
        row = copy.deepcopy(inventory["candidates"][0])
        row.update(lemma="温暖化", reading="オンダンカ", surfaces={"温暖化": 10}, raw_surfaces={"温暖化": 10},
                   rank=1, deck_status=status)
        row.pop("note_id")
        row["candidate_id"] = stable_candidate_id(row)
        inventory["candidates"][0]["rank"] = 2
        inventory["candidates"].append(row)
        inventory["metadata"].update(total_candidates=2, eligible_candidates=2)
        self.data["summary"].update(raw_candidates=2, eligible_candidates=2)
        write_json(self.root, "data/corpus-inventory.json", inventory)
        write_json(self.root, "data/corpus-summary.json", self.data["summary"])
        return row

    def test_transparent_pending_still_blocks_complete_release(self):
        row = self.add_uncovered_candidate("needs_teaching_material")
        write_json(self.root, "data/unmatched-review.json", [{"candidate_id": row["candidate_id"], "reason": "needs_material"}])
        with self.assertRaisesRegex(IntegrityError, "pending must be zero"):
            verify(self.root)

    def test_editorial_exclusion_requires_preserved_reason_and_evidence(self):
        row = self.add_uncovered_candidate("editorial_exclusion")
        reason = "Reviewed token is a malformed OCR fragment in the identified pages"
        row["editorial_reason"] = reason
        write_json(self.root, "data/corpus-inventory.json", self.data["inventory"])
        self.data["summary"]["editorially_excluded"] = 1
        write_json(self.root, "data/corpus-summary.json", self.data["summary"])
        entry = {"candidate_id": row["candidate_id"], "reason": reason, "evidence": [{"source_id": row["references"][0]["source_id"], "locator": "p.1"}]}
        write_json(self.root, "data/editorial-decisions.json", {"exclusions": [entry]})
        self.assertEqual(verify(self.root)["editorially_excluded"], 1)
        entry["evidence"][0]["locator"] = "p.999"
        write_json(self.root, "data/editorial-decisions.json", {"exclusions": [entry]})
        with self.assertRaisesRegex(IntegrityError, "not a counted candidate location"):
            verify(self.root)
        entry["evidence"] = []
        write_json(self.root, "data/editorial-decisions.json", {"exclusions": [entry]})
        with self.assertRaisesRegex(IntegrityError, "lacks linguistic reason/evidence"):
            verify(self.root)

    def test_jlpt_group_tag_is_rejected(self):
        self.data["note"]["tags"].append("JLPT::N2")
        write_json(self.root, "deck-source/notes.json", {"notes": [self.data["note"]]})
        with self.assertRaisesRegex(IntegrityError, "JLPT study tag"):
            verify(self.root)

    def test_unverifiable_source_hash_is_rejected(self):
        self.data["sources"][0]["sha256"] = "unknown"
        write_json(self.root, "data/sources.json", {"sources": self.data["sources"]})
        with self.assertRaisesRegex(IntegrityError, "missing source SHA-256"):
            verify(self.root)

    def test_reference_adjustment_delta_is_bound_to_raw_evidence_and_source_hash(self):
        row = self.data["inventory"]["candidates"][0]
        row["references"] = copy.deepcopy(row["references"])
        repository_ref = row["references"][-1]
        repository_ref["count"] = 6
        row.update(token_count=9, surfaces={"研究": 9}, repository_token_count=6,
                   reference_adjustment_ids=["adjust-check"])
        entry = dict(id="adjust-check", candidate_id=row["candidate_id"],
                     source_id=repository_ref["source_id"], locator=repository_ref["locator"],
                     surface="研究", remove_count=1, expected_ref_count=7, expected_surface_count=10,
                     reason="Reviewed false occurrence at this location", evidence_sha256="d" * 64)
        audit = {k: v for k, v in entry.items() if k != "id"}
        audit.update(rule_id=entry["id"], exam_id=repository_ref["exam_id"], status="applied",
                     ref_count_before=7, ref_count_after=6, surface_count_before=10, surface_count_after=9)
        meta = self.data["inventory"]["metadata"]
        meta.update(reference_adjustment_audit=[audit],
                    reference_adjustment_summary=dict(rules=1, affected_candidates=1, removed_tokens=1,
                        before_eligible_candidates=1, after_eligible_candidates=1,
                        before_accepted_tokens=10, after_accepted_tokens=9),
                    counters={"reviewed_reference_tokens_excluded": 1})
        self.data["note"]["fields"]["EjuTokenCount"] = "9"
        self.data["frequencies"][0].update(token_count=9, repository_token_count=6)
        write_json(self.root, "data/corpus-inventory.json", self.data["inventory"])
        write_json(self.root, "data/provenance.json", {"EJU-test": row["references"]})
        write_json(self.root, "data/repository-provenance.json", {"EJU-test": [repository_ref]})
        write_json(self.root, "deck-source/notes.json", {"notes": [self.data["note"]]})
        write_json(self.root, "data/reference-adjustments.json", {"adjustments": [entry]})
        write_frequency(self.root, self.data["frequencies"])
        self.assertEqual(verify(self.root)["reference_adjustments"], 1)
        audit["ref_count_after"] = 5
        write_json(self.root, "data/corpus-inventory.json", self.data["inventory"])
        with self.assertRaisesRegex(IntegrityError, "audit reference result differs"):
            verify(self.root)
        audit["ref_count_after"] = 6
        write_json(self.root, "data/corpus-inventory.json", self.data["inventory"])
        entry["evidence_sha256"] = "e" * 64
        write_json(self.root, "data/reference-adjustments.json", {"adjustments": [entry]})
        with self.assertRaisesRegex(IntegrityError, "adjustment source hash mismatch"):
            verify(self.root)

    def test_gzip_artifacts_use_real_paths_and_compressed_hashes(self):
        import hashlib
        paths = ["data/corpus-inventory.json", "data/provenance.json", "deck-source/notes.json"]
        for relative in paths:
            original = self.root / relative
            target = self.root / (relative + ".gz")
            target.write_bytes(gzip.compress(original.read_bytes(), mtime=0))
            original.unlink()
        report = verify(self.root)
        self.assertEqual(report["status"], "passed")
        for relative in paths:
            actual = relative + ".gz"
            self.assertNotIn(relative, report["artifact_sha256"])
            self.assertEqual(report["artifact_sha256"][actual], hashlib.sha256((self.root / actual).read_bytes()).hexdigest())


if __name__ == "__main__":
    unittest.main()
