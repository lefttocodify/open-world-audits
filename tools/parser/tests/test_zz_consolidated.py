"""Tests for the adapter of zz-consolidated/1, over the invented fixture and small texts."""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
from pathlib import Path
from typing import Any, ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import normdata
import zz_consolidated
from normdata import Norm, NormEntry, ParseError, Relation, Target

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "ZZ"


def fixture_entries() -> list[NormEntry]:
    """Return the fixture's norm entries, each with the SHA-256 of its raw copy."""
    entries = []
    for line in (FIXTURE / "entries.jsonl").read_text(encoding="utf-8").splitlines():
        entry = normdata.entry_from_json(line)
        raw = (FIXTURE / "sources" / f"{entry['norm']}.json").read_bytes()
        entry["raw_sha256"] = hashlib.sha256(raw).hexdigest()
        entries.append(entry)
    return entries


def parse_fixture() -> dict[str, Norm]:
    """Return every norm of the fixture, as the adapter reads it, by id."""
    entries = fixture_entries()
    adapter = zz_consolidated.Adapter(entries)
    norms = {}
    for entry in entries:
        raw = (FIXTURE / "sources" / f"{entry['norm']}.json").read_bytes()
        norms[entry["norm"]] = normdata.check(adapter.parse(raw, entry))
    return norms


def wording(number: str, text: str, made_by: str = "ZZ-A-2025-7") -> dict[str, Any]:
    return {
        "in_force_from": "2026-01-01",
        "published": "2025-11-03",
        "made_by": made_by,
        "text": f"{number}. Heading\n\n{text}",
    }


def raw_copy(sections: list[dict[str, Any]], **changes: Any) -> bytes:  # noqa: ANN401
    document = {
        "format": "zz-consolidated/1",
        "norm": "ZZ-A-2025-7",
        "title": "Wage Act 2025",
        "short_title": "wage-act",
        "relations": [],
        "sections": sections,
    }
    return json.dumps(document | changes).encode("utf-8")


def section(*wordings: dict[str, Any], anchor: str = "s1") -> dict[str, Any]:
    return {"anchor": anchor, "expires": None, "wordings": list(wordings)}


