"""Run this repository's checks: the unit tests, or every check at each commit.

Three ways to run it:

    python tools/ci/checks.py tests                 every unit test folder under tools/
    python tools/ci/checks.py e2e                   the audit of each fixture, end to end
    python tools/ci/checks.py replay --range A..B   the lint, the tests, the build and the
                                                    run end to end at each commit of a
                                                    range, in CI

The run end to end parses the invented fixture, fixtures/ZZ, checks it, proves
every finding and validates the three files, with tools/audit/run_audit.py; it
reads no network. It then checks that every launch check fired, and that the
files the run generates under Countries/ZZ are the ones committed. Where
contract 4's example says how it was made, in schemas/examples/example.toml,
the invented fixture runs with that date, audit commit and reviews, and the run
must write exactly the example's three files. Each other country with a
fixture and a configuration, such as fixtures/ES with Countries/ES/audit.toml,
is run after it, and its generated files are checked too; its checks need not
all fire. It runs step by step, as the publish workflow runs a country, with
its parse and its build in three shares and its proofs in two, so its files
must not depend on how the run is split. Validating needs check-jsonschema on
PATH.

The replay checks each commit out into a temporary worktree and runs the lint
(pre-commit), the unit tests and, where the commit has a lakefile.toml, the
Lean build there, then the run end to end where the commit has the audit run,
so that a commit that does not stand on its own fails. Each commit is checked
by its own checks: its run end to end is the one its own copy of this file
runs, as its lint, tests and build are its own, so a commit that changes how
the run is driven does not fail the commits before it. Above 30 commits it is
skipped with a notice. The rules are written out in docs/style.md.

Some unit tests read a file of the text mirror at the commit texts-pin.toml
names, which tools/pin/pinned.py fetches the first time into the folder
TEXTS_CACHE names. Unless it names one, every tree checked here, the
worktrees of a replay among them, shares .lake/texts of this checkout.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
LINT = ("uvx", "--python", "3.12", "pre-commit", "run", "--all-files", "--show-diff-on-failure")
BUILD = ("lake", "build", "--wfail")
REPLAY_LIMIT = 30
AUDIT = Path("tools/audit/run_audit.py")
CHECKS = Path("tools/ci/checks.py")
INVENTED = "ZZ"
EXAMPLE = Path("schemas/examples")
OUTPUTS = ("audit-summary.json", "faults.jsonl", "complexity.json")
FAULT_CHECKS = (
    "reference-to-repealed",
    "reference-to-nothing",
    "impossible-dates",
    "duplicate-numbering",
)
STATES = ("candidate", "confirmed", "withdrawn")
STEPWISE = (
    ("--step", "parse", "--shard", "1/3"),
    ("--step", "build", "--shard", "1/3"),
    ("--step", "parse", "--shard", "2/3"),
    ("--step", "build", "--shard", "2/3"),
    ("--step", "parse", "--shard", "3/3"),
    ("--step", "build", "--shard", "3/3"),
    ("--step", "join"),
    ("--step", "check"),
    ("--step", "prove", "--shard", "1/2"),
    ("--step", "prove", "--shard", "2/2"),
    ("--step", "validate"),
)

Runner = Callable[[Sequence[str], Path], bool]


def run(command: Sequence[str], folder: Path) -> bool:
    """Run one command in a folder, showing its output, and say whether it passed."""
    print(f"$ {' '.join(command)}", flush=True)
    return subprocess.run(list(command), cwd=folder, check=False).returncode == 0


def escape(text: str) -> str:
    """Return text made safe to print as the data of a GitHub workflow command."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def test_folders(root: Path) -> list[Path]:
    """Return every folder named tests under tools/ that holds a test module, in order."""
    folders = (path for path in (root / "tools").rglob("tests") if path.is_dir())
    return sorted(folder for folder in folders if any(folder.glob("test_*.py")))


