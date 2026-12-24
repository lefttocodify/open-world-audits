"""Check the three files an audit run publishes against contract 4.

    python tools/schemas/check_output.py <folder>...

Each folder holds audit-summary.json, faults.jsonl and complexity.json, as one
audit run writes them; schemas/examples/ holds a made-up set. Each JSON file,
and each line of faults.jsonl, is validated against its schema with
check-jsonschema, which must be on PATH: the pre-commit hook installs it.
Then come the rules a JSON Schema cannot state: each finding's id follows from
its check and its texts, ids and norms are unique and sorted, the summary's
counts match the findings and the norms, a check held back counts each of its
findings by the day of the run, faults.jsonl holds none of them, and the three
files describe one run. The contract is written out in schemas/README.md.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, NoReturn

SCHEMAS = Path(__file__).resolve().parents[2] / "schemas"
SUMMARY = "audit-summary.json"
FAULTS = "faults.jsonl"
COMPLEXITY = "complexity.json"
SCHEMA_FILES = {
    SUMMARY: "audit-summary.schema.json",
    FAULTS: "finding.schema.json",
    COMPLEXITY: "complexity.schema.json",
}
FAULT_CHECKS = (
    "reference-to-repealed",
    "reference-to-nothing",
    "impossible-dates",
    "duplicate-numbering",
)
STATES = ("candidate", "confirmed", "withdrawn")
# The check whose findings say how they stand on the day of the run, and what they can say.
DATED_CHECK = "reference-to-repealed"
RUN_DATE_VALUES = ("current", "past", "future")
KEY_FIELDS = ("role", "jurisdiction", "norm", "provision", "version", "language")
ID_HEX_DIGITS = 16
# Files given to one check-jsonschema call, to stay well inside the limit on a command's length.
BATCH = 1000

Json = dict[str, Any]
Validator = Callable[[Path, list[Path]], list[str]]


def key_lines(texts: Iterable[Json]) -> list[str]:
    """Return one line per text: its key fields joined by tabs, sorted by code point.

    The key fields are the role, jurisdiction, norm, provision, version and
    language, with an empty field for a null. None of them can hold a tab or a
    line break, so the lines cannot be misread.
    """
    return sorted("\t".join(text[field] or "" for field in KEY_FIELDS) for text in texts)


def finding_key(check: str, texts: Iterable[Json]) -> str:
    """Return the text a finding's id is hashed from: the check, then one line per text.

    The lines are sorted, so the order of the texts does not matter.
    """
    return "\n".join([check, *key_lines(texts)])


def finding_id(finding: Json) -> str:
    """Return the id a finding must carry: jurisdiction, check and a hash of its key."""
    key = finding_key(finding["check"], finding["texts"])
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:ID_HEX_DIGITS]
    return f"{finding['jurisdiction']}:{finding['check']}:{digest}"


def unique_keys(pairs: list[tuple[str, Any]]) -> Json:
    """Build a JSON object, refusing a key that appears twice."""
    counts = Counter(key for key, _ in pairs)
    repeated = sorted(key for key, count in counts.items() if count > 1)
    if repeated:
        message = f"a key appears twice: {', '.join(repeated)}"
        raise ValueError(message)
    return dict(pairs)


def refuse_constant(name: str) -> NoReturn:
    """Refuse NaN and the infinities, which JSON does not have."""
    message = f"{name} is not a JSON value"
    raise ValueError(message)


def parse(text: str) -> Json:
    """Parse one JSON object strictly: no repeated key, no NaN and no infinity."""
    value = json.loads(text, object_pairs_hook=unique_keys, parse_constant=refuse_constant)
    if not isinstance(value, dict):
        message = "not a JSON object"
        raise ValueError(message)
    return value


def split_lines(path: Path, text: str) -> tuple[list[str], list[str]]:
    """Return the lines of a JSON Lines file and what is wrong with its layout."""
    if not text:
        return [], []
    problems = []
    if text.endswith("\n"):
        text = text[:-1]
    else:
        problems.append(f"{path}: the last line does not end with a line break")
    lines = text.split("\n")
    problems += [
        f"{path}:{n}: an empty line" for n, line in enumerate(lines, 1) if not line.strip()
    ]
    return lines, problems


def check_jsonschema(schema: Path, instances: list[Path]) -> list[str]:
    """Validate files against a schema with check-jsonschema and return its complaints."""
    command = ["check-jsonschema", "--schemafile", str(schema), *map(str, instances)]
    try:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    except FileNotFoundError:
        return ["check-jsonschema is not on PATH; run this check through pre-commit"]
    if result.returncode == 0:
        return []
    output = [line.strip() for line in (result.stdout + result.stderr).splitlines()]
    return [line for line in output if line] or [f"check-jsonschema exited {result.returncode}"]


def validate_lines(path: Path, lines: list[str], validate: Validator) -> list[str]:
    """Validate each line of a JSON Lines file against the finding schema."""
    if not lines:
        return []
    with tempfile.TemporaryDirectory() as folder:
        files = [Path(folder) / f"line-{n}.json" for n in range(1, len(lines) + 1)]
        for file, line in zip(files, lines, strict=True):
            file.write_text(line + "\n", encoding="utf-8")
        schema = SCHEMAS / SCHEMA_FILES[FAULTS]
        problems = []
        for start in range(0, len(files), BATCH):
            problems += validate(schema, files[start : start + BATCH])
    for n, file in enumerate(files, 1):
        problems = [problem.replace(str(file), f"{path}:{n}") for problem in problems]
    return problems


def read_folder(folder: Path) -> tuple[dict[str, Json], list[str], list[str]]:
    """Read one run's files: the two JSON documents, the lines of findings, the problems."""
    documents: dict[str, Json] = {}
    lines: list[str] = []
    problems: list[str] = []
    for name in (SUMMARY, FAULTS, COMPLEXITY):
        path = folder / name
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as error:
            problems.append(f"{path}: cannot be read as UTF-8 text: {error}")
            continue
        if name == FAULTS:
            lines, layout = split_lines(path, text)
            problems += layout
            continue
        try:
            documents[name] = parse(text)
        except ValueError as error:
            problems.append(f"{path}: not valid JSON: {error}")
    return documents, lines, problems


