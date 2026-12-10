"""Tests for the pieces of the audit run that need neither Lean nor a network."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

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

    def test_spain_holds_reference_to_nothing_back_and_zedland_publishes_all(self) -> None:
        checks = run_audit.fault_checks()
        spain = run_audit.held_back_of(run_audit.config_of("ES", ROOT), checks)
        self.assertEqual([item["check"] for item in spain], ["reference-to-nothing"])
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


if __name__ == "__main__":
    unittest.main()
