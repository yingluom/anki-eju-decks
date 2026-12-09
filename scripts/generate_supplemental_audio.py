#!/usr/bin/env python3
"""Generate attributed local Mei speech for reviewed, project-authored EJU notes.

This preparation command is not part of release packaging. MP3s and hashes are
committed so users and CI need no TTS service. Word input uses the reviewed
hiragana reading; sentence input uses the original teaching sentence, or a
reviewed sentence_tts override for a specific ambiguous spelling. Generated
prosody is not a verified dictionary accent or a human recording.
"""
from __future__ import annotations

import argparse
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
import wave

import numpy as np
import pyopenjtalk

ROOT = Path(__file__).resolve().parents[1]
ENGINE_VERSION = "0.4.1"
ENGINE_COMMIT = "0f0fc44e782a8134cd9a51d80b57b48a7c95bb80"
VOICE_LICENSE_URL = f"https://raw.githubusercontent.com/r9y9/pyopenjtalk/{ENGINE_COMMIT}/pyopenjtalk/htsvoice/LICENSE_mei_normal.htsvoice"
SPEED = 0.95


def speech_inputs(note: dict) -> tuple[str, str]:
    """Keep written examples intact while allowing reviewed reading corrections."""
    word_text = note["reading_hiragana"].strip()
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
    result = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries",
        "stream=codec_name,sample_rate,channels:format=duration,size", "-of", "json", str(path)
    ], check=True, capture_output=True, text=True)
    probe = json.loads(result.stdout)
    streams = probe.get("streams", [])
    if len(streams) != 1 or streams[0].get("codec_name") != "mp3" or streams[0].get("channels") != 1:
        raise ValueError(f"Expected one mono MP3 stream: {path}")
    duration = float(probe["format"]["duration"])
    if not 0.15 <= duration <= 45.0:
        raise ValueError(f"Unexpected speech duration {duration}: {path}")
    return {"duration_seconds": round(duration, 4), "sample_rate": int(streams[0]["sample_rate"]), "channels": 1}


