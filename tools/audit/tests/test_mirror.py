"""Tests for reading norm entries through a mirror's manifest, with every hash checked."""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import fixture
import mirror

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "ZZ"


class CurrentEntries(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name) / "texts"
        fixture.build(FIXTURE, self.root)

    def norm_file(self) -> Path:
        return next((self.root / "manifest" / "ZZ" / "norms").glob("*.jsonl"))

    def rehash(self, path: Path) -> None:
        """Give a changed norm file's new hash to its part, and the part's to manifest.json."""
        part_path = self.root / "manifest" / "ZZ.json"
        part = json.loads(part_path.read_text(encoding="utf-8"))
        for item in part["norm_files"]:
            if self.root / item["path"] == path:
                item["file_sha256"] = mirror.sha256_of(path)
                item["entries"] = len(path.read_text(encoding="utf-8").splitlines())
        part_path.write_bytes(fixture.document(part))
        manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        manifest["jurisdictions"][0]["file_sha256"] = mirror.sha256_of(part_path)
        manifest["jurisdictions"][0]["norms"] = sum(item["entries"] for item in part["norm_files"])
        (self.root / "manifest.json").write_bytes(fixture.document(manifest))

    def test_reads_every_norm_once_sorted(self) -> None:
        entries = mirror.current_entries(self.root, ["ZZ"])
        self.assertEqual([e["norm"] for e in entries], sorted(e["norm"] for e in entries))
        self.assertEqual(len(entries), 7)
        for entry in entries:
            raw = self.root / "evidence" / "sha256" / entry["raw_sha256"]
            self.assertEqual(hashlib.sha256(raw.read_bytes()).hexdigest(), entry["raw_sha256"])

    def test_a_folder_the_manifest_lacks_has_no_entries(self) -> None:
        self.assertEqual(mirror.current_entries(self.root, ["ZZ--harbour"]), [])

    def test_the_latest_fetch_is_current(self) -> None:
        path = self.norm_file()
        first = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        later = first | {"fetched_at": "2026-12-10T09:00:00Z", "raw_sha256": "f" * 64}
        earlier = first | {"fetched_at": "2026-01-01T09:00:00Z", "raw_sha256": "e" * 64}
        with path.open("a", encoding="utf-8") as file:
            file.write(fixture.line(later) + "\n" + fixture.line(earlier) + "\n")
        self.rehash(path)
        entries = {e["norm"]: e for e in mirror.current_entries(self.root, ["ZZ"])}
        self.assertEqual(len(entries), 7)
        self.assertEqual(entries[first["norm"]]["raw_sha256"], "f" * 64)

    def test_a_changed_file_breaks_the_chain(self) -> None:
        path = self.norm_file()
        path.write_text(path.read_text(encoding="utf-8").replace("2026-12-09", "2026-12-08"))
        with self.assertRaisesRegex(mirror.ManifestError, "SHA-256"):
            mirror.current_entries(self.root, ["ZZ"])

    def test_a_missing_file_breaks_the_chain(self) -> None:
        self.norm_file().unlink()
        with self.assertRaisesRegex(mirror.ManifestError, "missing"):
            mirror.current_entries(self.root, ["ZZ"])

    def test_counts_must_match(self) -> None:
        path = self.norm_file()
        self.rehash(path)
        part_path = self.root / "manifest" / "ZZ.json"
        part = json.loads(part_path.read_text(encoding="utf-8"))
        part["norm_files"][0]["entries"] += 1
        part_path.write_bytes(fixture.document(part))
        manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        manifest["jurisdictions"][0]["file_sha256"] = mirror.sha256_of(part_path)
        (self.root / "manifest.json").write_bytes(fixture.document(manifest))
        with self.assertRaisesRegex(mirror.ManifestError, "entries"):
            mirror.current_entries(self.root, ["ZZ"])


if __name__ == "__main__":
    unittest.main()
