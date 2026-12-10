"""Run this repository's checks: the unit tests, or every check at each commit.

Two ways to run it:

    python tools/ci/checks.py tests                 every unit test folder under tools/
    python tools/ci/checks.py replay --range A..B   the lint, the tests and the build at
                                                    each commit of a range, in CI

The replay checks each commit out into a temporary worktree and runs the lint
(pre-commit), the unit tests and, where the commit has a lakefile.toml, the
Lean build there, so that a commit that does not stand on its own fails. Above
30 commits it is skipped with a notice. The rules are written out in
docs/style.md.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LINT = ("uvx", "--python", "3.12", "pre-commit", "run", "--all-files", "--show-diff-on-failure")
BUILD = ("lake", "build", "--wfail")
REPLAY_LIMIT = 30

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


def check_tree(root: Path, runner: Runner = run) -> dict[str, bool]:
    """Run the lint, the tests and, where there is Lean, the build; return each result."""
    results = {"lint": runner(LINT, root), "tests": run_tests(root, runner)}
    if (root / "lakefile.toml").is_file():
        results["build"] = runner(BUILD, root)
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
    replay_command = commands.add_parser("replay", help="check each commit of a range")
    replay_command.add_argument(
        "--range", dest="revisions", required=True, help="a git revision range, such as A..B"
    )
    arguments = parser.parse_args(argv)
    if arguments.command == "tests":
        return 0 if run_tests(ROOT) else 1
    return replay(arguments.revisions)


if __name__ == "__main__":
    sys.exit(main())
