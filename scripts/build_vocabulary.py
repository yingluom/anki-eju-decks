#!/usr/bin/env python3
"""Derive traceable EJU sample frequencies and retain the exact upstream notes.

Raw question text stays in local caches. Public outputs contain word counts and
source locators, never whole exam passages. Run with --help for source paths.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from bs4 import BeautifulSoup
from sudachipy import dictionary, tokenizer

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM_COMMIT = "bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2"
EXAM_COMMIT = "d4cfe355da7decee73fba644a4e276114b0b3743"
FIELD_NAMES = [
    "NoteID", "VocabKanji", "VocabPitch", "VocabPoS", "VocabFurigana",
    "VocabDefSC", "VocabDefTC", "VocabPlus", "VocabAudio",
    *[f"{name}{n}" for n in range(1, 5) for name in
      ("SentType", "SentKanji", "SentFurigana", "SentDefSC", "SentDefTC", "SentAudio")],
    "Sort", "Alt1", "Alt2",
]
EXTRA_FIELDS = ["UpstreamNoteID", "EjuExamCount", "EjuTokenCount", "EjuCorpusSize", "EjuRank", "EjuSources"]
JP = r"\u3040-\u30ff\u3400-\u9fffー"
SPEAKER = r"(?:女子学生|男子学生|女子留学生|男子留学生|女の学生|男の学生|女の人|男の人|先生|教授|事務員|店員|学生|女性|男性|女|男|ナレーション)"


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def norm(text):
    return unicodedata.normalize("NFKC", text)


def plain(text):
    return BeautifulSoup(text or "", "html.parser").get_text("", strip=False)


def kana(text):
    text = norm(plain(text))
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c for c in text if not c.isspace()).replace("ヂ", "ジ").replace("ヅ", "ズ")


def headword(text):
    text = re.sub(r"\[[^\]]*\]", "", plain(text))
    text = re.sub(r"\((?:副|名|動|形|接|助|代)[^)]*\)", "", norm(text))
    return re.sub(r"\s+", "", text)


def clean_text(text, pdf=False):
    """Structural exclusions; never globally remove content words like 著作権."""
    text = norm(plain(text)).replace("\r", "")
    compact = re.sub(r"\s+", "", text)
    if pdf and ("問題冊子" in compact[:450] and
                any(x in compact for x in ("試験全体に関する注意", "問題冊子に関する注意", "試験開始の合図"))):
        return "", "cover_instructions"
    top = re.sub(r"^日本語[―—ー一\-]?\d+", "", compact)
    if pdf and re.match(r"(?:記述|読解|聴読解|聴解)問題(?:説明|練習)", top):
        return "", "section_instructions_or_practice"
    # OCR can add spaces even inside a word. Rejoin horizontal Japanese spacing,
    # but keep paragraph boundaries until headers/citations have been excluded.
    text = re.sub(rf"(?<=[{JP}])[ \t]+(?=[{JP}])", "", text)
    notice_end = r"掲載(?:.{0,2}いたしません|しません|されていません|していません)"
    text = re.sub(r"試験問題として(?:は)?成立していますが[\s\S]{0,100}?" + notice_end + r"[。.]?", "", text)
    text = re.sub(r"[（(]?(?:出版上|著作権上)の都合により[\s\S]{0,65}?" + notice_end + r"[。.)）]?", "", text)
    text = re.sub(r"(?:このページには問題はありません|ウェブへの掲載許諾を得た問題のみ掲載しています)[。.]?", "", text)
    # Bibliographic credits are source metadata, not test vocabulary.
    text = re.sub(r"[（(](?:出典[:：])?[^()（）\n]{0,100}『[^()（）]{0,250}?[）)]", "", text)
    lines = []
    raw_lines = text.splitlines()
    for line_index, line in enumerate(raw_lines):
        line = line.strip()
        squeezed = re.sub(r"\s+", "", line)
        if not squeezed:
            lines.append("")
            continue
        if re.search(r"Japan.*(?:Student|Studant).*?(?:Service|Sarvic|Organization|Drgan)", line, re.I):
            continue
        if (pdf and (line_index < 3 or line_index >= len(raw_lines) - 4)
                and len(line) < 130 and len(re.findall(r"[A-Za-z]", line)) >= 18
                and re.search(r"(?:[Jj][aA][pPn][aA][nrt]|apan|anan).*(?:[Ss]t[ui]|[hHtT][uui]|h[il]dan|hldant|tudant|[aA]rw).*?(?:rga[mn]|rman|rgar|[Oo]rg)", line)):
            continue
        if re.match(r"^[©ⓒⒸ].*20\d\d", line):
            continue
        if re.fullmatch(r"日本語[―—ー一\-]?\d+(?:[―—ー一\-]\d+)?", squeezed):
            continue
        if re.fullmatch(r"[―—ー\-]?[\d\s]+[―—ー\-]?", line):
            continue
        if re.fullmatch(r"(?:メモ|記述問題|読解問題|聴読解問題|聴解問題|(?:聴読解|聴解)問題スクリプト|練習|説明)", squeezed):
            continue
        if re.match(r"^(?:出典|参考文献)[:：]", squeezed):
            continue
        if re.match(r"^以下の二つのテーマのうち.*(?:字|書いて)", squeezed):
            continue
        if squeezed in ("(句読点を含む)。", "(句読点を含む)"):
            continue
        if re.match(r"^[*＊※]?(?:注|註)[\d:：]", squeezed):
            continue
        if re.fullmatch(rf"{SPEAKER}[:：]?", squeezed):
            continue
        line = re.sub(rf"^{SPEAKER}\s*[:：]\s*", "", line)
        lines.append(line)
    text = "\n".join(lines)
    # Soft line breaks in one paragraph must not split a conjugated word.
    text = re.sub(rf"(?<=[{JP}、，,])[ \t]*\n(?=[{JP}])", "", text)
    return text.strip(), "kept" if re.search(rf"[{JP}]", text) else "empty_or_placeholder"


def collect_sources(official_manifest, exam_dir):
    manifest = json.loads(Path(official_manifest).read_text()) if official_manifest else {"exams": []}
    manual_path = ROOT / "data/manual-page-exclusions.json"
    manual = json.loads(manual_path.read_text()) if manual_path.exists() else {}
    exclusions = {(r["source_id"], r["page"]): r for r in manual.get("exclusions", [])}
    trims = {(r["source_id"], r["page"]): r for r in manual.get("prefix_trims", [])}
    sources, units, cleaning = [], [], Counter()
    for exam in manifest["exams"]:
        for doc in exam.get("documents", []):
            if doc.get("download_status") != "ok":
                continue
            pages_path = Path(doc["local_pages_json"])
            pages = json.loads(pages_path.read_text())
            source_id = f'{doc["exam_id"]}/{doc["section"]}'
            for override in [*exclusions.values(), *trims.values()]:
                if override["source_id"] == source_id and override["pdf_sha256"] != doc["sha256"]:
                    raise ValueError(f"Reviewed exclusion refers to different PDF bytes: {source_id}")
            source = {k: doc[k] for k in ("exam_id", "year", "session", "section", "url", "source_page", "sha256", "pages")}
            source.update(id=source_id, kind="jasso_official_public_sample", coverage="permission-cleared subset; not necessarily a complete paper", page_quality=[])
            for page in pages:
                raw = page["text"]
                if (source_id, page["page"]) in trims:
                    trim = trims[(source_id, page["page"])]
                    marker = re.search(trim["keep_from_regex"], norm(raw))
                    if not marker:
                        raise ValueError(f"Expected reviewed practice boundary missing: {source_id} p.{page['page']}")
                    raw = norm(raw)[marker.start():]
                text, reason = clean_text(raw, pdf=True)
                if (source_id, page["page"]) in exclusions:
                    text, reason = "", "manual_page_exclusion"
                cleaning[reason] += 1
                quality = {k: page[k] for k in ("page", "extraction_method", "extracted_chars", "japanese_chars", "ocr_confidence", "ocr_review_required", "low_resolution_source") if k in page}
                quality.update(cleaning=reason, cleaned_japanese_chars=len(re.findall(rf"[{JP}]", text)))
                source["page_quality"].append(quality)
                if reason == "kept":
                    units.append(dict(source_id=source_id, exam_id=doc["exam_id"], section=doc["section"], locator=f'p.{page["page"]}', url=doc["url"] + f'#page={page["page"]}', text=text, ocr=page.get("extraction_method", "").startswith("tesseract")))
            sources.append(source)
    for path in sorted(Path(exam_dir).glob("jp-*.json")):
        exam = json.loads(path.read_text())
        eid = exam["id"]
        url = f"https://github.com/yingluom/eju-mock-exam/blob/{EXAM_COMMIT}/data/exams/{path.name}"
        source_id = f"{eid}/repository"
        counts = Counter()
        def add(section, locator, text):
            if not isinstance(text, str):
                raise TypeError(f"Expected text: {eid}/{locator}")
            value, reason = clean_text(text)
            cleaning["json_" + reason] += 1
            if reason == "kept":
                units.append(dict(source_id=source_id, exam_id=eid, section=section, locator=locator, url=url, text=value, ocr=False))
                counts[section] += 1
        sections = exam["sections"]
        for p in sections.get("writing", {}).get("prompts", []):
            add("writing", f'writing/{p["id"]}/prompt', p.get("prompt", ""))
        for p in sections.get("reading", {}).get("passages", []):
            add("reading", f'reading/{p["id"]}/body', p.get("body", ""))
        for sec in ("reading", "listeningReading", "listening"):
            for q in sections.get(sec, {}).get("questions", []):
                loc = f'{sec}/{q["id"]}'
                add(sec, loc + "/stem", q.get("stem", ""))
                for i, option in enumerate(q.get("options", []), 1):
                    add(sec, loc + f"/option-{i}", option)
                for i, turn in enumerate(q.get("script", []), 1):
                    add(sec, loc + f"/script-{i}", turn.get("text", ""))
        sources.append(dict(id=source_id, exam_id=eid, year=exam["year"], session=exam["session"], kind="user_repository_transcription", section="mixed", url=url, sha256=hashlib.sha256(path.read_bytes()).hexdigest(), source_commit=EXAM_COMMIT, coverage=dict(counts), coverage_note="User-provided transcription, not independently line-by-line verified. Missing sections are not counted as word absence. Chinese explanations, sample essays, vocabulary annotations, citations and UI text excluded."))
    # Repeated identical blocks inside the same exam must not inflate raw TF.
    # DF always counts one exam once regardless of booklet/script duplication.
    seen, unique = set(), []
    for unit in units:
        key = (unit["exam_id"], re.sub(r"\s+", "", unit["text"]))
        if key in seen:
            cleaning["identical_same_exam_block"] += 1
            continue
        seen.add(key)
        unique.append(unit)
    return sources, unique, dict(cleaning)


class Lexicon:
    def __init__(self, upstream_csv, rules):
        self.tok = dictionary.Dictionary().create()
        self.root = {"next": {}, "end": defaultdict(list)}
        self.rows, self.meta = {}, {}
        self.onomatopoeia = set()
        self.stop = set(rules["excluded_function_words"])
        self.badpos = set(rules["excluded_pos"])
        self.rejected = Counter()
        with open(upstream_csv, encoding="utf-8", newline="") as stream:
            for cells in csv.reader((line for line in stream if not line.startswith("#")), delimiter="\t"):
                if len(cells) != 39:
                    raise ValueError(f"Unexpected upstream column count: {len(cells)}")
                fields = dict(zip(FIELD_NAMES, cells[2:38]))
                uid, word = fields["NoteID"], headword(fields["VocabKanji"])
                self.rows[uid] = fields
                if any(part == "オノマトペ" for tag in cells[38].split() for part in tag.split("::")):
                    self.onomatopoeia.add(uid)
                ts = list(self.tok.tokenize(word, tokenizer.Tokenizer.SplitMode.A))
                # For katakana entries the upstream display field is often
                # etymology (e.g. エネルギー -> '(ド) Energie'), not a reading.
                # Preserve that original field in cards; keep a separate
                # Japanese lexical reading for matching/statistics.
                display_reading = plain(fields["VocabFurigana"])
                lexical_reading = word if re.fullmatch(r"[ぁ-ゖァ-ヺー]+", word) else display_reading
                self.meta[uid] = dict(headword=word, reading=lexical_reading)
                if not word or word in self.stop or not ts or (len(ts) == 1 and ts[0].part_of_speech()[0] in self.badpos):
                    self.rejected["function_word"] += 1
                    continue
                if not all(fields[k] for k in ("VocabDefSC", "VocabDefTC", "VocabAudio", "SentKanji1", "SentAudio1")):
                    self.rejected["incomplete_teaching_entry"] += 1
                    continue
                node = self.root
                for t in ts[:-1]:
                    node = node["next"].setdefault(self.atom(t), {"next": {}, "end": defaultdict(list)})
                node["end"][ts[-1].normalized_form()].append(uid)
                # A bare headword such as 行い/問い may be analyzed as a verb
                # out of context, whereas a nominal occurrence has its own
                # lemma. Retain that nominal key; score() still enforces POS.
                if len(ts) == 1 and "名" in fields["VocabPoS"] and word != ts[-1].normalized_form():
                    node["end"][word].append(uid)
                # Context can turn a multi-token isolated headword into a
                # single lexical token (十分: 十 + 分 versus 十分/ジュウブン).
                # The exact whole-headword alias still requires its reading.
                if uid not in self.root["end"][word]:
                    self.root["end"][word].append(uid)

    @staticmethod
    def atom(t):
        return t.surface() if t.part_of_speech()[0] in ("動詞", "形容詞", "助動詞") else t.normalized_form()

    def score(self, uid, ts):
        pos = self.rows[uid]["VocabPoS"]
        observed_pos = ts[-1].part_of_speech()
        if len(ts) == 1:
            if observed_pos[1] == "数詞":
                return -1
            if observed_pos[0] == "動詞" and "動" not in pos:
                return -1
            if observed_pos[0] == "名詞" and "動" in pos and not any(p in pos for p in ("名", "連語")):
                return -1
            if observed_pos[0] in ("接尾辞", "接頭辞") and not any(p in pos for p in ("接尾", "接頭", "造")):
                return -1
            if observed_pos[0] in self.badpos:
                return -1
        expected = kana(self.meta[uid]["reading"])
        observed = kana("".join(t.reading_form() for t in ts))
        observed_base = "".join(t.surface() for t in ts[:-1]) + ts[-1].dictionary_form()
        exact = headword("".join(t.surface() for t in ts)) == self.meta[uid]["headword"] or headword(observed_base) == self.meta[uid]["headword"]
        if self.meta[uid]["headword"] == "言う" and observed == "ユウ":
            return 100 + (10 if exact else 0)
        if self.meta[uid]["headword"] == "日本" and observed == "ニッポン":
            return 100 + (10 if exact else 0)
        if expected == observed:
            return 100 + (10 if exact else 0)
        last = ts[-1]
        if last.part_of_speech()[0] not in ("動詞", "形容詞", "助動詞"):
            return -1
        if last.surface() == last.dictionary_form() == last.normalized_form():
            return -1
        prefix = 0
        for a, b in zip(expected, observed):
            if a != b:
                break
            prefix += 1
        if prefix >= min(2, max(1, len(expected) - 1)):
            return 50 + prefix + (10 if exact else 0)
        if expected.endswith("クル") and observed in ("キ", "コ"):
            return 40
        return -1

    def matches(self, text):
        ts = list(self.tok.tokenize(text, tokenizer.Tokenizer.SplitMode.A))
        hits, unmatched, ambiguous = [], Counter(), Counter()
        i = 0
        while i < len(ts):
            node, best = self.root, None
            for j in range(i, min(i + 12, len(ts))):
                current = ts[j]
                candidates = list(dict.fromkeys(node["end"].get(current.normalized_form(), [])))
                # A phrase such as すると/では is a conjunction only in a
                # sentence-linking position. Do not count 調査すると as すると.
                candidates = [uid for uid in candidates if not (
                    self.rows[uid]["VocabPoS"] == "接"
                    and ts[i].part_of_speech()[0] != "接続詞"
                    and i > 0 and ts[i - 1].part_of_speech()[0] not in ("補助記号", "空白")
                )]
                candidates = [uid for uid in candidates if self.meta[uid]["headword"] not in ("それを",)]
                scores = [(self.score(uid, ts[i:j + 1]), uid) for uid in candidates]
                scores = sorted((v for v in scores if v[0] >= 0), reverse=True)
                if scores:
                    if len(scores) > 1 and scores[0][0] == scores[1][0]:
                        ambiguous[(current.normalized_form(), current.reading_form())] += 1
                    else:
                        best = (j + 1, scores[0][1])
                key = self.atom(current)
                if key not in node["next"]:
                    break
                node = node["next"][key]
            if best:
                i, uid = best
                hits.append(uid)
            else:
                t = ts[i]
                if t.part_of_speech()[0] in ("名詞", "動詞", "形容詞", "形状詞", "副詞") and t.normalized_form() not in self.stop and len(t.normalized_form()) > 1:
                    unmatched[(t.normalized_form(), t.reading_form())] += 1
                i += 1
        return Counter(hits), unmatched, ambiguous


def sources_html(refs):
    grouped = defaultdict(list)
    labels = {"booklet": "問題冊子", "writing": "記述", "reading": "読解", "listeningReading": "聴読解", "listening": "聴解"}
    for ref in refs:
        grouped[ref["exam_id"]].append(ref)
    out = ["<ul>"]
    for eid, entries in sorted(grouped.items(), reverse=True):
        # One compact link per document/section; full locators remain in JSON.
        by_section = defaultdict(list)
        for ref in entries:
            by_section[ref["section"]].append(ref)
        links = []
        for section, values in sorted(by_section.items()):
            first = sorted(values, key=lambda x: int(x["locator"][2:]) if x["locator"].startswith("p.") else x["locator"])[0]
            pages = sorted({v["locator"] for v in values if v["locator"].startswith("p.")}, key=lambda p: int(p[2:]))
            label = labels[section] + (" " + ", ".join(pages) if pages else "")
            links.append(f'<a href="{html.escape(first["url"], quote=True)}">{html.escape(label)}</a>')
        exam_label = eid.removeprefix("jp-").replace("-", "年第") + "回"
        out.append(f"<li>{exam_label} · {' / '.join(links)}</li>")
    out.append("</ul><p>JASSO公式公開過去問とプロジェクトに収録されたEJU過去問を集計。取得できた範囲の頻度で、全年度・全文を網羅しません。OCR・転記を含みます。教材例文は試験原文ではありません。</p>")
    return "".join(out)


class TeachingResources:
    """Attach reusable teaching material after independent EJU selection.

    JLPT tags/levels/frequencies are neither read nor used. An absent or
    ambiguous resource match cannot change a corpus candidate's eligibility.
    """
    def __init__(self, upstream_csv, rules):
        self.lexicon = Lexicon(upstream_csv, rules)
        self.rows, self.meta = self.lexicon.rows, self.lexicon.meta
        self.tok = self.lexicon.tok
        self.index = defaultdict(list)
        for uid, meta in self.meta.items():
            self.index[self.key(meta["headword"], meta["reading"])].append(uid)

    def key(self, word, reading):
        lemma = "".join(t.normalized_form() for t in self.tok.tokenize(word, tokenizer.Tokenizer.SplitMode.B))
        reading = kana(reading)
        if lemma == "言う" and reading == "ユウ": reading = "イウ"
        if lemma == "日本" and reading == "ニッポン": reading = "ニホン"
        return lemma, reading

    def find(self, candidate):
        choices = self.index.get(self.key(candidate["lemma"], candidate["reading"]), [])
        scored = []
        for uid in choices:
            fields, meta = self.rows[uid], self.meta[uid]
            pos = plain(fields["VocabPoS"])
            if candidate["pos"][0] == "動詞" and "動" not in pos: continue
            if candidate["pos"][0] == "名詞" and "動" in pos and not any(x in pos for x in ("名", "連語")): continue
            if not all(fields[k] for k in ("VocabDefSC", "VocabDefTC", "VocabAudio", "SentKanji1", "SentAudio1")): continue
            score = 10 * (meta["headword"] == candidate["lemma"])
            score += 2 * (meta["headword"] in candidate.get("surfaces", {}))
            if candidate["pos"][0] == "名詞" and "造" in pos: score -= 3
            scored.append((score, uid))
        scored.sort(reverse=True)
        if not scored: return None, "no_complete_teaching_entry"
        if len(scored) > 1 and scored[0][0] == scored[1][0]: return None, "ambiguous_teaching_sense"
        return scored[0][1], "reused_teaching_material"


def run(args):
    from assemble_vocabulary import run as assemble
    return assemble(args)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--official-manifest")
    source.add_argument("--inventory", help="Reviewed official-only inventory to merge with the user past-paper corpus")
    parser.add_argument("--source-metadata", default=str(ROOT / "data/sources.json"))
    parser.add_argument("--exam-dir", required=True)
    parser.add_argument("--upstream-csv", required=True)
    parser.add_argument("--upstream-tree", required=True)
    parser.add_argument("--inventory-only", action="store_true", help="Recount EJU candidates and teaching gaps without producing a deck")
    run(parser.parse_args())
