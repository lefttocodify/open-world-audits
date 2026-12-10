"""Tests for the check runner and the replay of a branch, one commit at a time."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import checks

GIT_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Ada Example",
    "GIT_AUTHOR_EMAIL": "ada@example.org",
    "GIT_COMMITTER_NAME": "Ada Example",
    "GIT_COMMITTER_EMAIL": "ada@example.org",
}


class Recorder:
    """A runner that records each command, and fails in a folder holding a file named BROKEN."""

    def __init__(self) -> None:
        self.calls: list[tuple[tuple[str, ...], Path]] = []

    def __call__(self, command: Sequence[str], folder: Path) -> bool:
        self.calls.append((tuple(command), folder))
        return not (folder / "BROKEN").exists()

    def commands(self) -> list[tuple[str, ...]]:
        return [command for command, _ in self.calls]


def write(path: Path, text: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class TestFolders(unittest.TestCase):
    def test_finds_only_folders_that_hold_test_modules(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "tools/a/tests/test_a.py")
            write(root / "tools/b/tests/notes.txt")
            write(root / "tools/c/deep/tests/test_c.py")
            write(root / "elsewhere/tests/test_d.py")
            found = checks.test_folders(root)
            self.assertEqual(found, [root / "tools/a/tests", root / "tools/c/deep/tests"])


class RunTests(unittest.TestCase):
    def test_no_test_folders_is_a_failure(self) -> None:
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(checks.run_tests(Path(folder), Recorder()))

    def test_runs_unittest_in_each_folder(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "tools/a/tests/test_a.py")
            write(root / "tools/b/tests/test_b.py")
            recorder = Recorder()
            self.assertTrue(checks.run_tests(root, recorder))
            expected = [
                (sys.executable, "-m", "unittest", "discover", "-s", str(root / f"tools/{x}/tests"))
                for x in ("a", "b")
            ]
            self.assertEqual(recorder.commands(), expected)


def summary(found: dict[str, int], depth: int = 2, loops: int = 2) -> dict[str, str]:
    """Return the two documents of a run's files that say what the run found."""
    by_check = [
        {"check": check, "candidate": count, "confirmed": 0, "withdrawn": 0}
        for check, count in found.items()
    ]
    norm = {"reference_chain_depth": depth, "provisions_in_loops": loops}
    return {
        "audit-summary.json": json.dumps({"findings": {"by_check": by_check}}),
        "complexity.json": json.dumps({"norms": [norm]}),
    }


EVERY_CHECK = dict.fromkeys(checks.FAULT_CHECKS, 1)


class Fired(unittest.TestCase):
    def check(self, documents: dict[str, str]) -> list[str]:
        with tempfile.TemporaryDirectory() as folder:
            for name, text in documents.items():
                write(Path(folder) / name, text)
            return checks.unfired(Path(folder))

    def test_every_check_fired(self) -> None:
        self.assertEqual(self.check(summary(EVERY_CHECK)), [])

    def test_a_check_held_back_fired_if_it_made_findings(self) -> None:
        documents = summary(EVERY_CHECK | {"impossible-dates": 0})
        data = json.loads(documents["audit-summary.json"])
        held = {"reason": "Not yet shown.", "candidate": 2, "confirmed": 0, "withdrawn": 0}
        data["findings"]["by_check"][2]["held_back"] = held
        documents["audit-summary.json"] = json.dumps(data)
        self.assertEqual(self.check(documents), [])

    def test_names_each_check_that_found_nothing(self) -> None:
        found = EVERY_CHECK | {"impossible-dates": 0}
        self.assertEqual(
            self.check(summary(found, 1, 0)),
            [
                "impossible-dates found nothing",
                "reference-chain-depth found no chain longer than one step",
                "reference-chain-depth found no loop",
            ],
        )