def synthesize(text: str, destination: Path) -> dict:
    audio, sample_rate = pyopenjtalk.tts(text, speed=SPEED, run_marine=False)
    audio = np.asarray(audio, dtype=np.float64)
    if audio.ndim != 1 or audio.size < sample_rate // 8 or not np.isfinite(audio).all():
        raise ValueError(f"TTS returned invalid audio for {text!r}")
    peak = float(np.max(np.abs(audio)))
    if peak <= 1.0:
        raise ValueError(f"TTS returned silent audio for {text!r}")
    # Normalize PCM amplitude without claiming that signal checks verify speech.
    pcm = np.clip(np.rint(audio * (0.90 * 32767.0 / peak)), -32767, 32767).astype("<i2")
    with tempfile.TemporaryDirectory(prefix="eju-mei-") as temporary:
        wav_path = Path(temporary) / "speech.wav"
        mp3_path = Path(temporary) / "speech.mp3"
        with wave.open(str(wav_path), "wb") as stream:
            stream.setnchannels(1)
            stream.setsampwidth(2)
            stream.setframerate(int(sample_rate))
            stream.writeframes(pcm.tobytes())
        subprocess.run([
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", str(wav_path),
            "-map_metadata", "-1", "-ac", "1", "-ar", str(sample_rate),
            "-codec:a", "libmp3lame", "-b:a", "128k", "-id3v2_version", "0",
            "-fflags", "+bitexact", "-flags:a", "+bitexact", str(mp3_path),
        ], check=True)
        inspection = inspect_mp3(mp3_path)
        with tempfile.NamedTemporaryFile(prefix=".audio-", dir=destination.parent, delete=False) as temporary_file:
            temporary_path = Path(temporary_file.name)
        try:
            shutil.copyfile(mp3_path, temporary_path)
            os.replace(temporary_path, destination)
        finally:
            temporary_path.unlink(missing_ok=True)
    return inspection


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=ROOT / "data/supplemental-vocabulary.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "deck-source/media-generated")
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/generated-media.json")
    parser.add_argument("--force", action="store_true", help="Regenerate even if an existing file matches the prior manifest")
    args = parser.parse_args()
    if version("pyopenjtalk") != ENGINE_VERSION or version("numpy") != "2.2.6":
        raise ValueError("Install the pinned requirements-audio.txt before regenerating speech")
    for command in ("ffmpeg", "ffprobe"):
        if shutil.which(command) is None:
            raise ValueError(f"Missing local encoder utility: {command}")
    source_bytes = args.input.read_bytes()
    source = json.loads(source_bytes)
    if source.get("schema_version") != 1 or not source.get("notes"):
        raise ValueError("Expected reviewed supplemental vocabulary schema_version 1 with notes")
    voice_path = Path(pyopenjtalk.__file__).resolve().parent / "htsvoice/mei_normal.htsvoice"
    license_path = ROOT / "licenses/HTS-Mei.txt"
    if not voice_path.is_file() or not license_path.is_file():
        raise ValueError("The pinned Mei voice and its attributed license must be present")
    # Include actual dictionary bytes before calculating cache keys.
    pyopenjtalk.g2p("音声", kana=True)
    dictionary_dir = Path(os.fsdecode(pyopenjtalk.OPEN_JTALK_DICT_DIR))
    dictionary_files = {path.name: sha256(path) for path in sorted(dictionary_dir.iterdir()) if path.is_file()}
    ffmpeg_version = subprocess.run(["ffmpeg", "-version"], check=True, capture_output=True, text=True).stdout.splitlines()[0]
    generator = {
        "engine": "pyopenjtalk", "engine_version": ENGINE_VERSION, "engine_source_commit": ENGINE_COMMIT,
        "voice": "Mei normal", "voice_sha256": sha256(voice_path), "voice_license": "CC BY 3.0",
        "voice_author": "MMDAgent Project Team / Nagoya Institute of Technology, Department of Computer Science",
        "voice_license_source": VOICE_LICENSE_URL, "voice_license_file": "licenses/HTS-Mei.txt",
        "voice_license_sha256": sha256(license_path), "numpy_version": version("numpy"),
        "speed": SPEED, "run_marine": False, "format": "mono MP3 128 kbit/s", "encoder": ffmpeg_version,
        "dictionary_files": dictionary_files,
        "word_input": "reading_hiragana", "sentence_input": "sentence_tts when explicitly reviewed, otherwise sentence",
        "human_pronunciation_review": False,
        "quality_note": "Local synthetic speech. Readings and prosody are not certified native recordings or independently verified dictionary pitch accents. Saved MP3 hashes identify this release; toolchain changes may alter regenerated bytes.",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    previous = {}
    if args.manifest.is_file():
        previous = {item["filename"]: item for item in json.loads(args.manifest.read_text()).get("files", [])}
    file_entries, note_entries = {}, []
    seen_lexemes = set()
    for number, note in enumerate(source["notes"], 1):
        lemma, reading = note["lemma"], note["reading"]
        key = (lemma, reading)
        if key in seen_lexemes:
            raise ValueError(f"Duplicate supplemental lexeme: {key}")
        seen_lexemes.add(key)
        word_text, sentence_text = speech_inputs(note)
        prepared = {"lemma": lemma, "reading": reading, "headword": note.get("headword", lemma),
                    "candidate_ids": note.get("candidate_ids", []), "teaching_source": "project_authored",
                    "sentence_display": note["sentence"],
                    "sentence_input_field": "sentence_tts" if "sentence_tts" in note else "sentence"}
        if "sentence_tts_note" in note:
            prepared["sentence_tts_note"] = note["sentence_tts_note"]
        for kind, text in (("word", word_text), ("sentence", sentence_text)):
            fingerprint = hashlib.sha256(json.dumps({"generator": generator, "kind": kind, "text": text},
                                                    ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:20]
            filename = f"eju-mei-{kind}-{fingerprint}.mp3"
            destination = args.output_dir / filename
            old = previous.get(filename)
            reusable = bool(not args.force and old and destination.is_file() and sha256(destination) == old.get("sha256"))
            details = inspect_mp3(destination) if reusable else synthesize(text, destination)
            file_entries[filename] = {
                "filename": filename, "path": f"deck-source/media-generated/{filename}", "git_blob_sha": blob_sha(destination),
                "size": destination.stat().st_size, "sha256": sha256(destination), "source": "project_tts",
                "kind": kind, "source_text": text, "source_text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                "engine": "pyopenjtalk 0.4.1 / Mei normal", "license": "CC BY 3.0 (Mei voice attribution)", **details,
            }
            prepared[f"{kind}_filename"] = filename
            prepared[f"{kind}_text"] = text
            prepared[f"{kind}_g2p_kana"] = pyopenjtalk.g2p(text, kana=True)
        note_entries.append(prepared)
        print(f"Prepared local speech {number}/{len(source['notes'])}: {lemma}", flush=True)
    manifest = {
        "schema_version": 1, "generated_at": datetime.now(timezone.utc).isoformat(),
        "input": str(args.input.resolve().relative_to(ROOT)) if args.input.resolve().is_relative_to(ROOT) else str(args.input),
        "input_sha256": hashlib.sha256(source_bytes).hexdigest(),
        "generator": generator, "notes": note_entries, "files": sorted(file_entries.values(), key=lambda entry: entry["filename"]),
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    temporary_manifest = args.manifest.with_suffix(args.manifest.suffix + ".tmp")
    temporary_manifest.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary_manifest, args.manifest)
    print(json.dumps({"notes": len(note_entries), "mp3_files": len(file_entries), "bytes": sum(item["size"] for item in file_entries.values()), "manifest": str(args.manifest)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