def run_tests(root: Path, runner: Runner = run) -> bool:
    """Run each test folder under root with unittest and say whether all of them passed."""
    folders = test_folders(root)
    if not folders:
        print(f"no test folders under {root / 'tools'}", flush=True)
        return False
    results = [
        runner([sys.executable, "-m", "unittest", "discover", "-s", str(folder)], root)
        for folder in folders
    ]
    return all(results)


def made(item: dict[str, Any]) -> int:
    """Return how many findings a check made, from its entry in the summary's by_check.

    Its counts are of faults.jsonl; held_back, where the country holds the check back, counts the
    findings the run made and left out of it.
    """
    held = item.get("held_back") or {}
    return int(sum(item[state] + held.get(state, 0) for state in STATES))


def unfired(out: Path) -> list[str]:
    """Return a complaint for each launch check that found nothing in a run's files."""
    try:
        summary = json.loads((out / "audit-summary.json").read_text(encoding="utf-8"))
        complexity = json.loads((out / "complexity.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return [f"the run's files cannot be read: {error}"]
    found = {item["check"]: made(item) for item in summary["findings"]["by_check"]}
    problems = [f"{check} found nothing" for check in FAULT_CHECKS if not found.get(check)]
    norms = complexity["norms"]
    if not any(norm["reference_chain_depth"] > 1 for norm in norms):
        problems.append("reference-chain-depth found no chain longer than one step")
    if not any(norm["provisions_in_loops"] for norm in norms):
        problems.append("reference-chain-depth found no loop")
    return problems


def changes(root: Path, path: str) -> list[str]:
    """Return git's short status of every change under a path: an empty list if none."""
    status = git(root, "status", "--porcelain", "--untracked-files=all", "--", path)
    return status.splitlines()


def fixture_countries(root: Path) -> list[str]:
    """Return the countries to run end to end: the invented one, then each other with a fixture.

    A country has a fixture where fixtures/<country> and Countries/<country>/audit.toml exist.
    """
    configured = (path.parent.name for path in (root / "Countries").glob("*/audit.toml"))
    found = sorted(c for c in configured if c != INVENTED and (root / "fixtures" / c).is_dir())
    return [INVENTED, *found]


def example_options(root: Path) -> list[str]:
    """Return the options that remake contract 4's example, or none where it does not say how."""
    recipe = root / EXAMPLE / "example.toml"
    if not recipe.is_file():
        return []
    with recipe.open("rb") as file:
        made = tomllib.load(file)
    reviews = root / EXAMPLE / made["reviews"]
    return [
        "--date",
        made["date"],
        "--audit-commit",
        made["audit_commit"],
        "--reviews",
        str(reviews),
    ]


def same_bytes(a: Path, b: Path) -> bool:
    """Say whether two files hold the same bytes; a missing file is never the same."""
    try:
        return a.read_bytes() == b.read_bytes()
    except OSError:
        return False


def example_differences(root: Path, out: Path) -> list[str]:
    """Return a complaint for each file of the example that a run did not write the same."""
    return [
        f"{EXAMPLE / name} is not what the run writes; copy the run's file there"
        for name in OUTPUTS
        if not same_bytes(out / name, root / EXAMPLE / name)
    ]


def run_fixture(root: Path, country: str, runner: Runner) -> list[str]:
    """Run one country's fixture end to end; return what is wrong with what it found and wrote.

    The invented collection runs in one command; every other runs step by step, with its parse,
    its build and its proofs in shares. Every launch check must fire on the invented collection
    only, and its run must remake contract 4's example where the example says how it was made.
    """
    options = example_options(root) if country == INVENTED else []
    steps: Sequence[Sequence[str]] = [()] if country == INVENTED else STEPWISE
    with tempfile.TemporaryDirectory(prefix="audit-") as folder:
        out = Path(folder)
        command = (sys.executable, str(AUDIT), country, "--fixture", f"fixtures/{country}")
        for step in steps:
            if not runner([*command, *options, "--out", str(out), *step], root):
                return [f"the run of {country} failed"]
        problems = unfired(out) if country == INVENTED else []
        if options:
            problems += example_differences(root, out)
    generated = changes(root, f"Countries/{country}")
    if generated:
        problems.append(f"the run of {country} changed generated files; commit what it writes:")
        problems.extend(f"  {line}" for line in generated)
    return problems


def end_to_end(root: Path, runner: Runner = run) -> bool:
    """Run each fixture end to end, and check what it found and what it wrote."""
    problems = [
        p for country in fixture_countries(root) for p in run_fixture(root, country, runner)
    ]
    for problem in problems:
        print(problem, flush=True)
    return not problems


def check_tree(root: Path, runner: Runner = run) -> dict[str, bool]:
    """Run the lint, the tests and, where there is Lean, the build; return each result.

    Where the tree has the audit run, each fixture is then run end to end, by the tree's own copy
    of this file.
    """
    results = {"lint": runner(LINT, root), "tests": run_tests(root, runner)}
    if (root / "lakefile.toml").is_file():
        results["build"] = runner(BUILD, root)
        if (root / AUDIT).is_file():
            results["end to end"] = runner((sys.executable, str(CHECKS), "e2e"), root)
    return results


def git(repository: Path, *arguments: str) -> str:
    """Run git in a repository and return what it prints."""
    return subprocess.run(
        ["git", *arguments],
        cwd=repository,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    ).stdout


def check_commit(repository: Path, commit: str, runner: Runner) -> dict[str, bool]:
    """Check one commit in a temporary worktree of its own and return each result."""
    with tempfile.TemporaryDirectory(prefix="replay-") as folder:
        tree = Path(folder) / "tree"
        git(repository, "worktree", "add", "--detach", "--quiet", str(tree), commit)
        try:
            return check_tree(tree, runner)
        finally:
            git(repository, "worktree", "remove", "--force", str(tree))


def replay(
    revisions: str,
    repository: Path = ROOT,
    runner: Runner = run,
    limit: int = REPLAY_LIMIT,
) -> int:
    """Check every commit of a range on its own and return the exit status."""
    commits = git(repository, "rev-list", "--reverse", revisions).split()
    if not commits:
        print(f"The range {revisions} holds no commits.")
        return 0
    if len(commits) > limit:
        print(
            f"::notice title=Replay skipped::The range holds {len(commits)} commits, more than "
            f"{limit}, so its commits were not checked one at a time. Split the pull request "
            "to have them checked.",
            flush=True,
        )
        return 0
    failed: list[str] = []
    for commit in commits:
        title = f"{commit[:12]} {git(repository, 'log', '-n', '1', '--format=%s', commit).strip()}"
        print(f"::group::{escape(title)}", flush=True)
        results = check_commit(repository, commit, runner)
        print("::endgroup::", flush=True)
        verdict = ", ".join(
            f"{name} {'passed' if ok else 'FAILED'}" for name, ok in results.items()
        )
        print(f"{title}: {verdict}", flush=True)
        if not all(results.values()):
            failed.append(title)
            print(f"::error title=A commit does not pass on its own::{escape(title)}", flush=True)
    if failed:
        print(f"{len(failed)} of {len(commits)} commits do not pass on their own.")
        return 1
    print(f"All {len(commits)} commits pass on their own.")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the command named on the command line and return the exit status."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("tests", help="run every unit test folder under tools/")
    commands.add_parser("e2e", help="run the audit of each fixture, end to end")
    replay_command = commands.add_parser("replay", help="check each commit of a range")
    replay_command.add_argument(
        "--range", dest="revisions", required=True, help="a git revision range, such as A..B"
    )
    arguments = parser.parse_args(argv)
    os.environ["TEXTS_CACHE"] = os.environ.get("TEXTS_CACHE") or str(ROOT / ".lake" / "texts")
    if arguments.command == "tests":
        return 0 if run_tests(ROOT) else 1
    if arguments.command == "e2e":
        return 0 if end_to_end(ROOT) else 1
    return replay(arguments.revisions)


if __name__ == "__main__":
    sys.exit(main())
