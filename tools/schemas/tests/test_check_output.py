"""Tests for the check of an audit run's three files. None of them needs check-jsonschema."""

from __future__ import annotations

import copy
import json
import re
import shutil
import sys
import tempfile
import unittest
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import check_output

EXAMPLES = check_output.SCHEMAS / "examples"
# The provision id of the text mirror's contract 1.
PROVISION = r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*(?:/[a-z0-9]+(?:[.-][a-z0-9]+)*)*$"
Json = dict[str, Any]


def no_schema_problems(schema: Path, instances: list[Path]) -> list[str]:
    return []


def load(path: Path) -> Json:
    data: Json = json.loads(path.read_text(encoding="utf-8"))
    return data


def text(role: str, norm: str, provision: str | None, version: str | None) -> Json:
    return {
        "role": role,
        "jurisdiction": "ZZ",
        "norm": norm,
        "provision": provision,
        "version": version,
        "language": "en",
        "raw_sha256": "0" * 64,
        "official_url": f"https://laws.zz.example/consolidated/{norm}",
        "authentic": False,
    }


def example_finding() -> Json:
    return {
        "id": "",
        "jurisdiction": "ZZ",
        "check": "reference-to-repealed",
        "texts": [
            text("citing", "ZZ-A-2025-7", "wage-act/6", "2026-01-01"),
            text("cited", "ZZ-A-2025-7", "wage-act/5", "2026-07-01"),
        ],
        "on_run_date": "current",
        "statement": "A statement.",
        "state": "candidate",
        "review": None,
    }


class FindingId(unittest.TestCase):
    def test_known_value(self) -> None:
        finding = example_finding()
        self.assertEqual(
            check_output.finding_key(finding["check"], finding["texts"]),
            "reference-to-repealed\n"
            "cited\tZZ\tZZ-A-2025-7\twage-act/5\t2026-07-01\ten\n"
            "citing\tZZ\tZZ-A-2025-7\twage-act/6\t2026-01-01\ten",
        )
        self.assertEqual(
            check_output.finding_id(finding), "ZZ:reference-to-repealed:d7a5d9e02d35a753"
        )

    def test_the_order_of_the_texts_does_not_count(self) -> None:
        finding = example_finding()
        swapped = copy.deepcopy(finding)
        swapped["texts"].reverse()
        self.assertEqual(check_output.finding_id(finding), check_output.finding_id(swapped))

    def test_only_the_check_and_the_texts_count(self) -> None:
        finding = example_finding()
        changed = copy.deepcopy(finding)
        changed.update(statement="Another.", state="confirmed", review={"note": "Read."})
        changed.update(on_run_date="past")
        changed["texts"][0].update(raw_sha256="1" * 64, official_url="https://example.org/x")
        self.assertEqual(check_output.finding_id(finding), check_output.finding_id(changed))

    def test_a_new_wording_makes_a_new_finding(self) -> None:
        finding = example_finding()
        amended = copy.deepcopy(finding)
        amended["texts"][0]["version"] = "2025-01-01"
        self.assertNotEqual(check_output.finding_id(finding), check_output.finding_id(amended))

    def test_a_null_field_is_empty_in_the_key(self) -> None:
        texts = [text("cited", "ZZ-A-2019-2", None, None)]
        self.assertEqual(
            check_output.finding_key("reference-to-repealed", texts),
            "reference-to-repealed\ncited\tZZ\tZZ-A-2019-2\t\t\ten",
        )


