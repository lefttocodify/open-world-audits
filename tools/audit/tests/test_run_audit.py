"""Tests for the pieces of the audit run that need neither Lean nor a network."""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mirror
import run_audit

ROOT = Path(__file__).resolve().parents[3]


class Shards(unittest.TestCase):
    def test_every_item_is_in_exactly_one_share(self) -> None:
        items = [f"m{i}" for i in range(10)]
        shares = [run_audit.shard_of(items, f"{i}/3") for i in (1, 2, 3)]
        self.assertEqual(shares[1], ["m1", "m4", "m7"])
        self.assertEqual(sorted(m for share in shares for m in share), sorted(items))
        self.assertEqual(run_audit.shard_of(items, "1/1"), items)

    def test_a_share_that_does_not_exist_is_refused(self) -> None:
        for shard in ("0/3", "4/3", "a/b", "3"):
            with self.subTest(shard=shard), self.assertRaises(SystemExit):
                run_audit.shard_of(["m"], shard)


class Inputs(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def test_reviews_are_read_if_there_are_any(self) -> None:
        self.assertEqual(run_audit.reviews_of(self.root / "none.jsonl"), [])
        path = self.root / "ZZ.jsonl"
        review = {"id": "ZZ:impossible-dates:0123456789abcdef", "state": "confirmed"}
        path.write_text(json.dumps(review) + "\n\n", encoding="utf-8")
        self.assertEqual(run_audit.reviews_of(path), [review])

    def batch(self, claim: int, *answers: tuple[str, str]) -> None:
        folder = self.root / "ZZ"
        folder.mkdir(exist_ok=True)
        data = {
            "account": {"account_id": 5, "login": "reader"},
            "model": "a-model",
            "read_at": "2026-12-25T10:00:00Z",
            "findings": [
                {"id": id_, "answer": answer, "quote": "the words", "note": f"note {claim}"}
                for id_, answer in answers
            ],
        }
        (folder / f"{claim}.json").write_text(json.dumps(data), encoding="utf-8")

    def test_a_batch_gives_a_review_for_each_answer_but_unsure(self) -> None:
        self.batch(7, ("ZZ:b", "withdrawn"), ("ZZ:c", "unsure"), ("ZZ:a", "confirmed"))
        found = run_audit.reviews_of(self.root / "ZZ.jsonl")
        self.assertEqual(
            [(r["id"], r["state"]) for r in found], [("ZZ:a", "confirmed"), ("ZZ:b", "withdrawn")]
        )
        self.assertEqual(
            found[0]["review"],
            {
                "account": "reader",
                "model": "a-model",
                "at": "2026-12-25T10:00:00Z",
                "note": "note 7",
            },
        )

    def test_a_maintainers_review_stands_over_a_batchs(self) -> None:
        self.batch(7, ("ZZ:a", "confirmed"))
        path = self.root / "ZZ.jsonl"
        own = {"id": "ZZ:a", "state": "withdrawn"}
        path.write_text(json.dumps(own) + "\n", encoding="utf-8")
        self.assertEqual(run_audit.reviews_of(path), [own])

    def test_two_batches_with_one_finding_stop_the_run(self) -> None:
        self.batch(7, ("ZZ:a", "confirmed"))
        self.batch(8, ("ZZ:a", "confirmed"))
        with self.assertRaises(SystemExit):
            run_audit.reviews_of(self.root / "ZZ.jsonl")

    def test_the_inputs_carry_what_the_executable_reads(self) -> None:
        config = run_audit.config_of("ZZ", ROOT)
        self.assertEqual(config["jurisdiction"], "ZZ")
        self.assertEqual(config["executable"], "audit-zz")
        self.assertFalse(config["authentic"])
        inputs = run_audit.inputs_of({"date": "2026-12-10"}, config, 7, [])
        self.assertEqual(set(inputs), {"run", "collection", "reviews", "publish", "held_back"})
        self.assertEqual(inputs["collection"]["norms"], 7)
        self.assertEqual(inputs["collection"]["description"], config["description"])
        self.assertEqual(inputs["publish"], run_audit.fault_checks())
        self.assertEqual(inputs["held_back"], [])

    def test_the_checks_are_contract_4s(self) -> None:
        self.assertEqual(
            run_audit.fault_checks(),
            [
                "reference-to-repealed",
                "reference-to-nothing",
                "impossible-dates",
                "duplicate-numbering",
            ],
        )

    def test_the_files_of_theorems_are_listed_as_modules(self) -> None:
        folder = self.root / "Countries" / "ZZ" / "Findings"
        folder.mkdir(parents=True)
        for name in ("ZZ_A_2025_7", "ZZ_A_2015_8"):
            (folder / f"{name}.lean").write_text("", encoding="utf-8")
        self.assertEqual(
            run_audit.findings_modules("ZZ", self.root),
            ["Countries.ZZ.Findings.ZZ_A_2015_8", "Countries.ZZ.Findings.ZZ_A_2025_7"],
        )


class Publishing(unittest.TestCase):
    checks = ("reference-to-repealed", "reference-to-nothing", "impossible-dates")

    def test_a_check_held_back_comes_with_its_reason(self) -> None:
        config = {
            "publish": ["reference-to-repealed", "impossible-dates"],
            "held_back": {"reference-to-nothing": "Not yet shown to hold."},
        }
        self.assertEqual(
            run_audit.held_back_of(config, self.checks),
            [{"check": "reference-to-nothing", "reason": "Not yet shown to hold."}],
        )

    def test_every_check_is_named_once(self) -> None:
        broken: list[dict[str, object]] = [
            {"publish": ["reference-to-repealed", "impossible-dates"]},
            {"publish": list(self.checks), "held_back": {"impossible-dates": "Twice."}},
            {"publish": [*self.checks, "loops"]},
            {"publish": list(self.checks[:2]), "held_back": {"impossible-dates": " "}},
        ]
        for config in broken:
            with self.subTest(config=config), self.assertRaises(SystemExit):
                run_audit.held_back_of(config, self.checks)

    def test_every_country_names_each_check_once(self) -> None:
        checks = run_audit.fault_checks()
        for path in sorted((ROOT / "Countries").glob("*/audit.toml")):
            with self.subTest(country=path.parent.name):
                config = run_audit.config_of(path.parent.name, ROOT)
                run_audit.held_back_of(config, checks)

    def test_spain_publishes_one_check_and_zedland_publishes_all(self) -> None:
        checks = run_audit.fault_checks()
        spain = run_audit.held_back_of(run_audit.config_of("ES", ROOT), checks)
        self.assertEqual(
            [item["check"] for item in spain],
            ["reference-to-nothing", "impossible-dates", "duplicate-numbering"],
        )
        self.assertEqual(run_audit.held_back_of(run_audit.config_of("ZZ", ROOT), checks), [])


class Texts(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def test_a_fixture_names_this_repository_as_its_texts(self) -> None:
        options = run_audit.arguments().parse_args(
            ["ZZ", "--out", str(self.work / "out"), "--fixture", str(ROOT / "fixtures" / "ZZ")]
        )
        texts, identity, folders = run_audit.texts_of(options, self.work, "a" * 40)
        self.assertEqual(identity["repo"], "lefttocodify/open-world-audits")
        self.assertEqual(identity["commit"], "a" * 40)
        self.assertEqual(identity["manifest_sha256"], mirror.sha256_of(texts / "manifest.json"))
        self.assertEqual(folders, [texts / "evidence"])

    def test_a_mirror_whose_manifest_is_not_the_pinned_one_is_refused(self) -> None:
        texts = self.work / "texts"
        texts.mkdir()
        (texts / "manifest.json").write_text("{}\n", encoding="utf-8")
        options = run_audit.arguments().parse_args(
            ["ZZ", "--out", str(self.work / "out"), "--texts", str(texts)]
        )
        with self.assertRaisesRegex(SystemExit, "not the one texts-pin.toml names"):
            run_audit.texts_of(options, self.work, "a" * 40)

    def test_no_store_is_read_unless_one_is_named(self) -> None:
        options = run_audit.arguments().parse_args(["ZZ", "--out", "out"])
        self.assertIsNone(options.evidence_address)
        self.assertEqual(options.evidence, [])


class Date(unittest.TestCase):
    def date(self, *arguments: str) -> str:
        options = run_audit.arguments().parse_args(["ZZ", "--out", "out", *arguments])
        return run_audit.date_of(options)

    def test_a_run_over_a_fixture_keeps_a_fixed_date(self) -> None:
        self.assertEqual(self.date("--fixture", "fixtures/ZZ"), run_audit.FIXTURE_DATE)

    def test_a_date_given_is_the_date(self) -> None:
        given = self.date("--fixture", "fixtures/ZZ", "--date", "2027-01-04")
        self.assertEqual(given, "2027-01-04")

    def test_a_run_over_the_texts_is_dated_today(self) -> None:
        today = datetime.datetime.now(datetime.UTC).date()
        dated = datetime.date.fromisoformat(self.date("--texts", "texts"))
        self.assertLessEqual(abs((dated - today).days), 1)


class Steps(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)
        self.fixture = str(ROOT / "fixtures" / "ZZ")

    def main(self, *arguments: str) -> None:
        run_audit.main(
            ["ZZ", "--out", str(self.work / "out"), "--work", str(self.work), *arguments]
        )

    def test_only_the_parse_the_build_and_the_proofs_split_into_shares(self) -> None:
        for step in ("all", "join", "check", "validate"):
            with self.subTest(step=step), self.assertRaisesRegex(SystemExit, "--shard splits"):
                self.main("--fixture", self.fixture, "--step", step, "--shard", "2/3")
        with self.assertRaisesRegex(SystemExit, "no share 2/3 of a parse"):
            self.main("--step", "build", "--shard", "2/3")

    def test_the_parse_and_the_join_read_the_texts(self) -> None:
        for step in ("parse", "join", "all"):
            with (
                self.subTest(step=step),
                self.assertRaisesRegex(SystemExit, "--fixture or --texts"),
            ):
                self.main("--step", step)

    def test_the_join_needs_the_shares_of_a_parse(self) -> None:
        with self.assertRaisesRegex(SystemExit, "no share of a parse"):
            self.main("--fixture", self.fixture, "--step", "join")

    def test_a_share_of_the_parse_gathers_only_its_own_raw_copies(self) -> None:
        shares = run_audit.shares_folder(self.work)
        shares.mkdir()
        other = shares / "1-of-2.json"
        same = shares / "1-of-3.json"
        for path in (other, same):
            path.write_text("{}\n", encoding="utf-8")
        options = run_audit.arguments().parse_args(
            ["ZZ", "--out", "out", "--fixture", self.fixture, "--shard", "2/3"]
        )
        with mock.patch.object(run_audit, "run") as ran:
            run_audit.parse_step(options, run_audit.config_of("ZZ", ROOT), self.work)
        [command] = [call.args[0] for call in ran.call_args_list]
        self.assertEqual(command[-4:], ["--summary", str(shares / "2-of-3.json"), "--shard", "2/3"])
        lines = (self.work / "entries.jsonl").read_text(encoding="utf-8").splitlines()
        hashes = [json.loads(line)["raw_sha256"] for line in lines]
        gathered = sorted(path.name for path in (self.work / "evidence" / "sha256").iterdir())
        self.assertEqual(gathered, sorted(hashes[1::3]))
        self.assertFalse(other.exists())
        self.assertTrue(same.exists())

    def test_a_share_of_the_build_builds_the_norms_its_parse_read(self) -> None:
        shares = run_audit.shares_folder(self.work)
        shares.mkdir()
        results = [
            {"norm": "ZZ-A-2015-8", "left_out": None, "remarks": []},
            {"norm": "ZZ-A-2019-2", "left_out": "ZZ-A-2019-2: no raw copy", "remarks": []},
            {"norm": "ZZ-A-2025-3", "left_out": None, "remarks": ["a remark"]},
        ]
        share = {"shard": "2/3", "results": results}
        (shares / "2-of-3.json").write_text(json.dumps(share), encoding="utf-8")
        (shares / "1-of-3.json").write_text(json.dumps({"results": []}), encoding="utf-8")
        with mock.patch.object(run_audit, "run") as ran:
            self.main("--step", "build", "--shard", "2/3")
            self.main("--step", "build", "--shard", "1/3")
        [command] = [call.args[0] for call in ran.call_args_list]
        self.assertEqual(
            command,
            [
                "lake",
                "build",
                "--wfail",
                "Countries.ZZ.Norms.ZZ_A_2015_8:o",
                "Countries.ZZ.Norms.ZZ_A_2025_3:o",
            ],
        )


if __name__ == "__main__":
    unittest.main()
