"""The claim job's decisions: which claims are granted, refused, released, or lapse.

A claim is an issue titled `Claim: <country> findings`, opened with the claim form. The job runs
one at a time, and each run decides everything that waits:

- a claim whose batch is on main is done, and is closed;
- a granted claim that was closed is released, and its findings are open again;
- a granted claim lapses after 7 days without activity, and after 21 days in all. The holder's
  comments on it and their pull request for the batch are activity. That pull request holds it
  past both while it is open, not a draft and with no check failed. When the hold ends, the 7
  days count from that day at the earliest, and the 21 days end no sooner than 7 days after it;
- every pending claim, oldest first, is granted the next findings of the newest release, or
  refused. An account holds 1 claim until a batch of its own is on main, then 3, or fewer where
  claims.toml says so, and is granted 5 a day at most, by the day in UTC.

Every open claim's findings are counted before any is granted, and each grant counts for the
next, so no two claims hold the same finding. Accounts are told apart by their numeric ids.

When a claim lapses, and what holds it, is the rule of open-world-laws: Lease, Hold and lapse
follow its tools/owllib/claims.py. Nothing here talks to GitHub; claimjob.py does.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from github import Json
from grant import CLAIM, GRANTED, OPENING, Grant, marker

REFUSED = "claim: refused"
RELEASED = "claim: released"
EXPIRED = "claim: expired"
OUTCOMES = (GRANTED, REFUSED, RELEASED, EXPIRED)
TITLE = re.compile(r"Claim: (?P<country>[A-Z]{2}) findings")

FIRST_LIMIT = 1
PROVEN_LIMIT = 3
DAILY_LIMIT = 5
SMALLEST = 20
LARGEST = 25
LEASE = timedelta(days=7)
LONGEST = timedelta(days=21)

# How docs/checking-findings.md runs batch.py, from the root of a clone.
COMMAND = "uv run --python 3.12 --no-project python tools/reviews/batch.py"

COMPLETED = "completed"
NOT_PLANNED = "not_planned"


def parse_time(text: str) -> datetime:
    """Read a time as GitHub writes it, such as 2026-12-10T08:00:00Z."""
    return datetime.fromisoformat(text).astimezone(UTC)


def stamp(moment: datetime) -> str:
    """Write a time as the project does: RFC 3339, in UTC, to the second."""
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def day(moment: datetime) -> str:
    """Write the day of a time, in UTC."""
    return stamp(moment)[:10]


@dataclass(frozen=True)
class Claim:
    """A claim, with what the decisions read of its issue."""

    number: int
    title: str
    account_id: int
    created_at: datetime
    is_open: bool
    labels: frozenset[str]
    grant: Grant | None = None
    """What the job granted it, from the job's own comment."""
    comments: tuple[datetime, ...] = ()
    """When its account commented on it."""

    @property
    def outcome(self) -> str | None:
        """Return the label of what happened to the claim, or None while it waits.

        A claim that holds a grant and no label is granted: a run that stopped between the
        comment and the label left it so.
        """
        label = next((label for label in OUTCOMES if label in self.labels), None)
        return label or (GRANTED if self.grant else None)


@dataclass(frozen=True)
class Pull:
    """An open pull request that adds the batch of a claim, by the claim's account."""

    number: int
    claim: int
    created_at: datetime
    head_date: datetime | None
    failed_at: tuple[datetime, ...] = ()
    """When each check that failed on its head ended."""
    failed: bool = False
    draft: bool = False
    drafted_at: datetime | None = None


@dataclass(frozen=True)
class Hold:
    """Something that keeps a claim from lapsing, or that did, until it ended."""

    ended_at: datetime | None = None
    ended_by: str = ""


@dataclass(frozen=True)
class Action:
    """One thing for the job to do on an issue."""

    number: int
    what: str
    comment: str = ""
    add: tuple[str, ...] = ()
    remove: tuple[str, ...] = ()
    close: str | None = None