class Examples(unittest.TestCase):
    def test_the_examples_follow_every_rule(self) -> None:
        self.assertEqual(check_output.check_folder(EXAMPLES, no_schema_problems), [])

    def test_each_file_and_each_line_is_validated(self) -> None:
        calls: list[tuple[str, int]] = []

        def record(schema: Path, instances: list[Path]) -> list[str]:
            calls.append((schema.name, len(instances)))
            return []

        check_output.check_folder(EXAMPLES, record)
        lines = len((EXAMPLES / "faults.jsonl").read_text(encoding="utf-8").splitlines())
        self.assertEqual(
            calls,
            [
                ("audit-summary.schema.json", 1),
                ("complexity.schema.json", 1),
                ("finding.schema.json", lines),
            ],
        )

    def test_the_examples_show_each_value_on_the_day_of_the_run(self) -> None:
        lines = (EXAMPLES / "faults.jsonl").read_text(encoding="utf-8").splitlines()
        values = {finding["on_run_date"]: finding for finding in map(json.loads, lines)}
        self.assertEqual(set(values), {None, *check_output.RUN_DATE_VALUES})
        self.assertIn(" This is past: it held until ", values["past"]["statement"])
        self.assertIn(" This is still to come: ", values["future"]["statement"])
        self.assertNotIn(" This is ", values["current"]["statement"])

    def test_the_examples_are_made_up(self) -> None:
        summary = load(EXAMPLES / "audit-summary.json")
        self.assertEqual(summary["jurisdiction"], "ZZ")
        self.assertIn("None of it is real law", summary["collection"]["description"])

    def test_the_examples_carry_the_reviews_they_were_made_with(self) -> None:
        lines = (EXAMPLES / "faults.jsonl").read_text(encoding="utf-8").splitlines()
        findings = {finding["id"]: finding for finding in map(json.loads, lines)}
        reviews = (EXAMPLES / "reviews.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertTrue(reviews)
        for review in map(json.loads, reviews):
            finding = findings[review["id"]]
            self.assertEqual(
                (finding["state"], finding["review"]), (review["state"], review["review"])
            )


class Names(unittest.TestCase):
    """Norms are named by their publishers' ids, and provisions by contract 1's ids."""

    def test_the_schemas_take_contract_1s_provision_ids(self) -> None:
        finding = load(check_output.SCHEMAS / "finding.schema.json")
        complexity = load(check_output.SCHEMAS / "complexity.schema.json")
        fields = [
            finding["$defs"]["text"]["properties"]["provision"],
            complexity["$defs"]["norm"]["properties"]["deepest_provision"],
        ]
        for field in fields:
            self.assertEqual((field["pattern"], field["maxLength"]), (PROVISION, 200))
        pattern = re.compile(PROVISION)
        for good in ("wage-act/3", "tax-code-2025/9-2", "boe-a-2015-3178/anexo.articulo-1"):
            self.assertTrue(pattern.match(good), good)
        for bad in ("Wage-Act/3", "wage act/3", "wage-act//3", "wage-act/3/", "-wage-act/3"):
            self.assertFalse(pattern.match(bad), bad)

    def test_the_examples_use_the_mirrors_names(self) -> None:
        lines = (EXAMPLES / "faults.jsonl").read_text(encoding="utf-8").splitlines()
        texts = [text for line in lines for text in json.loads(line)["texts"]]
        norms = [norm["norm"] for norm in load(EXAMPLES / "complexity.json")["norms"]]
        for norm in [text["norm"] for text in texts] + norms:
            self.assertRegex(norm, r"^ZZ-A-\d{4}-\d+$")
        for provision in [text["provision"] for text in texts if text["provision"]]:
            self.assertRegex(provision, PROVISION)


class Rules(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for path in filter(Path.is_file, EXAMPLES.iterdir()):
            shutil.copy(path, self.folder / path.name)

    def findings(self) -> list[Json]:
        lines = (self.folder / "faults.jsonl").read_text(encoding="utf-8").splitlines()
        return [json.loads(line) for line in lines]

    def write_findings(self, findings: list[Json]) -> None:
        lines = "".join(json.dumps(finding) + "\n" for finding in findings)
        (self.folder / "faults.jsonl").write_text(lines, encoding="utf-8")

    def edit(self, name: str, change: Callable[[Json], None]) -> None:
        data = load(self.folder / name)
        change(data)
        (self.folder / name).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def problems(self) -> list[str]:
        return check_output.check_folder(self.folder, no_schema_problems)

    def assert_problem(self, fragment: str) -> None:
        problems = self.problems()
        self.assertTrue(any(fragment in problem for problem in problems), problems)

    def test_an_id_must_follow_from_the_texts(self) -> None:
        findings = self.findings()
        findings[0]["texts"][0]["version"] = "1999-01-01"
        self.write_findings(findings)
        self.assert_problem("faults.jsonl:1: the id is")

    def test_lines_are_sorted_by_id(self) -> None:
        self.write_findings(list(reversed(self.findings())))
        self.assert_problem("not sorted by id")

    def test_an_id_appears_once(self) -> None:
        findings = self.findings()
        self.write_findings([findings[0], *findings])
        self.assert_problem("an id appears more than once")

    def change_duplicate_numbering(self, change: Callable[[list[Json]], None]) -> None:
        findings = self.findings()
        duplicate = next(f for f in findings if f["check"] == "duplicate-numbering")
        change(duplicate["texts"])
        duplicate["id"] = check_output.finding_id(duplicate)
        self.write_findings(sorted(findings, key=lambda finding: finding["id"]))

    def test_duplicate_numbering_is_within_one_version(self) -> None:
        self.change_duplicate_numbering(lambda texts: texts[1].update(version="2023-01-01"))
        self.assert_problem("duplicate numbering needs one norm in one version")

    def test_a_text_appears_once(self) -> None:
        self.change_duplicate_numbering(lambda texts: texts[1].update(provision="tax-code-2025/9"))
        self.assert_problem("a text appears twice")

    def test_the_summary_counts_the_findings(self) -> None:
        self.edit("audit-summary.json", lambda s: s["findings"]["by_state"].update(candidate=9))
        self.assert_problem("findings.by_state does not match")

    def test_a_check_held_back_has_no_finding_in_the_faults_file(self) -> None:
        reason = {
            "reason": "Not yet shown to hold.",
            "candidate": 0,
            "confirmed": 0,
            "withdrawn": 0,
            "on_run_date": None,
        }

        def hold_back(summary: Json) -> None:
            entry = next(
                item
                for item in summary["findings"]["by_check"]
                if item["check"] == "duplicate-numbering"
            )
            entry["held_back"] = reason

        self.edit("audit-summary.json", hold_back)
        self.assert_problem("a finding of duplicate-numbering, which is held back")

    def test_what_a_check_held_back_found_is_not_in_the_faults_file(self) -> None:
        findings = [f for f in self.findings() if f["check"] != "duplicate-numbering"]
        self.write_findings(findings)
        held = {
            "reason": "Not yet shown to hold.",
            "candidate": 1,
            "confirmed": 0,
            "withdrawn": 0,
            "on_run_date": None,
        }

        def hold_back(summary: Json) -> None:
            summary["findings"].update(check_output.tally(findings))
            for item in summary["findings"]["by_check"]:
                item["held_back"] = held if item["check"] == "duplicate-numbering" else None

        self.edit("audit-summary.json", hold_back)
        self.assertEqual(self.problems(), [])

    def test_the_summary_counts_the_findings_by_the_day_of_the_run(self) -> None:
        def move_one(summary: Json) -> None:
            dated = summary["findings"]["by_check"][0]["on_run_date"]
            dated.update(current=dated["current"] + 1, past=dated["past"] - 1)

        self.edit("audit-summary.json", move_one)
        self.assert_problem("findings.by_check does not match")

    def test_a_check_held_back_counts_each_finding_by_the_day_of_the_run(self) -> None:
        findings = self.findings()
        repealed = [f for f in findings if f["check"] == "reference-to-repealed"]
        entry = check_output.tally(findings)["by_check"][0]
        rest = [f for f in findings if f not in repealed]
        self.write_findings(rest)
        held = {"reason": "Why."} | {key: entry[key] for key in entry if key != "check"}

        def hold_back(summary: Json) -> None:
            summary["findings"].update(check_output.tally(rest))
            for item in summary["findings"]["by_check"]:
                item["held_back"] = held if item["check"] == "reference-to-repealed" else None

        self.edit("audit-summary.json", hold_back)
        self.assertEqual(self.problems(), [])
        held["on_run_date"]["future"] += 1
        self.edit("audit-summary.json", hold_back)
        self.assert_problem("does not count each finding by the day")

    def test_only_a_reference_to_something_repealed_has_a_day_to_count_by(self) -> None:
        held = {"reason": "Why.", "candidate": 0, "confirmed": 0, "withdrawn": 0}
        held["on_run_date"] = {"current": 0, "past": 0, "future": 0}

        def hold_back(summary: Json) -> None:
            summary["findings"]["by_check"][1]["held_back"] = held

        self.edit("audit-summary.json", hold_back)
        self.assert_problem("reference-to-nothing held back has counts by the day")

    def test_the_files_describe_one_run(self) -> None:
        self.edit("complexity.json", lambda c: c["run"].update(date="2026-12-10"))
        self.assert_problem("the run differs")

    def test_the_files_describe_one_jurisdiction(self) -> None:
        self.edit("complexity.json", lambda c: c.update(jurisdiction="ES"))
        self.assert_problem("the jurisdiction is not ZZ")

    def test_norms_are_sorted_and_unique(self) -> None:
        self.edit("complexity.json", lambda c: c["norms"].reverse())
        self.assert_problem("not sorted by norm")
        self.edit("complexity.json", lambda c: c["norms"].append(c["norms"][0]))
        self.assert_problem("a norm appears more than once")

    def test_one_entry_per_norm_parsed(self) -> None:
        self.edit("audit-summary.json", lambda s: s["collection"].update(norms_parsed=5))
        self.assert_problem("not one entry per norm parsed")

    def test_the_provisions_add_up(self) -> None:
        self.edit("audit-summary.json", lambda s: s["collection"].update(provisions_parsed=1))
        self.assert_problem("the provisions do not add up")

    def test_no_more_provisions_in_loops_than_provisions(self) -> None:
        self.edit("complexity.json", lambda c: c["norms"][0].update(provisions_in_loops=99))
        self.assert_problem("more provisions in loops than provisions")


class Reading(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        for path in filter(Path.is_file, EXAMPLES.iterdir()):
            shutil.copy(path, self.folder / path.name)
        self.lines = (self.folder / "faults.jsonl").read_text(encoding="utf-8").splitlines()

    def write(self, text: str) -> list[str]:
        (self.folder / "faults.jsonl").write_text(text, encoding="utf-8")
        return check_output.check_folder(self.folder, no_schema_problems)

    def test_an_empty_line_is_refused(self) -> None:
        problems = self.write("\n".join([self.lines[0], "", *self.lines[1:]]) + "\n")
        self.assertIn(f"{self.folder / 'faults.jsonl'}:2: an empty line", problems)

    def test_the_last_line_ends_with_a_line_break(self) -> None:
        problems = self.write("\n".join(self.lines))
        self.assertIn(f"{self.folder / 'faults.jsonl'}: the last line does not end", problems[0])

    def test_a_line_that_is_not_json_is_named(self) -> None:
        problems = self.write("\n".join([self.lines[0], "{not json", *self.lines[1:]]) + "\n")
        self.assertTrue(problems[0].startswith(f"{self.folder / 'faults.jsonl'}:2: not valid"))

    def test_a_repeated_key_is_refused(self) -> None:
        repeated = self.lines[0][:-1] + ', "state": "candidate"}'
        problems = self.write("\n".join([repeated, *self.lines[1:]]) + "\n")
        self.assertIn("a key appears twice: state", problems[0])

    def test_nan_is_refused(self) -> None:
        line = self.lines[0].replace('"authentic": false', '"authentic": NaN', 1)
        problems = self.write("\n".join([line, *self.lines[1:]]) + "\n")
        self.assertEqual(
            problems,
            [f"{self.folder / 'faults.jsonl'}:1: not valid JSON: NaN is not a JSON value"],
        )

    def test_a_line_must_be_an_object(self) -> None:
        problems = self.write("\n".join([*self.lines, "[1, 2]"]) + "\n")
        line = len(self.lines) + 1
        path = self.folder / "faults.jsonl"
        self.assertEqual(problems, [f"{path}:{line}: not valid JSON: not a JSON object"])

    def test_a_missing_file_is_named(self) -> None:
        (self.folder / "complexity.json").unlink()
        problems = check_output.check_folder(self.folder, no_schema_problems)
        self.assertTrue(
            problems[0].startswith(f"{self.folder / 'complexity.json'}: cannot be read")
        )

    def test_an_empty_file_has_no_lines(self) -> None:
        self.assertEqual(check_output.split_lines(Path("faults.jsonl"), ""), ([], []))

    def test_schema_problems_name_the_line(self) -> None:
        def second_line_is_bad(schema: Path, instances: list[Path]) -> list[str]:
            return [f"{instances[1]}::$.state: bad"] if len(instances) > 1 else []

        problems = check_output.check_folder(self.folder, second_line_is_bad)
        self.assertEqual(problems, [f"{self.folder / 'faults.jsonl'}:2::$.state: bad"])

    def test_long_files_are_validated_in_batches(self) -> None:
        sizes: list[int] = []

        def every_line_is_bad(schema: Path, instances: list[Path]) -> list[str]:
            if schema.name != "finding.schema.json":
                return []
            sizes.append(len(instances))
            return [f"{instance}::$: bad" for instance in instances]

        with mock.patch.object(check_output, "BATCH", 4):
            problems = check_output.check_folder(self.folder, every_line_is_bad)
        whole, rest = divmod(len(self.lines), 4)
        self.assertEqual(sizes, [4] * whole + ([rest] if rest else []))
        self.assertGreater(len(sizes), 1)
        path = self.folder / "faults.jsonl"
        self.assertEqual(problems, [f"{path}:{n}::$: bad" for n in range(1, len(self.lines) + 1)])


def fields(schema: Json, where: str) -> Iterator[tuple[str, Json]]:
    """Yield every field a schema defines, with where it is, without entering conditions."""
    for name, field in schema.get("properties", {}).items():
        yield f"{where}.{name}", field
        yield from fields(field, f"{where}.{name}")
    for name, definition in schema.get("$defs", {}).items():
        yield f"{where}/$defs/{name}", definition
        yield from fields(definition, f"{where}/$defs/{name}")


class Schemas(unittest.TestCase):
    def setUp(self) -> None:
        self.schemas = {
            name: load(check_output.SCHEMAS / schema)
            for name, schema in check_output.SCHEMA_FILES.items()
        }

    def test_each_schema_is_draft_2020_12(self) -> None:
        for schema in self.schemas.values():
            self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")

    def test_every_field_is_described(self) -> None:
        for name, schema in self.schemas.items():
            for where, field in fields(schema, name):
                self.assertIn("description", field, where)

    def test_every_object_is_closed(self) -> None:
        for name, schema in self.schemas.items():
            for where, field in [(name, schema), *fields(schema, name)]:
                if "properties" in field:
                    self.assertIs(field.get("additionalProperties"), False, where)

    def test_shared_definitions_are_the_same_everywhere(self) -> None:
        seen: dict[str, Json] = {}
        for schema in self.schemas.values():
            for name, definition in schema["$defs"].items():
                self.assertEqual(definition, seen.setdefault(name, definition), name)

    def test_the_notice_is_the_same_in_both_documents(self) -> None:
        summary = self.schemas[check_output.SUMMARY]["properties"]["notice"]
        complexity = self.schemas[check_output.COMPLEXITY]["properties"]["notice"]
        self.assertEqual(summary["const"], complexity["const"])

    def test_check_ids_and_states_match_the_checker(self) -> None:
        finding = self.schemas[check_output.FAULTS]["properties"]
        self.assertEqual(tuple(finding["check"]["enum"]), check_output.FAULT_CHECKS)
        self.assertEqual(tuple(finding["state"]["enum"]), check_output.STATES)
        self.assertEqual(
            tuple(finding["on_run_date"]["enum"]), (*check_output.RUN_DATE_VALUES, None)
        )
        summary = self.schemas[check_output.SUMMARY]
        self.assertEqual(
            tuple(summary["$defs"]["run_date_counts"]["required"]), check_output.RUN_DATE_VALUES
        )
        counted = summary["properties"]["findings"]["properties"]["by_check"]["prefixItems"]
        self.assertEqual(
            tuple(item["properties"]["check"]["const"] for item in counted),
            check_output.FAULT_CHECKS,
        )


if __name__ == "__main__":
    unittest.main()
