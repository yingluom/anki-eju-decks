#!/usr/bin/env python3
"""Count independent EJU lexical candidates before attaching teaching assets.

Only cleaned source units and explicit rules are inputs. JLPT word lists,
example sentences, audio availability and teaching definitions never determine
corpus eligibility or frequency. ``eligible`` means ready for editorial review,
not that a candidate has received complete manual linguistic validation.
"""
from __future__ import annotations

import argparse
import csv
import copy
import hashlib
import json
import re
import unicodedata
import warnings
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from sudachipy import dictionary, tokenizer

JP = re.compile(r"[\u3040-\u30ff\u3400-\u9fff]")
KANA = re.compile(r"[ァ-ヺー]+")
CONTENT_POS = {"名詞", "動詞", "形容詞", "形状詞", "副詞", "接続詞", "連体詞"}
DEFAULT_STOP = {
    "する", "為る", "ある", "有る", "いる", "居る", "なる", "成る",
    "できる", "出来る", "こと", "事", "もの", "物", "よう", "様",
    "ため", "為", "ない", "無い", "この", "その", "あの", "どの",
}
REFERENCE_FIELDS = ("source_id", "exam_id", "section", "locator", "url", "ocr")
AUXILIARY_AFTER_TE = {
    "見る", "みる", "来る", "くる", "行く", "いく", "おく", "置く",
    "仕舞う", "しまう", "上げる", "あげる", "貰う", "もらう",
    "呉れる", "くれる", "下さる", "くださる",
}


def normalized(text):
    return unicodedata.normalize("NFKC", text)


def katakana(text):
    return "".join(chr(ord(c) + 0x60) if "ぁ" <= c <= "ゖ" else c
                   for c in normalized(text) if not c.isspace())


def candidate_id(lemma, reading, pos):
    identity = json.dumps([lemma, reading, list(pos)], ensure_ascii=False,
                          separators=(",", ":"))
    return "EJU-C-" + hashlib.sha256(identity.encode()).hexdigest()[:24]


def context_exclusions(morphs, index, lemma):
    """Narrow filters for grammar that otherwise resembles a lexical verb."""
    morph = morphs[index]
    previous = morphs[index - 1] if index else None
    following = morphs[index + 1] if index + 1 < len(morphs) else None
    before = previous.surface() if previous else ""
    after = following.surface() if following else ""
    surface = morph.surface()
    if previous and previous.part_of_speech()[0] == "助詞":
        if before in {"て", "で"} and lemma in AUXILIARY_AFTER_TE:
            return ["auxiliary_after_te"]
        if before == "に":
            if lemma == "つく" and ((surface == "つい" and after == "て") or surface == "つき"):
                return ["grammar_expression_ni_tsuite"]
            if lemma in {"取る", "とる"} and surface == "とっ" and after == "て":
                return ["grammar_expression_ni_totte"]
            if lemma == "よる" and (surface in {"よる", "より"} or
                                    (surface == "よっ" and after == "て") or
                                    (surface == "よれ" and after == "ば")):
                return ["grammar_expression_ni_yoru"]
            if lemma in {"おく", "置く"} and surface == "おい" and after == "て":
                return ["grammar_expression_ni_oite"]
            if lemma == "つれる" and surface == "つれ" and after == "て":
                return ["grammar_expression_ni_tsurete"]
    return []