class EndToEnd(unittest.TestCase):
    """The run end to end, with a runner that writes what a run would."""

    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, GIT_ENVIRONMENT)
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        write(self.root / "Countries/ZZ/Collection.lean", "-- generated\n")
        for command in (["init", "-q"], ["add", "--all"], ["commit", "-q", "-m", "start"]):
            subprocess.run(["git", *command], cwd=self.root, check=True, capture_output=True)

    def runner(self, found: dict[str, int], change: str = "", fails: str = "") -> checks.Runner:
        """Return a runner that writes what a run of each country would.

        Every country but the invented one finds nothing. The run of the country named by change
        writes a generated file that is not committed; that of the country named by fails fails.
        """

        def run(command: Sequence[str], folder: Path) -> bool:
            country = command[2]
            out = Path(command[command.index("--out") + 1])
            if country == checks.INVENTED:
                documents = summary(found)
            else:
                documents = summary(dict.fromkeys(found, 0), 1, 0)
            for name, text in (documents | {"faults.jsonl": ""}).items():
                write(out / name, text)
            if change == country:
                write(folder / f"Countries/{country}/Norms/{country}_A_1.lean", "-- new\n")
            return fails != country

        return run

    def add_country(self, country: str) -> None:
        """Commit a fixture and a configuration of the audit of one more country."""
        write(self.root / f"Countries/{country}/audit.toml", f'jurisdiction = "{country}"\n')
        write(self.root / f"fixtures/{country}/entries.jsonl")
        for command in (["add", "--all"], ["commit", "-q", "-m", country]):
            subprocess.run(["git", *command], cwd=self.root, check=True, capture_output=True)

    def end_to_end(self, runner: checks.Runner) -> tuple[bool, str]:
        with contextlib.redirect_stdout(io.StringIO()) as output:
            passed = checks.end_to_end(self.root, runner)
        return passed, output.getvalue()

    def test_passes_when_every_check_fires_and_nothing_changed(self) -> None:
        self.assertEqual(self.end_to_end(self.runner(EVERY_CHECK)), (True, ""))

    def test_runs_the_invented_fixture_through_the_audit(self) -> None:
        recorder = Recorder()
        self.assertFalse(checks.end_to_end(self.root, recorder))
        [(command, folder)] = recorder.calls
        self.assertEqual(folder, self.root)
        self.assertEqual(command[1:5], (str(checks.AUDIT), "ZZ", "--fixture", "fixtures/ZZ"))
        self.assertNotIn("--evidence-address", command)
        self.assertNotIn("--step", command)

    def test_fails_when_a_check_finds_nothing(self) -> None:
        passed, output = self.end_to_end(self.runner(EVERY_CHECK | {"duplicate-numbering": 0}))
        self.assertFalse(passed)
        self.assertIn("duplicate-numbering found nothing", output)

    def test_fails_when_the_generated_files_are_not_the_committed_ones(self) -> None:
        passed, output = self.end_to_end(self.runner(EVERY_CHECK, change="ZZ"))
        self.assertFalse(passed)
        self.assertIn("?? Countries/ZZ/Norms/ZZ_A_1.lean", output)

    def add_example(self, faults: str = "") -> None:
        """Commit contract 4's example, made from the invented fixture, and how it was made."""
        example = self.root / checks.EXAMPLE
        for name, text in (summary(EVERY_CHECK) | {"faults.jsonl": faults}).items():
            write(example / name, text)
        write(example / "reviews.jsonl")
        write(
            example / "example.toml",
            'date = "2026-12-09"\naudit_commit = "' + "a" * 40 + '"\nreviews = "reviews.jsonl"\n',
        )
        for command in (["add", "--all"], ["commit", "-q", "-m", "example"]):
            subprocess.run(["git", *command], cwd=self.root, check=True, capture_output=True)

    def test_remakes_the_example_as_it_says_it_was_made(self) -> None:
        self.add_example()
        recorder = Recorder()
        with contextlib.redirect_stdout(io.StringIO()):
            checks.end_to_end(self.root, recorder)
        [(command, _)] = recorder.calls
        reviews = str(self.root / checks.EXAMPLE / "reviews.jsonl")
        self.assertEqual(
            command[5:11],
            ("--date", "2026-12-09", "--audit-commit", "a" * 40, "--reviews", reviews),
        )
        self.assertEqual(self.end_to_end(self.runner(EVERY_CHECK)), (True, ""))

    def test_fails_when_the_example_is_not_what_the_run_writes(self) -> None:
        self.add_example(faults="{}\n")
        passed, output = self.end_to_end(self.runner(EVERY_CHECK))
        self.assertFalse(passed)
        self.assertEqual(
            output,
            "schemas/examples/faults.jsonl is not what the run writes; copy the run's file there\n",
        )

    def test_runs_each_country_with_a_fixture_after_the_invented_one(self) -> None:
        self.add_country("ES")
        write(self.root / "fixtures/FR/entries.jsonl")
        write(self.root / "Countries/DE/audit.toml")
        recorder = Recorder()
        with contextlib.redirect_stdout(io.StringIO()):
            checks.end_to_end(self.root, recorder)
        commands = recorder.commands()
        spain = [("ES", "--fixture", "fixtures/ES")] * len(checks.STEPWISE)
        self.assertEqual(
            [command[2:5] for command in commands], [("ZZ", "--fixture", "fixtures/ZZ"), *spain]
        )
        self.assertEqual([command[7:] for command in commands[1:]], list(checks.STEPWISE))

    def test_a_country_need_not_fire_every_check(self) -> None:
        self.add_country("ES")
        self.assertEqual(self.end_to_end(self.runner(EVERY_CHECK)), (True, ""))

    def test_a_country_must_commit_what_its_run_writes(self) -> None:
        self.add_country("ES")
        passed, output = self.end_to_end(self.runner(EVERY_CHECK, change="ES"))
        self.assertFalse(passed)
        self.assertIn("the run of ES changed generated files", output)
        self.assertIn("?? Countries/ES/Norms/ES_A_1.lean", output)

    def test_a_failed_run_fails_and_the_next_country_still_runs(self) -> None:
        self.add_country("ES")
        passed, output = self.end_to_end(self.runner(EVERY_CHECK, change="ES", fails="ZZ"))
        self.assertFalse(passed)
        self.assertTrue(output.startswith("the run of ZZ failed\n"))
        self.assertIn("the run of ES changed generated files", output)


