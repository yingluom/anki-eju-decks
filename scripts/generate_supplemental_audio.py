#!/usr/bin/env python3
"""Generate attributed offline neural speech for reviewed, project-authored EJU notes.

This preparation command is not part of release packaging. MP3s and hashes are
committed in deterministic ZIP shards so users and CI need no TTS service.
Word input uses the reviewed hiragana reading (or word_tts override); sentence
input uses the original teaching sentence (or sentence_tts override).
"""
from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
from importlib.metadata import version
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

import edge_tts
import imageio_ffmpeg
from mutagen.mp3 import MP3

ROOT = Path(__file__).resolve().parents[1]
WORD_VOICE = "ja-JP-NanamiNeural"
SENTENCE_VOICES = ("ja-JP-NanamiNeural", "ja-JP-KeitaNeural")
RATE = "-4%"
SAMPLE_RATE = 24000
BITRATE = "48k"
LOUDNORM_FILTER = (
    "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-50dB,"
    "areverse,"
    "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-50dB,"
    "areverse,"
    "loudnorm=I=-16:TP=-1.5:LRA=11"
)


def speech_inputs(note: dict) -> tuple[str, str]:
    """Keep written examples intact while allowing reviewed reading corrections."""
    word_text = note.get("word_tts", note["reading_hiragana"]).strip()
    sentence_text = note.get("sentence_tts", note["sentence"])
    if not isinstance(sentence_text, str):
        raise ValueError("sentence_tts must be a reviewed sentence string")
    sentence_text = sentence_text.strip()
    if not re.fullmatch(r"[ぁ-ゖー・\s]+", word_text) or not sentence_text:
        raise ValueError(f"Missing reviewed hiragana reading or original example: {note.get('lemma')}")
    return word_text, sentence_text


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def blob_sha(path: Path) -> str:
    digest = hashlib.sha1(f"blob {path.stat().st_size}\0".encode("ascii"))
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def inspect_mp3(path: Path) -> dict:
    audio = MP3(str(path))
    info = audio.info
    channels = getattr(info, "channels", 1)
    if channels != 1:
        raise ValueError(f"Expected mono MP3 ({channels} ch): {path}")
    duration = float(info.length)
    if not 0.15 <= duration <= 45.0:
        raise ValueError(f"Unexpected speech duration {duration}: {path}")
    return {
        "duration_seconds": round(duration, 4),
        "sample_rate": int(info.sample_rate),
        "channels": 1,
    }


def resolve_ffmpeg() -> str:
    return shutil.which("ffmpeg") or imageio_ffmpeg.get_ffmpeg_exe()


def normalize_mp3(raw_path: Path, destination: Path, ffmpeg_exe: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="eju-norm-") as temporary:
        norm_path = Path(temporary) / "norm.mp3"
        subprocess.run(
            [
                ffmpeg_exe, "-hide_banner", "-loglevel", "error", "-y",
                "-i", str(raw_path),
                "-af", LOUDNORM_FILTER,
                "-map_metadata", "-1",
                "-ac", "1", "-ar", str(SAMPLE_RATE),
                "-codec:a", "libmp3lame", "-b:a", BITRATE, "-id3v2_version", "0",
                "-fflags", "+bitexact", "-flags:a", "+bitexact",
                str(norm_path),
            ],
            check=True,
        )
        details = inspect_mp3(norm_path)
        with tempfile.NamedTemporaryFile(prefix=".audio-", dir=destination.parent, delete=False) as tmp_file:
            tmp_path = Path(tmp_file.name)
        try:
            shutil.copyfile(norm_path, tmp_path)
            os.replace(tmp_path, destination)
        finally:
            tmp_path.unlink(missing_ok=True)
    return details


async def synthesize_one(
    sem: asyncio.Semaphore,
    text: str,
    voice: str,
    destination: Path,
    ffmpeg_exe: str,
) -> dict:
    async with sem:
        last_err: Exception | None = None
        for attempt in range(4):
            try:
                with tempfile.TemporaryDirectory(prefix="eju-edge-") as temporary:
                    raw_path = Path(temporary) / "raw.mp3"
                    comm = edge_tts.Communicate(text, voice, rate=RATE)
                    await comm.save(str(raw_path))
                    if not raw_path.is_file() or raw_path.stat().st_size < 128:
                        raise ValueError(f"Empty TTS output for {text!r}")
                    return normalize_mp3(raw_path, destination, ffmpeg_exe)
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(1.0 * (attempt + 1))
        raise RuntimeError(f"Failed TTS for {text!r} ({voice}): {last_err}") from last_err


