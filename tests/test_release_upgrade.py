"""Protect release timestamps, native note identities, and compressed sources."""
import copy
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys
import tempfile
import unittest
import uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from build_deck import BuildError, load_notes, load_schema, release_timestamp, stable_guid


class ReleaseRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = json.loads((ROOT / "data/schema.json").read_text())

    def load(self, schema):
        with tempfile.TemporaryDirectory(prefix="eju-schema-test-") as temporary:
            path = Path(temporary) / "schema.json"
            path.write_text(json.dumps(schema), encoding="utf-8")
            return load_schema(path)

    def test_revision_has_later_model_mod_than_original_release(self):
        original = copy.deepcopy(self.schema)
        original.update(release="v26.12.09", release_date="2026-12-09")
        original.pop("release_timestamp", None)
        revised = copy.deepcopy(original)
        revised.update(release="v26.12.09.1", release_timestamp="2026-12-09T14:00:00+00:00")
        self.assertGreater(release_timestamp(self.load(revised)), release_timestamp(self.load(original)))
        self.assertEqual(revised["field_ids"], original["field_ids"])
        self.assertEqual(revised["model"]["id"], original["model"]["id"])

    def test_revision_cannot_silently_reuse_midnight_fallback(self):
        revised = copy.deepcopy(self.schema)
        revised.update(release="v26.12.09.1", release_date="2026-12-09")
        revised.pop("release_timestamp", None)
        with self.assertRaisesRegex(BuildError, "explicit release_timestamp"):
            self.load(revised)

    def test_timestamp_timezone_and_calendar_must_be_unambiguous(self):
        for value in ("2026-12-09T14:00:00", "2026-12-10T14:00:00+00:00"):
            with self.subTest(timestamp=value):
                revised = copy.deepcopy(self.schema)
                revised.update(release="v26.12.09.1", release_date="2026-12-09", release_timestamp=value)
                with self.assertRaises(BuildError):
                    self.load(revised)

    def test_tokyo_release_date_can_be_the_day_after_utc(self):
        revised = copy.deepcopy(self.schema)
        revised.update(release="v26.12.10", release_date="2026-12-10",
                       release_timestamp="2026-12-10T00:02:00+09:00")
        loaded = self.load(revised)
        self.assertEqual(datetime.fromtimestamp(release_timestamp(loaded), timezone.utc).date().isoformat(), "2026-12-09")


class CompressedNotesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.schema = load_schema()

    def fixture(self, native=False):
        fields = {name: "" for name in self.schema["fields"]}
        native_uuid = uuid.uuid5(uuid.NAMESPACE_URL, "https://github.com/yingluom/anki-eju-decks/word/実験/ジッケン")
        fields.update(NoteID="EJU-" + str(native_uuid), UpstreamNoteID="" if native else "0b570f24-2ed7-11ef-a183-99ad05e145f0",
                      VocabKanji="実験", VocabFurigana="じっけん", VocabDefSC="实验", VocabDefTC="實驗",
                      VocabAudio="[sound:fixture-word.mp3]", VocabPlus="合成音声" if native else "",
                      SentKanji1="実験をする。", SentFurigana1="実験[じっけん]をする。", SentDefSC1="做实验。", SentDefTC1="做實驗。",
                      SentAudio1="[sound:fixture-sentence.mp3]", EjuSources="<p>Isolated test fixture.</p>",
                      EjuExamCount="3", EjuTokenCount="4", EjuCorpusSize="15", EjuRank="1")
        row = {"fields": fields, "tags": ["EJU::fixture"], "deck": self.schema["subdecks"][0]["name"],
               "teaching_source": "project_authored" if native else "egg_rolls"}
        return {"schema_version": 1, "upstream_commit": "bfcaf2f3829b6aef38bf4eff967f974bf32b2dc2", "notes": [row]}

    def test_plain_gzip_and_default_fallback_preserve_the_same_notes(self):
        document = self.fixture()
        with tempfile.TemporaryDirectory(prefix="eju-gzip-test-") as temporary:
            path = Path(temporary) / "notes.json"
            encoded = json.dumps(document, ensure_ascii=False).encode("utf-8")
            path.write_bytes(encoded)
            plain = load_notes(path, self.schema)
            compressed_path = path.with_name(path.name + ".gz")
            compressed_path.write_bytes(gzip.compress(encoded, mtime=0))
            explicit = load_notes(compressed_path, self.schema)
            path.unlink()
            fallback = load_notes(path, self.schema)
        self.assertEqual(plain, explicit)
        self.assertEqual(plain, fallback)
        note_id = document["notes"][0]["fields"]["NoteID"]
        self.assertEqual(stable_guid(note_id, self.schema), stable_guid(fallback["notes"][0]["fields"]["NoteID"], self.schema))

    def test_empty_upstream_identity_requires_explicit_native_authorship(self):
        document = self.fixture(native=True)
        with tempfile.TemporaryDirectory(prefix="eju-native-test-") as temporary:
            path = Path(temporary) / "notes.json"
            path.write_text(json.dumps(document))
            self.assertEqual(load_notes(path, self.schema)["notes"][0]["fields"]["UpstreamNoteID"], "")
            document["notes"][0]["teaching_source"] = "egg_rolls"
            path.write_text(json.dumps(document))
            with self.assertRaises(BuildError):
                load_notes(path, self.schema)


if __name__ == "__main__":
    unittest.main()