class Fixture(unittest.TestCase):
    norms: ClassVar[dict[str, Norm]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.norms = parse_fixture()

    def test_reads_every_norm(self) -> None:
        self.assertEqual(len(self.norms), 7)
        for norm in self.norms.values():
            self.assertEqual(norm.language, "en")
            self.assertFalse(norm.authentic)

    def test_relations_and_status_come_from_the_publisher(self) -> None:
        wage_act = self.norms["ZZ-A-2025-7"]
        self.assertEqual(wage_act.relations, (Relation("repeals", "ZZ-A-2019-2"),))
        self.assertEqual(self.norms["ZZ-A-2019-2"].status, "repealed")
        self.assertEqual(self.norms["ZZ-A-2019-2"].ended, "2026-01-01")

    def test_provisions_and_their_references(self) -> None:
        articles = {a.id: a for a in self.norms["ZZ-A-2025-7"].articles}
        self.assertEqual(list(articles), [f"wage-act/{n}" for n in range(3, 10)])
        self.assertEqual(articles["wage-act/4"].versions[0].refs, (Target("ZZ-A-2019-2", "6"),))
        self.assertEqual(
            articles["wage-act/7"].versions[0].refs,
            (Target("ZZ-A-2025-7", "3"), Target("ZZ-A-2025-7", "12")),
        )
        amendment = {a.id: a for a in self.norms["ZZ-A-2026-4"].articles}
        refs = amendment["wage-amendment-act-2026/2"].versions[0].refs
        self.assertEqual(refs, (Target("ZZ-A-2025-7", "5"),))

    def test_a_wording_that_records_a_repeal_cites_nothing(self) -> None:
        fifth = self.norms["ZZ-A-2025-7"].articles[2]
        self.assertEqual([v.notice for v in fifth.versions], [None, "repealed"])
        self.assertEqual(fifth.versions[1].refs, ())
        self.assertEqual(fifth.versions[1].made_by, "ZZ-A-2026-4")

    def test_whole_norms_and_text_outside_the_collection(self) -> None:
        leave = self.norms["ZZ-A-2024-3"].articles[0]
        self.assertEqual(leave.versions[0].refs, (Target("ZZ-A-2019-2"),))
        pension = self.norms["ZZ-A-2016-1"].articles[1]
        self.assertEqual(pension.versions[1].refs, (Target(),))

    def test_versions_follow_their_publication(self) -> None:
        third = self.norms["ZZ-A-2016-1"].articles[0]
        self.assertEqual(
            [v.start for v in third.versions], ["2016-06-01", "2018-04-01", "2017-01-01"]
        )
        self.assertEqual(self.norms["ZZ-A-2016-1"].articles[1].expires, "2019-12-31")

    def test_a_number_used_twice_gets_a_second_id(self) -> None:
        tax = self.norms["ZZ-A-2025-3"]
        self.assertEqual([a.id for a in tax.articles[:2]], ["tax-code-2025/9", "tax-code-2025/9-2"])
        self.assertEqual([a.anchor for a in tax.articles[:2]], ["s9", "s9-reliefs"])


class References(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = zz_consolidated.Adapter(fixture_entries())

    def refs(self, text: str) -> tuple[Target, ...]:
        return self.adapter.references(text, "ZZ-A-2025-7")

    def test_numbers_of_the_citing_norm(self) -> None:
        own = "ZZ-A-2025-7"
        self.assertEqual(self.refs("under section 5"), (Target(own, "5"),))
        self.assertEqual(
            self.refs("sections 5, 6 and 7a of this Act"),
            (Target(own, "5"), Target(own, "6"), Target(own, "7a")),
        )

    def test_numbers_of_another_norm(self) -> None:
        self.assertEqual(
            self.refs("Section 6 of the Wages Act 2019 applies."), (Target("ZZ-A-2019-2", "6"),)
        )

    def test_a_title_outside_the_collection(self) -> None:
        self.assertEqual(self.refs("section 2 of the Holidays Act 2010"), (Target(),))

    def test_a_whole_norm_by_title(self) -> None:
        self.assertEqual(
            self.refs("as the Leave Act 2024 and section 4 say"),
            (Target("ZZ-A-2024-3"), Target("ZZ-A-2025-7", "4")),
        )

    def test_a_norm_naming_itself_is_no_reference(self) -> None:
        self.assertEqual(self.refs("This is the Wage Act 2025."), ())

    def test_the_longest_title_wins(self) -> None:
        self.assertEqual(
            self.refs("section 1 of the Wage Amendment Act 2026"), (Target("ZZ-A-2026-4", "1"),)
        )


class Refusals(unittest.TestCase):
    def setUp(self) -> None:
        self.entry = next(e for e in fixture_entries() if e["norm"] == "ZZ-A-2025-7")
        self.adapter = zz_consolidated.Adapter([self.entry])

    def test_a_small_raw_copy_reads(self) -> None:
        norm = self.adapter.parse(raw_copy([section(wording("3", "Text."))]), self.entry)
        self.assertEqual([a.id for a in norm.articles], ["wage-act/3"])

    def test_refuses_what_it_cannot_read(self) -> None:
        unreadable = [
            b"\xff",
            b"[]",
            raw_copy([], format="zz-consolidated/2"),
            raw_copy([], norm="ZZ-A-2025-8"),
            raw_copy([section(wording("", "No number."))]),
            raw_copy([section()]),
            raw_copy([], relations=[{"kind": "replaces", "norm": "ZZ-A-2019-2"}]),
            raw_copy([section(wording("3", "Text.") | {"made_by": 7})]),
        ]
        for raw in unreadable:
            with self.subTest(raw=raw), self.assertRaises(ParseError):
                self.adapter.parse(raw, self.entry)


if __name__ == "__main__":
    unittest.main()