def tally(findings: list[Json]) -> Json:
    """Return the counts a summary must give for a list of findings, but for held_back."""
    states = Counter(finding["state"] for finding in findings)
    by_check = []
    for check in FAULT_CHECKS:
        mine = [finding for finding in findings if finding["check"] == check]
        counts = Counter(finding["state"] for finding in mine)
        dated = Counter(finding["on_run_date"] for finding in mine)
        by_check.append(
            {"check": check}
            | {state: counts[state] for state in STATES}
            | {
                "on_run_date": {value: dated[value] for value in RUN_DATE_VALUES}
                if check == DATED_CHECK
                else None
            }
        )
    return {
        "total": len(findings),
        "by_state": {state: states[state] for state in STATES},
        "by_check": by_check,
    }


def check_held_back(path: Path, by_check: list[Json]) -> list[str]:
    """Return what is wrong with the counts of checks held back, whose findings no file holds."""
    problems = []
    for item in by_check:
        held = item["held_back"]
        if not held:
            continue
        dated, check = held["on_run_date"], item["check"]
        if check != DATED_CHECK:
            if dated is not None:
                problems.append(f"{path}: {check} held back has counts by the day of the run")
        elif dated is None or sum(dated.values()) != sum(held[state] for state in STATES):
            problems.append(f"{path}: {check} held back does not count each finding by the day")
    return problems


def check_findings(path: Path, findings: list[Json]) -> list[str]:
    """Return what breaks the rules on ids and texts in a list of findings."""
    problems = []
    for n, finding in enumerate(findings, 1):
        expected = finding_id(finding)
        if finding["id"] != expected:
            problems.append(f"{path}:{n}: the id is {finding['id']}; its texts give {expected}")
        texts = finding["texts"]
        lines = key_lines(texts)
        if len(set(lines)) != len(lines):
            problems.append(f"{path}:{n}: a text appears twice")
        if (
            finding["check"] == "duplicate-numbering"
            and len({(text["norm"], text["version"]) for text in texts}) != 1
        ):
            problems.append(f"{path}:{n}: duplicate numbering needs one norm in one version")
    ids = [finding["id"] for finding in findings]
    repeated = sorted(id_ for id_, count in Counter(ids).items() if count > 1)
    if repeated:
        problems.append(f"{path}: an id appears more than once: {', '.join(repeated)}")
    if ids != sorted(ids):
        problems.append(f"{path}: the lines are not sorted by id")
    return problems