class OccurrenceExclusions:
    """Reviewed exclusions bound to a source hash, page, candidate and surface."""

    def __init__(self, rules):
        self.entries = rules.get("inventory_occurrence_exclusions", [])
        self.source_hashes = rules.get("inventory_source_sha256", {})
        self.by_unit = defaultdict(list)
        self.matches = Counter()
        self.units_seen = set()
        for index, rule in enumerate(self.entries):
            for key in ("source_id", "locator", "surface", "reason", "evidence_sha256"):
                if not isinstance(rule.get(key), str) or not rule[key]:
                    raise ValueError(f"Occurrence exclusion {index} requires {key}")
            if not rule.get("candidate_id") and not (rule.get("lemma") and rule.get("reading")):
                raise ValueError("Occurrence exclusion requires candidate_id or both lemma and reading")
            if not re.fullmatch(r"[0-9a-f]{64}", rule["evidence_sha256"]):
                raise ValueError("Occurrence exclusion evidence_sha256 must be lowercase SHA-256")
            kind = rule.get("evidence_kind", "normalized_unit_text_sha256")
            if kind not in {"normalized_unit_text_sha256", "source_pdf_sha256"}:
                raise ValueError(f"Unsupported exclusion evidence_kind: {kind}")
            if "expected_count" in rule and (not isinstance(rule["expected_count"], int) or rule["expected_count"] < 1):
                raise ValueError("Occurrence exclusion expected_count must be a positive integer")
            if kind == "source_pdf_sha256" and rule["source_id"] in self.source_hashes:
                if self.source_hashes[rule["source_id"]] != rule["evidence_sha256"]:
                    raise ValueError(f"Reviewed exclusion refers to different PDF bytes: {rule['source_id']}")
            self.by_unit[(rule["source_id"], rule["locator"])].append((index, rule))

    def check_unit(self, unit, text):
        key = (unit["source_id"], unit["locator"])
        scoped = self.by_unit.get(key, ())
        if scoped:
            self.units_seen.add(key)
        for _, rule in scoped:
            kind = rule.get("evidence_kind", "normalized_unit_text_sha256")
            if kind == "source_pdf_sha256":
                actual = unit.get("source_sha256") or self.source_hashes.get(unit["source_id"])
            else:
                actual = hashlib.sha256(text.encode()).hexdigest()
            if not actual:
                raise ValueError(f"Source hash required for reviewed exclusion: {unit['source_id']}")
            if actual != rule["evidence_sha256"]:
                raise ValueError(f"Occurrence exclusion evidence changed: {unit['source_id']} {unit['locator']}")
        return scoped

    def reasons(self, scoped_rules, data, cid, surface):
        reasons = []
        for index, rule in scoped_rules:
            if surface != rule["surface"]:
                continue
            if rule.get("candidate_id") and cid != rule["candidate_id"]:
                continue
            if rule.get("lemma") and data["lemma"] != rule["lemma"]:
                continue
            if rule.get("reading") and data["reading"] != rule["reading"]:
                continue
            self.matches[index] += 1
            reasons.append("reviewed_occurrence:" + rule["reason"])
        return reasons

    def audit(self):
        audit = []
        for index, rule in enumerate(self.entries):
            count = self.matches[index]
            if count and "expected_count" in rule and count != rule["expected_count"]:
                raise ValueError(f"Reviewed occurrence count changed: {rule['source_id']} {rule['locator']} {rule['surface']}: expected {rule['expected_count']}, found {count}")
            key = (rule["source_id"], rule["locator"])
            if rule.get("evidence_kind") == "source_pdf_sha256" and key not in self.units_seen and rule["source_id"] not in self.source_hashes:
                raise ValueError(f"Source hash required for absent reviewed page: {rule['source_id']}")
            audit.append(dict(rule_id=rule.get("id", str(index)), source_id=rule["source_id"],
                              locator=rule["locator"], candidate_id=rule.get("candidate_id"),
                              surface=rule["surface"], excluded_tokens=count,
                              status="applied" if count else "already_absent_after_cleaning"))
        return audit


class CorpusTokenizer:
    """Recover a conjugated token's reading using its base dictionary word ID."""

    def __init__(self, rules=None):
        self.rules = rules or {}
        self.dictionary = dictionary.Dictionary()
        self.split_mode = self.rules.get("inventory_split_mode", "B")
        if self.split_mode not in {"A", "B", "C"}:
            raise ValueError("inventory_split_mode must be A, B or C")
        self.mode = getattr(tokenizer.Tokenizer.SplitMode, self.split_mode)
        self.tokenizer = self.dictionary.create()
        self.stop = DEFAULT_STOP | set(self.rules.get("excluded_function_words", []))
        self.extra_excluded = set(self.rules.get("inventory_excluded_lemmas", []))

    @lru_cache(maxsize=32768)
    def lookup(self, text):
        return tuple(self.dictionary.lookup(text))

    @lru_cache(maxsize=131072)
    def _canonical(self, word_id, dict_id, dictionary_form, lemma, observed_reading,
                   pos, base_word_id, is_oov):
        reading, note = katakana(observed_reading), None
        # Surface readings (e.g. 行った -> イッ) are not headword readings.
        if not is_oov and base_word_id >= 0:
            bases = [m for m in self.lookup(dictionary_form)
                     if m.word_id() == base_word_id and m.dictionary_id() == dict_id]
            if len(bases) == 1:
                reading = katakana(bases[0].reading_form())
            else:
                return dictionary_form, reading, "unresolved_base_reading"
        if lemma != dictionary_form and not is_oov:
            choices = [m for m in self.lookup(lemma)
                       if m.part_of_speech()[0] == pos[0] and m.dictionary_form() == lemma]
            readings = {katakana(m.reading_form()) for m in choices}
            if reading in readings:
                pass
            elif len(readings) == 1:
                reading = next(iter(readings))
                note = "dictionary_normalized_reading"
            else:
                lemma = dictionary_form
                note = "normalization_kept_dictionary_form"
        return lemma, reading, note

    def token(self, morph):
        pos = tuple(morph.part_of_speech()[:4])
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            base_word_id = morph.get_word_info().dictionary_form_word_id
        lemma, reading, note = self._canonical(
            morph.word_id(), morph.dictionary_id(), normalized(morph.dictionary_form()),
            normalized(morph.normalized_form()), morph.reading_form(), pos,
            base_word_id, morph.is_oov())
        reasons = []
        if pos[0] not in CONTENT_POS:
            reasons.append("non_content_pos")
        if pos[1] == "数詞" or re.fullmatch(r"[\d.,+\-％%]+", lemma):
            reasons.append("number_or_question_label")
        if pos[1] == "固有名詞":
            reasons.append("proper_name")
        if pos[2] == "助数詞可能":
            reasons.append("counter_candidate")
        if lemma in self.stop or normalized(morph.dictionary_form()) in self.stop:
            reasons.append("function_word")
        if lemma in self.extra_excluded:
            reasons.append("editorial_exclusion")
        if not JP.search(morph.surface()):
            reasons.append("non_japanese_surface")
        if morph.is_oov():
            reasons.append("out_of_dictionary")
        if not KANA.fullmatch(reading):
            reasons.append("unresolved_reading")
        if note == "unresolved_base_reading":
            reasons.append(note)
        return dict(lemma=lemma, reading=reading, pos=list(pos), normalization_note=note,
                    exclusion_reasons=sorted(set(reasons)))


