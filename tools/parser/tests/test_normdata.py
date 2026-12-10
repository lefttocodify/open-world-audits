"""Tests for the structure a parser reads and the Lean data file written from it."""

from __future__ import annotations

import dataclasses
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import normdata
from normdata import Article, Norm, ParseError, Relation, Target, Version

LONG_ID = "a" + "-b" * 80  # 161 characters, longer than a line
# The longest ids and numbers the files are laid out for.
LONGEST_NORM = "ZZ-" + "9" * (normdata.NORM_MAX - 3)
LONGEST_NUMBER = "1" * normdata.NUMBER_MAX
LONGEST_PROVISION = "a" + "/b" * ((normdata.PROVISION_MAX - 1) // 2)


def sample() -> Norm:
    """Return a small norm with every kind of field filled in."""
    first = Version("2026-01-01", "ZZ-A-2025-7", ("3",), (Target("ZZ-A-2019-2", "6"),))
    second = Version("2026-07-01", "ZZ-A-2026-4", ("3",), (), "repealed")
    return Norm(
        jurisdiction="ZZ",
        id="ZZ-A-2025-7",
        slug="wage-act",
        status="in-force",
        published="2025-11-03",
        in_force_from="2026-01-01",
        ended=None,
        relations=(Relation("repeals", "ZZ-A-2019-2"),),
        articles=(
            Article("wage-act/3", "s3", None, (first, second)),
            Article(
                "wage-act/4", None, "2030-12-31", (Version("2026-01-01", "ZZ-A-2025-7", ("4",)),)
            ),
        ),
        raw_sha256="0" * 64,
        url="https://laws.zz.example/consolidated/wage-act",
        language="en",
        authentic=False,
    )


def lines_fit(text: str) -> bool:
    return all(len(line) <= normdata.LINE_MAX for line in text.splitlines())


class ModuleName(unittest.TestCase):
    def test_follows_the_rule_of_the_lean_export(self) -> None:
        self.assertEqual(normdata.module_name("ZZ-A-2025-7"), "ZZ_A_2025_7")
        self.assertEqual(normdata.module_name("BOE-A-2015-10565"), "BOE_A_2015_10565")
        self.assertEqual(normdata.module_name("2025/7"), "N2025_7")
        self.assertEqual(normdata.module_name("ZZ-Ä"), "ZZ__")


class LeanText(unittest.TestCase):
    def test_a_short_string_is_one_escaped_literal(self) -> None:
        self.assertEqual(normdata.lean_string('say "5" \\'), '"say \\"5\\" \\\\"')

    def test_a_long_string_is_cut_with_gaps_that_fit(self) -> None:
        literal = normdata.lean_string(LONG_ID, 8)
        lines = literal.split("\n")
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(line) <= normdata.LINE_MAX for line in lines))
        self.assertTrue(all(line.endswith("\\") for line in lines[:-1]))
        pieces = [line.removesuffix("\\").strip().strip('"') for line in lines]
        self.assertEqual("".join(pieces), LONG_ID)

    def test_a_piece_never_starts_with_a_space_a_gap_would_skip(self) -> None:
        literal = normdata.lean_string("x" * 98 + " y", 0)
        self.assertEqual(literal, '"' + "x" * 98 + '\\\n\\x20y"')

    def test_room_is_kept_for_what_follows(self) -> None:
        self.assertEqual(normdata.lean_string("x" * 96, 0, tail=2), '"' + "x" * 96 + '"')
        self.assertIn("\n", normdata.lean_string("x" * 97, 0, tail=2))

    def test_an_address_is_never_cut(self) -> None:
        url = "https://laws.zz.example/" + "x" * 120
        self.assertEqual(normdata.lean_string(url, 8), f'"{url}"')

    def test_days(self) -> None:
        self.assertEqual(normdata.lean_day("2026-01-01"), "⟨20260101⟩")
        self.assertEqual(normdata.lean_option_day(None), "none")
        self.assertEqual(normdata.lean_option_day("2019-12-31"), "some ⟨20191231⟩")

    def test_a_list_goes_on_one_line_if_it_fits(self) -> None:
        self.assertEqual(normdata.lean_list(["1", "2"], 10, 4), "[1, 2]")
        many = normdata.lean_list([f'"{"x" * 30}"'] * 4, 10, 4)
        self.assertEqual(many.count("\n"), 4)
        self.assertTrue(lines_fit(many))

    def test_targets(self) -> None:
        self.assertEqual(Target().lean(), ".outside")
        self.assertEqual(Target("ZZ-A-1").lean(), '.norm "ZZ-A-1"')
        self.assertEqual(Target("ZZ-A-1", "5").lean(), '.provision "ZZ-A-1" "5"')

    def test_a_long_target_takes_two_lines(self) -> None:
        text = Target(LONGEST_NORM, LONGEST_NUMBER).lean(8)
        self.assertEqual(text.count("\n"), 1)
        self.assertTrue(lines_fit(" " * 8 + text + ","))

    def test_fill_breaks_a_long_list_of_names(self) -> None:
        names = [f"p{i}" for i in range(1, 60)]
        text = normdata.fill("  articles := [", names, "]", 4)
        self.assertTrue(lines_fit(text))
        self.assertTrue(text.endswith("p59]"))
        expected = ["articles", ":=", "[p1,", *[f"p{i}," for i in range(2, 59)], "p59]"]
        self.assertEqual(text.split(), expected)


