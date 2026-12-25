"""Tests for the second reading: what is drawn, what its reader sees, and what is refused."""

from __future__ import annotations

import contextlib
import io
import json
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
import second

IDS = [f"ES:reference-to-repealed:{n:016x}" for n in range(20)]
TEXT = {"role": "cited", "norm": "BOE-A-2", "official_url": "x", "version": "2020-01-02"}


def reading(id_: str, answer: str = "confirmed") -> dict[str, Any]:
    return {"id": id_, "answer": answer, "quote": "SECRET QUOTE", "note": f"SECRET NOTE\x1b {id_}"}


class Drawing(unittest.TestCase):
    def test_every_withdrawal_is_read_and_no_unsure_answer(self) -> None:
        answers = ["withdrawn", "withdrawn", "unsure", *["confirmed"] * 17]
        readings = [reading(i, a) for i, a in zip(IDS, answers, strict=True)]
        ids = second.drawn(readings, [], 3, lambda left, count: left[-count:])
        self.assertEqual(ids, [*IDS[:2], *IDS[-3:]])
        more = second.drawn(readings, ids, 5, lambda left, count: left[:count])
        self.assertEqual(more, [*IDS[:2], *IDS[3:8], *IDS[-3:]])
        few = second.drawn(readings[:4], [], 3, lambda left, count: left[:count])
        self.assertEqual(few, [*IDS[:2], IDS[3]])

    def test_names_that_may_be_one_model_are_told(self) -> None:
        self.assertTrue(second.may_be_same("Opus 5.6", "Claude opus 5.6"))
        self.assertTrue(second.may_be_same("GPT-6", "GPT-6"))
        self.assertTrue(second.may_be_same("claude-opus-5-6", "Claude Opus 5.6"))
        self.assertFalse(second.may_be_same("claude-opus-5-6", "claude-fable-5-2"))
        self.assertFalse(second.may_be_same("Claude Opus 5.6", "Claude Fable 5.2"))