def build_inventory(units, rules=None, *, context_sink=None):
    """Return metadata/candidates; optional source fragments stay in a private sink.

    Every unit supplies source_id, exam_id, section, locator, url, ocr and text.
    The caller can tokenize each EJU source origin independently and merge the
    resulting inventories before selecting words. No source is implicitly
    promoted because an upstream teaching entry happens to match it.
    """
    rules = rules or {}
    engine, reviewed = CorpusTokenizer(rules), OccurrenceExclusions(rules)
    minimum = int(rules.get("min_exam_count", 3))
    if minimum < 1:
        raise ValueError("min_exam_count must be positive")
    stats, exams, seen_units, counters = {}, set(), set(), Counter()
    for unit in units:
        missing = [key for key in REFERENCE_FIELDS + ("text",) if key not in unit]
        if missing:
            raise ValueError(f"Source unit missing fields: {missing}")
        text = normalized(unit["text"])
        scoped_exclusions = reviewed.check_unit(unit, text)
        exams.add(unit["exam_id"])
        key = (unit["exam_id"], re.sub(r"\s+", "", text))
        if key in seen_units:
            counters["identical_same_exam_units_excluded"] += 1
            continue
        seen_units.add(key)
        counters["text_units"] += 1
        unit_hits, accepted_hits = Counter(), Counter()
        morphs = engine.tokenizer.tokenize(text, engine.mode)
        for index, morph in enumerate(morphs):
            counters["raw_tokens"] += 1
            if morph.part_of_speech()[0] not in CONTENT_POS:
                counters["structural_tokens_excluded"] += 1
                continue
            data = engine.token(morph)
            data["exclusion_reasons"].extend(context_exclusions(morphs, index, data["lemma"]))
            cid = candidate_id(data["lemma"], data["reading"], data["pos"])
            data["exclusion_reasons"].extend(reviewed.reasons(scoped_exclusions, data, cid, morph.surface()))
            item = stats.setdefault(cid, dict(
                candidate_id=cid, lemma=data["lemma"], reading=data["reading"], pos=data["pos"],
                exams=set(), token_count=0, references=[], raw_exams=set(), raw_token_count=0,
                raw_references=[], surfaces=Counter(), raw_surfaces=Counter(), observed_readings=Counter(),
                normalization_notes=set(), observed_exclusions=Counter()))
            item["raw_exams"].add(unit["exam_id"])
            item["raw_token_count"] += 1
            item["raw_surfaces"][morph.surface()] += 1
            item["observed_readings"][morph.reading_form()] += 1
            if data["normalization_note"]:
                item["normalization_notes"].add(data["normalization_note"])
            item["observed_exclusions"].update(data["exclusion_reasons"])
            if not data["exclusion_reasons"]:
                item["exams"].add(unit["exam_id"])
                item["token_count"] += 1
                item["surfaces"][morph.surface()] += 1
                accepted_hits[cid] += 1
            unit_hits[cid] += 1
            if context_sink is not None:
                contexts = context_sink.setdefault(cid, [])
                accepted = not data["exclusion_reasons"]
                if sum(c["accepted"] == accepted for c in contexts) < 3:
                    contexts.append({**{k: unit[k] for k in REFERENCE_FIELDS}, "accepted": accepted,
                                     "exclusion_reasons": data["exclusion_reasons"], "surface": morph.surface(),
                                     "fragment": text[max(0, morph.begin()-22):morph.end()+22]})
        for cid, count in unit_hits.items():
            stats[cid]["raw_references"].append({**{k: unit[k] for k in REFERENCE_FIELDS}, "count": count})
        for cid, count in accepted_hits.items():
            stats[cid]["references"].append({**{k: unit[k] for k in REFERENCE_FIELDS}, "count": count})
    rows = []
    for item in stats.values():
        item["raw_exams"] = sorted(item["raw_exams"])
        item["raw_exam_count"] = len(item["raw_exams"])
        item["exams"] = sorted(item["exams"])
        item["exam_count"] = len(item["exams"])
        item["accepted_exam_count"] = item["exam_count"]
        item["accepted_token_count"] = item["token_count"]
        item["corpus_exam_count"] = len(exams)
        for name in ("surfaces", "raw_surfaces", "observed_readings"):
            item[name] = dict(sorted(item[name].items(), key=lambda p: (-p[1], p[0])))
        item["normalization_notes"] = sorted(item["normalization_notes"])
        item["observed_exclusions"] = dict(sorted(item["observed_exclusions"].items()))
        reasons = sorted(item["observed_exclusions"]) if not item["token_count"] else []
        item["frequency_eligible"] = item["exam_count"] >= minimum
        item["lexical_eligible"] = item["token_count"] > 0
        item["eligible"] = item["lexical_eligible"] and item["frequency_eligible"]
        item["exclusion_reasons"] = reasons + ([] if item["frequency_eligible"] else ["below_min_exam_count"])
        item["review_status"] = "unreviewed"
        rows.append(item)
    for rank, row in enumerate(sorted(rows, key=lambda r: (-r["raw_exam_count"], -r["raw_token_count"], r["lemma"], r["reading"], r["pos"])), 1):
        row["raw_rank"] = rank
    rows.sort(key=lambda r: (-r["exam_count"], -r["token_count"], r["lemma"], r["reading"], r["pos"]))
    eligible_rank = 0
    for row in rows:
        if row["eligible"]:
            eligible_rank += 1
            row["rank"] = eligible_rank
        else:
            row["rank"] = None
    return dict(metadata=dict(
        schema_version=1, tokenizer="SudachiPy 0.6.11 / SudachiDict-core 20251022",
        split_mode=engine.split_mode, candidate_basis="corpus_only", upstream_vocabulary_required=False,
        min_exam_count=minimum, corpus_exam_count=len(exams), exams=sorted(exams),
        total_candidates=len(rows), eligible_candidates=eligible_rank, counters=dict(counters),
        occurrence_exclusion_audit=reviewed.audit(),
        count_basis="exam_count, token_count and references contain accepted lexical occurrences only; raw_* preserve before-filter evidence",
        note="Automatic corpus candidates, not approved flashcards. Frequency is observed across supplied partial samples; corpus coverage is not uniform. Context filters are conservative and do not replace manual sense review.",
    ), candidates=rows)


