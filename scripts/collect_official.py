#!/usr/bin/env python3
"""Rebuild a private JASSO EJU sample cache and source/quality metadata.

Install PyMuPDF and Tesseract 5 with Japanese support. No pytesseract dependency
is required: the CLI is invoked directly with one OpenMP thread per worker.
Raw PDFs and extracted question text stay under --cache-dir, never in releases.
Use --source-manifest to pin the source URLs and PDF hashes of a release.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import csv
import hashlib
import html.parser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

INDEX = "https://www.jasso.go.jp/ryugaku/eju/examinee/pastpaper_sample/"
JP = re.compile(r"[ぁ-ゖァ-ヺ一-龯]")
NOTICE = re.compile(
    r"試験問題として(?:は)?成立していますが[、,，\s]*"
    r"著作権上の都合により本問題のウェブ掲載はいたしません[。．.\s]*"
    r"|このページには問題はありません[。.]?"
)
MODELS = {
    "fast": {
        "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_fast/main/jpn.traineddata",
        "sha256": "1f5de9236d2e85f5fdf4b3c500f2d4926f8d9449f28f5394472d9e8d83b91b4d",
    },
    "best": {
        "url": "https://raw.githubusercontent.com/tesseract-ocr/tessdata_best/main/jpn.traineddata",
        "sha256": "36bdf9ac823f5911e624c30d0553e890b8abc7c31a65b3ef14da943658c40b79",
    },
}


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def fetch(url, attempts=3):
    for attempt in range(attempts):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "anki-eju-decks source collector"})
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except (urllib.error.URLError, TimeoutError):
            if attempt + 1 == attempts:
                raise
            time.sleep(1 + attempt)


class Links(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links, self.parts, self.href = [], [], None

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href, self.parts = dict(attrs).get("href"), []

    def handle_data(self, value):
        if self.href:
            self.parts.append(value)

    def handle_endtag(self, tag):
        if tag == "a" and self.href:
            self.links.append((self.href, "".join(self.parts).strip()))
            self.href = None


def links_from(raw):
    parser = Links()
    parser.feed(raw.decode("utf-8"))
    return parser.links


def discover(cache):
    """Discover the fixed 2011-1..2018-1 release scope, not future sessions."""
    exams, seen = [], set()
    for href, label in links_from(fetch(INDEX)):
        match = re.search(r"pastpaper_(\d{4})_(\d)\.html", href)
        if not match:
            continue
        year, session = map(int, match.groups())
        if not (2011, 1) <= (year, session) <= (2018, 1) or (year, session) in seen:
            continue
        seen.add((year, session))
        page_url = urllib.parse.urljoin(INDEX, href)
        raw = fetch(page_url)
        page_path = cache / "pages" / f"{year}-{session}.html"
        page_path.parent.mkdir(parents=True, exist_ok=True)
        page_path.write_bytes(raw)
        exam = dict(exam_id=f"jp-{year}-{session}", year=year, session=session,
                    source_page=page_url, label=label, documents=[])
        for link, title in links_from(raw):
            section = None
            if title.startswith("日本語（記述、読解、聴解・聴読解）"):
                section = "booklet"
            elif title == "聴読解問題スクリプト":
                section = "listeningReading"
            elif title == "聴解問題スクリプト":
                section = "listening"
            if section and ".pdf" in link.lower():
                exam["documents"].append(dict(
                    exam_id=exam["exam_id"], year=year, session=session,
                    source_page=page_url, source_kind="jasso_official_public_sample",
                    coverage="permission-cleared subset; not necessarily a complete paper",
                    section=section, title=title, url=urllib.parse.urljoin(page_url, link),
                ))
        exams.append(exam)
    return {"index_url": INDEX, "exams": sorted(exams, key=lambda e: (e["year"], e["session"]))}


def load_manifest(path):
    """Accept either the collector manifest or the release's data/sources.json."""
    value = json.loads(path.read_text(encoding="utf-8"))
    if "exams" in value:
        return value
    if "sources" not in value:
        raise ValueError("Expected a collector manifest or the release data/sources.json")
    exams = {}
    for source in value["sources"]:
        if source.get("kind") != "jasso_official_public_sample":
            continue
        doc = dict(source)
        doc["page_metadata"] = doc.pop("page_quality", [])
        eid = doc["exam_id"]
        exam = exams.setdefault(eid, dict(exam_id=eid, year=doc["year"], session=doc["session"],
                                         source_page=doc["source_page"], documents=[]))
        exam["documents"].append(doc)
    return {"index_url": value.get("official_index", INDEX),
            "source_snapshot_date": value.get("accessed_date"),
            "exams": sorted(exams.values(), key=lambda e: (e["year"], e["session"]))}


