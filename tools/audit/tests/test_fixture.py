"""Tests for building a small text mirror from a fixture of raw copies."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fixture

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "ZZ"
# What check-added-large-files allows, as the lint's other files must keep to it.
LARGEST = 512 * 1024


def files(folder: Path) -> dict[Path, bytes]:
    """Return the bytes of every file under a folder, by its path within it."""
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Build(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.out = Path(folder.name) / "texts"

    def test_the_same_fixture_gives_the_same_bytes(self) -> None:
        fixture.build(FIXTURE, self.out)
        first = files(self.out)
        fixture.build(FIXTURE, self.out)
        self.assertEqual(files(self.out), first)

    def test_the_manifest_names_its_parts_by_hash(self) -> None:
        fixture.build(FIXTURE, self.out)
        manifest = json.loads((self.out / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["schema"], "texts-manifest/1")
        [zedland] = manifest["jurisdictions"]
        self.assertEqual((zedland["jurisdiction"], zedland["folder"]), ("ZZ", "ZZ"))
        part_bytes = (self.out / zedland["path"]).read_bytes()
        self.assertEqual(hashlib.sha256(part_bytes).hexdigest(), zedland["file_sha256"])
        part = json.loads(part_bytes)
        self.assertEqual(part["schema"], "texts-manifest-jurisdiction/2")
        self.assertEqual((part["snapshot_files"], part["capture_files"]), ([], []))
        self.assertEqual(sum(item["entries"] for item in part["norm_files"]), zedland["norms"])
        for item in part["norm_files"]:
            data = (self.out / item["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), item["file_sha256"])
            for line in data.decode("utf-8").splitlines():
                entry = json.loads(line)
                shard = hashlib.sha256(entry["norm"].encode("utf-8")).hexdigest()[:2]
                self.assertEqual(item["path"], f"manifest/ZZ/norms/{shard}.jsonl")
                self.assertEqual(line, fixture.line(entry))

    def test_each_raw_copy_is_stored_under_its_hash(self) -> None:
        fixture.build(FIXTURE, self.out)
        stored = list((self.out / "evidence" / "sha256").iterdir())
        self.assertEqual(len(stored), 7)
        for path in stored:
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)

    def test_a_norm_without_its_raw_copy_is_refused(self) -> None:
        broken = Path(tempfile.mkdtemp(dir=self.out.parent))
        (broken / "sources").mkdir()
        (broken / "entries.jsonl").write_text('{"norm": "ZZ-A-1", "jurisdiction": "ZZ"}\n')
        with self.assertRaisesRegex(ValueError, "not one raw copy of ZZ-A-1"):
            fixture.build(broken, self.out)

    def test_folders_of_jurisdictions(self) -> None:
        self.assertEqual(fixture.folder_of("ZZ/harbour"), "ZZ--harbour")
        self.assertEqual(fixture.folder_of("ES"), "ES")


class Fixtures(unittest.TestCase):
    def test_every_raw_copy_is_small_enough_to_keep(self) -> None:
        for path in FIXTURE.parent.glob("*/sources/*"):
            self.assertLessEqual(path.stat().st_size, LARGEST, path)

    def test_every_invented_text_says_so(self) -> None:
        sentence = "This text is invented for Open World Laws."
        for path in (FIXTURE / "sources").iterdir():
            data = json.loads(path.read_text(encoding="utf-8"))
            self.assertIn(sentence, data["notice"])
            for section in data["sections"]:
                for wording in section["wordings"]:
                    self.assertIn(sentence, wording["text"], path)


if __name__ == "__main__":
    unittest.main()