@dataclass(frozen=True)
class World:
    """What main and the releases say: what is offered, what is read, and by whom."""

    releases: Mapping[str, str | None]
    """The newest release of each country offered, or None while none is new enough."""
    offered: Mapping[str, Sequence[Json]]
    """The findings of each release that contributors read."""
    read: frozenset[str]
    """The ids that a batch or a maintainer's review on main holds."""
    done: Mapping[int, int]
    """The account of each batch on main, by its claim."""
    limits: Mapping[int, int]
    """The most claims an account may hold, where claims.toml says fewer."""


@dataclass
class Counted:
    """What the claims hold so far in a run: the findings, and the claims of each account."""

    taken: set[str]
    holding: Counter[int] = field(default_factory=Counter)
    today: Counter[int] = field(default_factory=Counter)


def pull_holds(pulls: Iterable[Pull]) -> list[Hold]:
    """Return how a claim's pull requests hold it, or held it."""
    holds: list[Hold] = []
    for pull in pulls:
        what = f"pull request #{pull.number}"
        if not (pull.draft or pull.failed):
            holds.append(Hold())
        if pull.failed_at:
            holds.append(Hold(max(pull.failed_at), f"a check of {what} failed"))
        if pull.draft and pull.drafted_at is not None:
            holds.append(Hold(pull.drafted_at, f"{what} went back to draft"))
    return holds


def lapse(claim: Claim, granted_at: datetime, pulls: Sequence[Pull], now: datetime) -> str | None:
    """Say why a granted claim has lapsed, or return None while it stands."""
    holds = pull_holds(pulls)
    if any(hold.ended_at is None for hold in holds):
        return None
    times = [granted_at, *claim.comments]
    for pull in pulls:
        times += [pull.created_at, min(pull.head_date or pull.created_at, now)]
    latest = max(times)
    idle = f"there has been no activity on it or on a pull request since {day(latest)}"
    ends = [
        (min(hold.ended_at, now), hold.ended_by)
        for hold in holds
        if hold.ended_at is not None and hold.ended_at > granted_at
    ]
    longest = granted_at + LONGEST
    if ends:
        ended_at, ended_by = max(ends)
        longest = max(longest, ended_at + LEASE)
        if ended_at >= latest:
            latest = ended_at
            idle = f"{ended_by} on {day(ended_at)}, and there has been no activity since"
    if now >= longest:
        return f"it was granted on {day(granted_at)}, and 21 days is the longest it can be held"
    return None if now - latest < LEASE else idle


def next_batch(offered: Iterable[Json], taken: set[str]) -> list[str]:
    """Return the ids of the next findings to grant, those that taken does not hold.

    The findings of one citing norm stay together, so that its text is read once, unless they
    are more than a batch holds. Norms that cite provisions of their own come first, since the
    known misreadings gather there.
    """
    norms: dict[str, list[tuple[str, str]]] = {}
    own: set[str] = set()
    for finding in offered:
        citing, cited = finding["texts"]
        if finding["id"] not in taken:
            norms.setdefault(citing["norm"], []).append((citing["provision"], finding["id"]))
            if citing["norm"] == cited["norm"]:
                own.add(citing["norm"])
    batch: list[str] = []
    for norm in sorted(norms, key=lambda norm: (norm not in own, norm)):
        ids = [id_ for _, id_ in sorted(norms[norm])]
        if not batch and len(ids) > LARGEST:
            return ids[:SMALLEST]
        if len(batch) + len(ids) <= LARGEST:
            batch += ids
        if len(batch) >= SMALLEST:
            break
    return batch


def limit(account_id: int, world: World) -> int:
    """Return how many claims an account may hold at once."""
    usual = PROVEN_LIMIT if account_id in world.done.values() else FIRST_LIMIT
    return min(usual, world.limits.get(account_id, usual))


def grant_message(claim: Claim, country: str, held: Grant, now: datetime) -> str:
    """Return the job's comment that grants a claim, with the marker that records it."""
    ids = "\n".join(f"- `{id_}`" for id_ in held.ids)
    return (
        f"{OPENING}{len(held.ids)} findings of the release {held.release}, to read by "
        f"{day(now + LONGEST)}.\n\n{ids}\n\n"
        f"Run `{COMMAND} new {claim.number}` to write "
        f"`reviews/{country}/{claim.number}.json` and the texts to read. The claim lapses after 7 "
        "days without activity, and after 21 days in all, but not while your pull request is "
        "ready and no check of it has failed. To give it up, close this issue and say why.\n\n"
        f"{marker(held)}"
    )