class LeanModule(unittest.TestCase):
    def test_writes_the_structure_within_the_line_limit(self) -> None:
        text = normdata.lean_module(sample(), "ZZ", "zz-consolidated 0.1.0")
        self.assertTrue(lines_fit(text))
        self.assertTrue(text.startswith("import AuditCore.Model\n"))
        self.assertIn("namespace Countries.ZZ.Norms.ZZ_A_2025_7\n", text)
        self.assertIn("def p1 : Article where\n", text)
        self.assertIn('refs := [.provision "ZZ-A-2019-2" "6"]', text)
        self.assertIn("notice := some .repealed }]", text)
        self.assertIn("expires := some ⟨20301231⟩", text)
        self.assertIn('relations := [⟨.repeals, "ZZ-A-2019-2"⟩]', text)
        self.assertIn("  articles := [p1, p2]\n", text)
        self.assertTrue(text.endswith("end Countries.ZZ.Norms.ZZ_A_2025_7\n"))

    def test_the_same_norm_gives_the_same_bytes(self) -> None:
        first = normdata.lean_module(sample(), "ZZ", "zz-consolidated 0.1.0")
        self.assertEqual(first, normdata.lean_module(sample(), "ZZ", "zz-consolidated 0.1.0"))

    def test_the_longest_ids_still_fit(self) -> None:
        refs = (Target(LONGEST_NORM, LONGEST_NUMBER), Target(LONGEST_NORM), Target())
        version = Version("2026-01-01", LONGEST_NORM, (LONGEST_NUMBER,) * 3, refs * 2)
        article = Article(LONGEST_PROVISION, LONG_ID, None, (version,))
        relations = (Relation("amends", LONGEST_NORM),) * 3
        norm = dataclasses.replace(
            sample(),
            id=LONGEST_NORM,
            slug=LONGEST_PROVISION,
            relations=relations,
            articles=(article,) * 40,
        )
        text = normdata.lean_module(norm, "ZZ", "zz-consolidated 0.1.0")
        self.assertTrue(lines_fit(text), [line for line in text.splitlines() if len(line) > 100])
        self.assertIn("/-- A provision, whose id is too long for this line. -/", text)

    def test_the_collection_lists_every_module_in_order(self) -> None:
        text = normdata.collection_module("ZZ", ["ZZ-A-2025-7", "ZZ-A-2019-2"])
        self.assertLess(text.index("Norms.ZZ_A_2019_2.norm"), text.index("Norms.ZZ_A_2025_7.norm"))
        self.assertIn("import Countries.ZZ.Norms.ZZ_A_2019_2\n", text)
        self.assertTrue(lines_fit(text))

    def test_an_empty_collection_still_builds(self) -> None:
        text = normdata.collection_module("ZZ", [])
        self.assertTrue(text.startswith("import AuditCore.Model\n"))
        self.assertIn("def collection : AuditCore.Collection := []", text)

    def test_a_large_collection_joins_parts_that_lean_can_elaborate(self) -> None:
        ids = [f"ZZ-A-2025-{number}" for number in range(1, 2 * normdata.LIST_PART + 2)]
        text = normdata.collection_module("ZZ", ids)
        self.assertTrue(lines_fit(text))
        self.assertEqual(text.count("import Countries.ZZ.Norms."), len(ids))
        self.assertIn("def collection : AuditCore.Collection := List.flatten [\n", text)
        self.assertIn("  part1,\n  part2,\n  part3]\n", text)
        parts = text.split("def part")[1:]
        self.assertEqual([part.count(".norm") for part in parts], [1000, 1000, 1])
        lines = text.splitlines()
        listed = [line.strip(" ,]") for line in lines if line.endswith((".norm,", ".norm]"))]
        modules = sorted(normdata.module_name(norm) for norm in ids)
        self.assertEqual(listed, [f"Norms.{module}.norm" for module in modules])
        within = normdata.collection_module("ZZ", ids[: normdata.LIST_PART])
        self.assertNotIn("part1", within)

    def test_a_norm_of_many_provisions_joins_parts_that_lean_can_elaborate(self) -> None:
        article = sample().articles[1]
        count = 2 * normdata.LIST_PART + 1
        norm = dataclasses.replace(sample(), articles=(article,) * count)
        text = normdata.lean_module(norm, "ZZ", "zz-consolidated 0.1.0")
        self.assertTrue(lines_fit(text))
        self.assertIn("  articles := List.flatten [part1, part2, part3]\n", text)
        parts = text.split("def part")[1:]
        self.assertEqual(len(parts), 3)
        self.assertTrue(parts[0].startswith("1 : List Article := [p1, p2, p3,"))
        names = [re.findall(r"\bp[0-9]+\b", part.split("\n\n")[0]) for part in parts]
        self.assertEqual([len(part) for part in names], [1000, 1000, 1])
        listed = [name for part in names for name in part]
        self.assertEqual(listed, [f"p{i}" for i in range(1, count + 1)])
        self.assertLess(text.index("def p2001 "), text.index("def part1 "))
        self.assertLess(text.index("def part3 "), text.index("def norm "))
        within = dataclasses.replace(sample(), articles=(article,) * normdata.LIST_PART)
        text = normdata.lean_module(within, "ZZ", "zz-consolidated 0.1.0")
        self.assertIn("  articles := [p1, p2, p3,", text)
        self.assertNotIn("def part", text)


