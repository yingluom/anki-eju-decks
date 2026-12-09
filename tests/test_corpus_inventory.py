"""Corpus-first invariants independent of upstream teaching assets."""
import hashlib
import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from corpus_inventory import apply_reference_adjustments, build_inventory, merge_inventories


def unit(text, exam="jp-2018-1", locator="p.1"):
    return dict(text=text, exam_id=exam, source_id=exam + "/booklet",
                section="booklet", locator=locator,
                url="https://example.invalid/paper.pdf#page=1", ocr=False)


class CorpusInventoryTests(unittest.TestCase):
    def inventory(self, units, **rules):
        return build_inventory(units, {"min_exam_count": 1, **rules})

    def test_candidates_exist_without_upstream_and_keep_compounds(self):
        data = self.inventory([unit("留学生は研究室で温暖化と生態系を研究した。")])
        words = {r["lemma"] for r in data["candidates"] if r["eligible"]}
        self.assertTrue({"留学生", "研究室", "温暖化", "生態系", "研究"}.issubset(words))
        self.assertFalse(data["metadata"]["upstream_vocabulary_required"])

    def test_inflections_recover_dictionary_form_reading(self):
        data = self.inventory([unit("昨日走った。今日走ります。明日も走る。")])
        rows = [r for r in data["candidates"] if r["lemma"] == "走る"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["reading"], "ハシル")
        self.assertEqual(rows[0]["token_count"], 3)

    def test_homograph_readings_are_not_merged(self):
        data = self.inventory([unit("上手から登場する。彼は歌が上手だ。")])
        rows = [r for r in data["candidates"] if r["lemma"] == "上手"]
        self.assertEqual({r["reading"] for r in rows}, {"カミテ", "ジョウズ"})
        self.assertEqual(len({r["candidate_id"] for r in rows}), 2)

    def test_number_latin_footer_and_suffix_are_not_eligible(self):
        data = self.inventory([unit("30人が参加した。 APAN STUDENT 20 2020")])
        words = {r["lemma"] for r in data["candidates"] if r["eligible"]}
        self.assertFalse({"30", "APAN", "スチューデント", "人"} & words)
        self.assertIn("参加", words)

    def test_exam_frequency_and_duplicate_units(self):
        data = self.inventory([unit("調査を調査で確認する。"),
                               unit("調査を調査で確認する。", locator="p.2"),
                               unit("調査する。", exam="jp-2017-2")])
        row = next(r for r in data["candidates"] if r["lemma"] == "調査")
        self.assertEqual((row["exam_count"], row["token_count"], len(row["references"])), (2, 3, 2))

    def test_threshold_preserves_raw_candidates_and_stable_identity(self):
        a = self.inventory([unit("研究室で調査した。")], min_exam_count=3)
        b = self.inventory([unit("研究室で調査した。"), unit("調査した。", exam="jp-2017-1")])
        ar = next(r for r in a["candidates"] if r["lemma"] == "研究室")
        br = next(r for r in b["candidates"] if r["lemma"] == "研究室")
        self.assertFalse(ar["eligible"])
        self.assertIn("below_min_exam_count", ar["exclusion_reasons"])
        self.assertEqual(ar["candidate_id"], br["candidate_id"])

    def test_private_contexts_do_not_leak_into_public_output(self):
        contexts = {}
        data = build_inventory([unit("この研究室では植物を研究する。")],
                               {"min_exam_count": 1}, context_sink=contexts)
        self.assertTrue(contexts)
        self.assertFalse(any("fragment" in row for row in data["candidates"]))

    def test_grammar_occurrences_do_not_inflate_or_discard_lexical_word(self):
        data = self.inventory([unit("私にとって必要なことだ。これは私が取った。"),
                               unit("彼にとって大切だ。", exam="jp-2017-1")])
        row = next(r for r in data["candidates"] if r["lemma"] == "取る")
        self.assertEqual((row["raw_exam_count"], row["raw_token_count"]), (2, 3))
        self.assertEqual((row["exam_count"], row["token_count"]), (1, 1))
        self.assertTrue(row["eligible"])
        self.assertEqual(sum(r["count"] for r in row["references"]), 1)

    def test_ni_tsuite_is_not_standalone_verb(self):
        data = self.inventory([unit("この問題について考えた。")])
        rows = [r for r in data["candidates"] if r["lemma"] == "つく"]
        self.assertEqual(len(rows), 1)
        self.assertEqual((rows[0]["token_count"], rows[0]["raw_token_count"]), (0, 1))
        self.assertFalse(rows[0]["eligible"])

    def test_latin_normalization_does_not_quarantine_real_japanese(self):
        data = self.inventory([unit("STUDENT スチューデント")])
        row = next(r for r in data["candidates"] if r["lemma"] == "スチューデント")
        self.assertEqual((row["raw_token_count"], row["token_count"]), (2, 1))
        self.assertTrue(row["eligible"])

    def test_reviewed_occurrences_keep_real_word_on_other_page(self):
        malformed = unit("機械を停止きせる。よ\n\nうにする。", locator="p.1")
        genuine = unit("祖父はきせるを使う。うにを食べる。", locator="p.2")
        digest = hashlib.sha256(malformed["text"].encode()).hexdigest()
        exclusions = [dict(source_id=malformed["source_id"], locator="p.1", surface=s,
                           lemma=l, reading=r, reason="reviewed_ocr_fragment",
                           evidence_sha256=digest, expected_count=1)
                      for s, l, r in [("きせる", "キセル", "キセル"), ("うに", "雲丹", "ウニ")]]
        data = self.inventory([malformed, genuine], inventory_occurrence_exclusions=exclusions)
        for lemma in ("キセル", "雲丹"):
            row = next(r for r in data["candidates"] if r["lemma"] == lemma)
            self.assertEqual((row["raw_token_count"], row["token_count"]), (2, 1))
            self.assertTrue(row["eligible"])
            self.assertEqual([r["locator"] for r in row["references"]], ["p.2"])

    def test_pdf_hash_is_checked_and_cleaned_occurrence_may_be_absent(self):
        source = unit("機械を停止きせる。")
        exclusion = dict(source_id=source["source_id"], locator="p.1", surface="きせる",
                         lemma="キセル", reading="キセル", reason="reviewed_ocr_fragment",
                         evidence_kind="source_pdf_sha256", evidence_sha256="a" * 64, expected_count=1)
        with self.assertRaisesRegex(ValueError, "different PDF bytes"):
            self.inventory([source], inventory_occurrence_exclusions=[exclusion],
                           inventory_source_sha256={source["source_id"]: "b" * 64})
        data = self.inventory([unit("機械を停止させる。")], inventory_occurrence_exclusions=[exclusion],
                              inventory_source_sha256={source["source_id"]: "a" * 64})
        self.assertEqual(data["metadata"]["occurrence_exclusion_audit"][0]["status"], "already_absent_after_cleaning")

    def test_reviewed_nonzero_count_change_is_rejected(self):
        source = unit("停止きせる。発展きせる。")
        exclusion = dict(source_id=source["source_id"], locator="p.1", surface="きせる",
                         lemma="キセル", reading="キセル", reason="reviewed_ocr_fragment",
                         evidence_kind="source_pdf_sha256", evidence_sha256="a" * 64, expected_count=1)
        with self.assertRaisesRegex(ValueError, "occurrence count changed"):
            self.inventory([source], inventory_occurrence_exclusions=[exclusion],
                           inventory_source_sha256={source["source_id"]: "a" * 64})

    def test_merged_main_corpus_can_reach_threshold_across_both_sources(self):
        rules = {"min_exam_count": 3, "inventory_split_mode": "B"}
        official = build_inventory([unit("調査を行った。", exam="jp-2011-1"),
                                    unit("調査を続けた。", exam="jp-2012-1")], rules)
        repository = build_inventory([unit("調査を調査で確認する。", exam="jp-2020-2")], rules)
        before = copy.deepcopy((official, repository))
        merged = merge_inventories(official, repository, rules)
        row = next(r for r in merged["candidates"] if r["lemma"] == "調査")
        self.assertEqual((row["exam_count"], row["token_count"]), (3, 4))
        self.assertEqual((row["official_exam_count"], row["repository_exam_count"]), (2, 1))
        self.assertTrue(row["eligible"])
        self.assertEqual(row["corpus_exam_count"], 3)
        self.assertEqual((official, repository), before)
        self.assertFalse(merged["metadata"]["upstream_vocabulary_required"])

    def test_merge_rejects_overlapping_sessions_until_question_deduplication(self):
        official = self.inventory([unit("調査を行った。")])
        repository = self.inventory([unit("研究を続けた。")])
        with self.assertRaisesRegex(ValueError, "question-level deduplication"):
            merge_inventories(official, repository, {"min_exam_count": 1})

    def test_merge_keeps_raw_exclusions_without_quarantining_other_source(self):
        official = self.inventory([unit("STUDENT", exam="jp-2011-1")])
        repository = self.inventory([unit("スチューデント", exam="jp-2020-2")])
        merged = merge_inventories(official, repository, {"min_exam_count": 1})
        row = next(r for r in merged["candidates"] if r["lemma"] == "スチューデント")
        self.assertEqual((row["raw_token_count"], row["token_count"]), (2, 1))
        self.assertTrue(row["eligible"])
        self.assertEqual(row["official_token_count"], 0)
        self.assertEqual(row["repository_token_count"], 1)

    def test_merge_rejects_corrupted_input_counts(self):
        official = self.inventory([unit("研究", exam="jp-2011-1")])
        repository = self.inventory([unit("研究", exam="jp-2020-2")])
        next(r for r in repository["candidates"] if r["lemma"] == "研究")["token_count"] = 999
        with self.assertRaisesRegex(ValueError, "counts disagree with evidence"):
            merge_inventories(official, repository, {"min_exam_count": 1})

    def adjustment_fixture(self):
        rules = {"min_exam_count": 3}
        official = build_inventory([unit("研究を研究した。研究室。", exam="jp-2011-1"),
                                    unit("研究した。研究室。", exam="jp-2012-1")], rules)
        repository = build_inventory([unit("研究する。研究室。", exam="jp-2020-2")], rules)
        combined = merge_inventories(official, repository, rules)
        row = next(r for r in combined["candidates"] if r["lemma"] == "研究")
        hashes = {r["source_id"]: "a" * 64 for r in row["references"]}
        adjustments = [dict(id="adjust-" + ref["exam_id"], candidate_id=row["candidate_id"],
                            source_id=ref["source_id"], locator=ref["locator"], surface="研究",
                            remove_count=1, expected_ref_count=ref["count"], expected_surface_count=4,
                            reason="Reviewed false occurrence at the specified source location",
                            evidence_sha256="a" * 64)
                       for ref in row["references"] if ref["exam_id"] != "jp-2020-2"]
        return combined, adjustments, hashes

    def test_reference_adjustments_preserve_raw_and_recount_both_origins(self):
        combined, adjustments, hashes = self.adjustment_fixture()
        row = next(r for r in combined["candidates"] if r["lemma"] == "研究")
        # Protect even callers that reuse the exact same containers for raw.
        row["raw_references"] = row["references"]
        row["raw_surfaces"] = row["surfaces"]
        before = copy.deepcopy(combined)
        adjusted = apply_reference_adjustments(combined, adjustments, hashes)
        self.assertEqual(combined, before)
        before_by_id = {r["candidate_id"]: r for r in before["candidates"]}
        for after in adjusted["candidates"]:
            original = before_by_id[after["candidate_id"]]
            self.assertEqual({k: v for k, v in after.items() if k.startswith("raw_")},
                             {k: v for k, v in original.items() if k.startswith("raw_")})
        row = next(r for r in adjusted["candidates"] if r["lemma"] == "研究")
        self.assertEqual((row["exam_count"], row["token_count"]), (2, 2))
        self.assertEqual(row["surfaces"], {"研究": 2})
        self.assertEqual((row["official_token_count"], row["repository_token_count"]), (1, 1))
        self.assertEqual((row["official_exam_count"], row["repository_exam_count"]), (1, 1))
        self.assertFalse(row["eligible"])
        self.assertIsNone(row["rank"])
        self.assertEqual(next(r for r in adjusted["candidates"] if r["lemma"] == "研究室")["rank"], 1)
        self.assertEqual(adjusted["metadata"]["eligible_candidates"], 1)
        self.assertEqual(adjusted["metadata"]["reference_adjustment_summary"]["removed_tokens"], 2)
        self.assertEqual([a["surface_count_after"] for a in adjusted["metadata"]["reference_adjustment_audit"]], [2, 2])
        with self.assertRaisesRegex(ValueError, "already has reference adjustments"):
            apply_reference_adjustments(adjusted, adjustments, hashes)

    def test_reference_adjustment_hash_count_and_surface_mismatches_fail_atomically(self):
        combined, adjustments, hashes = self.adjustment_fixture()
        before = copy.deepcopy(combined)
        for key, value, expected_error in [
            ("evidence_sha256", "b" * 64, "source hash mismatch"),
            ("expected_ref_count", 999, "expected_ref_count mismatch"),
            ("expected_surface_count", 999, "expected_surface_count mismatch"),
            ("surface", "別の表層", "surface count is insufficient"),
            ("locator", "p.999", "not accepted evidence")]:
            with self.subTest(key=key):
                damaged = copy.deepcopy(adjustments)
                damaged[0][key] = value
                with self.assertRaisesRegex(ValueError, expected_error):
                    apply_reference_adjustments(combined, damaged, hashes)
                self.assertEqual(combined, before)


if __name__ == "__main__":
    unittest.main()
