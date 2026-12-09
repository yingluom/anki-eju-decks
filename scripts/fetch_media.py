#!/usr/bin/env python3
"""Prepare hash-verified upstream media and pre-generated local project audio."""
from __future__ import annotations

import argparse
from contextlib import ExitStack
import gzip
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile
import time
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[1]
HEX40 = re.compile(r"^[0-9a-f]{40}$")
HEX64 = re.compile(r"^[0-9a-f]{64}$")
SOURCE_REPOSITORY = "5mdld/anki-jlpt-decks"


class MediaError(ValueError):
    """An incomplete or untrusted source must never produce a release package."""


def load_manifest(path: Path) -> dict:
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema_version") != 1:
        raise MediaError("Media manifest must be an object with schema_version: 1")
    upstream = manifest.get("upstream", {})
    if upstream.get("repository") != SOURCE_REPOSITORY:
        raise MediaError(f"Expected the audited upstream {SOURCE_REPOSITORY}")
    if not HEX40.fullmatch(str(upstream.get("commit", ""))):
        raise MediaError("Media manifest must pin a full lowercase 40-character commit")
    files = manifest.get("files")
    if not isinstance(files, list) or not files:
        raise MediaError("Media manifest has no files")
    names: set[str] = set()
    for entry in files:
        if not isinstance(entry, dict):
            raise MediaError("Every media entry must be an object")
        name = entry.get("filename")
        if not isinstance(name, str) or not name or name in {".", ".."}:
            raise MediaError(f"Invalid media filename: {name!r}")
        if any(c in name for c in ("/", "\\", "\x00", "\n", "\r")):
            raise MediaError(f"Media filenames must be flat basenames: {name!r}")
        source_path = entry.get("path")
        source = entry.get("source", "upstream")
        if source not in {"upstream", "project_tts"}:
            raise MediaError(f"Unknown media source: {source!r}")
        prefix = "deck-source/media-generated" if source == "project_tts" else "deck-source/medias"
        if source_path != f"{prefix}/{name}":
            raise MediaError(f"Unexpected {source} media path: {source_path!r}")
        if PurePosixPath(source_path).is_absolute() or ".." in PurePosixPath(source_path).parts:
            raise MediaError(f"Unsafe upstream media path: {source_path!r}")
        if name in names:
            raise MediaError(f"Duplicate media filename: {name}")
        names.add(name)
        size = entry.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise MediaError(f"Invalid media size for {name}")
        if not HEX40.fullmatch(str(entry.get("git_blob_sha", ""))):
            raise MediaError(f"Missing Git blob SHA-1 for {name}")
        if source == "project_tts" and not HEX64.fullmatch(str(entry.get("sha256", ""))):
            raise MediaError(f"Missing SHA-256 for project-generated audio {name}")
    return manifest


def git_blob_sha(path: Path) -> str:
    size = path.stat().st_size
    digest = hashlib.sha1(f"blob {size}\0".encode("ascii"))
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_matches(path: Path, entry: dict) -> bool:
    matches = (
        path.is_file()
        and not path.is_symlink()
        and path.stat().st_size == entry["size"]
        and git_blob_sha(path) == entry["git_blob_sha"]
    )
    if matches and entry.get("source") == "project_tts":
        with path.open("rb") as stream:
            matches = hashlib.file_digest(stream, "sha256").hexdigest() == entry["sha256"]
    return matches


def verify_media_directory(manifest: dict, media_dir: Path) -> dict:
    failed = [e["filename"] for e in manifest["files"] if not file_matches(media_dir / e["filename"], e)]
    if failed:
        sample = ", ".join(failed[:8])
        raise MediaError(f"Missing or hash-mismatched media ({len(failed)}): {sample}")
    return {
        "files": len(manifest["files"]),
        "bytes": sum(entry["size"] for entry in manifest["files"]),
        "git_blob_sha_verified": True,
        "upstream_files": sum(entry.get("source", "upstream") == "upstream" for entry in manifest["files"]),
        "project_tts_files": sum(entry.get("source") == "project_tts" for entry in manifest["files"]),
        "project_tts_sha256_verified": True,
        "upstream_commit": manifest["upstream"]["commit"],
    }


