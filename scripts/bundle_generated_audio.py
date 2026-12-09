#!/usr/bin/env python3
"""Pack verified project MP3s into deterministic, bounded local ZIP parts.

The original MP3s remain useful for local editing. Only these indexed bundles
need to be committed for release builds; fetch_media reads required members.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PART_BYTES = 1024 * 1024


def read_document(path: Path) -> tuple[Path, dict]:
    if not path.is_file() and path.suffix != ".gz":
        path = path.with_name(path.name + ".gz")
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf-8") as stream:
            return path, json.load(stream)
    return path, json.loads(path.read_text(encoding="utf-8"))


def write_document(path: Path, document: dict) -> None:
    data = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if path.suffix == ".gz":
        data = gzip.compress(data, mtime=0)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_bytes(data)
    os.replace(temporary, path)


def bundle_audio(root: Path = ROOT, max_part_bytes: int = DEFAULT_PART_BYTES) -> dict:
    if max_part_bytes <= 22:
        raise ValueError("The part limit must exceed the ZIP directory overhead")
    manifest_path, document = read_document(root / "data/generated-media.json")
    if document.get("schema_version") != 1 or not document.get("files"):
        raise ValueError("Generate the project audio and its manifest before bundling")
    members, names = [], set()
    for entry in sorted(document["files"], key=lambda item: item["filename"]):
        name = entry["filename"]
        if not isinstance(name, str) or not name or name in names or any(c in name for c in ("/", "\\", "\x00", "\n", "\r")):
            raise ValueError(f"Invalid or duplicated media basename: {name!r}")
        names.add(name)
        if entry.get("source") != "project_tts" or entry.get("path") != f"deck-source/media-generated/{name}":
            raise ValueError(f"Unexpected project media source/path: {name}")
        path = root / entry["path"]
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Missing local generated audio: {path}")
        data = path.read_bytes()
        git_sha = hashlib.sha1(f"blob {len(data)}\0".encode("ascii") + data).hexdigest()
        if len(data) != entry["size"] or git_sha != entry["git_blob_sha"] or hashlib.sha256(data).hexdigest() != entry["sha256"]:
            raise ValueError(f"Generated audio hashes changed: {name}")
        # Stored ZIP: local header + central-directory header + both names.
        cost = len(data) + 30 + 46 + 2 * len(name.encode("utf-8"))
        if cost + 22 > max_part_bytes:
            raise ValueError(f"One media file exceeds the selected ZIP-part limit: {name}")
        members.append((name, data, cost))
    groups, current, current_bytes = [], [], 22
    for member in members:
        if current and current_bytes + member[2] > max_part_bytes:
            groups.append(current)
            current, current_bytes = [], 22
        current.append(member)
        current_bytes += member[2]
    if current:
        groups.append(current)
    output_dir = root / "deck-source/generated-audio"
    output_dir.mkdir(parents=True, exist_ok=True)
    bundles = []
    with tempfile.TemporaryDirectory(prefix=".parts-", dir=output_dir) as temporary:
        for number, group in enumerate(groups, 1):
            name = f"part-{number:03d}.zip"
            staged = Path(temporary) / name
            with zipfile.ZipFile(staged, "w", compression=zipfile.ZIP_STORED, strict_timestamps=True) as archive:
                for filename, data, _ in group:
                    info = zipfile.ZipInfo(filename, date_time=(1980, 1, 1, 0, 0, 0))
                    info.create_system = 3
                    info.external_attr = (0o100644 << 16)
                    info.compress_type = zipfile.ZIP_STORED
                    archive.writestr(info, data)
            data = staged.read_bytes()
            if len(data) > max_part_bytes:
                raise ValueError(f"ZIP overhead exceeded part limit: {name}")
            bundles.append({"path": f"deck-source/generated-audio/{name}", "size": len(data),
                            "sha256": hashlib.sha256(data).hexdigest(), "filenames": [item[0] for item in group]})
            os.replace(staged, output_dir / name)
    document["bundles"] = bundles
    document["bundling"] = {"format": "ZIP", "compression": "stored", "max_part_bytes": max_part_bytes,
                            "member_timestamp": "1980-01-01T00:00:00", "member_order": "filename ascending",
                            "media_hashes_unchanged": True}
    write_document(manifest_path, document)
    # This directory is reserved for this generator; leave unrelated files alone.
    keep = {Path(bundle["path"]).name for bundle in bundles}
    for path in output_dir.iterdir():
        if path.is_file() and re.fullmatch(r"part-[0-9]{3,}\.zip", path.name) and path.name not in keep:
            path.unlink()
    return {"files": len(members), "parts": len(bundles), "bytes": sum(item["size"] for item in bundles),
            "largest_part_bytes": max(item["size"] for item in bundles), "max_part_bytes": max_part_bytes,
            "manifest": str(manifest_path)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-part-bytes", type=int, default=DEFAULT_PART_BYTES)
    args = parser.parse_args()
    print(json.dumps(bundle_audio(ROOT, args.max_part_bytes), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