class Reading(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.head = "a" * 40
        self.account = 5
        self.merged: list[dict[str, Any]] = []
        self.batch: dict[str, Any] = {
            "release": "ES-2026-12-28-12",
            "account": {"account_id": 5, "login": "reader"},
            "model": "Claude Opus 5.6",
            "findings": [reading(id_) for id_ in IDS],
        }
        release = {id_: {"id": id_, "statement": "It cites.", "texts": [TEXT]} for id_ in IDS}
        for target, name, value in (
            (second, "batch_of", lambda _: (self.batch, self.head)),
            (batch, "merged", lambda _: self.merged),
            (findings, "CACHE", self.root),
            (findings, "of_release", lambda _: release),
            (findings, "marked", lambda _: "(Anulado)"),
            (findings, "days", lambda _: ("1999-01-01", "2004-01-01")),
            (findings, "law", lambda _: es_boe.Law("Ley citada.", None)),
            (
                findings,
                "before_repeal",
                lambda _: es_boe.Earlier("2004-01-01", "2020-01-02", "Un."),
            ),
            (github, "gh", lambda *_: json.dumps({"id": self.account, "login": "owner"})),
        ):
            patch = mock.patch.object(target, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        self.texts, self.answers, self.record = second.files_of(3)

    def run_it(self, *arguments: str) -> tuple[int, str]:
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            status = second.main([*arguments, "3"])
        return status, printed.getvalue()

    def answer(self, answer: str = "confirmed", model: str | None = "Claude Fable 5.2") -> None:
        data = json.loads(self.answers.read_text(encoding="utf-8"))
        for entry in data["findings"]:
            entry.update(answer=answer, note="Read it.")
        self.answers.write_text(json.dumps(data | {"model": model}), encoding="utf-8")

    def drawn(self) -> list[str]:
        data = json.loads(self.answers.read_text(encoding="utf-8"))
        return [entry["id"] for entry in data["findings"]]

    def test_the_reader_sees_nothing_of_the_first_answers(self) -> None:
        status, printed = self.run_it("draw")
        self.assertEqual(status, 0)
        written = printed + self.texts.read_text("utf-8") + self.answers.read_text("utf-8")
        self.assertNotIn("SECRET", written)
        self.assertNotIn("confirmed", written)

    def test_the_reader_gets_the_last_wording_before_the_repeal_and_the_title(self) -> None:
        self.run_it("draw")
        written = self.texts.read_text("utf-8")
        for expected in (
            "Title: Ley citada.",
            "last wording before the repeal",
            "> Un.",
            "from: 1999-01-01.",
        ):
            self.assertEqual(written.count(expected), second.FIRST_DRAWS)

    def test_an_accounts_first_batch_is_read_more(self) -> None:
        self.run_it("draw")
        self.assertEqual(len(self.drawn()), second.FIRST_DRAWS)
        self.head = "b" * 40
        self.merged = [{"account": {"account_id": 5}}]
        self.run_it("draw")
        self.assertEqual(len(self.drawn()), second.DRAWS)

    def test_a_draw_is_made_once_for_a_commit_and_can_grow(self) -> None:
        self.assertEqual(self.run_it("draw", "--more")[0], 1)
        self.run_it("draw")
        before = self.drawn()
        self.assertEqual(self.run_it("draw")[0], 1)
        self.answer()
        self.assertEqual(self.run_it("draw", "--more")[0], 0)
        self.assertEqual(len(self.drawn()), len(before) + second.MORE)
        self.assertLessEqual(set(before), set(self.drawn()))
        self.assertIn("Read it.", self.answers.read_text("utf-8"))

    def test_the_two_readings_are_shown_and_recorded(self) -> None:
        self.run_it("draw")
        self.answer("withdrawn")
        status, printed = self.run_it("compare")
        self.assertEqual(status, 0)
        self.assertEqual(printed.count("SECRET NOTE"), 20)
        self.assertNotIn("\x1b", printed)
        record = self.record.read_text("utf-8")
        self.assertEqual(record.count("DIFFERENT"), 5)
        self.assertIn(self.head, record)
        self.assertNotIn("SECRET", record)

    def test_a_reading_that_is_not_finished_or_is_of_another_commit_is_refused(self) -> None:
        self.assertIn("draw first", self.run_it("compare")[1])
        self.run_it("draw")
        self.assertIn("each finding needs", self.run_it("compare")[1])
        self.answer()
        self.head = "b" * 40
        self.assertIn("draw again", self.run_it("compare")[1])

    def test_the_second_reader_is_another(self) -> None:
        self.run_it("draw")
        self.answer(model="Opus 5.6")
        self.assertIn("may be the model", self.run_it("compare")[1])
        self.batch["model"] = None
        self.answer(model=None)
        self.assertIn("same person", self.run_it("compare")[1])
        self.account = 9
        self.assertEqual(self.run_it("compare")[0], 0)

    def test_a_maintainers_own_batch_passes_with_another_model(self) -> None:
        self.run_it("draw")
        self.answer()
        self.assertEqual(self.run_it("compare")[0], 0)


class Trusted(unittest.TestCase):
    def pull(self, **changed: Any) -> dict[str, Any]:  # noqa: ANN401
        known = {"state": "open", "draft": False, "base": {"ref": "main"}}
        return known | {"head": {"sha": "a" * 40}, "user": {"id": 5, "login": "x"}} | changed

    def test_only_mains_tools_check_a_ready_pull_request(self) -> None:
        def git(*arguments: str) -> str:
            return "changed" if arguments[0] == "diff" else ""

        with mock.patch.object(github, "read", return_value=self.pull(draft=True)):
            self.assertRaisesRegex(batch.RefusedError, "ready", second.batch_of, 3)
        with (
            mock.patch.object(github, "read", return_value=self.pull()),
            mock.patch.object(second, "git", git),
        ):
            self.assertRaisesRegex(batch.RefusedError, "not main's", second.batch_of, 3)


if __name__ == "__main__":
    unittest.main()
