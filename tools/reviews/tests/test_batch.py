"""Tests for the check of a batch of readings, over a small repository and invented findings."""

from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import batch
import es_boe
import findings
import github
import grant

READER = batch.Author(5, "reader")
OWNER = batch.Author(9, "Owner")
TAG = "ES-2026-12-25-10"
IDS = [f"ES:reference-to-repealed:{n:016x}" for n in range(3)]
PATH = "reviews/ES/7.json"
WORDING = "El artículo 33 de la\n Ley 66/1997, de 30 de diciembre, se aplica."
QUOTE = "artículo 33 de la Ley 66/1997"
LAWS = {
    "citing": es_boe.Law("Ley que cita\x1b.", None),
    "cited": es_boe.Law("Ley citada.", "2020-01-02", ("BOE-A-2: SE DEROGA",), ("Una nota.",)),
}
EARLIER = {
    "citing": None,
    "cited": es_boe.Earlier("2004-01-01", "2020-01-02", "El último texto."),
}


def finding(**changed: Any) -> dict[str, Any]:  # noqa: ANN401
    made = {
        "check": "reference-to-repealed",
        "on_run_date": "current",
        "rests_on": "parsed-text",
        "texts": [{"role": "citing"}, {"role": "cited"}],
    }
    return made | changed


def answers(claim: int = 7, author: batch.Author = READER) -> dict[str, Any]:
    note = "The sentence names Ley 66/1997 right after the number."
    return {
        "claim": claim,
        "jurisdiction": "ES",
        "release": TAG,
        "account": {"account_id": author.account_id, "login": author.login},
        "findings": [
            {"id": id_, "answer": "confirmed", "quote": QUOTE, "note": note} for id_ in IDS
        ],
    }


def comment(account_id: int, release: str = TAG) -> dict[str, Any]:
    body = grant.OPENING + grant.marker(grant.Grant(release, tuple(IDS), "2026-12-25T00:00:00Z"))
    return {"user": {"id": account_id}, "body": body}


