"""Read some answers of a batch a second time, before a maintainer merges it.

    python tools/reviews/second.py draw <pull request> [--more]
    python tools/reviews/second.py compare <pull request>

draw runs main's check of the batch, then draws some of its confirmed answers at random and adds
every withdrawn one. It writes .lake/reviews/second-<pull request>.md, the texts to read, and
second-<pull request>.json, the answers to give, with nothing of what the contributor answered.
The draw is made once the answers are in, so nobody can know it before. It is kept for the
commit it was made for: a push means a new draw. --more adds the answers that are read once one
does not hold.

compare shows each second answer beside the contributor's, with the quote and the note to judge,
and every note of the batch, since a run publishes them. It writes second-<pull request>.txt,
which records the reading in the pull request. It refuses a reading by a model that may be the
one that read first, or by the same person. It decides nothing and merges nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import secrets
import sys
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import Any

import batch
import findings
import github
from batch import Author, RefusedError, git, shown
from evidence import StoreError
from github import Json

# How many confirmed answers of a batch are read again: of an account's first batch, of each
# later one, and in addition once one of them does not hold.
FIRST_DRAWS = 5
DRAWS = 3
MORE = 5
MAIN = "origin/main"
# What the check runs, which must be as main has it.
TRUSTED = ("tools", "schemas", "publish.toml")
ANSWERS = ("confirmed", "withdrawn", "unsure")


def files_of(number: int) -> tuple[Path, Path, Path]:
    """Return where a second reading keeps its texts, its answers and its record."""
    stem = findings.CACHE / f"second-{number}"
    return stem.with_suffix(".md"), stem.with_suffix(".json"), stem.with_suffix(".txt")


def batch_of(number: int) -> tuple[Json, str]:
    """Return the batch a pull request adds, once main's check passes it, and its head commit.

    Raises:
        RefusedError: the check refuses it, or this checkout does not have main's tools.
    """
    pull = github.read(f"pulls/{number}")
    if pull["state"] != "open" or pull["draft"] or pull["base"]["ref"] != "main":
        raise RefusedError(f"#{number} is not open, ready and against main")
    git("fetch", "--quiet", "origin", "main", f"refs/pull/{number}/head")
    if git("status", "--porcelain", "--", *TRUSTED) or git("diff", MAIN, "--", *TRUSTED):
        raise RefusedError("the tools here are not main's; check out main and pull")
    head = pull["head"]["sha"]
    found = batch.checked(MAIN, head, Author(pull["user"]["id"], pull["user"]["login"]))
    if found is None:
        raise RefusedError(f"#{number} adds no batch")
    return found, head


def has_merged(account_id: int) -> bool:
    """Say whether main holds a batch of an account."""
    return any(b["account"]["account_id"] == account_id for b in batch.merged(MAIN))


def drawn(
    readings: Iterable[Json], before: Iterable[str], count: int, choose: Callable[..., list[Any]]
) -> list[str]:
    """Return the ids to read again: those before, every withdrawn one, and count more."""
    listed = list(readings)
    kept = {*before, *(r["id"] for r in listed if r["answer"] == "withdrawn")}
    left = [r["id"] for r in listed if r["answer"] == "confirmed" and r["id"] not in kept]
    return sorted({*kept, *choose(left, min(count, len(left)))})


def draw(number: int, *, more: bool) -> None:
    """Draw the answers to read again, and write what their reader needs."""
    found, head = batch_of(number)
    texts, answers, _ = files_of(number)
    earlier = json.loads(answers.read_text(encoding="utf-8")) if answers.exists() else None
    if earlier and earlier["head"] != head:
        earlier = None
    if (earlier is None) == more:
        raise RefusedError(
            "nothing is drawn for this commit yet, so there is no more to add"
            if more
            else f"the draw for this commit is made: {answers}"
        )
    first = not has_merged(found["account"]["account_id"])
    count = MORE if more else FIRST_DRAWS if first else DRAWS
    given = {entry["id"]: entry for entry in earlier["findings"]} if earlier else {}
    ids = drawn(found["findings"], given, count, secrets.SystemRandom().sample)
    release = findings.of_release(found["release"])
    blank = {"answer": None, "note": ""}
    record = {
        "head": head,
        "model": earlier["model"] if earlier else None,
        "findings": [given.get(id_) or {"id": id_, **blank} for id_ in ids],
    }
    described = [batch.described(n, release[id_]) for n, id_ in enumerate(ids, 1)]
    texts.write_text("\n".join(described), encoding="utf-8")
    answers.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    print(f"Read {texts}, then answer in {answers}: {len(ids)} findings")


def may_be_same(one: str, other: str) -> bool:
    """Say whether two names may be one model's: the words of one are a run of the other's.

    Words are letters and digits, so an id, claude-opus-5-6, and a name, Claude Opus 5.6, agree.
    """
    names = (re.findall(r"[^\W_]+", name.casefold()) for name in (one, other))
    short, long = sorted(names, key=len)
    starts = range(len(long) - len(short) + 1)
    return any(long[at : at + len(short)] == short for at in starts)


def compare(number: int) -> None:
    """Show the two readings side by side, and write the record of the second."""
    found, head = batch_of(number)
    _, answers, record = files_of(number)
    if not answers.exists():
        raise RefusedError("nothing is drawn yet; run draw first")
    second = json.loads(answers.read_text(encoding="utf-8"))
    if second["head"] != head:
        raise RefusedError("the pull request changed since the draw; draw again")
    if any(entry["answer"] not in ANSWERS or not entry["note"] for entry in second["findings"]):
        raise RefusedError(f"each finding needs one of {', '.join(ANSWERS)}, and a note")
    model, other = second["model"], found["model"]
    reader = json.loads(github.gh("api", "user"))
    if model and other and may_be_same(model, other):
        raise RefusedError(f"{model} may be the model that read first")
    if not model and not other and reader["id"] == found["account"]["account_id"]:
        raise RefusedError("the same person read both times")
    first = {reading["id"]: reading for reading in found["findings"]}
    lines = [
        f"Second reading of the batch at {head}, from the account {reader['login']}, by "
        f"{model or 'a person'}. The first was by {other or 'a person'}.",
        "",
    ]
    for entry in second["findings"]:
        reading = first[entry["id"]]
        same = "same" if reading["answer"] == entry["answer"] else "DIFFERENT"
        lines.append(f"- `{entry['id']}`: {reading['answer']}, then {entry['answer']}: {same}")
        print(f"\n{entry['id']}: {same}")
        print(f"  first:  {reading['answer']}. {shown(reading['note'])}")
        print(f"  quote:  {shown(reading['quote'] or 'none')}")
        print(f"  second: {entry['answer']}. {shown(entry['note'])}")
    print("\nEvery other note, which a run publishes:")
    for reading in found["findings"]:
        if reading["id"] not in {entry["id"] for entry in second["findings"]}:
            print(f"  {reading['id']}: {reading['answer']}. {shown(reading['note'])}")
    record.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nThe record for the pull request is {record}. Merge only the commit {head}.")


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command the arguments name, and return the exit status."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    drawing = commands.add_parser("draw")
    drawing.add_argument("pull", type=int)
    drawing.add_argument("--more", action="store_true")
    commands.add_parser("compare").add_argument("pull", type=int)
    options = parser.parse_args(argv)
    try:
        if options.command == "draw":
            draw(options.pull, more=options.more)
        else:
            compare(options.pull)
    except (RefusedError, github.GitHubError, StoreError) as error:
        for line in str(error).splitlines():
            print(f"refused: {shown(line)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
