"""Tests for texts-pin.toml, the commit of the text mirror that every check reads.

The pin's schema lives in the main repository. These tests check, with the
standard library only, the form the three repositories agree on.
"""

from __future__ import annotations

import re
import tomllib
import unittest
from datetime import datetime
from pathlib import Path

PIN = Path(__file__).resolve().parents[3] / "texts-pin.toml"
KEYS = {"schema", "repo", "commit", "manifest_sha256", "pinned_at"}
COMMIT = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")
NO_COMMIT = "0" * 40
NO_MANIFEST = "0" * 64


def read_pin() -> dict[str, object]:
    with PIN.open("rb") as file:
        return tomllib.load(file)


class TextsPin(unittest.TestCase):
    def setUp(self) -> None:
        self.pin = read_pin()

    def text(self, key: str) -> str:
        value = self.pin[key]
        self.assertIsInstance(value, str, key)
        assert isinstance(value, str)
        return value

    def test_has_exactly_the_agreed_keys(self) -> None:
        self.assertEqual(set(self.pin), KEYS)

    def test_names_the_contract_and_the_mirror(self) -> None:
        self.assertEqual(self.text("schema"), "texts-pin/1")
        self.assertEqual(self.text("repo"), "lefttocodify/open-world-texts")

    def test_commit_is_a_full_git_commit(self) -> None:
        self.assertIsNotNone(COMMIT.fullmatch(self.text("commit")))

    def test_manifest_hash_is_a_sha256(self) -> None:
        self.assertIsNotNone(SHA256.fullmatch(self.text("manifest_sha256")))

    def test_all_zeros_means_nothing_pinned_in_both_fields(self) -> None:
        no_commit = self.text("commit") == NO_COMMIT
        no_manifest = self.text("manifest_sha256") == NO_MANIFEST
        self.assertEqual(no_commit, no_manifest)

    def test_pinned_at_is_a_utc_time_to_the_second(self) -> None:
        value = self.text("pinned_at")
        self.assertIsNotNone(TIME.fullmatch(value))
        datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")  # raises on an impossible time


if __name__ == "__main__":
    unittest.main()