def ensure_model(kind, directory):
    path = directory / "jpn.traineddata"
    metadata = MODELS[kind]
    if not path.exists():
        directory.mkdir(parents=True, exist_ok=True)
        raw = fetch(metadata["url"])
        if sha256(raw) != metadata["sha256"]:
            raise ValueError(f"The official {kind} model hash changed; review the model before updating its pin")
        path.write_bytes(raw)
    if sha256(path.read_bytes()) != metadata["sha256"]:
        raise ValueError(f"Unexpected Japanese model at {path}; use the pinned model or a separate cache")


def ocr_page(image, model_dir, tesseract, first_psm=3):
    """PSM 6 recovers a known noisy blank scan that stalls PSM 3."""
    choices = [first_psm] if first_psm == 6 else [3, 6]
    with tempfile.TemporaryDirectory(prefix="eju-ocr-") as temporary:
        output = Path(temporary) / "page"
        for psm in choices:
            command = [tesseract, "stdin", str(output), "--tessdata-dir", str(model_dir),
                       "-l", "jpn", "--oem", "1", "--psm", str(psm),
                       "-c", "tessedit_create_txt=1", "-c", "tessedit_create_tsv=1"]
            try:
                result = subprocess.run(command, input=image, capture_output=True,
                                        timeout=20 if psm == 3 else 35,
                                        env={**os.environ, "OMP_THREAD_LIMIT": "1"})
            except subprocess.TimeoutExpired:
                continue
            if result.returncode:
                raise RuntimeError(result.stderr.decode(errors="replace")[:300])
            text = output.with_suffix(".txt").read_text(encoding="utf-8")
            weighted = []
            with output.with_suffix(".tsv").open(encoding="utf-8", newline="") as stream:
                for row in csv.DictReader(stream, delimiter="\t"):
                    weight = len(JP.findall(row.get("text") or ""))
                    confidence = float(row["conf"])
                    if weight and confidence >= 0:
                        weighted.append((confidence, weight))
            confidence = (round(sum(c * w for c, w in weighted) / sum(w for _, w in weighted), 2)
                          if weighted else None)
            return text, confidence, psm
    raise TimeoutError("Japanese OCR timed out in both page segmentation modes")