def generated_bundle_index() -> dict:
    """Read the checked-in index; no download or TTS is allowed here."""
    path = ROOT / "data/generated-media.json"
    if not path.is_file():
        path = path.with_name(path.name + ".gz")
    if not path.is_file():
        raise MediaError("Project audio is absent and no generated-media bundle index exists")
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            document = json.load(stream)
    else:
        document = json.loads(path.read_text(encoding="utf-8"))
    if document.get("schema_version") != 1 or not document.get("bundles"):
        raise MediaError("Project audio is absent; generate and commit the local audio bundles first")
    files = {}
    for entry in document.get("files", []):
        name = entry.get("filename")
        if not isinstance(name, str) or name in files or not name or any(c in name for c in ("/", "\\", "\x00", "\n", "\r")):
            raise MediaError("Invalid or duplicate generated-media filename")
        if entry.get("source") != "project_tts":
            raise MediaError(f"Bundle index contains a non-project audio entry: {name}")
        files[name] = entry
    index, paths = {}, set()
    for bundle in document["bundles"]:
        relative = bundle.get("path", "")
        if not isinstance(relative, str) or not re.fullmatch(r"deck-source/generated-audio/part-[0-9]{3,}\.zip", relative) or relative in paths:
            raise MediaError(f"Invalid or repeated audio bundle path: {relative!r}")
        paths.add(relative)
        if not HEX64.fullmatch(str(bundle.get("sha256", ""))):
            raise MediaError(f"Missing audio bundle SHA-256: {relative}")
        size = bundle.get("size")
        if isinstance(size, bool) or not isinstance(size, int) or size <= 0:
            raise MediaError(f"Invalid audio bundle size: {relative}")
        names = bundle.get("filenames")
        if not isinstance(names, list) or not names:
            raise MediaError(f"Audio bundle has no declared members: {relative}")
        for name in names:
            if name not in files or name in index:
                raise MediaError(f"Unknown or repeated bundled audio member: {name!r}")
            index[name] = (bundle, files[name])
    if set(index) != set(files):
        raise MediaError("The audio bundle index does not cover every generated media file")
    return index


def bundled_audio_bytes(entry: dict, index: dict, opened: dict, stack: ExitStack) -> bytes:
    name = entry["filename"]
    if name not in index:
        raise MediaError(f"No bundle contains project audio: {name}")
    bundle, declared = index[name]
    for key in ("filename", "path", "size", "git_blob_sha", "sha256"):
        if entry.get(key) != declared.get(key):
            raise MediaError(f"Generated media manifests disagree for {name}: {key}")
    relative = bundle["path"]
    if relative not in opened:
        path = ROOT / relative
        if not path.is_file() or path.is_symlink() or path.stat().st_size != bundle["size"]:
            raise MediaError(f"Missing or size-mismatched audio bundle: {relative}")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != bundle["sha256"]:
                raise MediaError(f"Audio bundle SHA-256 mismatch: {relative}")
        archive = stack.enter_context(zipfile.ZipFile(path))
        if sorted(archive.namelist()) != sorted(bundle["filenames"]):
            raise MediaError(f"Audio bundle members differ from its index: {relative}")
        opened[relative] = archive
    archive = opened[relative]
    info = archive.getinfo(name)
    if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16) or info.file_size != entry["size"]:
        raise MediaError(f"Invalid audio bundle member: {relative}/{name}")
    # Read only this required member, never extract an archive's paths.
    return archive.read(info)


def download_archive(manifest: dict, destination: Path) -> Path:
    if destination.is_file() and zipfile.is_zipfile(destination):
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    commit = manifest["upstream"]["commit"]
    repository = manifest["upstream"]["repository"]
    url = f"https://codeload.github.com/{repository}/zip/{commit}"
    request = urllib.request.Request(url, headers={"User-Agent": "anki-eju-decks/26.12.09"})
    print(f"Downloading pinned archive: {url}", file=sys.stderr, flush=True)
    temporary = destination.with_name(destination.name + ".part")
    started = last_report = time.monotonic()
    total = 0
    try:
        with urllib.request.urlopen(request, timeout=60) as response, temporary.open("wb") as stream:
            while chunk := response.read(1024 * 1024):
                stream.write(chunk)
                total += len(chunk)
                now = time.monotonic()
                if now - last_report >= 10:
                    print(f"  {total / (1024 * 1024):.1f} MiB received", file=sys.stderr, flush=True)
                    last_report = now
        if not zipfile.is_zipfile(temporary):
            raise MediaError("Downloaded source archive is not a ZIP file")
        os.replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    print(f"Source archive ready: {total} bytes in {time.monotonic() - started:.1f}s", file=sys.stderr, flush=True)
    return destination