def merge_inventories(official, repository, rules=None):
    """Merge independent, disjoint EJU session inventories before teaching lookup.

    Counts come from accepted references, including words below either input's
    threshold. Overlapping sittings require question-level deduplication of the
    source units and a fresh inventory; aggregate snapshots cannot safely do
    that, so this function rejects overlaps instead of silently double-counting.
    The input objects are not mutated.
    """
    rules = rules or {}
    minimum = int(rules.get("min_exam_count", 3))
    if minimum < 1:
        raise ValueError("min_exam_count must be positive")
    inputs = {"official": official, "repository": repository}
    sessions = {}
    for label, inventory in inputs.items():
        meta = inventory["metadata"]
        if meta.get("candidate_basis") != "corpus_only" or meta.get("upstream_vocabulary_required") is not False:
            raise ValueError(f"{label} must be an independent corpus inventory")
        sessions[label] = set(meta["exams"])
        if len(sessions[label]) != meta["corpus_exam_count"]:
            raise ValueError(f"{label} inventory session denominator mismatch")
    overlap = sessions["official"] & sessions["repository"]
    if overlap:
        raise ValueError("Overlapping EJU sessions require question-level deduplication before merging inventories: " + ", ".join(sorted(overlap)))
    for key in ("tokenizer", "split_mode"):
        if official["metadata"].get(key) != repository["metadata"].get(key):
            raise ValueError(f"Cannot merge inventories with different {key}")
    if rules.get("inventory_split_mode", official["metadata"]["split_mode"]) != official["metadata"]["split_mode"]:
        raise ValueError("Configured tokenizer mode differs from inventory snapshots")
    all_exams = sessions["official"] | sessions["repository"]
    rows, seen_sources = {}, {}
    for label, inventory in inputs.items():
        seen_ids = set()
        for candidate in inventory["candidates"]:
            cid = candidate["candidate_id"]
            if cid in seen_ids or cid != candidate_id(candidate["lemma"], candidate["reading"], candidate["pos"]):
                raise ValueError(f"Duplicate or unstable candidate identity in {label}: {cid}")
            seen_ids.add(cid)
            for prefix in ("", "raw_"):
                refs = candidate[prefix + "references"]
                keys = set()
                for ref in refs:
                    key = (ref["source_id"], ref["locator"])
                    if key in keys or ref["exam_id"] not in sessions[label] or not isinstance(ref["count"], int) or ref["count"] < 1:
                        raise ValueError(f"Invalid or duplicate {label} evidence for {cid}")
                    keys.add(key)
                    known = seen_sources.setdefault(ref["source_id"], (label, ref["exam_id"]))
                    if known != (label, ref["exam_id"]):
                        raise ValueError(f"Source identity reused across inventories or sessions: {ref['source_id']}")
                ref_exams = {r["exam_id"] for r in refs}
                if (candidate[prefix + "exam_count"] != len(ref_exams)
                        or set(candidate[prefix + "exams"]) != ref_exams
                        or candidate[prefix + "token_count"] != sum(r["count"] for r in refs)
                        or sum(candidate[prefix + "surfaces"].values()) != candidate[prefix + "token_count"]):
                    raise ValueError(f"{label} {prefix}counts disagree with evidence for {cid}")
            row = rows.setdefault(cid, dict(
                candidate_id=cid, lemma=candidate["lemma"], reading=candidate["reading"], pos=list(candidate["pos"]),
                references=[], raw_references=[], surfaces=Counter(), raw_surfaces=Counter(),
                observed_readings=Counter(), observed_exclusions=Counter(), normalization_notes=set(),
                official_exam_count=0, official_token_count=0, repository_exam_count=0, repository_token_count=0))
            row["references"].extend(copy.deepcopy(candidate["references"]))
            row["raw_references"].extend(copy.deepcopy(candidate["raw_references"]))
            for key in ("surfaces", "raw_surfaces", "observed_readings", "observed_exclusions"):
                row[key].update(candidate.get(key, {}))
            row["normalization_notes"].update(candidate.get("normalization_notes", []))
            row[label + "_exam_count"] = candidate["exam_count"]
            row[label + "_token_count"] = candidate["token_count"]
    candidates = list(rows.values())
    for row in candidates:
        for prefix in ("", "raw_"):
            row[prefix + "references"].sort(key=lambda r: (r["source_id"], r["locator"]))
            refs = row[prefix + "references"]
            row[prefix + "exams"] = sorted({r["exam_id"] for r in refs})
            row[prefix + "exam_count"] = len(row[prefix + "exams"])
            row[prefix + "token_count"] = sum(r["count"] for r in refs)
        row["accepted_exam_count"] = row["exam_count"]
        row["accepted_token_count"] = row["token_count"]
        row["corpus_exam_count"] = len(all_exams)
        for key in ("surfaces", "raw_surfaces", "observed_readings"):
            row[key] = dict(sorted(row[key].items(), key=lambda p: (-p[1], p[0])))
        row["observed_exclusions"] = dict(sorted(row["observed_exclusions"].items()))
        row["normalization_notes"] = sorted(row["normalization_notes"])
        row["lexical_eligible"] = row["token_count"] > 0
        row["frequency_eligible"] = row["exam_count"] >= minimum
        row["eligible"] = row["lexical_eligible"] and row["frequency_eligible"]
        reasons = sorted(row["observed_exclusions"]) if not row["lexical_eligible"] else []
        row["exclusion_reasons"] = reasons + ([] if row["frequency_eligible"] else ["below_min_exam_count"])
        row["review_status"] = "unreviewed"
    for rank, row in enumerate(sorted(candidates, key=lambda r: (-r["raw_exam_count"], -r["raw_token_count"], r["lemma"], r["reading"], r["pos"])), 1):
        row["raw_rank"] = rank
    candidates.sort(key=lambda r: (-r["exam_count"], -r["token_count"], r["lemma"], r["reading"], r["pos"]))
    eligible_rank = 0
    for row in candidates:
        if row["eligible"]:
            eligible_rank += 1
            row["rank"] = eligible_rank
        else:
            row["rank"] = None
    counters = Counter()
    audits = {}
    for inventory in inputs.values():
        counters.update(inventory["metadata"].get("counters", {}))
        for audit in inventory["metadata"].get("occurrence_exclusion_audit", []):
            key = audit["rule_id"]
            if key in audits:
                existing = audits[key]
                for field in ("source_id", "locator", "candidate_id", "surface"):
                    if existing.get(field) != audit.get(field):
                        raise ValueError(f"Reviewed exclusion audit identity conflict: {key}")
                existing["excluded_tokens"] += audit["excluded_tokens"]
                existing["status"] = "applied" if existing["excluded_tokens"] else "already_absent_after_cleaning"
            else:
                audits[key] = copy.deepcopy(audit)
    return dict(metadata=dict(
        schema_version=2, tokenizer=official["metadata"]["tokenizer"], split_mode=official["metadata"]["split_mode"],
        candidate_basis="corpus_only", corpus_policy="combined_eju_past_papers", upstream_vocabulary_required=False,
        min_exam_count=minimum, corpus_exam_count=len(all_exams), exams=sorted(all_exams),
        official_exam_count=len(sessions["official"]), repository_exam_count=len(sessions["repository"]),
        official_exams=sorted(sessions["official"]), repository_exams=sorted(sessions["repository"]),
        total_candidates=len(candidates), eligible_candidates=eligible_rank, counters=dict(counters),
        occurrence_exclusion_audit=list(audits.values()),
        merge_policy="Disjoint sitting inventories only; overlapping sittings require question-level source deduplication and re-tokenization.",
        count_basis="Accepted lexical occurrences from both official public EJU past papers and user-uploaded EJU past papers; source kinds remain separately identifiable. raw_* retain pre-filter evidence.",
        note="Automatic corpus candidates, not approved flashcards. Corpus coverage varies, OCR/transcriptions can contain errors, and teaching availability never changes eligibility.",
    ), candidates=candidates)