def process_document(source, args):
    import fitz
    doc = dict(source)
    prefix = doc["exam_id"] + "-" + doc["section"]
    pdf_path, text_path, pages_path = (args.cache_dir / "pdfs" / f"{prefix}.pdf",
                                     args.cache_dir / "texts" / f"{prefix}.txt",
                                     args.cache_dir / "texts" / f"{prefix}.pages.json")
    for path in (pdf_path, text_path):
        path.parent.mkdir(parents=True, exist_ok=True)
    pinned_hash = doc.get("sha256")
    raw = pdf_path.read_bytes() if pdf_path.exists() else fetch(doc["url"])
    if not raw.startswith(b"%PDF"):
        raise ValueError(f"Not a PDF: {doc['url']}")
    if pinned_hash and sha256(raw) != pinned_hash:
        raise ValueError(f"PDF hash mismatch for {prefix}; source changed or local cache is damaged")
    pdf_path.write_bytes(raw)
    source_hash = sha256(raw)
    old_pages = json.loads(pages_path.read_text()) if pages_path.exists() else []
    cached = {p["page"]: p for p in old_pages if p.get("source_pdf_sha256") == source_hash}
    plan = {p["page"]: p for p in doc.get("page_metadata", [])}
    pages = []
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        for index, page in enumerate(pdf):
            number = index + 1
            previous = cached.get(number)
            if previous and (previous.get("extraction_method") == "pdf_text_layer"
                             or previous.get("extraction_method", "").startswith("tesseract")):
                pages.append(previous)
                continue
            original = page.get_text(sort=True)
            planned = plan.get(number, {})
            planned_method = planned.get("extraction_method", "")
            use_text = (planned_method == "pdf_text_layer" if planned_method
                        else len(JP.findall(NOTICE.sub("", original))) >= 25)
            record = dict(page=number, text=original, source_pdf_sha256=source_hash,
                          text_layer_chars=len(original), ocr_confidence=None)
            if use_text:
                record["extraction_method"] = "pdf_text_layer"
            elif args.no_ocr:
                record["extraction_method"] = "pdf_text_layer_unusable_ocr_skipped"
            else:
                best = "_best_" in planned_method or (doc["exam_id"], doc["section"]) == ("jp-2016-2", "listening")
                kind, dpi = ("best", 300) if best else ("fast", 250)
                model = args.best_tessdata_dir if best else args.tessdata_dir
                image = page.get_pixmap(dpi=dpi, colorspace=fitz.csGRAY, alpha=False).tobytes("png")
                try:
                    text, confidence, psm = ocr_page(image, model, args.tesseract, planned.get("page_segmentation_mode", 3))
                    record.update(text=text, extraction_method=f"tesseract_{args.tesseract_version}_jpn_{kind}_{dpi}dpi",
                                  ocr_confidence=confidence, page_segmentation_mode=psm,
                                  ocr_review_required=confidence is not None and confidence < 65)
                    if best:
                        record["low_resolution_source"] = True
                except (TimeoutError, RuntimeError) as error:
                    record.update(extraction_method="ocr_failed", ocr_review_required=True, ocr_error=str(error))
            record.update(extracted_chars=len(record["text"]), japanese_chars=len(JP.findall(record["text"])))
            pages.append(record)
            # Save every page, including failures, so an interrupted run can resume.
            remaining = [p for p in old_pages if p["page"] > number]
            write_json(pages_path, pages + remaining)
    combined = "\n\f\n".join(p["text"] for p in pages)
    text_path.write_text(combined, encoding="utf-8")
    write_json(pages_path, pages)
    doc.update(download_status="ok", bytes=len(raw), sha256=source_hash, pages=len(pages),
               local_pdf=str(pdf_path), local_text=str(text_path), local_pages_json=str(pages_path),
               extracted_chars=len(combined), japanese_chars=len(JP.findall(combined)),
               text_sha256=sha256(combined.encode()),
               page_metadata=[{k: v for k, v in p.items() if k != "text"} for p in pages],
               extraction="Per-page PDF text layer or Japanese OCR; not fully manually proofread")
    return doc


