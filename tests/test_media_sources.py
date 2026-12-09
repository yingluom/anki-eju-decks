"""Keep local synthetic media offline and preserve source/hash boundaries."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import fetch_media
from bundle_generated_audio import bundle_audio


class LocalGeneratedMediaTests(unittest.TestCase):
    def prepare(self, root):
        directory = root / "deck-source/media-generated"
        directory.mkdir(parents=True)
        source = directory / "eju-test.mp3"
        source.write_bytes(b"integrity fixture bytes; audio decoding is checked by the generator")
        entry = {"filename": source.name, "path": "deck-source/media-generated/" + source.name,
                 "size": source.stat().st_size, "git_blob_sha": fetch_media.git_blob_sha(source),
                 "sha256": hashlib.sha256(source.read_bytes()).hexdigest(), "source": "project_tts"}
        manifest = {"schema_version": 1, "upstream": {"repository": "5mdld/anki-jlpt-decks",
                    "commit": "bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2"}, "files": [entry]}
        path = root / "manifest.json"
        path.write_text(json.dumps(manifest))
        return source, entry, manifest, path

    def test_checked_in_synthetic_audio_never_downloads_an_archive(self):
        with tempfile.TemporaryDirectory(prefix="eju-media-test-") as temporary:
            root = Path(temporary)
            source, _, _, manifest_path = self.prepare(root)
            with patch.object(fetch_media, "ROOT", root), patch.object(fetch_media, "download_archive", side_effect=AssertionError("Network access is forbidden for local project audio")):
                report = fetch_media.fetch_media(manifest_path, root / "prepared")
            self.assertEqual((root / "prepared" / source.name).read_bytes(), source.read_bytes())
            self.assertEqual(report["project_tts_files"], 1)
            self.assertEqual(report["upstream_files"], 0)

    def test_generated_audio_must_match_both_hashes(self):
        with tempfile.TemporaryDirectory(prefix="eju-media-test-") as temporary:
            source, entry, _, _ = self.prepare(Path(temporary))
            self.assertTrue(fetch_media.file_matches(source, entry))
            entry["sha256"] = "0" * 64
            self.assertFalse(fetch_media.file_matches(source, entry))

    def test_upstream_entry_cannot_claim_a_local_project_path(self):
        with tempfile.TemporaryDirectory(prefix="eju-media-test-") as temporary:
            _, entry, manifest, path = self.prepare(Path(temporary))
            entry.pop("source")
            path.write_text(json.dumps(manifest))
            with self.assertRaisesRegex(fetch_media.MediaError, "Unexpected upstream media path"):
                fetch_media.load_manifest(path)


class AudioBundleTests(unittest.TestCase):
    def prepare(self, root):
        (root / "data").mkdir(parents=True)
        directory = root / "deck-source/media-generated"
        directory.mkdir(parents=True)
        entries, original = [], {}
        for index in range(3):
            filename = f"eju-{index}.mp3"
            data = bytes([index + 1]) * 400
            path = directory / filename
            path.write_bytes(data)
            original[filename] = data
            entries.append({"filename": filename, "path": "deck-source/media-generated/" + filename,
                            "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                            "git_blob_sha": fetch_media.git_blob_sha(path), "source": "project_tts"})
        document = {"schema_version": 1, "files": entries, "notes": []}
        (root / "data/generated-media.json").write_text(json.dumps(document))
        return entries, original

    def test_parts_are_deterministic_bounded_and_selectively_read_offline(self):
        with tempfile.TemporaryDirectory(prefix="eju-bundle-test-") as temporary:
            root = Path(temporary)
            entries, original = self.prepare(root)
            report = bundle_audio(root, max_part_bytes=1200)
            first = {p.name: p.read_bytes() for p in (root / "deck-source/generated-audio").glob("*.zip")}
            bundle_audio(root, max_part_bytes=1200)
            second = {p.name: p.read_bytes() for p in (root / "deck-source/generated-audio").glob("*.zip")}
            self.assertEqual(first, second)
            self.assertGreater(report["parts"], 1)
            self.assertLessEqual(report["largest_part_bytes"], 1200)
            for path in (root / "deck-source/media-generated").iterdir():
                path.unlink()
            manifest = {"schema_version": 1, "upstream": {"repository": "5mdld/anki-jlpt-decks",
                        "commit": "bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2"}, "files": [entries[1]]}
            path = root / "selected.json"
            path.write_text(json.dumps(manifest))
            with patch.object(fetch_media, "ROOT", root), patch.object(fetch_media, "download_archive", side_effect=AssertionError("Bundled project audio must stay offline")):
                fetch_media.fetch_media(path, root / "prepared")
            self.assertEqual(sorted(p.name for p in (root / "prepared").iterdir()), [entries[1]["filename"]])
            self.assertEqual((root / "prepared" / entries[1]["filename"]).read_bytes(), original[entries[1]["filename"]])

    def test_changed_bundle_bytes_are_rejected(self):
        with tempfile.TemporaryDirectory(prefix="eju-bundle-test-") as temporary:
            root = Path(temporary)
            entries, _ = self.prepare(root)
            bundle_audio(root, max_part_bytes=1200)
            for path in (root / "deck-source/media-generated").iterdir():
                path.unlink()
            bundle = root / "deck-source/generated-audio/part-001.zip"
            data = bytearray(bundle.read_bytes())
            data[-1] ^= 1
            bundle.write_bytes(data)
            manifest = {"schema_version": 1, "upstream": {"repository": "5mdld/anki-jlpt-decks",
                        "commit": "bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2"}, "files": [entries[0]]}
            path = root / "selected.json"
            path.write_text(json.dumps(manifest))
            with patch.object(fetch_media, "ROOT", root), self.assertRaisesRegex(fetch_media.MediaError, "bundle SHA-256 mismatch"):
                fetch_media.fetch_media(path, root / "prepared")


if __name__ == "__main__":
    unittest.main()
