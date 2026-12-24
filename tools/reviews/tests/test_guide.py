"""Tests that the guide, the skill for agents and the claim job's comment give one path."""

from __future__ import annotations

import re
import sys
import unittest
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import claims
import grant

ROOT = Path(__file__).resolve().parents[3]
BLOCK = re.compile(r"^ *```sh\n(.*?)^ *```$", re.DOTALL | re.MULTILINE)


def steps(path: str) -> tuple[str, list[str]]:
    """Return the text of the steps a page gives, and the commands in them, in order."""
    text = (ROOT / path).read_text(encoding="utf-8")
    text = text.split("\n## The steps\n" if "\n## The steps\n" in text else "\n## Steps\n")[1]
    text = text.split("\n## ")[0]
    return text, [re.sub(r"^ +", "", block, flags=re.MULTILINE) for block in BLOCK.findall(text)]


class Steps(unittest.TestCase):
    def test_the_guide_and_the_skill_give_the_same_commands_in_the_same_order(self) -> None:
        _, guide = steps("docs/checking-findings.md")
        _, skill = steps("skills/check-findings/SKILL.md")
        # An agent stops at the draft; marking it ready is the person's.
        self.assertIn("gh pr ready", guide[-1])
        self.assertEqual(skill, guide[:-1])

    def test_the_check_comes_before_the_commit(self) -> None:
        commands = "".join(steps("docs/checking-findings.md")[1])
        self.assertLess(commands.index("batch.py check"), commands.index("git commit"))

    def test_the_claim_jobs_comment_gives_the_guides_command(self) -> None:
        now = datetime(2027, 1, 4, tzinfo=UTC)
        claim = claims.Claim(123, "Claim: ES findings", 5, now, True, frozenset())
        held = grant.Grant("ES-2027-01-04-12", ("ES:a:0123456789abcdef",), claims.stamp(now))
        comment = claims.grant_message(claim, "ES", held, now)
        command = f"{claims.COMMAND} new 123"
        self.assertIn(f"`{command}`", comment)
        self.assertIn(f"{command}\n", steps("docs/checking-findings.md")[1])


if __name__ == "__main__":
    unittest.main()