def without_private_paths(value):
    if isinstance(value, dict):
        return {k: without_private_paths(v) for k, v in value.items()
                if not k.startswith("local_") and k not in ("text", "ocr_error", "error")}
    if isinstance(value, list):
        return [without_private_paths(v) for v in value]
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-manifest", type=Path, help="Frozen metadata manifest; pins URLs, PDF hashes and extraction methods")
    parser.add_argument("--cache-dir", type=Path, default=Path(".cache/eju-official"))
    parser.add_argument("--public-manifest", type=Path, help="Optional metadata-only export (never contains question text)")
    parser.add_argument("--only", help="One source ID, e.g. jp-2011-1/listeningReading, for a smoke run")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--no-ocr", action="store_true", help="Text-layer inspection only; scanned pages remain unusable")
    parser.add_argument("--tesseract", default="tesseract")
    parser.add_argument("--tessdata-dir", type=Path)
    parser.add_argument("--best-tessdata-dir", type=Path)
    args = parser.parse_args()
    try:
        import fitz  # noqa: F401
    except ImportError:
        parser.error("Install the optional collector dependency: python -m pip install PyMuPDF")
    args.cache_dir = args.cache_dir.resolve()
    args.cache_dir.mkdir(parents=True, exist_ok=True)
    ignore = args.cache_dir / ".gitignore"
    if not ignore.exists():
        ignore.write_text("*\n", encoding="utf-8")
    args.workers = max(1, min(args.workers, 6))
    manifest = load_manifest(args.source_manifest) if args.source_manifest else discover(args.cache_dir)
    if args.only:
        manifest["exams"] = [dict(e, documents=[d for d in e["documents"]
                             if d["exam_id"] + "/" + d["section"] == args.only]) for e in manifest["exams"]]
        manifest["exams"] = [e for e in manifest["exams"] if e["documents"]]
    docs = [d for e in manifest["exams"] for d in e["documents"]]
    if not docs:
        parser.error("No matching Japanese source documents")
    if not args.no_ocr:
        if not shutil.which(args.tesseract):
            parser.error("Install the Tesseract CLI, or pass --no-ocr for incomplete text-layer inspection")
        version = subprocess.run([args.tesseract, "--version"], capture_output=True, text=True, check=True)
        args.tesseract_version = version.stdout.splitlines()[0].split()[-1]
        args.tessdata_dir = (args.tessdata_dir or args.cache_dir / "tessdata_fast").resolve()
        args.best_tessdata_dir = (args.best_tessdata_dir or args.cache_dir / "tessdata_best").resolve()
        ensure_model("fast", args.tessdata_dir)
        if any((d["exam_id"], d["section"]) == ("jp-2016-2", "listening") for d in docs):
            ensure_model("best", args.best_tessdata_dir)
    by_id = {}
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
        futures = {pool.submit(process_document, d, args): d for d in docs}
        for future in concurrent.futures.as_completed(futures):
            source = futures[future]
            key = (source["exam_id"], source["section"])
            try:
                by_id[key] = future.result()
                print(f"Collected {key[0]}/{key[1]}: {by_id[key]['pages']} pages", flush=True)
            except Exception as error:
                by_id[key] = dict(source, download_status="failed", error=str(error))
                print(f"FAILED {key[0]}/{key[1]}: {error}", flush=True)
    for exam in manifest["exams"]:
        exam["documents"] = [by_id[(d["exam_id"], d["section"])] for d in exam["documents"]]
    collected = [d for d in by_id.values() if d.get("download_status") == "ok"]
    pages = [p for d in collected for p in d["page_metadata"]]
    problems = [p for p in pages if p["extraction_method"] in ("ocr_failed", "pdf_text_layer_unusable_ocr_skipped")]
    manifest.update(collector="scripts/collect_official.py", selected_source=args.only,
                    redistribution="Raw PDFs and question text are local research intermediates; publish metadata and derived vocabulary only",
                    extraction_summary=dict(documents=len(collected), expected_documents=len(docs),
                                            available_exams=len({d['exam_id'] for d in collected}), pdf_pages=len(pages),
                                            ocr_pages=sum(p['extraction_method'].startswith('tesseract') for p in pages),
                                            pdf_text_pages=sum(p['extraction_method'] == 'pdf_text_layer' for p in pages),
                                            incomplete_pages=len(problems), not_manually_proofread=True))
    output = args.cache_dir / "official_sources.json"
    write_json(output, manifest)
    if args.public_manifest:
        write_json(args.public_manifest, without_private_paths(manifest))
    print(f"Local manifest: {output}", flush=True)
    if len(collected) != len(docs) or problems:
        raise SystemExit("Collection incomplete; inspect per-document status and per-page metadata before counting vocabulary")


if __name__ == "__main__":
    main()