def apply_reference_adjustments(inventory, adjustments, source_hashes):
    """Apply reviewed, hash-bound corrections to accepted combined evidence.

    Returns a deep copy; neither the input nor any ``raw_*`` value is changed.
    Expected counts refer to the input snapshot, before *all* rules in this
    batch. Multiple removals from one reference/surface are aggregated, so the
    result does not depend on rule order. An already adjusted snapshot must not
    be adjusted again: rebuild it from the frozen origin inventories instead.

    Aggregate inventories do not retain a surface-by-reference matrix. The
    reviewer must identify the surface at the exact source/locator; this method
    binds that claim to the source bytes, exact reference count and accepted
    surface total, then preserves the claim and counts in the audit ledger.
    """
    if isinstance(adjustments, dict):
        adjustments = adjustments["adjustments"]
    if not isinstance(adjustments, list):
        raise ValueError("Reference adjustments must be a list")
    result = copy.deepcopy(inventory)
    if not adjustments:
        return result
    meta = result["metadata"]
    if meta.get("corpus_policy") != "combined_eju_past_papers" or meta.get("candidate_basis") != "corpus_only":
        raise ValueError("Reference adjustments require a combined independent corpus inventory")
    if meta.get("reference_adjustment_audit"):
        raise ValueError("Inventory already has reference adjustments; rebuild from unadjusted origin snapshots")
    minimum = meta["min_exam_count"]
    official_exams, repository_exams = set(meta["official_exams"]), set(meta["repository_exams"])
    all_exams = official_exams | repository_exams
    if official_exams & repository_exams or all_exams != set(meta["exams"]):
        raise ValueError("Combined source session metadata is inconsistent")
    rows = {row["candidate_id"]: row for row in result["candidates"]}
    if len(rows) != len(result["candidates"]):
        raise ValueError("Duplicate candidate identities in adjustment input")
    refs_by_id = {}
    for cid, row in rows.items():
        # Detach accepted containers even if a caller has aliased them to raw
        # containers in memory; a correction must never rewrite raw evidence.
        row["references"] = copy.deepcopy(row["references"])
        row["surfaces"] = dict(row["surfaces"])
        refs = {(r["source_id"], r["locator"]): r for r in row["references"]}
        if (len(refs) != len(row["references"])
                or sum(r["count"] for r in refs.values()) != row["token_count"]
                or sum(row["surfaces"].values()) != row["token_count"]):
            raise ValueError(f"Adjustment input accepted counts disagree with evidence: {cid}")
        refs_by_id[cid] = refs

    def positive(value, name):
        if isinstance(value, bool) or not isinstance(value, int) or value < 1:
            raise ValueError(f"Reference adjustment {name} must be a positive integer")
        return value

    removals_ref, removals_surface = Counter(), Counter()
    prepared, seen_ids, seen_locations = [], set(), set()
    for entry in adjustments:
        cid = entry.get("candidate_id", entry.get("cid"))
        if cid not in rows:
            raise ValueError(f"Reference adjustment candidate does not exist: {cid}")
        for key in ("source_id", "locator", "surface", "reason", "evidence_sha256"):
            if not isinstance(entry.get(key), str) or not entry[key].strip():
                raise ValueError(f"Reference adjustment requires {key}")
        sid, locator, surface = (entry[k] for k in ("source_id", "locator", "surface"))
        digest = entry["evidence_sha256"]
        if not re.fullmatch(r"[0-9a-f]{64}", digest) or source_hashes.get(sid) != digest:
            raise ValueError(f"Reference adjustment source hash mismatch: {sid}")
        row = rows[cid]
        for key in ("lemma", "reading"):
            if key in entry and entry[key] != row[key]:
                raise ValueError(f"Reference adjustment {key} mismatch: {cid}")
        ref = refs_by_id[cid].get((sid, locator))
        if ref is None:
            raise ValueError(f"Reference adjustment locator is not accepted evidence: {cid} {sid} {locator}")
        remove = positive(entry.get("remove_count"), "remove_count")
        expected = positive(entry.get("expected_ref_count"), "expected_ref_count")
        if expected != ref["count"]:
            raise ValueError(f"Reference adjustment expected_ref_count mismatch: {cid} {sid} {locator}")
        surface_before = row["surfaces"].get(surface, 0)
        if surface_before < remove:
            raise ValueError(f"Reference adjustment surface count is insufficient: {cid} {surface}")
        if "expected_surface_count" in entry:
            if positive(entry["expected_surface_count"], "expected_surface_count") != surface_before:
                raise ValueError(f"Reference adjustment expected_surface_count mismatch: {cid} {surface}")
        identity = [cid, sid, locator, surface, remove]
        rid = entry.get("id") or "refadj-" + hashlib.sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()[:16]
        location_key = (cid, sid, locator, surface)
        if not isinstance(rid, str) or rid in seen_ids or location_key in seen_locations:
            raise ValueError("Duplicate reference adjustment ID or candidate/location/surface")
        seen_ids.add(rid)
        seen_locations.add(location_key)
        removals_ref[(cid, sid, locator)] += remove
        removals_surface[(cid, surface)] += remove
        prepared.append(dict(rule_id=rid, candidate_id=cid, source_id=sid, locator=locator,
                             exam_id=ref["exam_id"], surface=surface, remove_count=remove,
                             expected_ref_count=expected, expected_surface_count=surface_before,
                             evidence_sha256=digest, reason=entry["reason"], status="applied"))
    for (cid, sid, locator), count in removals_ref.items():
        if count > refs_by_id[cid][(sid, locator)]["count"]:
            raise ValueError(f"Reference adjustments exceed accepted reference count: {cid} {sid} {locator}")
    for (cid, surface), count in removals_surface.items():
        if count > rows[cid]["surfaces"][surface]:
            raise ValueError(f"Reference adjustments exceed accepted surface count: {cid} {surface}")

    before_eligible = meta["eligible_candidates"]
    before_tokens = sum(row["token_count"] for row in rows.values())
    for item in prepared:
        cid, sid, locator, surface = (item[k] for k in ("candidate_id", "source_id", "locator", "surface"))
        item["ref_count_before"] = item["expected_ref_count"]
        item["ref_count_after"] = item["ref_count_before"] - removals_ref[(cid, sid, locator)]
        item["surface_count_before"] = item["expected_surface_count"]
        item["surface_count_after"] = item["surface_count_before"] - removals_surface[(cid, surface)]
        row = rows[cid]
        row.setdefault("reference_adjustment_ids", []).append(item["rule_id"])
        observed = row.setdefault("observed_exclusions", {})
        observed["reviewed_reference_adjustment:" + item["rule_id"]] = item["remove_count"]
        row["review_status"] = "reference_adjusted"
    for (cid, sid, locator), count in removals_ref.items():
        refs_by_id[cid][(sid, locator)]["count"] -= count
    for (cid, surface), count in removals_surface.items():
        rows[cid]["surfaces"][surface] -= count
    for row in rows.values():
        row["references"] = [ref for ref in row["references"] if ref["count"] > 0]
        row["surfaces"] = dict(sorted(((s, n) for s, n in row["surfaces"].items() if n), key=lambda pair: (-pair[1], pair[0])))
        row["exams"] = sorted({ref["exam_id"] for ref in row["references"]})
        row["exam_count"] = row["accepted_exam_count"] = len(row["exams"])
        row["token_count"] = row["accepted_token_count"] = sum(ref["count"] for ref in row["references"])
        for origin, exams in (("official", official_exams), ("repository", repository_exams)):
            refs = [ref for ref in row["references"] if ref["exam_id"] in exams]
            row[origin + "_exam_count"] = len({ref["exam_id"] for ref in refs})
            row[origin + "_token_count"] = sum(ref["count"] for ref in refs)
        row["lexical_eligible"] = row["token_count"] > 0
        row["frequency_eligible"] = row["exam_count"] >= minimum
        row["eligible"] = row["lexical_eligible"] and row["frequency_eligible"]
        reasons = sorted(row["observed_exclusions"]) if not row["lexical_eligible"] else []
        row["exclusion_reasons"] = reasons + ([] if row["frequency_eligible"] else ["below_min_exam_count"])
        # Any previous card assignment must be rebuilt after changing evidence.
        for key in ("deck_status", "note_id", "editorial_reason"):
            row.pop(key, None)
    result["candidates"].sort(key=lambda row: (-row["exam_count"], -row["token_count"], row["lemma"], row["reading"], row["pos"]))
    rank = 0
    for row in result["candidates"]:
        if row["eligible"]:
            rank += 1
            row["rank"] = rank
        else:
            row["rank"] = None
    removed = sum(removals_ref.values())
    meta["eligible_candidates"] = rank
    meta["reference_adjustment_audit"] = prepared
    meta["reference_adjustment_summary"] = dict(rules=len(prepared), affected_candidates=len({a["candidate_id"] for a in prepared}),
        removed_tokens=removed, before_eligible_candidates=before_eligible, after_eligible_candidates=rank,
        before_accepted_tokens=before_tokens, after_accepted_tokens=before_tokens - removed)
    meta.setdefault("counters", {})["reviewed_reference_tokens_excluded"] = removed
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    inputs = parser.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--official-manifest")
    inputs.add_argument("--units-json")
    parser.add_argument("--rules")
    parser.add_argument("--occurrence-exclusions", help="Reviewed source/page/token exclusions JSON")
    parser.add_argument("--output", required=True)
    parser.add_argument("--csv")
    parser.add_argument("--private-contexts", help="Private review fragments; do not publish")
    args = parser.parse_args()
    rules = json.loads(Path(args.rules).read_text()) if args.rules else {}
    if args.occurrence_exclusions:
        exclusions = json.loads(Path(args.occurrence_exclusions).read_text())
        rules["inventory_occurrence_exclusions"] = exclusions.get("exclusions", []) if isinstance(exclusions, dict) else exclusions
    if args.official_manifest:
        from build_vocabulary import collect_sources
        sources, units, _ = collect_sources(args.official_manifest, "/nonexistent-eju-repository-input")
        allowed = {s["id"] for s in sources if s["kind"] == "jasso_official_public_sample"}
        units = [u for u in units if u["source_id"] in allowed]
        rules["inventory_source_sha256"] = {s["id"]: s["sha256"] for s in sources if s["id"] in allowed}
    else:
        units = json.loads(Path(args.units_json).read_text())
    contexts = {} if args.private_contexts else None
    result = build_inventory(units, rules, context_sink=contexts)
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    if args.private_contexts:
        p = Path(args.private_contexts)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(contexts, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    if args.csv:
        p = Path(args.csv)
        p.parent.mkdir(parents=True, exist_ok=True)
        columns = ["candidate_id", "rank", "lemma", "reading", "pos", "exam_count", "token_count",
                   "corpus_exam_count", "eligible", "exclusion_reasons", "exams"]
        with p.open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=columns)
            writer.writeheader()
            for row in result["candidates"]:
                writer.writerow({k: " ".join(map(str, row[k])) if isinstance(row[k], list) else row[k]
                                 for k in columns})
    print(json.dumps(result["metadata"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