class CheckTree(unittest.TestCase):
    def test_runs_the_trees_own_end_to_end_where_there_is_the_audit_run(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "tools/a/tests/test_a.py")
            write(root / "lakefile.toml")
            write(root / checks.AUDIT)
            recorder = Recorder()
            with mock.patch.object(checks, "end_to_end") as end_to_end:
                results = checks.check_tree(root, recorder)
            self.assertEqual(set(results), {"lint", "tests", "build", "end to end"})
            self.assertTrue(all(results.values()))
            own = (sys.executable, str(checks.CHECKS), "e2e")
            self.assertEqual(recorder.calls[-1], (own, root))
            end_to_end.assert_not_called()

    def test_a_failing_end_to_end_of_the_tree_fails(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "tools/a/tests/test_a.py")
            write(root / "lakefile.toml")
            write(root / checks.AUDIT)
            own = (sys.executable, str(checks.CHECKS), "e2e")

            def runner(command: Sequence[str], folder: Path) -> bool:
                return tuple(command) != own

            results = checks.check_tree(root, runner)
            self.assertTrue(results["build"])
            self.assertFalse(results["end to end"])

    def test_builds_only_where_there_is_a_lakefile(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            write(root / "tools/a/tests/test_a.py")
            self.assertEqual(set(checks.check_tree(root, Recorder())), {"lint", "tests"})
            write(root / "lakefile.toml")
            recorder = Recorder()
            self.assertEqual(set(checks.check_tree(root, recorder)), {"lint", "tests", "build"})
            self.assertEqual(recorder.commands()[0], checks.LINT)
            self.assertEqual(recorder.commands()[-1], checks.BUILD)


class Run(unittest.TestCase):
    def test_reports_the_exit_status(self) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(checks.run([sys.executable, "-c", "pass"], Path.cwd()))
            self.assertFalse(checks.run([sys.executable, "-c", "raise SystemExit(3)"], Path.cwd()))

    def test_escape_keeps_workflow_commands_on_one_line(self) -> None:
        self.assertEqual(checks.escape("50% done\r\nnext"), "50%25 done%0D%0Anext")

    def test_every_tree_shares_one_cache_of_the_mirror(self) -> None:
        def cache(configured: str) -> str:
            with (
                mock.patch.dict(os.environ, {"TEXTS_CACHE": configured}),
                mock.patch.object(checks, "run_tests", return_value=True),
            ):
                self.assertEqual(checks.main(["tests"]), 0)
                return os.environ["TEXTS_CACHE"]

        self.assertEqual(cache(""), str(checks.ROOT / ".lake" / "texts"))
        self.assertEqual(cache("/srv/cache"), "/srv/cache")


class Replay(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, GIT_ENVIRONMENT)
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repository = Path(folder.name) / "repository"
        self.repository.mkdir()
        self.git("init", "-q")
        self.base = self.commit("tools/a/tests/test_a.py", "start")
        self.first = self.commit("tools/a/tests/test_more.py", "add tests")
        self.second = self.commit("lakefile.toml", "add a lakefile")
        self.third = self.commit("BROKEN", "break the build")

    def git(self, *arguments: str) -> str:
        return subprocess.run(
            ["git", *arguments],
            cwd=self.repository,
            check=True,
            capture_output=True,
            text=True,
        ).stdout.strip()

    def commit(self, name: str, subject: str) -> str:
        write(self.repository / name)
        self.git("add", "--all")
        self.git("commit", "-q", "--no-verify", "-m", subject)
        return self.git("rev-parse", "HEAD")

    def replay(self, revisions: str, limit: int = checks.REPLAY_LIMIT) -> tuple[int, str, Recorder]:
        recorder = Recorder()
        with contextlib.redirect_stdout(io.StringIO()) as output:
            status = checks.replay(revisions, self.repository, recorder, limit)
        return status, output.getvalue(), recorder

    def test_checks_each_commit_in_its_own_worktree(self) -> None:
        status, output, recorder = self.replay(f"{self.base}..{self.second}")
        self.assertEqual(status, 0)
        self.assertIn("All 2 commits pass on their own.", output)
        lints = [folder for command, folder in recorder.calls if command == checks.LINT]
        builds = [folder for command, folder in recorder.calls if command == checks.BUILD]
        self.assertEqual(len(lints), 2)
        self.assertNotEqual(lints[0], lints[1])
        self.assertEqual(len(builds), 1)
        self.assertNotEqual(lints[0], self.repository)

    def test_a_failing_commit_fails_the_replay(self) -> None:
        status, output, _ = self.replay(f"{self.base}..{self.third}")
        self.assertEqual(status, 1)
        self.assertIn("1 of 3 commits do not pass on their own.", output)
        self.assertIn(f"::error title=A commit does not pass on its own::{self.third[:12]}", output)

    def test_worktrees_are_removed(self) -> None:
        self.replay(f"{self.base}..{self.third}")
        self.assertEqual(len(self.git("worktree", "list").splitlines()), 1)

    def test_an_empty_range_passes(self) -> None:
        status, output, recorder = self.replay(f"{self.third}..{self.third}")
        self.assertEqual(status, 0)
        self.assertIn("holds no commits", output)
        self.assertEqual(recorder.calls, [])

    def test_skips_with_a_notice_above_the_limit(self) -> None:
        status, output, recorder = self.replay(f"{self.base}..{self.third}", limit=2)
        self.assertEqual(status, 0)
        self.assertIn("::notice title=Replay skipped::The range holds 3 commits", output)
        self.assertEqual(recorder.calls, [])


if __name__ == "__main__":
    unittest.main()
