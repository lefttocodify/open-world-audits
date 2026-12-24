"""Tests for the parser's commands: raw copies in, one Lean file per norm out, in shares or not."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import join
import parse
import zz_consolidated
from normdata import Norm, NormEntry
from test_zz_consolidated import FIXTURE, fixture_entries

LINE_MAX = 100


def files(folder: Path) -> dict[Path, bytes]:
    """Return the bytes of every file under a folder, by its path within it."""
    return {p.relative_to(folder): p.read_bytes() for p in folder.rglob("*") if p.is_file()}


class FixtureCase(unittest.TestCase):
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


class Collection(FixtureCase):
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
        self.assertEqual(summary["remark_counts"], {"a remark": len(norms)})

    def test_files_of_norms_no_longer_read_are_removed(self) -> None:
        out = self.root / "ZZ"
        (out / "Norms").mkdir(parents=True)
        (out / "Norms" / "ZZ_A_1999_1.lean").write_text("stale", encoding="utf-8")
        (out / "Norms" / "notes.txt").write_text("kept", encoding="utf-8")
        self.run_parser(out)
        self.assertFalse((out / "Norms" / "ZZ_A_1999_1.lean").exists())
        self.assertTrue((out / "Norms" / "notes.txt").exists())


class RemarkingTwice(zz_consolidated.Adapter):
    """The invented adapter, with two remarks on each norm it reads, to see where remarks go."""

    def parse(self, raw: bytes, entry: NormEntry) -> Norm:
        """Remark on the norm, then read it."""
        self.remarks.append(f"{entry['norm']}: a remark")
        self.remarks.append(f"{entry['norm']}: another remark: a detail")
        return super().parse(raw, entry)


class Shares(FixtureCase):
    def run_shares(self, out: Path, count: int) -> bytes:
        """Parse the collection in count shares, join them, and return the joined summary."""
        shares = [self.root / f"share-{index}-of-{count}.json" for index in range(1, count + 1)]
        for index, share in enumerate(shares, start=1):
            arguments = [str(self.listed), str(self.evidence), str(out), "--summary", str(share)]
            arguments += ["--shard", f"{index}/{count}"]
            self.assertEqual(self.quietly(parse.main, arguments), 0)
            self.assertFalse((out / "Collection.lean").exists())
        summary = self.root / f"joined-{count}.json"
        given = ["ZZ", str(out), *map(str, shares[::-1]), "--summary", str(summary)]
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(join.main(given), 0)
        return summary.read_bytes()

    def quietly(self, command: Callable[[list[str]], int], arguments: list[str]) -> int:
        """Run the parser's command on the invented collection, and hide what it prints."""
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return command(["zz-consolidated", "ZZ", *arguments])

    def test_shares_joined_write_what_one_parse_writes(self) -> None:
        (self.evidence / "sha256" / self.entries[3]["raw_sha256"]).unlink()
        self.entries[5]["status"] = "lapsed"
        self.write_entries()
        with mock.patch.dict(parse.ADAPTERS, {zz_consolidated.NAME: RemarkingTwice}):
            self.run_parser(self.root / "whole")
            whole = (self.root / "summary.json").read_bytes()
            for count in (1, 2, 3, 9):
                with self.subTest(count=count):
                    out = self.root / f"in-{count}"
                    (out / "Norms").mkdir(parents=True)
                    (out / "Norms" / "ZZ_A_1999_1.lean").write_text("stale", encoding="utf-8")
                    self.assertEqual(self.run_shares(out, count), whole)
                    self.assertEqual(files(out), files(self.root / "whole"))
        summary = json.loads(whole)
        self.assertEqual(summary["parsed"], 5)
        self.assertEqual(len(summary["left_out"]), 2)
        self.assertEqual(len(summary["remarks"]), 12)
        self.assertEqual(summary["remark_counts"], {"a remark": 6, "another remark": 6})

    def test_a_share_is_every_nth_norm_from_the_ith(self) -> None:
        norms = sorted(entry["norm"] for entry in self.entries)
        share = parse.share_of(self.entries[::-1], "2/3")
        self.assertEqual([entry["norm"] for entry in share], [norms[1], norms[4]])
        for shard in ("0/3", "4/3", "a/b", "3", "1/2/3"):
            with self.subTest(shard=shard), self.assertRaises(ValueError):
                parse.shard_numbers(shard)

    def test_a_share_needs_a_summary_and_a_share_that_exists(self) -> None:
        arguments = ["zz-consolidated", "ZZ", str(self.listed), str(self.evidence), str(self.root)]
        for extra in (["--shard", "1/2"], ["--shard", "3/2", "--summary", "share.json"]):
            with (
                self.subTest(extra=extra),
                contextlib.redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit),
            ):
                parse.main([*arguments, *extra])

    def test_the_join_takes_only_the_shares_of_one_parse(self) -> None:
        shares = []
        for index in (1, 2, 3):
            share = self.root / f"share-{index}.json"
            arguments = [str(self.listed), str(self.evidence), str(self.root / "out")]
            arguments += ["--summary", str(share), "--shard", f"{index}/3"]
            self.assertEqual(self.quietly(parse.main, arguments), 0)
            shares.append(json.loads(share.read_text(encoding="utf-8")))
        self.assertEqual(len(join.results_of(shares)), 7)
        other_parser = {**shares[2], "parser": {"name": "zz-consolidated", "version": "0.2.0"}}
        other_entries = {**shares[2], "entries_sha256": "0" * 64}
        fewer_norms = {**shares[2], "norms": 8}
        moved = {**shares[2], "results": shares[2]["results"] + shares[1]["results"][:1]}
        broken = {
            "a share missing": shares[:2],
            "a share twice": [shares[0], shares[1], shares[1]],
            "shares of another count": [*shares[:2], {**shares[2], "shard": "3/4"}],
            "another parser": [*shares[:2], other_parser],
            "other entries": [*shares[:2], other_entries],
            "another count of norms": [*shares[:2], fewer_norms],
            "a norm in two shares": [*shares[:2], moved],
            "not a share": [*shares[:2], {"parsed": 7}],
        }
        for name, given in broken.items():
            with self.subTest(name), self.assertRaises(join.JoinError):
                join.results_of(given)

    def test_the_join_needs_the_lean_file_of_each_norm_read(self) -> None:
        out = self.root / "out"
        self.run_shares(out, 2)
        (out / "Norms" / "ZZ_A_2016_1.lean").unlink()
        shares = [str(self.root / f"share-{index}-of-2.json") for index in (1, 2)]
        summary = str(self.root / "joined.json")
        with contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(join.main(["ZZ", str(out), *shares, "--summary", summary]), 1)
        self.assertIn("ZZ-A-2016-1", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
