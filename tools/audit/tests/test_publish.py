"""Tests for the plan and the releases of the scheduled audit, with gh replaced by a fake."""

from __future__ import annotations

import contextlib
import datetime
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import publish

ROOT = Path(__file__).resolve().parents[3]
EXAMPLE = ROOT / "schemas" / "examples"
REPO = "lefttocodify/open-world-audits"
ADDRESS = "https://evidence.lefttocodify.com/sha256/"


def quietly[T](function: Callable[..., T], *args: object) -> tuple[T, str]:
    """Call a function, and return what it returns and what it printed."""
    printed = io.StringIO()
    with contextlib.redirect_stdout(printed):
        result = function(*args)
    return result, printed.getvalue()


class Plan(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for country in ("ES", "ZZ"):
            config = self.root / "Countries" / country / "audit.toml"
            config.parent.mkdir(parents=True)
            config.write_text(f'jurisdiction = "{country}"\n', encoding="utf-8")
        shutil.copyfile(ROOT / "texts-pin.toml", self.root / "texts-pin.toml")

    def configure(self, **values: object) -> None:
        """Write publish.toml with these values; a value of None leaves its key out."""
        config = {
            "evidence_address": ADDRESS,
            "countries": [],
            "parse_shards": 4,
            "proof_shards": 8,
            **values,
        }
        lines = [
            f"{key} = {json.dumps(value)}" for key, value in config.items() if value is not None
        ]
        (self.root / "publish.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def unpin(self) -> None:
        pin = self.root / "texts-pin.toml"
        text = pin.read_text(encoding="utf-8")
        commit = publish.read_toml(pin)["commit"]
        pin.write_text(text.replace(commit, publish.NO_COMMIT), encoding="utf-8")

    def test_nothing_runs_while_no_country_is_listed(self) -> None:
        self.configure()
        outputs, notices = publish.plan(self.root)
        self.assertEqual(outputs["countries"], "[]")
        self.assertEqual(outputs["publish"], "false")
        self.assertIn("lists no country", notices[0])

    def test_each_country_listed_runs_with_its_shares_of_the_parse_and_the_proofs(self) -> None:
        self.configure(countries=["ES", "ZZ"], parse_shards=2, proof_shards=3)
        pin = publish.read_toml(ROOT / "texts-pin.toml")
        outputs, notices = publish.plan(self.root)
        self.assertEqual(notices, [])
        dated = datetime.date.fromisoformat(outputs.pop("date"))
        today = datetime.datetime.now(datetime.UTC).date()
        self.assertLessEqual(abs((dated - today).days), 1)
        self.assertEqual(
            outputs,
            {
                "countries": '["ES","ZZ"]',
                "publish": "true",
                "parse_shards": '["1/2","2/2"]',
                "proof_shards": '["1/3","2/3","3/3"]',
                "evidence_address": ADDRESS,
                "texts_repo": pin["repo"],
                "texts_commit": pin["commit"],
            },
        )

    def test_nothing_runs_while_the_pin_names_no_commit(self) -> None:
        self.configure(countries=["ES"])
        self.unpin()
        outputs, notices = publish.plan(self.root)
        self.assertEqual(outputs["countries"], "[]")
        self.assertEqual(outputs["publish"], "false")
        self.assertIn("names no mirror commit", notices[0])

    def test_a_trial_runs_its_country_alone_and_publishes_nothing(self) -> None:
        for listed in ([], ["ES"], ["ZZ"], ["ES", "ZZ"]):
            with self.subTest(listed=listed):
                self.configure(countries=listed)
                outputs, notices = publish.plan(self.root, "ES")
                self.assertEqual(outputs["countries"], '["ES"]')
                self.assertEqual(outputs["publish"], "false")
                self.assertIn("nothing is published", notices[0])

    def test_a_trial_needs_a_country_that_can_run(self) -> None:
        self.configure(countries=["ES"])
        for trial in ("FR", "es", "ES ", "../ES", "ES\nZZ"):
            with self.subTest(trial=trial), self.assertRaises(publish.ConfigError):
                publish.plan(self.root, trial)

    def test_the_command_line_takes_an_empty_trial_for_none(self) -> None:
        self.configure(countries=["ZZ"])
        for argv, expected in (
            (["plan", "--trial", ""], ['countries=["ZZ"]', "publish=true"]),
            (["plan", "--trial", "ES"], ['countries=["ES"]', "publish=false"]),
        ):
            with self.subTest(argv=argv):
                _, printed = quietly(publish.main, argv, {}, publish.call, self.root)
                lines = printed.splitlines()
                self.assertEqual([line for line in lines if line in expected], expected)

    def test_a_configuration_that_cannot_be_used_is_refused(self) -> None:
        cases: dict[str, dict[str, object]] = {
            "a key left out": {"parse_shards": None},
            "a key it should not have": {"shards": 8},
            "countries that are not a list": {"countries": "ES"},
            "a code in lowercase": {"countries": ["es"]},
            "a country with no audit.toml": {"countries": ["FR"]},
            "a country listed twice": {"countries": ["ES", "ES"]},
            "an address that is not https": {"evidence_address": "http://example.com/sha256/"},
            "an address that does not end in /": {"evidence_address": ADDRESS.rstrip("/")},
            "an address with a space": {"evidence_address": "https://a b/"},
            "no proof shard": {"proof_shards": 0},
            "proof shards that are not a number": {"proof_shards": "8"},
            "proof shards that are true": {"proof_shards": True},
            "more jobs than a matrix makes": {"countries": ["ES", "ZZ"], "proof_shards": 129},
            "no parse shard": {"parse_shards": 0},
            "more parse jobs than a matrix makes": {"countries": ["ES", "ZZ"], "parse_shards": 129},
        }
        for case, values in cases.items():
            with self.subTest(case=case):
                self.configure(**values)
                with self.assertRaises(publish.ConfigError):
                    publish.plan(self.root)

    def test_the_committed_configuration_can_be_used(self) -> None:
        outputs, _ = publish.plan(ROOT)
        self.assertTrue(outputs["evidence_address"].startswith("https://"))
        self.assertTrue(json.loads(outputs["parse_shards"]))
        self.assertTrue(json.loads(outputs["proof_shards"]))

    def test_the_outputs_go_to_the_file_the_workflow_names(self) -> None:
        self.configure(countries=["ES"], parse_shards=1, proof_shards=2)
        path = self.root / "outputs"
        path.write_text("earlier=1\n", encoding="utf-8")
        env = {"GITHUB_OUTPUT": str(path), "GITHUB_ACTIONS": "true"}
        code, printed = quietly(publish.main, ["plan"], env, publish.call, self.root)
        self.assertEqual(code, 0)
        self.assertEqual(printed, "")
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(
            lines[:5],
            [
                "earlier=1",
                'countries=["ES"]',
                "publish=true",
                'parse_shards=["1/1"]',
                'proof_shards=["1/2","2/2"]',
            ],
        )
        self.assertEqual(lines[5], f"evidence_address={ADDRESS}")

    def test_the_outputs_are_printed_where_no_file_is_named(self) -> None:
        self.configure()
        code, printed = quietly(publish.main, ["plan"], {}, publish.call, self.root)
        self.assertEqual(code, 0)
        self.assertIn("lists no country", printed)
        self.assertIn("countries=[]\n", printed)
        self.assertNotIn("::notice::", printed)

    def test_a_notice_is_a_workflow_command_in_a_workflow(self) -> None:
        self.configure()
        env = {"GITHUB_OUTPUT": str(self.root / "outputs"), "GITHUB_ACTIONS": "true"}
        _, printed = quietly(publish.main, ["plan"], env, publish.call, self.root)
        self.assertTrue(printed.startswith("::notice::publish.toml lists no country"))

    def test_an_unusable_configuration_stops_the_plan(self) -> None:
        self.configure(countries=["FR"])
        with self.assertRaises(SystemExit) as stop:
            publish.main(["plan"], {}, publish.call, self.root)
        self.assertIn("publish.toml: countries: FR", str(stop.exception))

    def test_an_output_with_a_line_break_is_refused(self) -> None:
        with self.assertRaises(SystemExit):
            publish.write_outputs({"texts_repo": "a\nb"}, None)


class Daily(unittest.TestCase):
    """The daily run, over a real repository whose releases are those a test names."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.git("init", "-q", "-b", "main")
        self.git("remote", "add", "origin", str(self.root))
        for name in ("texts-pin.toml", "publish.toml"):
            shutil.copyfile(ROOT / name, self.root / name)
        self.write("Countries/ES/audit.toml", 'jurisdiction = "ES"\n')
        self.write("reviews/ES/3.json")
        self.git("tag", "ES-2027-01-04-9")
        self.releases = ["ES-2027-01-04-9"]

    def git(self, *arguments: str) -> None:
        name = ("-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "core.hooksPath=")
        command = ["git", *name, *arguments]
        subprocess.run(command, cwd=self.root, check=True, capture_output=True)

    def write(self, path: str, text: str = "{}\n") -> None:
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def plan(self, daily: str = "true") -> str:
        def releases(command: Sequence[str]) -> str:
            self.assertIn(f"repos/{REPO}/releases?per_page=100", command)
            return "".join(f"{tag}\n" for tag in self.releases)

        argv = ["plan", "--trial", "", "--daily", daily, "--repo", REPO]
        code, printed = quietly(publish.main, argv, {}, publish.call, self.root, releases)
        self.assertEqual(code, 0)
        return printed

    def runs(self, printed: str) -> bool:
        kept = 'countries=["ES"]\n' in printed and "publish=true\n" in printed
        none = "countries=[]\n" in printed and "publish=false\n" in printed
        self.assertNotEqual(kept, none)
        return kept

    def test_a_new_batch_runs_the_country(self) -> None:
        self.write("reviews/ES/7.json")
        self.assertTrue(self.runs(self.plan()))

    def test_a_maintainers_review_or_a_batch_taken_out_runs_it_too(self) -> None:
        self.write("reviews/ES.jsonl")
        self.assertTrue(self.runs(self.plan()))
        self.git("tag", "ES-2027-01-05-10")
        self.releases.append("ES-2027-01-05-10")
        self.assertFalse(self.runs(self.plan()))
        self.git("rm", "-q", "reviews/ES/3.json")
        self.git("commit", "-q", "-m", "out")
        self.assertTrue(self.runs(self.plan()))

    def test_with_no_new_batch_nothing_runs_and_a_notice_says_so(self) -> None:
        self.write("README.md")
        self.write("reviews/PT/8.json")
        printed = self.plan()
        self.assertFalse(self.runs(printed))
        self.assertIn("ES has no new review since its release ES-2027-01-04-9", printed)

    def test_the_tag_of_a_failed_run_is_not_compared_with(self) -> None:
        self.write("reviews/ES/7.json")
        self.git("tag", "ES-2027-01-05-10")
        self.assertTrue(self.runs(self.plan()))

    def test_the_newest_release_is_the_latest_runs(self) -> None:
        self.write("reviews/ES/7.json")
        self.git("tag", "ES-2027-01-05-10")
        self.releases = ["ES-2027-01-04-9", "ES-2027-01-05-10", "ZZ-2027-01-05-11"]
        self.assertFalse(self.runs(self.plan()))

    def test_a_country_with_no_release_runs_where_it_has_a_review(self) -> None:
        self.releases = []
        self.assertTrue(self.runs(self.plan()))
        self.git("rm", "-q", "-r", "reviews")
        self.git("commit", "-q", "-m", "out")
        printed = self.plan()
        self.assertFalse(self.runs(printed))
        self.assertIn("no new review and no release", printed)

    def test_what_cannot_be_compared_fails(self) -> None:
        self.releases = ["ES-2027-01-05-10"]
        with self.assertRaisesRegex(SystemExit, "failed to fetch ES-2027-01-05-10"):
            quietly(self.plan)
        self.releases = ["ES-2027-01-04-9"]

        def broken(command: Sequence[str]) -> int:
            return 128 if "diff" in command else 0

        with self.assertRaisesRegex(SystemExit, "failed to compare the reviews of ES"):
            publish.with_new_reviews(["ES"], REPO, broken, lambda _: "", self.root)
        with self.assertRaisesRegex(SystemExit, "failed: false"):
            publish.read(["false"])

    def test_every_other_run_compares_nothing(self) -> None:
        self.releases = ["ES-2027-01-05-10"]
        self.assertTrue(self.runs(self.plan(daily="false")))

    def test_the_workflow_tells_the_daily_run_by_its_schedule(self) -> None:
        text = (ROOT / ".github/workflows/publish.yml").read_text(encoding="utf-8")
        named = text.split("github.event.schedule == '")[1].split("'")[0]
        self.assertIn(f'- cron: "{named}" # the daily run', text)


class FakeGh:
    """Stands in for gh: records each command, and answers as a test sets it to."""

    def __init__(
        self, *, published: bool = False, tagged: bool = True, fails: bool = False
    ) -> None:
        self.commands: list[list[str]] = []
        self.published = published
        self.tagged = tagged
        self.fails = fails

    def __call__(self, command: Sequence[str]) -> int:
        self.commands.append(list(command))
        if command[:3] == ["gh", "release", "view"]:
            return 0 if self.published else 1
        if "--jq" in command:
            return 0 if self.tagged else 1
        return 1 if self.fails else 0


class Tags(unittest.TestCase):
    COMMIT = "a" * 40

    def tag(self, gh: FakeGh, commit: str = COMMIT, run: str = "7") -> str:
        argv = ["tag", "ES", "--repo", REPO, "--commit", commit]
        argv += ["--date", "2027-01-04", "--run", run]
        code, printed = quietly(publish.main, argv, {}, gh, ROOT)
        self.assertEqual(code, 0)
        return printed

    def test_the_commit_a_run_audits_is_tagged(self) -> None:
        gh = FakeGh(tagged=False)
        printed = self.tag(gh)
        look, create = gh.commands
        self.assertEqual(look[2], f"repos/{REPO}/commits/tags/ES-2027-01-04-7")
        self.assertIn(self.COMMIT, look[4])
        fields = ["-f", "ref=refs/tags/ES-2027-01-04-7", "-f", f"sha={self.COMMIT}"]
        self.assertEqual(create, ["gh", "api", f"repos/{REPO}/git/refs", "--silent", *fields])
        self.assertIn(f"tagged {self.COMMIT} as ES-2027-01-04-7", printed)

    def test_a_tag_made_already_is_not_made_again(self) -> None:
        gh = FakeGh(tagged=True)
        self.assertIn("already", self.tag(gh))
        self.assertEqual(len(gh.commands), 1)

    def test_a_tag_that_fails_stops_the_run(self) -> None:
        with self.assertRaises(SystemExit) as stop:
            self.tag(FakeGh(tagged=False, fails=True))
        self.assertIn("start a new run", str(stop.exception))

    def test_a_commit_or_a_run_number_that_is_not_one_is_refused(self) -> None:
        for commit, run in (("main", "7"), ("a" * 39, "7"), (self.COMMIT, "07")):
            gh = FakeGh()
            with self.subTest(commit=commit, run=run), self.assertRaises(SystemExit):
                self.tag(gh, commit, run)
            self.assertEqual(gh.commands, [])


class Releases(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        config = self.root / "Countries" / "ZZ" / "audit.toml"
        config.parent.mkdir(parents=True)
        config.write_text('jurisdiction = "ZZ"\n', encoding="utf-8")
        self.out = self.root / "out" / "ZZ"
        self.out.mkdir(parents=True)
        for name in publish.FILES:
            shutil.copyfile(EXAMPLE / name, self.out / name)
        self.summary = json.loads((EXAMPLE / "audit-summary.json").read_text(encoding="utf-8"))

    def change(self, **collection: object) -> None:
        summary = {**self.summary, "collection": {**self.summary["collection"], **collection}}
        text = json.dumps(summary, indent=2) + "\n"
        (self.out / "audit-summary.json").write_text(text, encoding="utf-8")

    def release(self, gh: FakeGh, country: str = "ZZ", run: str = "7") -> str:
        item = publish.Release(country, self.out, REPO, run)
        env = {"GITHUB_ACTIONS": "true"}
        code, printed = quietly(publish.release, item, env, gh, self.root)
        self.assertEqual(code, 0)
        return printed

    def test_a_run_is_published_with_its_three_files_on_the_tag_of_the_audited_commit(self) -> None:
        gh = FakeGh()
        printed = self.release(gh)
        view, look, create = gh.commands
        self.assertEqual(view, ["gh", "release", "view", "ZZ-2026-12-09-7", "--repo", REPO])
        files = [str(self.out / name) for name in publish.FILES]
        commit = self.summary["run"]["audit_commit"]
        self.assertEqual(look[2], f"repos/{REPO}/commits/tags/ZZ-2026-12-09-7")
        self.assertIn(commit, look[4])
        self.assertEqual(create[:4], ["gh", "release", "create", "ZZ-2026-12-09-7"])
        self.assertEqual(create[4:7], files)
        title = "Audit of ZZ, 2026-12-09"
        options = ["--repo", REPO, "--verify-tag", "--title", title, "--notes"]
        self.assertEqual(create[7:13], options)
        self.assertEqual(create[13:], [publish.notes_of(self.summary, REPO)])
        self.assertIn("::notice::published ZZ-2026-12-09-7", printed)

    def test_the_notes_are_made_from_the_summary_alone(self) -> None:
        notes = publish.notes_of(self.summary, REPO)
        run = self.summary["run"]
        for expected in (
            "The audit of ZZ run on 2026-12-09",
            self.summary["collection"]["description"],
            f"{run['texts']['repo']} at {run['texts']['commit']}",
            run["texts"]["manifest_sha256"],
            f"{REPO} at {run['audit_commit']}, with the parser zz-consolidated 0.1.0",
            "- Norms: 7 in the collection, 7 parsed, with 23 provisions.",
            "- Findings: 12, of which 10 candidates, 2 confirmed and 0 withdrawn.",
            self.summary["notice"],
            "CC BY 4.0",
        ):
            self.assertIn(expected, notes)
        self.assertTrue(notes.endswith("\n"))

    def test_a_run_that_read_no_norm_publishes_nothing(self) -> None:
        self.change(norms_parsed=0, provisions_parsed=0)
        gh = FakeGh()
        printed = self.release(gh)
        self.assertEqual(gh.commands, [])
        self.assertIn("read no norm, so nothing is published", printed)

    def test_a_release_made_already_is_not_made_again(self) -> None:
        gh = FakeGh(published=True)
        printed = self.release(gh)
        self.assertEqual([command[2] for command in gh.commands], ["view"])
        self.assertIn("published already", printed)

    def test_a_run_with_no_tag_on_the_audited_commit_is_not_published(self) -> None:
        gh = FakeGh(tagged=False)
        with self.assertRaises(SystemExit) as stop:
            self.release(gh)
        self.assertIn("no tag ZZ-2026-12-09-7", str(stop.exception))
        self.assertEqual(len(gh.commands), 2)

    def test_a_release_that_fails_stops_the_job(self) -> None:
        with self.assertRaises(SystemExit):
            self.release(FakeGh(fails=True))

    def test_a_folder_without_the_three_files_is_refused(self) -> None:
        (self.out / "faults.jsonl").unlink()
        with self.assertRaises(SystemExit) as stop:
            self.release(FakeGh())
        self.assertIn("no faults.jsonl", str(stop.exception))

    def test_a_run_of_another_jurisdiction_is_refused(self) -> None:
        config = self.root / "Countries" / "ES" / "audit.toml"
        config.parent.mkdir(parents=True)
        config.write_text('jurisdiction = "ES"\n', encoding="utf-8")
        with self.assertRaises(SystemExit) as stop:
            self.release(FakeGh(), country="ES")
        self.assertIn("not a run of ES", str(stop.exception))

    def test_a_run_number_that_is_not_one_is_refused(self) -> None:
        for run in ("", "0", "07", "7a", "-7"):
            with self.subTest(run=run), self.assertRaises(SystemExit):
                self.release(FakeGh(), run=run)

    def test_the_command_line_publishes_one_country(self) -> None:
        gh = FakeGh()
        argv = ["release", "ZZ", str(self.out), "--repo", REPO, "--run", "12"]
        code, _ = quietly(publish.main, argv, {}, gh, self.root)
        self.assertEqual(code, 0)
        self.assertEqual(gh.commands[-1][3], "ZZ-2026-12-09-12")


if __name__ == "__main__":
    unittest.main()