def check_norms(path: Path, norms: list[Json]) -> list[str]:
    """Return what breaks the rules on the list of norms in complexity.json."""
    problems = []
    names = [norm["norm"] for norm in norms]
    repeated = sorted(name for name, count in Counter(names).items() if count > 1)
    if repeated:
        problems.append(f"{path}: a norm appears more than once: {', '.join(repeated)}")
    if names != sorted(names):
        problems.append(f"{path}: the norms are not sorted by norm")
    for norm in norms:
        if norm["provisions_in_loops"] > norm["provisions"]:
            problems.append(f"{path}: {norm['norm']} has more provisions in loops than provisions")
    return problems


def check_run(folder: Path, summary: Json, findings: list[Json], complexity: Json) -> list[str]:
    """Return what breaks the rules that tie the three files of one run together."""
    problems = check_findings(folder / FAULTS, findings)
    problems += check_norms(folder / COMPLEXITY, complexity["norms"])
    jurisdiction = summary["jurisdiction"]
    if complexity["jurisdiction"] != jurisdiction:
        problems.append(f"{folder / COMPLEXITY}: the jurisdiction is not {jurisdiction}")
    if complexity["run"] != summary["run"]:
        problems.append(f"{folder / COMPLEXITY}: the run differs from the one in {SUMMARY}")
    for n, finding in enumerate(findings, 1):
        if finding["jurisdiction"] != jurisdiction:
            problems.append(f"{folder / FAULTS}:{n}: the jurisdiction is not {jurisdiction}")
    expected = tally(findings)
    counted = summary["findings"] | {
        "by_check": [
            {key: value for key, value in item.items() if key != "held_back"}
            for item in summary["findings"]["by_check"]
        ]
    }
    for key, value in expected.items():
        if counted[key] != value:
            problems.append(f"{folder / SUMMARY}: findings.{key} does not match {FAULTS}")
    problems += check_held_back(folder / SUMMARY, summary["findings"]["by_check"])
    held = {item["check"] for item in summary["findings"]["by_check"] if item["held_back"]}
    for n, finding in enumerate(findings, 1):
        if finding["check"] in held:
            problems.append(
                f"{folder / FAULTS}:{n}: a finding of {finding['check']}, which is held back"
            )
    collection = summary["collection"]
    if collection["norms_parsed"] > collection["norms"]:
        problems.append(f"{folder / SUMMARY}: more norms parsed than the collection holds")
    if len(complexity["norms"]) != collection["norms_parsed"]:
        problems.append(f"{folder / COMPLEXITY}: not one entry per norm parsed")
    if sum(norm["provisions"] for norm in complexity["norms"]) != collection["provisions_parsed"]:
        problems.append(f"{folder / COMPLEXITY}: the provisions do not add up to the summary's")
    return problems


def check_folder(folder: Path, validate: Validator = check_jsonschema) -> list[str]:
    """Return every problem found in the three files of one audit run."""
    documents, lines, problems = read_folder(folder)
    findings: list[Json] = []
    for n, line in enumerate(lines, 1):
        if not line.strip():
            continue
        try:
            findings.append(parse(line))
        except ValueError as error:
            problems.append(f"{folder / FAULTS}:{n}: not valid JSON: {error}")
    if problems:
        return problems
    for name in (SUMMARY, COMPLEXITY):
        problems += validate(SCHEMAS / SCHEMA_FILES[name], [folder / name])
    problems += validate_lines(folder / FAULTS, lines, validate)
    if problems:
        return problems
    return check_run(folder, documents[SUMMARY], findings, documents[COMPLEXITY])


def main(argv: list[str] | None = None) -> int:
    """Check each folder named on the command line and return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folders", nargs="+", type=Path, help="folders holding one run's files")
    arguments = parser.parse_args(argv)
    problems = [problem for folder in arguments.folders for problem in check_folder(folder)]
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