def fetch_media(manifest_path: Path, output_dir: Path, archive: Path | None = None) -> dict:
    manifest = load_manifest(manifest_path)
    output_dir.mkdir(parents=True, exist_ok=True)
    missing = [entry for entry in manifest["files"] if not file_matches(output_dir / entry["filename"], entry)]
    # Release builds only copy reviewed, already-generated MP3s. They never
    # contact a TTS service or regenerate audio during packaging.
    bundle_index, opened_bundles = None, {}
    with ExitStack() as stack:
        for entry in [item for item in missing if item.get("source") == "project_tts"]:
            source_path = ROOT / entry["path"]
            local_exists = source_path.exists() or source_path.is_symlink()
            if local_exists and not file_matches(source_path, entry):
                raise MediaError(f"Hash-mismatched project audio: {entry['path']}")
            destination = output_dir / entry["filename"]
            with tempfile.NamedTemporaryFile(prefix=".project-audio-", dir=output_dir, delete=False) as temporary:
                temporary_path = Path(temporary.name)
            try:
                if local_exists:
                    shutil.copyfile(source_path, temporary_path)
                else:
                    if bundle_index is None:
                        bundle_index = generated_bundle_index()
                    temporary_path.write_bytes(bundled_audio_bytes(entry, bundle_index, opened_bundles, stack))
                if not file_matches(temporary_path, entry):
                    raise MediaError(f"Project audio copy failed verification: {entry['filename']}")
                os.replace(temporary_path, destination)
            finally:
                temporary_path.unlink(missing_ok=True)
    missing = [entry for entry in missing if entry.get("source", "upstream") == "upstream"]
    if not missing:
        return verify_media_directory(manifest, output_dir)
    if archive is None:
        archive = ROOT / ".cache" / f"anki-jlpt-decks-{manifest['upstream']['commit']}.zip"
        archive = download_archive(manifest, archive)
    if not archive.is_file() or not zipfile.is_zipfile(archive):
        raise MediaError(f"Not a readable ZIP archive: {archive}")

    with zipfile.ZipFile(archive) as source:
        by_path: dict[str, zipfile.ZipInfo] = {}
        for info in source.infolist():
            parts = PurePosixPath(info.filename).parts
            if len(parts) > 1:
                relative = str(PurePosixPath(*parts[1:]))
                if relative in by_path:
                    raise MediaError(f"Duplicate source ZIP entry: {relative}")
                by_path[relative] = info
        for number, entry in enumerate(missing, 1):
            info = by_path.get(entry["path"])
            if info is None:
                raise MediaError(f"Pinned archive is missing {entry['path']}")
            if info.is_dir() or stat.S_ISLNK(info.external_attr >> 16) or info.file_size != entry["size"]:
                raise MediaError(f"Invalid source entry or unexpected size: {entry['path']}")
            destination = output_dir / entry["filename"]
            # Never extract archive paths directly; only a validated manifest basename is written.
            with tempfile.NamedTemporaryFile(prefix=".media-", dir=output_dir, delete=False) as temporary:
                temporary_path = Path(temporary.name)
            try:
                with temporary_path.open("wb") as temporary:
                    with source.open(info) as stream:
                        shutil.copyfileobj(stream, temporary, length=1024 * 1024)
                if not file_matches(temporary_path, entry):
                    raise MediaError(f"Git blob SHA-1 verification failed: {entry['filename']}")
                os.replace(temporary_path, destination)
            finally:
                temporary_path.unlink(missing_ok=True)
            if number % 250 == 0 or number == len(missing):
                print(f"Verified media: {number}/{len(missing)}", file=sys.stderr, flush=True)
    return verify_media_directory(manifest, output_dir)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, default=ROOT / "data/media-manifest.json")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "build/media")
    parser.add_argument("--archive", type=Path, help="Reuse an already downloaded pinned upstream ZIP")
    args = parser.parse_args(argv)
    try:
        report = fetch_media(args.manifest.resolve(), args.output_dir.resolve(), args.archive.resolve() if args.archive else None)
    except Exception as exc:
        print(f"Media fetch failed: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