class Check(unittest.TestCase):
    def test_a_sound_norm_passes(self) -> None:
        self.assertEqual(normdata.check(sample()), sample())

    def test_every_status_of_a_norm_entry_passes(self) -> None:
        # The scale of texts-norm-entry/1's status, which the model holds as it is.
        statuses = ("in-force", "repealed", "annulled", "spent", "not-yet-in-force")
        self.assertEqual(tuple(normdata.STATUSES), statuses)
        for status in statuses:
            norm = dataclasses.replace(sample(), status=status)
            self.assertEqual(normdata.check(norm), norm)

    def test_the_longest_ids_pass(self) -> None:
        version = Version("2026-01-01", LONGEST_NORM, (LONGEST_NUMBER,))
        article = Article(LONGEST_PROVISION, LONG_ID, None, (version,))
        norm = dataclasses.replace(sample(), id=LONGEST_NORM, articles=(article,))
        self.assertEqual(normdata.check(norm), norm)

    def test_refuses_what_the_model_cannot_hold(self) -> None:
        article = sample().articles[0]
        version = article.versions[0]
        broken = [
            dataclasses.replace(sample(), id=LONGEST_NORM + "9"),
            dataclasses.replace(sample(), raw_sha256="0" * 63),
            dataclasses.replace(sample(), slug="Wage Act"),
            dataclasses.replace(
                sample(),
                articles=(
                    dataclasses.replace(
                        article,
                        versions=(dataclasses.replace(version, numbers=(LONGEST_NUMBER + "1",)),),
                    ),
                ),
            ),
            dataclasses.replace(
                sample(),
                articles=(
                    dataclasses.replace(
                        article,
                        versions=(dataclasses.replace(version, refs=(Target("ZZ-A-1", "5 bis"),)),),
                    ),
                ),
            ),
            dataclasses.replace(sample(), articles=(dataclasses.replace(article, anchor="s 3"),)),
            dataclasses.replace(sample(), status="lapsed"),
            dataclasses.replace(sample(), ended="2026-02-30"),
            dataclasses.replace(sample(), published="1 May 2026"),
            dataclasses.replace(sample(), articles=(article, article)),
            dataclasses.replace(sample(), articles=(dataclasses.replace(article, id="Wage/3"),)),
            dataclasses.replace(sample(), articles=(dataclasses.replace(article, versions=()),)),
            dataclasses.replace(
                sample(), articles=(dataclasses.replace(article, id="a" + "/b" * 100),)
            ),
            dataclasses.replace(sample(), relations=(Relation("cites", "ZZ A 1"),)),
            dataclasses.replace(
                sample(),
                articles=(
                    dataclasses.replace(
                        article, versions=(Version("2026-01-01", "ZZ-A-2025-7", ("3 bis",)),)
                    ),
                ),
            ),
        ]
        for norm in broken:
            with self.subTest(norm=norm), self.assertRaises(ParseError):
                normdata.check(norm)

    def test_days_must_be_real(self) -> None:
        self.assertTrue(normdata.is_day("2024-02-29"))
        self.assertFalse(normdata.is_day("2023-02-29"))
        self.assertFalse(normdata.is_day("20240229"))


if __name__ == "__main__":
    unittest.main()
