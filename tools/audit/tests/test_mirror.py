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

    def save_part(self, part: dict[str, object]) -> None:
        """Write a changed part, and give its new hash to manifest.json."""
        part_path = self.root / "manifest" / "ZZ.json"
        part_path.write_bytes(fixture.document(part))
        manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        manifest["jurisdictions"][0]["file_sha256"] = mirror.sha256_of(part_path)
        (self.root / "manifest.json").write_bytes(fixture.document(manifest))

    def part(self) -> dict[str, object]:
        data: dict[str, object] = json.loads(
            (self.root / "manifest" / "ZZ.json").read_text(encoding="utf-8")
        )
        return data

    def listed(self, path: str, lines: list[dict[str, object]]) -> dict[str, object]:
        """Write a file of entries under the mirror and return the item a part lists it by."""
        data = "".join(fixture.line(line) + "\n" for line in lines).encode("utf-8")
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_bytes(data)
        return {"path": path, "file_sha256": mirror.sha256_of(self.root / path), "entries": 1}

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

    def test_a_part_of_the_first_version_is_read_too(self) -> None:
        part = self.part()
        del part["capture_files"]
        self.save_part(part | {"schema": "texts-manifest-jurisdiction/1"})
        self.assertEqual(len(mirror.current_entries(self.root, ["ZZ"])), 7)

    def test_each_later_version_known_is_read_with_its_other_files_left_alone(self) -> None:
        # A cut and a note, by a few of their fields, for an invented text.
        entry: dict[str, object] = {"norm": "ZZ-A-2020-1", "provision": "archives-act/4"}
        part = self.part() | {
            "cut_files": [self.listed("manifest/ZZ/cuts/00.jsonl", [entry])],
            "note_files": [self.listed("manifest/ZZ/notes/00.jsonl", [entry])],
        }
        for version in range(3, 7):
            with self.subTest(version=version):
                self.save_part(part | {"schema": f"texts-manifest-jurisdiction/{version}"})
                self.assertEqual(len(mirror.current_entries(self.root, ["ZZ"])), 7)

    def test_an_entry_of_a_first_publication_is_read(self) -> None:
        path = self.norm_file()
        lines = path.read_text(encoding="utf-8").splitlines()
        first = json.loads(lines[0]) | {"norm": "ZZ-A-2099-1", "first_published": True}
        path.write_text("\n".join([*lines, fixture.line(first | {"related": []})]) + "\n")
        self.rehash(path)
        self.save_part(self.part() | {"schema": "texts-manifest-jurisdiction/6"})
        entries = {e["norm"]: e for e in mirror.current_entries(self.root, ["ZZ"])}
        self.assertTrue(entries["ZZ-A-2099-1"]["first_published"])

    def test_snapshot_and_capture_files_are_left_alone(self) -> None:
        # A few fields of each, in the shape contract 1 gives them, for an invented text.
        snapshot: dict[str, object] = {
            "path": "ZZ/archives-act/4@2020-01-01.en.md",
            "jurisdiction": "ZZ",
            "norm": "ZZ-A-2020-1",
            "provision": "archives-act/4",
            "status": "in-force",
            "taken_down": "2026-12-01",
        }
        capture: dict[str, object] = {
            "jurisdiction": "ZZ",
            "raw_sha256": "a" * 64,
            "url": "https://laws.zz.example/acts/2020/1/en",
            "captured_at": "2026-12-02T09:00:00Z",
            "capture_url": "https://web.archive.org/web/20261202090000/https://laws.zz.example/acts/2020/1/en",
        }
        part = self.part()
        part["snapshot_files"] = [self.listed("manifest/ZZ/snapshots/00.jsonl", [snapshot])]
        part["capture_files"] = [self.listed("manifest/ZZ/captures/00.jsonl", [capture])]
        self.save_part(part)
        self.assertEqual(len(mirror.current_entries(self.root, ["ZZ"])), 7)

    def test_every_status_of_a_norm_entry_is_read(self) -> None:
        path = self.norm_file()
        lines = path.read_text(encoding="utf-8").splitlines()
        first = json.loads(lines[0])
        annulled = first | {"status": "annulled", "fetched_at": "2026-12-10T09:00:00Z"}
        spent = first | {"norm": "ZZ-A-2099-1", "status": "spent"}
        path.write_text("\n".join([*lines, fixture.line(annulled), fixture.line(spent)]) + "\n")
        self.rehash(path)
        entries = {e["norm"]: e for e in mirror.current_entries(self.root, ["ZZ"])}
        self.assertEqual(entries[first["norm"]]["status"], "annulled")
        self.assertEqual(entries["ZZ-A-2099-1"]["status"], "spent")

    def test_a_part_of_an_unknown_version_is_refused(self) -> None:
        self.save_part(self.part() | {"schema": "texts-manifest-jurisdiction/7"})
        with self.assertRaisesRegex(mirror.ManifestError, "manifest/ZZ.json: schema"):
            mirror.current_entries(self.root, ["ZZ"])

    def test_a_manifest_of_an_unknown_version_is_refused(self) -> None:
        manifest = json.loads((self.root / "manifest.json").read_text(encoding="utf-8"))
        manifest["schema"] = "texts-manifest/2"
        (self.root / "manifest.json").write_bytes(fixture.document(manifest))
        with self.assertRaisesRegex(mirror.ManifestError, "manifest.json: schema"):
            mirror.current_entries(self.root, ["ZZ"])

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
        part = json.loads((self.root / "manifest" / "ZZ.json").read_text(encoding="utf-8"))
        part["norm_files"][0]["entries"] += 1
        self.save_part(part)
        with self.assertRaisesRegex(mirror.ManifestError, "entries"):
            mirror.current_entries(self.root, ["ZZ"])


if __name__ == "__main__":
    unittest.main()