def refusal(claim: Claim, reason: str) -> Action:
    """Return the action that refuses a claim."""
    comment = f"Refused: {reason}."
    return Action(claim.number, "refuse", comment, add=(REFUSED,), close=NOT_PLANNED)


def standing(
    claim: Claim, held: Grant, world: World, pulls: Iterable[Pull], now: datetime
) -> Action | None:
    """Decide whether an open granted claim is done or has lapsed; None when it stands."""
    if claim.number in world.done:
        return Action(claim.number, "done", "This batch is on main.", close=COMPLETED)
    mine = [pull for pull in pulls if pull.claim == claim.number]
    reason = lapse(claim, parse_time(held.granted_at), mine, now)
    if reason is None:
        return None
    comment = f"This claim has lapsed: {reason}. Its findings are open again."
    return Action(claim.number, "expire", comment, (EXPIRED,), (GRANTED,), NOT_PLANNED)


def decide_pending(
    pending: Iterable[Claim], world: World, counted: Counted, now: datetime
) -> list[Action]:
    """Grant or refuse each pending claim, oldest first, and count what each grant takes."""
    actions: list[Action] = []
    for claim in sorted(pending, key=lambda claim: (claim.created_at, claim.number)):
        who = claim.account_id
        match = TITLE.fullmatch(claim.title.strip())
        country = match["country"] if match else ""
        most = limit(who, world)
        if country not in world.releases:
            offered = ", ".join(f"'Claim: {name} findings'" for name in sorted(world.releases))
            actions.append(refusal(claim, f"the title of a claim is one of {offered}"))
        elif (release := world.releases[country]) is None:
            continue  # It waits for a release that claims may be granted from.
        elif most == 0:
            actions.append(refusal(claim, "a maintainer has paused this account's claims"))
        elif counted.holding[who] >= most:
            why = f"this account holds {counted.holding[who]} open, and may hold {most} at once"
            actions.append(refusal(claim, why))
        elif counted.today[who] >= DAILY_LIMIT:
            why = f"this account was granted {DAILY_LIMIT} today, the most in a day (UTC)"
            actions.append(refusal(claim, why))
        elif not (ids := next_batch(world.offered[country], counted.taken)):
            actions.append(refusal(claim, "every finding offered is read or claimed"))
        else:
            counted.taken.update(ids)
            counted.holding[who] += 1
            counted.today[who] += 1
            held = Grant(release, tuple(sorted(ids)), stamp(now))
            comment = grant_message(claim, country, held, now)
            actions.append(Action(claim.number, "grant", comment, add=(CLAIM, GRANTED)))
    return actions


def plan(
    claims: Iterable[Claim], pulls: Sequence[Pull], world: World, now: datetime
) -> list[Action]:
    """Decide everything that waits. claims holds each open claim, and those closed lately."""
    actions: list[Action] = []
    pending: list[Claim] = []
    counted = Counted(set(world.read))
    for claim in sorted(claims, key=lambda claim: claim.number):
        held, outcome = claim.grant, claim.outcome
        if held and held.granted_at[:10] == day(now):
            counted.today[claim.account_id] += 1
        if not claim.is_open:
            if outcome == GRANTED and GRANTED in claim.labels and claim.number not in world.done:
                actions.append(Action(claim.number, "release", "", (RELEASED,), (GRANTED,)))
        elif outcome is None:
            pending.append(claim)
        elif outcome == GRANTED and held:
            action = standing(claim, held, world, pulls, now)
            if action is None:
                counted.taken.update(held.ids)
                counted.holding[claim.account_id] += 1
                if GRANTED not in claim.labels:
                    action = Action(claim.number, "label", add=(CLAIM, GRANTED))
            if action is not None:
                actions.append(action)
        else:
            comment = "This claim was decided already. To claim findings, open a new one."
            actions.append(Action(claim.number, "close", comment, close=NOT_PLANNED))
    return actions + decide_pending(pending, world, counted, now)
