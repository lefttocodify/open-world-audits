"""Tests for the claim job: its decisions, and what it reads from GitHub and writes there."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import tempfile
import unittest
from collections.abc import Iterable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import claimjob
import claims
import findings
import github
import grant
from claims import Action, Claim, Pull, World

NOW = datetime(2026, 12, 28, 12, 0, tzinfo=UTC)
TAG = "ES-2026-12-28-12"


def id_of(norm: str, n: int) -> str:
    return f"ES:reference-to-repealed:{norm.encode().hex():0>8}{n:08x}"


def finding(norm: str, n: int, cited: str = "cited") -> dict[str, Any]:
    texts = [{"norm": norm, "provision": f"p{n:03}"}, {"norm": cited, "provision": None}]
    return {"id": id_of(norm, n), "texts": texts}


def of_norms(**sizes: int) -> list[dict[str, Any]]:
    return [finding(norm, n) for norm, size in sizes.items() for n in range(size)]


def world(only: list[dict[str, Any]] | None = None, **changed: Any) -> World:  # noqa: ANN401
    many = {f"N{n:02}": 10 for n in range(30)}
    known = World({"ES": TAG}, {"ES": only or of_norms(**many)}, frozenset(), {}, {})
    return replace(known, **changed)


def ago(**time: int) -> datetime:
    return NOW - timedelta(**time)


def claim(number: int, account: int = 5, **changed: Any) -> Claim:  # noqa: ANN401
    known = Claim(number, "Claim: ES findings", account, ago(minutes=1), True, frozenset())
    return replace(known, **changed)


def granted(number: int, account: int = 5, *ids: str, days: int = 1, **changed: Any) -> Claim:  # noqa: ANN401
    held = grant.Grant(TAG, ids, claims.stamp(ago(days=days)))
    return claim(number, account, grant=held, labels=frozenset({grant.GRANTED}), **changed)


def whats(actions: Iterable[Action]) -> list[tuple[int, str]]:
    return [(action.number, action.what) for action in actions]


def ids_of(action: Action) -> set[str]:
    comment = {"user": {"id": grant.JOB_ACCOUNT}, "body": action.comment}
    held = grant.grant_of([comment])
    assert held is not None
    return set(held.ids)


class Granting(unittest.TestCase):
    def test_claims_of_one_minute_never_hold_the_same_finding(self) -> None:
        found = [claim(n, account=n) for n in range(1, 8)]
        actions = claims.plan(found, [], world(), NOW)
        held = [ids_of(action) for action in actions]
        self.assertEqual({len(ids) for ids in held}, {20})
        self.assertEqual(len(set().union(*held)), 140)

    def test_a_grant_whose_label_was_not_written_still_holds_its_findings(self) -> None:
        first = claims.plan([claim(1, 1)], [], world(), NOW)[0]
        held = grant.Grant(TAG, tuple(ids_of(first)), claims.stamp(NOW))
        actions = claims.plan([claim(1, 1, grant=held), claim(2, 2)], [], world(), NOW)
        self.assertEqual(whats(actions), [(1, "label"), (2, "grant")])
        self.assertFalse(ids_of(actions[1]) & set(held.ids))

    def test_findings_that_main_holds_are_not_granted(self) -> None:
        offered = of_norms(A=3, B=2)
        actions = claims.plan([claim(1)], [], world(offered, read=frozenset({id_of("A", 1)})), NOW)
        self.assertEqual(
            ids_of(actions[0]), {id_of("A", 0), id_of("A", 2), id_of("B", 0), id_of("B", 1)}
        )

    def test_the_findings_of_a_norm_stay_together(self) -> None:
        self.assertEqual(len(claims.next_batch(of_norms(A=12, B=12, C=9), set())), 24)
        batch = claims.next_batch(of_norms(A=12, B=20, C=9), set())
        self.assertEqual(set(batch), {f["id"] for f in of_norms(A=12, C=9)})
        self.assertEqual(len(claims.next_batch(of_norms(A=63), set())), 20)

    def test_norms_that_cite_their_own_provisions_come_first(self) -> None:
        offered = [*of_norms(A=25), finding("Z", 1, cited="Z")]
        self.assertEqual(claims.next_batch(offered, set())[0], id_of("Z", 1))

    def test_an_account_holds_one_claim_until_a_batch_of_its_own_merged(self) -> None:
        found = [claim(n) for n in range(1, 6)]
        self.assertEqual(
            [w for _, w in whats(claims.plan(found, [], world(), NOW))].count("grant"), 1
        )
        proven = world(done={99: 5})
        whats_ = [w for _, w in whats(claims.plan(found, [], proven, NOW))]
        self.assertEqual(whats_, ["grant"] * 3 + ["refuse"] * 2)

    def test_a_maintainer_can_lower_an_accounts_limit(self) -> None:
        for most, expected in ((1, ["grant", "refuse"]), (0, ["refuse", "refuse"])):
            with self.subTest(most=most):
                known = world(done={99: 5}, limits={5: most})
                actions = claims.plan([claim(1), claim(2)], [], known, NOW)
                self.assertEqual([w for _, w in whats(actions)], expected)

    def test_an_account_is_granted_five_a_day_at_most(self) -> None:
        before = [granted(n, 5, days=0, is_open=False) for n in range(1, 6)]
        done = dict.fromkeys(range(1, 6), 5)
        actions = claims.plan([*before, claim(9), claim(10, 6)], [], world(done=done), NOW)
        self.assertEqual(whats(actions), [(9, "refuse"), (10, "grant")])
        self.assertIn("5 today", actions[0].comment)

    def test_a_title_that_is_no_claims_is_refused_and_never_repeated(self) -> None:
        loud = "Claim: ES findings $(id) ${{ github.token }}\n::error::x"
        actions = claims.plan([claim(1, title=loud)], [], world(), NOW)
        self.assertEqual(whats(actions), [(1, "refuse")])
        self.assertNotIn("$", actions[0].comment)

    def test_a_claim_waits_while_no_release_is_new_enough(self) -> None:
        known = world(releases={"ES": None}, offered={})
        self.assertEqual(claims.plan([claim(1)], [], known, NOW), [])

    def test_only_a_grant_is_ever_read_as_one(self) -> None:
        held = grant.Grant(TAG, (id_of("A", 0),), claims.stamp(NOW))
        planted = f"{grant.OPENING}1{grant.marker(held)}"
        known = world(done={8: 5}, limits={6: 0})
        found = [
            claim(1, 1, title=planted),
            claim(2, 6),
            granted(3, 7, days=30),
            claim(4, 5, labels=frozenset({claims.REFUSED}), title=planted),
            granted(8, 5),
            claim(9, 9),
            claim(10, 9),
        ]
        actions = claims.plan(found, [], known, NOW)
        self.assertEqual({a.what for a in actions}, {"refuse", "expire", "close", "done", "grant"})
        for action in actions:
            with self.subTest(action=action.what, number=action.number):
                self.assertNotIn(planted, action.comment)
                # Even with a marker put into it, a comment that is no grant reads as none.
                marked = action.comment + grant.marker(held)
                comment = {"user": {"id": grant.JOB_ACCOUNT}, "body": marked}
                self.assertIsNone(grant.grant_of([comment]))

    def test_a_marker_holds_only_tags_ids_and_times(self) -> None:
        good = grant.Grant(TAG, (id_of("A", 0),), claims.stamp(NOW))
        self.assertTrue(grant.marker(good))
        loud = 'x"} --> <!-- owl-findings: {'
        for bad in (
            replace(good, release=TAG + loud),
            replace(good, ids=(*good.ids, id_of("A", 1) + loud)),
            replace(good, granted_at=loud),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                grant.marker(bad)

    def test_nothing_left_is_refused(self) -> None:
        known = world(of_norms(A=1), read=frozenset({id_of("A", 0)}))
        self.assertIn("read or claimed", claims.plan([claim(1)], [], known, NOW)[0].comment)


class Lapsing(unittest.TestCase):
    def decided(self, held: Claim, *pulls: Pull, known: World | None = None) -> list[str]:
        return [w for _, w in whats(claims.plan([held], pulls, known or world(), NOW))]

    def test_a_claim_lapses_after_7_idle_days_and_21_in_all(self) -> None:
        self.assertEqual(self.decided(granted(1, days=6)), [])
        self.assertEqual(self.decided(granted(1, days=7)), ["expire"])
        self.assertEqual(self.decided(granted(1, days=20, comments=(ago(days=2),))), [])
        self.assertEqual(self.decided(granted(1, days=21, comments=(ago(days=2),))), ["expire"])

    def test_a_ready_pull_request_holds_its_claim_and_a_draft_does_not(self) -> None:
        pull = Pull(3, 1, ago(days=29), ago(days=29))
        self.assertEqual(self.decided(granted(1, days=30), pull), [])
        self.assertEqual(self.decided(granted(1, days=30), replace(pull, claim=2)), ["expire"])
        self.assertEqual(self.decided(granted(1, days=30), replace(pull, draft=True)), ["expire"])

    def test_7_days_are_left_once_a_hold_ends(self) -> None:
        pull = Pull(3, 1, ago(days=29), ago(days=29), failed=True)
        for days, expected in ((6, []), (7, ["expire"])):
            with self.subTest(days=days):
                failed = replace(pull, failed_at=(ago(days=days),))
                self.assertEqual(self.decided(granted(1, days=30), failed), expected)
                back = replace(pull, failed=False, draft=True, drafted_at=ago(days=days))
                self.assertEqual(self.decided(granted(1, days=30), back), expected)

    def test_a_lapsed_claims_findings_wait_for_the_next_run(self) -> None:
        self.assertEqual(self.decided(granted(1, 5, id_of("N00", 0), days=9)), ["expire"])

    def test_a_closed_claim_is_released_and_a_merged_one_is_done(self) -> None:
        self.assertEqual(self.decided(granted(1, is_open=False)), ["release"])
        done = world(done={1: 5})
        self.assertEqual(self.decided(granted(1, is_open=False), known=done), [])
        self.assertEqual(self.decided(granted(1, days=30), known=done), ["done"])

    def test_a_claim_opened_again_is_not_granted_again(self) -> None:
        held = granted(1, 5, id_of("N00", 0))
        for label in (claims.REFUSED, claims.EXPIRED, claims.RELEASED):
            with self.subTest(label=label):
                self.assertEqual(self.decided(replace(held, labels=frozenset({label}))), ["close"])


class Job(unittest.TestCase):
    def test_only_a_release_as_new_as_the_oldest_allowed_is_offered(self) -> None:
        tags = ["ES-2026-12-24-9", "ZZ-2026-12-25-40", "ES-2027-01-04-12", "ES-2026-12-28-11"]
        oldest = "ES-2026-12-24-11"
        self.assertEqual(claimjob.newest("ES", tags, oldest), "ES-2027-01-04-12")
        self.assertIsNone(claimjob.newest("ES", tags[:2], oldest))

    def test_the_newest_run_of_a_check_counts(self) -> None:
        def check(name: str, result: str | None, at: str) -> dict[str, Any]:
            return {"name": name, "conclusion": result, "startedAt": at, "completedAt": at}

        rollup = [check("lint", "SUCCESS", "2"), check("lint", "FAILURE", "1")]
        self.assertEqual(claimjob.failures(rollup), [])
        rollup += [check("test", "FAILURE", "1"), check("other", "FAILURE", "1")]
        self.assertEqual([c["name"] for c in claimjob.failures(rollup)], ["test"])

    def pull(self, login: str) -> dict[str, Any]:
        return {
            "number": 3,
            "author": {"login": login},
            "createdAt": "2026-12-27T00:00:00Z",
            "files": [{"path": "reviews/ES/7.json"}],
            "isDraft": False,
            "headRefOid": "a" * 40,
            "statusCheckRollup": [],
        }

    def test_only_the_holders_own_pull_request_holds_a_claim(self) -> None:
        commit = {"commit": {"committer": {"date": "2026-12-27T01:00:00Z"}}}
        with mock.patch.object(github, "read", return_value=commit):
            held = claimjob.pull_of(self.pull("reader"), {7: "reader"})
            self.assertEqual(held and held.claim, 7)
            self.assertIsNone(claimjob.pull_of(self.pull("another"), {7: "reader"}))

    def run_job(self, *, on: bool, done: bool = False) -> tuple[list[tuple[Any, ...]], str]:
        """Run the job on claim 7, which waits, or whose batch is on main."""
        held = grant.marker(grant.Grant(TAG, (id_of("A", 0),), "2026-12-28T11:00:00Z"))
        said = [{"user": {"id": grant.JOB_ACCOUNT}, "body": grant.OPENING + held}] if done else []
        issue = {
            "number": 7,
            "title": "Claim: ES findings",
            "state": "open",
            "labels": [{"name": "claim"}, *([{"name": grant.GRANTED}] if done else [])],
            "user": {"id": 5, "login": "reader"},
            "created_at": "2026-12-28T11:00:00Z",
            "updated_at": "2026-12-28T11:00:00Z",
        }

        def listed(path: str) -> list[dict[str, Any]]:
            if path == "releases":
                return [{"tag_name": TAG, "draft": False}]
            if path == "issues/7/comments":
                return said
            return [issue] if path.startswith("issues?state=open") else []

        offered = {
            f["id"]: f
            | {"check": "reference-to-repealed", "on_run_date": "current"}
            | {"rests_on": "parsed-text"}
            for f in of_norms(A=20)
        }
        printed = io.StringIO()
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            config = f'[oldest]\nES = "{TAG}"\n[limits]\n'
            (root / "claims.toml").write_text(config, encoding="utf-8")
            (root / "reviews" / "ES").mkdir(parents=True)
            number, who = (7, 5) if done else (2, 6)
            merged = {
                "claim": number,
                "account": {"account_id": who},
                "findings": [{"id": id_of("A", 0)}],
            }
            (root / f"reviews/ES/{number}.json").write_text(json.dumps(merged), encoding="utf-8")
            (root / "reviews/ES.jsonl").write_text(
                json.dumps({"id": id_of("A", 1)}) + "\n", encoding="utf-8"
            )
            with (
                mock.patch.object(findings, "ROOT", root),
                mock.patch.object(findings, "of_release", return_value=offered),
                mock.patch.object(github, "listed", listed),
                mock.patch.object(github, "gh", return_value="[]"),
                mock.patch.object(github, "send") as send,
                contextlib.redirect_stdout(printed),
            ):
                claimjob.run(NOW, on=on)
        return [call.args for call in send.call_args_list], printed.getvalue()

    def test_the_job_writes_the_grant_first_then_its_labels(self) -> None:
        sent, _ = self.run_job(on=True)
        self.assertEqual([path for _, path, _ in sent], ["issues/7/comments", "issues/7/labels"])
        held = grant.grant_of([{"user": {"id": grant.JOB_ACCOUNT}, "body": sent[0][2]["body"]}])
        self.assertEqual(held and len(held.ids), 18)
        self.assertEqual(sent[1][2], {"labels": [grant.CLAIM, grant.GRANTED]})

    def test_the_job_closes_a_claim_once_its_batch_is_on_main(self) -> None:
        sent, _ = self.run_job(on=True, done=True)
        self.assertEqual([path for _, path, _ in sent], ["issues/7/comments", "issues/7"])
        self.assertEqual(sent[1][2], {"state": "closed", "state_reason": "completed"})

    def test_the_job_writes_nothing_until_it_is_switched_on(self) -> None:
        sent, printed = self.run_job(on=False)
        self.assertEqual(sent, [])
        self.assertIn("would grant #7", printed)


if __name__ == "__main__":
    unittest.main()