async def run_generation(args: argparse.Namespace) -> dict:
    ffmpeg_exe = resolve_ffmpeg()
    ffmpeg_version = subprocess.run([ffmpeg_exe, "-version"], check=True, capture_output=True, text=True).stdout.splitlines()[0]
    source_bytes = args.input.read_bytes()
    source = json.loads(source_bytes)
    if source.get("schema_version") != 1 or not source.get("notes"):
        raise ValueError("Expected reviewed supplemental vocabulary schema_version 1 with notes")

    generator = {
        "engine": "edge-tts",
        "engine_version": version("edge-tts"),
        "voices": {"word": WORD_VOICE, "sentence": list(SENTENCE_VOICES)},
        "rate": RATE,
        "format": f"mono MP3 {BITRATE} {SAMPLE_RATE}Hz",
        "loudnorm": LOUDNORM_FILTER,
        "encoder": ffmpeg_version,
        "word_input": "reading_hiragana",
        "sentence_input": "sentence_tts when explicitly reviewed, otherwise sentence",
        "human_pronunciation_review": False,
        "quality_note": (
            "Offline-packaged Microsoft Edge Neural Japanese speech (NanamiNeural / KeitaNeural), "
            "loudness-normalized to -16 LUFS. Saved MP3 hashes identify this release."
        ),
    }

    args.output_dir.mkdir(parents=True, exist_ok=True)
    previous = {}
    if args.manifest.is_file():
        previous = {item["filename"]: item for item in json.loads(args.manifest.read_text(encoding="utf-8")).get("files", [])}

    sem = asyncio.Semaphore(args.concurrency)
    tasks = []
    meta_records = []
    note_entries = []
    seen_lexemes = set()

    for number, note in enumerate(source["notes"], 1):
        lemma, reading = note["lemma"], note["reading"]
        key = (lemma, reading)
        if key in seen_lexemes:
            raise ValueError(f"Duplicate supplemental lexeme: {key}")
        seen_lexemes.add(key)
        word_text, sentence_text = speech_inputs(note)
        sentence_voice = SENTENCE_VOICES[(number - 1) % len(SENTENCE_VOICES)]

        prepared = {
            "lemma": lemma,
            "reading": reading,
            "headword": note.get("headword", lemma),
            "candidate_ids": note.get("candidate_ids", []),
            "teaching_source": "project_authored",
            "sentence_display": note["sentence"],
            "sentence_input_field": "sentence_tts" if "sentence_tts" in note else "sentence",
        }
        if "sentence_tts_note" in note:
            prepared["sentence_tts_note"] = note["sentence_tts_note"]

        for kind, text, voice in (
            ("word", word_text, WORD_VOICE),
            ("sentence", sentence_text, sentence_voice),
        ):
            fp_payload = {"engine": "edge-tts", "voice": voice, "rate": RATE, "loudnorm": LOUDNORM_FILTER, "kind": kind, "text": text}
            fingerprint = hashlib.sha256(json.dumps(fp_payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:20]
            filename = f"eju-neural-{kind}-{fingerprint}.mp3"
            destination = args.output_dir / filename
            old = previous.get(filename)
            reusable = bool(not args.force and old and destination.is_file() and sha256(destination) == old.get("sha256"))
            prepared[f"{kind}_filename"] = filename
            prepared[f"{kind}_text"] = text
            prepared[f"{kind}_voice"] = voice
            meta_records.append((kind, text, voice, filename, destination, reusable))

        note_entries.append(prepared)

    async def prepare_file(rec):
        kind, text, voice, filename, destination, reusable = rec
        details = inspect_mp3(destination) if reusable else await synthesize_one(sem, text, voice, destination, ffmpeg_exe)
        return {
            "filename": filename,
            "path": f"deck-source/media-generated/{filename}",
            "git_blob_sha": blob_sha(destination),
            "size": destination.stat().st_size,
            "sha256": sha256(destination),
            "source": "project_tts",
            "kind": kind,
            "voice": voice,
            "source_text": text,
            "source_text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "engine": f"edge-tts {version('edge-tts')} / {voice}",
            **details,
        }

    # Deduplicate identical filenames before scheduling
    unique_recs = {}
    for rec in meta_records:
        unique_recs.setdefault(rec[3], rec)

    total = len(unique_recs)
    completed = 0
    file_entries = {}
    coros = [prepare_file(rec) for rec in unique_recs.values()]
    for fut in asyncio.as_completed(coros):
        entry = await fut
        file_entries[entry["filename"]] = entry
        completed += 1
        if completed % 25 == 0 or completed == total:
            print(f"Prepared neural audio {completed}/{total}: {entry['filename']}", flush=True)

    # Remove stale files not in current manifest
    expected_names = set(file_entries)
    for existing in args.output_dir.glob("*.mp3"):
        if existing.name not in expected_names:
            existing.unlink()

    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input": str(args.input.resolve().relative_to(ROOT)) if args.input.resolve().is_relative_to(ROOT) else str(args.input),
        "input_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "generator": generator,
        "notes": note_entries,
        "files": sorted(file_entries.values(), key=lambda entry: entry["filename"]),
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    tmp_manifest = args.manifest.with_suffix(args.manifest.suffix + ".tmp")
    tmp_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp_manifest, args.manifest)
    return {
        "notes": len(note_entries),
        "mp3_files": len(file_entries),
        "bytes": sum(item["size"] for item in file_entries.values()),
        "manifest": str(args.manifest),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/supplemental-vocabulary.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "deck-source/media-generated")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/generated-media.json")
    parser.add_argument("--concurrency", type=int, default=4)
    parser.add_argument("--force", action="store_true", help="Regenerate even if an existing file matches the prior manifest")
    args = parser.parse_args()
    summary = asyncio.run(run_generation(args))
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
