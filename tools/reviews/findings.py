"""Read the findings of a release, and the texts they name.

A release's faults.jsonl is fetched once, into .lake/reviews/<tag>/, and each raw copy once, by
its hash, from the evidence store that publish.toml names.
"""

from __future__ import annotations

import json
import sys
import tomllib
import unicodedata
from collections.abc import Callable
from pathlib import Path

import github
from github import Json

ROOT = Path(__file__).resolve().parents[2]
for folder in ("audit", "parser"):
    sys.path.insert(0, str(ROOT / "tools" / folder))

import es_boe  # noqa: E402
import evidence  # noqa: E402

CACHE = ROOT / ".lake" / "reviews"
FAULTS = "faults.jsonl"
# How to read the text of a wording from a raw copy, for each country whose findings are offered.
WORDINGS: dict[str, Callable[[bytes, str, str], str | None]] = {"ES": es_boe.wording_text}


def of_release(tag: str) -> dict[str, Json]:
    """Return the findings of a release by their ids."""
    path = CACHE / tag / FAULTS
    if not path.is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        where = ("--repo", github.REPOSITORY, "--pattern", FAULTS, "--dir", str(path.parent))
        github.gh("release", "download", tag, *where)
    lines = path.read_text(encoding="utf-8").splitlines()
    return {finding["id"]: finding for finding in map(json.loads, lines)}


def offered(finding: Json) -> bool:
    """Say whether contributors read findings like this one.

    It holds on the day of the run, and rests on the parser's reading of a provision's text. A
    past or future finding, or one that rests on the publisher's data alone, is left for later.
    """
    return bool(
        finding["check"] == "reference-to-repealed"
        and finding["on_run_date"] == "current"
        and finding["rests_on"] == "parsed-text"
    )


def raw_copy(sha256: str) -> bytes:
    """Return the raw copy with this hash, from the evidence store or the copy kept of it.

    Raises:
        StoreError: the store does not hold it, or fails.
    """
    path = evidence.stored(CACHE, sha256)
    if not evidence.holds(path, sha256):
        address = tomllib.loads((ROOT / "publish.toml").read_text(encoding="utf-8"))
        data = evidence.download(address["evidence_address"], sha256)
        if data is None:
            raise evidence.StoreError(f"the evidence store does not hold {sha256}")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    return path.read_bytes()


def wording(text: Json) -> str | None:
    """Return the wording that a text of a finding names, or None if it names a whole norm."""
    if text["provision"] is None or text["version"] is None:
        return None
    read = WORDINGS[text["jurisdiction"]]
    return read(raw_copy(text["raw_sha256"]), text["provision"], text["version"])


def matching_form(text: str) -> str:
    """Return text in the form quotes are compared in: NFC, each run of white space one space."""
    return " ".join(unicodedata.normalize("NFC", text).split())
