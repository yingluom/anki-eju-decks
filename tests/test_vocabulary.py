"""Protect corpus exclusions and lexical boundaries that materially affect DF."""
import importlib.util
import json
import os
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/build_vocabulary.py"
spec = importlib.util.spec_from_file_location("vocabulary", SCRIPT)
vocabulary = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vocabulary)


class CleaningTests(unittest.TestCase):
    def test_licensing_notices_are_not_vocabulary(self):
        for notice in (
            "試験問題として成立していますが、著作権上の都合により本問題のウェブ掲載はいたしません。",
            "試験問題としては成立していますが、著作権上の都合により本問題のウェブ掲載よいたしません。",
            "(出版上の都合により本問題は掲載されていません)",
        ):
            with self.subTest(notice=notice):
                self.assertNotIn("掲載", vocabulary.clean_text(notice)[0])
                self.assertNotIn("都合", vocabulary.clean_text(notice)[0])

    def test_real_content_is_preserved(self):
        actual = "新聞に記事を掲載した。著作権の問題を考える。"
        self.assertEqual(vocabulary.clean_text(actual)[0], actual)

    def test_instructions_are_structural(self):
        self.assertEqual(vocabulary.clean_text("日本語－1\n記述問題\n説明\n解答用紙に書いてください。", pdf=True)[1], "section_instructions_or_practice")
        self.assertEqual(vocabulary.clean_text("環境問題について説明してください。", pdf=True)[1], "kept")


@unittest.skipUnless(os.environ.get("UPSTREAM_NOTES"), "Set UPSTREAM_NOTES to the pinned upstream TSV for lexical regression checks")
class LexicalTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rules = json.loads((SCRIPT.parents[1] / "data/selection-rules.json").read_text())
        cls.lex = vocabulary.Lexicon(os.environ["UPSTREAM_NOTES"], rules)

    def words(self, text):
        counts, _, _ = self.lex.matches(text)
        return {self.lex.meta[uid]["headword"]: count for uid, count in counts.items()}

    def test_verb_is_not_its_nominal_form(self):
        self.assertEqual(self.words("これを行いました。"), {"行う": 1})
        self.assertIn("行い", self.words("日々の行いが大切だ。"))

    def test_compound_is_not_substring_matching(self):
        words = self.words("人間が考え方を変えた。")
        self.assertIn("人間", words)
        self.assertNotIn("人", words)
        self.assertIn("考え方", words)
        self.assertNotIn("考える", words)

    def test_inflected_word_and_base_form(self):
        self.assertIn("取り組む", self.words("取り組んでいます。"))
        self.assertIn("言う", self.words("そう言う。"))

    def test_conjunction_is_not_conditional_suffix(self):
        self.assertNotIn("すると", self.words("調査すると分かる。"))
        self.assertIn("すると", self.words("すると、問題が見つかった。"))

    def test_numbered_labels_are_not_number_cards(self):
        words = self.words("1番の3問に答えてください。")
        self.assertNotIn("一", words)
        self.assertNotIn("三", words)

    def test_katakana_etymology_is_not_a_reading(self):
        words = self.words("エネルギーをテーマに、インターネットでデザインを調べる。")
        for word in ("エネルギー", "テーマ", "インターネット", "デザイン"):
            self.assertIn(word, words)

    def test_contextual_token_boundaries_and_homographs(self):
        self.assertIn("十分", self.words("十分な時間がある。"))
        self.assertNotIn("十分", self.words("十分間だけ待つ。"))

    def test_known_reading_variants_keep_original_fields(self):
        words = self.words("日本の身近な問題を考える。")
        self.assertIn("日本", words)
        self.assertIn("身近", words)

    def test_potential_forms_use_dictionary_normalization(self):
        self.assertIn("使う", self.words("この装置が使える。"))
        self.assertIn("読む", self.words("本が読める。"))


if __name__ == "__main__":
    unittest.main()
