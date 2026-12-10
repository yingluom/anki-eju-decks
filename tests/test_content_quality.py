"""Content quality, template integrity, and audio-manifest regression tests."""
from __future__ import annotations

import gzip
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]

SECTION_MAP = {
    "reading": "EJU::読解",
    "listeningReading": "EJU::聴読解",
    "listening": "EJU::聴解",
    "writing": "EJU::記述",
}
NONSTANDARD_POS_PATTERNS = (
    "名詞", "動詞", "形容詞", "形容動詞", "形状詞", "副詞", "接続詞", "連体詞", "接尾語", "可能形",
)


def strip_furigana(text: str) -> str:
    s = re.sub(r"</?b>", "", text)
    s = re.sub(r"\[[^\]]*\]", "", s)
    return re.sub(r"\s+", "", s)


class ContentQualityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.notes_doc = json.loads(gzip.decompress((ROOT / "deck-source/notes.json.gz").read_bytes()))
        cls.notes = cls.notes_doc["notes"]
        cls.supp = json.loads((ROOT / "data/supplemental-vocabulary.json").read_text(encoding="utf-8"))
        cls.provenance = json.loads(gzip.decompress((ROOT / "data/provenance.json.gz").read_bytes()))
        cls.basic = json.loads((ROOT / "data/basic-words.json").read_text(encoding="utf-8"))
        cls.schema = json.loads((ROOT / "data/schema.json").read_text(encoding="utf-8"))
        cls.generated_media = json.loads((ROOT / "data/generated-media.json").read_text(encoding="utf-8"))

    def test_no_duplicate_headword_reading_pairs(self):
        seen = {}
        dups = []
        for note in self.notes:
            f = note["fields"]
            key = (f["VocabKanji"], f["VocabFurigana"])
            if key in seen:
                dups.append((key, seen[key], f["NoteID"]))
            seen[key] = f["NoteID"]
        self.assertEqual(dups, [], f"Duplicate (VocabKanji, VocabFurigana) pairs: {dups}")

    def test_sort_field_is_zero_padded_rank_everywhere(self):
        self.assertEqual(self.schema["model"]["sort_field"], "Sort")
        for note in self.notes:
            f = note["fields"]
            rank = int(f["EjuRank"])
            self.assertEqual(f["Sort"], f"{rank:04d}", f"Bad Sort on {f['NoteID']}: {f['Sort']!r}")

    def test_standardized_pos_and_no_boilerplate_vocab_plus(self):
        for note in self.notes:
            f = note["fields"]
            pos = f["VocabPoS"]
            self.assertTrue(pos.strip(), f"Empty VocabPoS on {f['NoteID']}")
            for bad in NONSTANDARD_POS_PATTERNS:
                self.assertNotIn(bad, pos, f"Nonstandard PoS {pos!r} on {f['VocabKanji']}")
            self.assertNotIn("本项目依据 EJU 真题新增", f["VocabPlus"], f"Boilerplate VocabPlus on {f['VocabKanji']}")

    def test_project_authored_highlights_and_pitches(self):
        supp_by_key = {(e["lemma"], e["reading"]): e for e in self.supp["notes"]}
        self.assertEqual(len(supp_by_key), 190)
        proj = [n for n in self.notes if n["teaching_source"] == "project_authored"]
        self.assertEqual(len(proj), 190)
        for note in proj:
            f = note["fields"]
            sf = f["SentFurigana1"]
            self.assertIn("<b>", sf, f"Missing <b> highlight on {f['VocabKanji']}")
            self.assertEqual(strip_furigana(sf), f["SentKanji1"], f"Furigana mismatch on {f['VocabKanji']}")
            pitch = f["VocabPitch"].strip()
            if pitch:
                self.assertRegex(pitch, r"^[⓪①②③④⑤⑥⑦⑧⑨⑩⑪⑫]+$", f"Invalid pitch {pitch!r} on {f['VocabKanji']}")
        for entry in self.supp["notes"]:
            if entry.get("pitch"):
                self.assertIn(entry.get("pitch_source"), {"unidic-2.1.2", "unidic-2.1.2-compound"})

    def test_section_tags_and_basic_words_tags_match_sources(self):
        basic_set = {(w["headword"], w["reading"]) for w in self.basic["words"]}
        for note in self.notes:
            f = note["fields"]
            nid = f["NoteID"]
            tags = set(note["tags"])
            refs = self.provenance[nid]
            expected_sections = {SECTION_MAP[r["section"]] for r in refs if r["section"] in SECTION_MAP}
            actual_sections = {t for t in tags if t in SECTION_MAP.values()}
            self.assertEqual(actual_sections, expected_sections, f"Section tags mismatch for {nid}")
            is_basic = (f["VocabKanji"], f["VocabFurigana"]) in basic_set
            self.assertEqual("EJU::基础词" in tags, is_basic, f"Basic word tag mismatch for {f['VocabKanji']}")

    def test_templates_have_valid_links_and_eju_attribution(self):
        tdir = ROOT / "deck-source/templates"
        for name in ("eju-日-中-front.html", "eju-中-日-front.html"):
            text = (tdir / name).read_text(encoding="utf-8")
            self.assertNotIn("5mdld/anki-jlpt-decks/releases", text)
            self.assertNotIn("README.md#卡片设置", text)
            self.assertIn("README.md#修改跳转的链接", text)
            self.assertIn("EjuSectionBadge", text)
        for name in ("eju-日-中-back.html", "eju-中-日-back.html"):
            text = (tdir / name).read_text(encoding="utf-8")
            self.assertIn("Microsoft Edge Neural TTS", text)
            self.assertIn("setLang()", text)
            self.assertIn("setType()", text)

    def test_readme_anchors_referenced_by_templates_exist(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        headings = {
            re.sub(r"[^\w\u4e00-\u9fff-]+", "", h.strip().lower().replace(" ", "-"))
            for h in re.findall(r"^#{1,6}\s+(.+)$", readme, flags=re.M)
        }
        tdir = ROOT / "deck-source/templates"
        for name in ("eju-日-中-front.html", "eju-中-日-front.html"):
            text = (tdir / name).read_text(encoding="utf-8")
            for anchor in re.findall(r"README\.md#([^\s'\"`)]+)", text):
                norm_anchor = re.sub(r"[^\w\u4e00-\u9fff-]+", "", anchor.strip().lower())
                self.assertIn(norm_anchor, headings, f"Missing README heading for anchor #{anchor}")

    def test_generated_neural_audio_manifest(self):
        self.assertEqual(self.generated_media["generator"]["engine"], "edge-tts")
        self.assertEqual(len(self.generated_media["notes"]), 190)
        self.assertEqual(len(self.generated_media["files"]), 379)
        self.assertGreaterEqual(len(self.generated_media["bundles"]), 1)


if __name__ == "__main__":
    unittest.main()
