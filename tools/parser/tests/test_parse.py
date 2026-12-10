"""Tests for the parser's command: raw copies in, one Lean file per norm out."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import parse
import zz_consolidated
from normdata import Norm, NormEntry
from test_zz_consolidated import FIXTURE, fixture_entries

LINE_MAX = 100


def files(folder: Path) -> dict[Path, bytes]:
    """Return the bytes of every file under a folder, by its path within it."""
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class Collection(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.entries = fixture_entries()
        self.evidence = self.root / "evidence"
        (self.evidence / "sha256").mkdir(parents=True)
        for entry in self.entries:
            source = FIXTURE / "sources" / f"{entry['norm']}.json"
            shutil.copyfile(source, self.evidence / "sha256" / entry["raw_sha256"])
        self.listed = self.root / "entries.jsonl"
        self.write_entries()

    def write_entries(self) -> None:
        lines = "".join(json.dumps(entry) + "\n" for entry in self.entries)
        self.listed.write_text(lines, encoding="utf-8")

    def run_parser(self, out: Path) -> dict[str, object]:
        summary = self.root / "summary.json"
        arguments = [str(self.listed), str(self.evidence), str(out), "--summary", str(summary)]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            status = parse.main(["zz-consolidated", "ZZ", *arguments])
        self.assertEqual(status, 0)
        result: dict[str, object] = json.loads(summary.read_text(encoding="utf-8"))
        return result

    def test_writes_one_file_per_norm_and_the_collection(self) -> None:
        out = self.root / "ZZ"
        summary = self.run_parser(out)
        self.assertEqual(summary["parsed"], 7)
        self.assertEqual(summary["left_out"], [])
        self.assertEqual(summary["parser"], {"name": "zz-consolidated", "version": "0.1.0"})
        names = sorted(path.name for path in (out / "Norms").iterdir())
        self.assertEqual(len(names), 7)
        self.assertEqual(names[0], "ZZ_A_2015_8.lean")
        collection = (out / "Collection.lean").read_text(encoding="utf-8")
        self.assertIn("  Norms.ZZ_A_2026_4.norm]", collection)
        for path in [*out.rglob("*.lean")]:
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertTrue(all(len(line) <= LINE_MAX for line in lines), path)

    def test_the_same_inputs_give_the_same_bytes(self) -> None:
        self.run_parser(self.root / "first")
        self.run_parser(self.root / "second")
        self.assertEqual(files(self.root / "first"), files(self.root / "second"))

    def test_a_missing_or_altered_raw_copy_leaves_its_norm_out(self) -> None:
        (self.evidence / "sha256" / self.entries[0]["raw_sha256"]).unlink()
        (self.evidence / "sha256" / self.entries[1]["raw_sha256"]).write_bytes(b"{}")
        summary = self.run_parser(self.root / "ZZ")
        self.assertEqual(summary["parsed"], 5)
        left_out = summary["left_out"]
        assert isinstance(left_out, list)
        self.assertEqual([line.split(":")[0] for line in left_out], ["ZZ-A-2015-8", "ZZ-A-2016-1"])
        self.assertIn("another hash", left_out[1])

    def test_a_norm_the_model_cannot_hold_is_left_out(self) -> None:
        self.entries[2]["status"] = "lapsed"
        self.write_entries()
        summary = self.run_parser(self.root / "ZZ")
        self.assertEqual(summary["left_out"], ["ZZ-A-2019-2: unknown status 'lapsed'"])

    def test_the_remarks_of_the_adapter_are_kept(self) -> None:
        self.assertEqual(self.run_parser(self.root / "ZZ")["remarks"], [])

        class Remarking(zz_consolidated.Adapter):
            def parse(self, raw: bytes, entry: NormEntry) -> Norm:
                self.remarks.append(f"{entry['norm']}: a remark")
                return super().parse(raw, entry)

        with mock.patch.dict(parse.ADAPTERS, {zz_consolidated.NAME: Remarking}):
            summary = self.run_parser(self.root / "ZZ")
        norms = sorted(entry["norm"] for entry in self.entries)
        self.assertEqual(summary["remarks"], [f"{norm}: a remark" for norm in norms])

    def test_files_of_norms_no_longer_read_are_removed(self) -> None:
        out = self.root / "ZZ"
        (out / "Norms").mkdir(parents=True)
        (out / "Norms" / "ZZ_A_1999_1.lean").write_text("stale", encoding="utf-8")
        (out / "Norms" / "notes.txt").write_text("kept", encoding="utf-8")
        self.run_parser(out)
        self.assertFalse((out / "Norms" / "ZZ_A_1999_1.lean").exists())
        self.assertTrue((out / "Norms" / "notes.txt").exists())


if __name__ == "__main__":
    unittest.main()