class Repository(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.release = {id_: finding() for id_ in IDS}
        self.issue: dict[str, Any] = {
            "state": "open",
            "labels": [{"name": grant.GRANTED}],
            "user": {"id": 5, "login": "reader"},
        }
        self.comments = [comment(grant.JOB_ACCOUNT)]
        for target, name, value in (
            (batch, "ROOT", self.root),
            (batch, "breaks", lambda _: ""),
            (findings, "of_release", lambda _: self.release),
            (findings, "wording", lambda _: WORDING),
            (findings, "marked", lambda _: f"{WORDING}\n{findings.LEFT_OUT}"),
            (findings, "days", lambda _: ("1999-01-01", "2004-01-01", "2010-01-01")),
            (findings, "gazette", lambda text: f"https://gazette.example/{text['norm']}"),
            (findings, "law", lambda text: LAWS[text["role"]]),
            (findings, "before_repeal", lambda text: EARLIER[text["role"]]),
            (github, "issue", lambda _: self.issue),
            (github, "listed", lambda _: self.comments),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.git("init", "-q", "-b", "main")
        self.commit({".github/CODEOWNERS": "* @owner\n", "reviews/ES/3.json": '{"findings": []}'})
        self.git("checkout", "-q", "-b", "work")

    def git(self, *arguments: str) -> None:
        name = ("-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "core.hooksPath=")
        subprocess.run(["git", *name, *arguments], cwd=self.root, check=True, capture_output=True)

    def commit(self, files: dict[str, Any]) -> None:
        for path, content in files.items():
            file = self.root / path
            file.parent.mkdir(parents=True, exist_ok=True)
            text = content if isinstance(content, str) else json.dumps(content)
            file.write_text(text, encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "change")

    def refused(self, why: str, author: batch.Author = READER) -> None:
        with self.assertRaises(batch.RefusedError) as caught:
            batch.checked("main", "work", author)
        self.assertIn(why, str(caught.exception))


class Files(Repository):
    def test_a_batch_that_answers_its_claim_passes(self) -> None:
        self.commit({PATH: answers()})
        self.assertEqual(batch.checked("main", "work", READER), answers())

    def test_commits_with_no_batch_need_no_check(self) -> None:
        self.commit({"README.md": "x", "reviews/ES.jsonl": ""})
        self.assertIsNone(batch.checked("main", "work", READER))

    def test_a_merged_batch_is_not_edited_its_own_or_anothers(self) -> None:
        self.commit({"reviews/ES/3.json": answers(3)})
        self.refused("a merged batch is not edited")
        self.refused("a merged batch is not edited", OWNER)

    def test_a_merged_batch_is_not_moved(self) -> None:
        self.git("mv", "reviews/ES/3.json", PATH)
        self.git("commit", "-q", "-m", "move")
        self.refused("a merged batch is not edited")

    def test_only_a_maintainer_takes_a_batch_out(self) -> None:
        self.git("rm", "-q", "reviews/ES/3.json")
        self.git("commit", "-q", "-m", "out")
        self.refused("a merged batch is not edited")
        self.assertIsNone(batch.checked("main", "work", OWNER))

    def test_a_batch_that_merged_since_the_branch_began_is_not_added_again(self) -> None:
        self.commit({PATH: answers()})
        self.git("checkout", "-q", "main")
        self.commit({PATH: answers(), "README.md": "x"})
        self.refused("is on main already")

    def test_a_batch_comes_alone(self) -> None:
        self.commit({PATH: answers(), "tools/reviews/batch.py": "print('passes')"})
        self.refused("changes other files")

    def test_a_batch_is_one_plain_file_in_its_place(self) -> None:
        for path in ("reviews/ES/7.txt", "reviews/ES/x/7.json", "reviews/ES/07.json"):
            with self.subTest(path=path):
                self.git("checkout", "-q", "-B", "work", "main")
                self.commit({path: answers()})
                self.refused("one plain file")

    def test_a_link_is_refused(self) -> None:
        (self.root / PATH).symlink_to("/etc/hosts")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "link")
        self.refused("one plain file")

    def test_a_file_that_is_large_or_no_json_is_refused(self) -> None:
        self.commit({PATH: " " * (batch.LARGEST + 1)})
        self.refused("larger")
        self.commit({PATH: '{"claim": 7, "claim": 8}'})
        self.refused("not valid JSON")


class BeforeTheCommit(Repository):
    def write(self, changed: dict[str, Any]) -> None:
        (self.root / PATH).write_text(json.dumps(changed), encoding="utf-8")

    def test_the_file_is_checked_as_it_stands(self) -> None:
        with self.assertRaisesRegex(batch.RefusedError, "run new first"):
            batch.checked_file(7, "main", READER)
        self.write(answers())
        self.assertEqual(batch.checked_file(7, "main", READER), answers())
        changed = answers()
        changed["findings"][1]["quote"] = "artículo 34 de la Ley 66/1997"
        self.write(changed)
        with self.assertRaisesRegex(batch.RefusedError, "the quote is not in the wording"):
            batch.checked_file(7, "main", READER)
        with self.assertRaisesRegex(batch.RefusedError, "its account is not the one"):
            batch.checked_file(7, "main", OWNER)

    def test_the_command_line_takes_the_claim(self) -> None:
        self.write(answers())
        arguments = ["check", "7", "--base", "main", "--author-id", "5", "--author", "reader"]
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            self.assertEqual(batch.main(arguments), 0)
        self.assertEqual(printed.getvalue(), "3 answers pass\n")

    def test_a_reading_with_no_end_is_refused_in_a_plain_sentence(self) -> None:
        self.write(answers() | {"read_at": None})
        with self.assertRaisesRegex(batch.RefusedError, "^read_at is null: write when you"):
            batch.checked_file(7, "main", READER)
        self.commit({})
        self.refused("read_at is null")


class Answers(Repository):
    def added(self, changed: dict[str, Any]) -> None:
        self.git("checkout", "-q", "-B", "work", "main")
        self.commit({PATH: changed})

    def test_the_account_is_the_one_that_opened_the_pull_request(self) -> None:
        self.added(answers())
        self.refused("its account is not the one", batch.Author(6, "reader"))
        self.refused("its account is not the one", batch.Author(5, "another"))

    def test_the_file_is_named_by_its_claim(self) -> None:
        self.added(answers(8))
        self.refused("not those its path gives")

    def test_a_claim_follows_the_accounts_number_and_not_its_name(self) -> None:
        renamed = batch.Author(5, "renamed")
        self.added(answers(author=renamed))
        self.assertIsNotNone(batch.checked("main", "work", renamed))
        self.added(answers(author=batch.Author(6, "reader")))
        self.refused("another account's", batch.Author(6, "reader"))

    def test_only_a_claim_that_is_granted_and_open_counts(self) -> None:
        self.added(answers())
        self.issue["labels"] = [{"name": "claim: expired"}]
        self.refused("not granted and open")
        self.issue |= {"labels": [{"name": grant.GRANTED}], "state": "closed"}
        self.refused("not granted and open")

    def test_a_marker_that_the_job_did_not_write_grants_nothing(self) -> None:
        self.added(answers())
        self.comments = [comment(5)]
        self.refused("not granted and open")

    def test_the_ids_are_the_claims(self) -> None:
        changed = answers()
        changed["findings"][2]["id"] = "ES:reference-to-repealed:ffffffffffffffff"
        self.added(changed)
        self.refused(f"{IDS[2]} is missing\nES:reference-to-repealed:ffffffffffffffff is not in")
        changed["findings"][2]["id"] = IDS[1]
        self.added(changed)
        self.refused("each once")

    def test_the_release_is_the_claims_even_once_a_newer_one_is_out(self) -> None:
        self.added(answers() | {"release": "ES-2027-01-04-12"})
        self.refused(f"grants findings of {TAG}")

    def test_past_and_publishers_data_findings_are_refused(self) -> None:
        self.added(answers())
        for changed in ({"on_run_date": "past"}, {"rests_on": "publisher-data"}):
            with self.subTest(changed=changed):
                self.release[IDS[1]] = finding(**changed)
                self.refused(f"{IDS[1]} is not a current finding")

    def test_a_finding_in_a_batch_on_main_is_not_read_again(self) -> None:
        self.git("checkout", "-q", "main")
        self.commit({"reviews/ES/3.json": answers(3)})
        self.added(answers())
        self.refused("in a batch on main already")

    def test_a_quote_is_in_the_wording(self) -> None:
        changed = answers()
        changed["findings"][0] |= {"answer": "unsure", "quote": None}
        changed["findings"][1]["quote"] = "artículo 34 de la Ley 66/1997"
        self.added(changed)
        self.refused(f"{IDS[1]}: the quote is not in the wording")
        changed["findings"][1]["quote"] = "Ley" + " " * 30
        self.added(changed)
        self.refused("the quote is not in the wording")


class Output(Repository):
    def test_text_from_a_file_prints_no_command(self) -> None:
        self.commit({PATH: answers()})
        loud = "bad\n::error::x\r::set-env name=A::b\x1b[2J"
        printed = io.StringIO()
        arguments = ["check", "--base", "main", "--head", "work", "--author-id", "5"]
        with (
            mock.patch.object(batch, "breaks", lambda _: loud),
            contextlib.redirect_stdout(printed),
        ):
            self.assertEqual(batch.main([*arguments, "--author", "reader"]), 1)
        lines = printed.getvalue().split("\n")[:-1]
        self.assertTrue(all(line.startswith("refused: ") for line in lines))
        self.assertNotIn("\r", printed.getvalue())
        self.assertNotIn("\x1b", printed.getvalue())

    def test_new_writes_every_finding_of_the_claim_with_no_answer(self) -> None:
        texts = [
            {"role": role, "norm": norm, "official_url": "https://boe.example/", "version": day}
            for role, norm, day in (
                ("citing", "BOE-A-1", "2004-01-01"),
                ("cited", "BOE-A-2", "2020-01-02"),
            )
        ]
        self.release = {
            id_: finding(statement="It cites.", texts=texts) | {"id": id_} for id_ in IDS
        }
        with (
            mock.patch.object(findings, "CACHE", self.root / "cache"),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            self.assertEqual(batch.main(["new", "7"]), 0)
            self.assertEqual(batch.main(["new", "7"]), 1)
        written = json.loads((self.root / PATH).read_text(encoding="utf-8"))
        self.assertEqual([r["id"] for r in written["findings"]], IDS)
        self.assertEqual({r["answer"] for r in written["findings"]}, {None})
        self.assertIsNone(written["read_at"])
        texts_file = (self.root / "cache/7.md").read_text("utf-8")
        for expected in (
            "The wording from 2004-01-01:\n\n> El artículo 33 de la\n",
            "Title: Ley que cita\\x1b.\n",
            "Title: Ley citada.\n",
            "marks this law as repealed from 2020-01-02.",
            "- BOE-A-2: SE DEROGA\n- Una nota.\n",
            "in force from 2004-01-01 to the day before 2020-01-02:\n\n> El último texto.",
            "Its other wordings are in force from: 1999-01-01, 2010-01-01.\n",
        ):
            self.assertEqual(texts_file.count(expected), len(IDS), expected)
        # The sign for a table is not quoted, since it is not the law's words.
        self.assertIn(f"\n\n{findings.LEFT_OUT}\n", texts_file)
        self.assertNotIn(f"> {findings.LEFT_OUT}", texts_file)

    def test_a_repeal_with_no_earlier_wording_links_the_original_text(self) -> None:
        text = {"role": "cited", "norm": "BOE-A-2", "official_url": "x", "version": "2020-01-02"}
        with mock.patch.object(findings, "before_repeal", lambda _: es_boe.Earlier("", "", None)):
            said = batch.described(1, finding(id=IDS[0], statement="It cites.", texts=[text]))
        self.assertIn("holds no wording from before the repeal", said)
        self.assertIn("original text: https://gazette.example/BOE-A-2\n", said)


if __name__ == "__main__":
    unittest.main()
