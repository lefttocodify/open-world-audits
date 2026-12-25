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
from typing import NamedTuple

import github
from github import Json

ROOT = Path(__file__).resolve().parents[2]
for folder in ("audit", "parser"):
    sys.path.insert(0, str(ROOT / "tools" / folder))

import es_boe  # noqa: E402
import evidence  # noqa: E402

CACHE = ROOT / ".lake" / "reviews"
FAULTS = "faults.jsonl"
# The line of a marked wording that stands for a table or an image.
LEFT_OUT = es_boe.LEFT_OUT


class Reader(NamedTuple):
    """How to read a raw copy of a country whose findings are offered."""

    wording: Callable[[bytes, str, str], str | None]
    marked: Callable[[bytes, str, str], str | None]
    days: Callable[[bytes, str], tuple[str, ...]]
    gazette: Callable[[str], str | None]
    before_repeal: Callable[[bytes, str, str], es_boe.Earlier | None]
    law: Callable[[bytes], es_boe.Law]


READERS = {
    "ES": Reader(
        wording=es_boe.wording_text,
        marked=es_boe.marked_text,
        days=es_boe.text_days,
        gazette=es_boe.gazette_page,
        before_repeal=es_boe.before_repeal,
        law=es_boe.law_of,
    )
}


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
    read = READERS[text["jurisdiction"]].wording
    return read(raw_copy(text["raw_sha256"]), text["provision"], text["version"])


def marked(text: Json) -> str | None:
    """Return the wording that a text names, with a sign for each table or image left out."""
    if text["provision"] is None or text["version"] is None:
        return None
    read = READERS[text["jurisdiction"]].marked
    return read(raw_copy(text["raw_sha256"]), text["provision"], text["version"])


def days(text: Json) -> tuple[str, ...]:
    """Return the days of every wording of the provision a text names, but notices of a repeal."""
    if text["provision"] is None:
        return ()
    return READERS[text["jurisdiction"]].days(raw_copy(text["raw_sha256"]), text["provision"])


def gazette(text: Json) -> str | None:
    """Return the page of the original text of the norm a text names, where its gazette has one."""
    return READERS[text["jurisdiction"]].gazette(text["norm"])


def before_repeal(text: Json) -> es_boe.Earlier | None:
    """Return the last wording before the repeal that a text of a finding records, if it does."""
    if text["provision"] is None or text["version"] is None:
        return None
    read = READERS[text["jurisdiction"]].before_repeal
    return read(raw_copy(text["raw_sha256"]), text["provision"], text["version"])


def law(text: Json) -> es_boe.Law:
    """Return the title and the repeal of the norm that a text of a finding names."""
    return READERS[text["jurisdiction"]].law(raw_copy(text["raw_sha256"]))


def matching_form(text: str) -> str:
    """Return text in the form quotes are compared in: NFC, each run of white space one space."""
    return " ".join(unicodedata.normalize("NFC", text).split())
