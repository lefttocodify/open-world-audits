"""Write and check a batch of readings: what one account answers for the findings it claimed.

    python tools/reviews/batch.py new <claim>
    python tools/reviews/batch.py check <claim> [--base <commit>]
    python tools/reviews/batch.py check [--base <commit>] [--head <commit>]

new writes reviews/<country>/<claim>.json with every finding the claim grants and no answers
yet, and .lake/reviews/<claim>.md, which gives each finding's statement and the texts to read:
the title of each law, the wordings the finding names, the last wording of a repealed provision
before its repeal or a link to the original text, the days of the cited provision's other wordings,
and what the publisher records of the repeal of a cited law.

check <claim> reads the file as it stands, before it is committed, and applies every rule below
but the first. check alone reads the batch that the commits from base to head add, and refuses it
unless:

- they add that one file and change nothing else;
- the file follows contract finding-batch/1, is named by its claim, and names the account that
  opened the pull request, by its numeric id and its login;
- the claim is open, was granted to that account, and grants exactly the ids the file answers;
- each finding is of the release the claim names, holds on the day of its run and rests on the
  parser's reading, and no batch on base reads it already;
- each quote is in the wording the finding names, in the raw copy it names.

Commits that change no batch pass, and so do commits by a maintainer that only take batches out.
A batch that is merged can be changed in no other way.

It uses no model. It reads the commits as data, with git, and runs nothing of them. In ci.yml it
runs as the pull request has it, with a token that can only read, so its result there is advice;
a maintainer runs main's copy before a merge.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import findings
import github
import grant
from findings import ROOT
from github import Json

sys.path.insert(0, str(ROOT / "tools" / "schemas"))

import check_output
from evidence import StoreError

SCHEMA = ROOT / "schemas" / "finding-batch.schema.json"
# check-jsonschema 0.40.0, pinned by commit as the lint hooks pin it.
VALIDATOR = (
    "check-jsonschema@git+https://github.com/python-jsonschema/check-jsonschema"
    "@5cd68003238a7d47422b94d96a5fa492667cc92c"
)
FOLDER = "reviews/"
PATH = re.compile(r"reviews/(?P<country>[A-Z]{2})/(?P<claim>[1-9][0-9]*)\.json")
REGULAR = "100644"
LARGEST = 100_000


class RefusedError(ValueError):
    """A batch the check does not pass, with what is wrong with it."""


@dataclass(frozen=True)
class Author:
    """The account that opened the pull request."""

    account_id: int
    login: str


@dataclass(frozen=True)
class Change:
    """One file that the commits change: its mode after them, what happened to it, its path."""

    mode: str
    status: str
    path: str


def shown(text: str) -> str:
    """Return text with every character that could steer a terminal or a log made visible."""
    return "".join(c if c.isprintable() else repr(c)[1:-1] for c in text)


def git(*arguments: str) -> str:
    """Run git in the repository and return what it prints."""
    result = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, check=False)
    if result.returncode != 0:
        raise RefusedError(f"git {arguments[0]} failed: {result.stderr.decode(errors='replace')}")
    return result.stdout.decode("utf-8", errors="replace")


def changes(base: str, head: str) -> list[Change]:
    """Return every file that head changes from where it left base; a rename is two changes."""
    fields = git("diff", "--raw", "--no-renames", "-z", f"{base}...{head}").split("\0")[:-1]
    return [
        Change(meta.split()[1], meta.split()[4], path)
        for meta, path in zip(fields[::2], fields[1::2], strict=True)
    ]


def maintains(base: str, login: str) -> bool:
    """Say whether .github/CODEOWNERS on base names an account."""
    lines = git("show", f"{base}:.github/CODEOWNERS").splitlines()
    owners = {word for line in lines for word in line.split("#")[0].split()[1:]}
    return f"@{login}".lower() in {owner.lower() for owner in owners}


def added(base: str, head: str, author: Author) -> str | None:
    """Return the path of the one batch the commits add, or None where they need no check.

    Raises:
        RefusedError: they change a batch that is there, or anything beside the batch they add.
    """
    found = changes(base, head)
    batches = [c for c in found if c.path.startswith(FOLDER) and c.path.count("/") > 1]
    if not batches:
        return None
    if all(c.status == "D" for c in found) and maintains(base, author.login):
        return None
    if any(c.status != "A" for c in batches):
        raise RefusedError("a merged batch is not edited; only a maintainer takes one out")
    if len(found) != 1:
        raise RefusedError("it changes other files; a batch is a pull request of its own")
    change = found[0]
    if change.mode != REGULAR or not PATH.fullmatch(change.path):
        raise RefusedError("a batch is one plain file, reviews/<country>/<claim>.json")
    if git("ls-tree", base, "--", change.path):
        raise RefusedError(f"{change.path} is on main already")
    return change.path


def breaks(text: str) -> str:
    """Return how a batch breaks its schema, as check-jsonschema says it, or nothing."""
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "batch.json"
        file.write_text(text, encoding="utf-8")
        command = ("uvx", "--from", VALIDATOR, "check-jsonschema", "--schemafile", str(SCHEMA))
        result = subprocess.run([*command, str(file)], capture_output=True, text=True, check=False)
    return result.stdout + result.stderr if result.returncode else ""


def parsed(text: str) -> Json:
    """Return a batch, once it follows its contract.

    Raises:
        RefusedError: it does not.
    """
    try:
        batch: Any = check_output.parse(text)
    except ValueError as error:
        raise RefusedError(f"it is not valid JSON: {error}") from error
    if isinstance(batch, dict) and batch.get("read_at", "") is None:
        raise RefusedError(
            "read_at is null: write when you finished reading, in UTC, such as 2027-01-04T17:30:00Z"
        )
    if broken := breaks(text):
        raise RefusedError(f"it breaks contract finding-batch/1:\n{broken}")
    found: Json = batch
    return found


def merged(base: str) -> list[Json]:
    """Return the batches on base."""
    paths = git("ls-tree", "-r", "--name-only", base, "--", FOLDER).splitlines()
    return [json.loads(git("show", f"{base}:{path}")) for path in paths if PATH.fullmatch(path)]


def read_already(base: str) -> set[str]:
    """Return the ids of the findings that the batches on base answer."""
    return {reading["id"] for batch in merged(base) for reading in batch["findings"]}


def named_wrongly(batch: Json, path: str, author: Author) -> list[str]:
    """Say where a batch does not name its claim, its country or its account as it should."""
    match = PATH.fullmatch(path)
    problems = []
    if match is None or (batch["jurisdiction"], str(batch["claim"])) != match.groups():
        problems.append("its jurisdiction and claim are not those its path gives")
    if batch["account"] != {"account_id": author.account_id, "login": author.login}:
        problems.append(
            f"its account is not the one that opened the pull request, {author.login}, "
            f"number {author.account_id}"
        )
    return problems


def against_claim(batch: Json, issue: Json, held: grant.Grant | None) -> list[str]:
    """Say where a batch does not answer what its claim grants its account."""
    if held is None or not grant.stands(issue):
        return [f"claim #{batch['claim']} is not granted and open"]
    if issue["user"]["id"] != batch["account"]["account_id"]:
        return [f"claim #{batch['claim']} is another account's"]
    problems = []
    if batch["release"] != held.release:
        problems.append(f"the claim grants findings of {held.release}")
    ids = [reading["id"] for reading in batch["findings"]]
    if ids != sorted(set(ids)):
        problems.append("its findings are not sorted by id, each once")
    problems += [f"{id_} is missing" for id_ in sorted(set(held.ids) - set(ids))]
    problems += [f"{id_} is not in the claim" for id_ in sorted(set(ids) - set(held.ids))]
    return problems


def against_texts(readings: Iterable[Json], release: dict[str, Json], read: set[str]) -> list[str]:
    """Say which findings may not be read here, and which quotes are not in their wording."""
    problems = []
    for reading in readings:
        id_ = reading["id"]
        finding = release.get(id_)
        if finding is None:
            problems.append(f"{id_} is not in the release")
        elif not findings.offered(finding):
            problems.append(
                f"{id_} is not a current finding that rests on the parser's reading; "
                "others are not read in batches yet"
            )
        elif id_ in read:
            problems.append(f"{id_} is in a batch on main already")
        elif reading["quote"] is not None:
            wording = findings.matching_form(findings.wording(finding["texts"][0]) or "")
            quote = findings.matching_form(reading["quote"])
            if len(quote) < 20 or quote not in wording:  # noqa: PLR2004 (the contract's minimum)
                problems.append(f"{id_}: the quote is not in the wording that the finding names")
    return problems


def checked(base: str, head: str, author: Author) -> Json | None:
    """Return the batch that the commits add, once it passes; None where they add none.

    Raises:
        RefusedError: it does not pass.
    """
    path = added(base, head, author)
    if path is None:
        return None
    if int(git("cat-file", "-s", f"{head}:{path}")) > LARGEST:
        raise RefusedError(f"it is larger than {LARGEST} bytes")
    return passed(git("show", f"{head}:{path}"), path, base, author)


def checked_file(claim: int, base: str, author: Author) -> Json:
    """Return the batch of a claim as its file stands, committed or not, once it passes.

    Raises:
        RefusedError: it does not pass, or there is no such file.
    """
    found = sorted((ROOT / FOLDER).glob(f"*/{claim}.json"))
    if len(found) != 1:
        raise RefusedError(f"there is no one file reviews/<country>/{claim}.json; run new first")
    if found[0].stat().st_size > LARGEST:
        raise RefusedError(f"it is larger than {LARGEST} bytes")
    try:
        text = found[0].read_text(encoding="utf-8")
    except UnicodeDecodeError as error:
        raise RefusedError(f"it is not UTF-8: {error}") from error
    return passed(text, found[0].relative_to(ROOT).as_posix(), base, author)


def passed(text: str, path: str, base: str, author: Author) -> Json:
    """Return the batch that a file at path holds, once it passes.

    Raises:
        RefusedError: it does not pass.
    """
    batch = parsed(text)
    problems = named_wrongly(batch, path, author)
    if not problems:
        number = batch["claim"]
        held = grant.grant_of(github.listed(f"issues/{number}/comments"))
        problems = against_claim(batch, github.issue(number), held)
    if not problems:
        release = findings.of_release(batch["release"])
        problems = against_texts(batch["findings"], release, read_already(base))
    if problems:
        raise RefusedError("\n".join(problems))
    return batch


def quoted(wording: str) -> list[str]:
    """Return a wording as the quoted paragraphs of a texts file.

    The sign for what is left out is not the law's words, and is not quoted.
    """
    lines = filter(None, map(findings.matching_form, wording.split("\n")))
    return [line if line == findings.LEFT_OUT else f"> {shown(line)}" for line in lines]


def described(number: int, finding: Json) -> str:
    """Return a finding as its reader needs it: its statement, and each text with its law."""
    parts = [f"## {number}. {finding['id']}", finding["statement"]]
    for text in finding["texts"]:
        law = findings.law(text)
        parts.append(f"{text['role'].capitalize()}: {text['norm']}, {text['official_url']}")
        parts.append(f"Title: {shown(law.title)}")
        if text["role"] == "cited" and law.repealed is not None:
            parts.append(f"The publisher marks this law as repealed from {law.repealed}.")
            if law.acts or law.notes:
                records = [f"- {shown(record)}" for record in (*law.acts, *law.notes)]
                parts.append("What it records of the repeal, and in its opening notes:")
                parts.append("\n".join(records))
        wording = findings.marked(text)
        if wording is not None:
            parts += [f"The wording from {text['version']}:", *quoted(wording)]
        earlier = findings.before_repeal(text)
        if earlier is not None and earlier.text is None:
            said = "The publisher's copy holds no wording from before the repeal."
            page = findings.gazette(text)
            parts.append(f"{said} The law's original text: {page}" if page else said)
        elif earlier is not None:
            parts.append(
                f"Its last wording before the repeal, in force from {earlier.start} to the day "
                f"before {earlier.end}:"
            )
            parts += quoted(earlier.text or "")
        given = {text["version"], earlier.start if earlier else None}
        others = [day for day in findings.days(text) if day not in given]
        if text["role"] == "cited" and others:
            parts.append(f"Its other wordings are in force from: {', '.join(others)}.")
    return "\n\n".join(parts) + "\n"


def new(claim: int) -> None:
    """Write the file a claim's account fills in, and the texts to read."""
    issue = github.issue(claim)
    held = grant.grant_of(github.listed(f"issues/{claim}/comments"))
    if held is None or not grant.stands(issue):
        raise RefusedError(f"claim #{claim} is not granted and open")
    release = findings.of_release(held.release)
    country = held.ids[0].split(":")[0]
    batch = {
        "schema": "finding-batch/1",
        "claim": claim,
        "jurisdiction": country,
        "release": held.release,
        "account": {"account_id": issue["user"]["id"], "login": issue["user"]["login"]},
        "agent": None,
        "model": None,
        "read_at": None,
        "findings": [
            {"id": id_, "answer": None, "quote": None, "note": ""} for id_ in sorted(held.ids)
        ],
    }
    path = ROOT / FOLDER / country / f"{claim}.json"
    if path.exists():
        raise RefusedError(f"{path} exists; delete it to start again")
    texts = findings.CACHE / f"{claim}.md"
    texts.parent.mkdir(parents=True, exist_ok=True)
    described_ = [described(n, release[id_]) for n, id_ in enumerate(sorted(held.ids), 1)]
    texts.write_text("\n".join(described_), encoding="utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(batch, indent=2) + "\n", encoding="utf-8")
    print(f"Read {texts}, then answer in {path}")


def author_of(options: argparse.Namespace) -> Author:
    """Return the account the arguments name, or the one gh is logged in as."""
    if options.author_id:
        return Author(options.author_id, options.author)
    user = json.loads(github.gh("api", "user"))
    return Author(user["id"], user["login"])


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command the arguments name, and return the exit status."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("new").add_argument("claim", type=int)
    check = commands.add_parser("check")
    check.add_argument("claim", type=int, nargs="?")
    check.add_argument("--base", default="origin/main")
    check.add_argument("--head", default="HEAD")
    check.add_argument("--author-id", type=int)
    check.add_argument("--author")
    options = parser.parse_args(argv)
    try:
        if options.command == "new":
            new(options.claim)
            return 0
        author = author_of(options)
        if options.claim is None:
            batch = checked(options.base, options.head, author)
        else:
            batch = checked_file(options.claim, options.base, author)
    except (RefusedError, github.GitHubError, StoreError) as error:
        # Each line starts with a word of ours, so none is read as a workflow command.
        for line in str(error).splitlines():
            print(f"refused: {shown(line)}")
        return 1
    print("no batch to check" if batch is None else f"{len(batch['findings'])} answers pass")
    return 0


if __name__ == "__main__":
    sys.exit(main())
