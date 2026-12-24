"""Run the claim job: read the claims, decide with claims.py, and write what it decided.

    python tools/reviews/claimjob.py

.github/workflows/claims.yml runs it from main, on each claim and once a day, one run at a time.
Until the repository variable OWL_CLAIMS is "on", it prints what it would do and writes nothing.

It writes only words of its own, the ids of findings and the numbers of issues: no title,
comment or login of an account is in what it writes or prints.
"""

from __future__ import annotations

import json
import os
import re
import sys
import tomllib
from collections.abc import Callable, Iterable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import batch
import claims
import findings
import github
import grant
from claims import Action, Claim, Pull, World
from github import Json

SWITCH = "OWL_CLAIMS"
# How long a claim that was closed may wait for the run that marks it released.
RECENT = timedelta(days=30)
# The jobs of ci.yml that a batch must pass.
CHECKS = frozenset({"lint", "test", "build", "commits", "batch"})
FAILED = frozenset({"FAILURE", "TIMED_OUT", "STARTUP_FAILURE"})
PULL_FIELDS = "number,author,createdAt,files,isDraft,headRefOid,statusCheckRollup"


def run_of(tag: str) -> int:
    """Return the number of the workflow run that made a release, which ends its tag."""
    return int(tag.rsplit("-", 1)[1])


def newest(country: str, tags: Iterable[str], oldest: str) -> str | None:
    """Return a country's newest release, or None where none is as new as the oldest allowed."""
    form = re.compile(re.escape(country) + r"-\d{4}-\d{2}-\d{2}-\d+")
    found = [t for t in tags if form.fullmatch(t) and run_of(t) >= run_of(oldest)]
    return max(found, key=run_of, default=None)


def world_of(root: Path) -> World:
    """Read what main holds, and the newest release of each country that is offered."""
    config = tomllib.loads((root / "claims.toml").read_text(encoding="utf-8"))
    tags = [r["tag_name"] for r in github.listed("releases") if not r["draft"]]
    read: set[str] = set()
    done: dict[int, int] = {}
    for path in sorted((root / batch.FOLDER).rglob("*.json")):
        merged = json.loads(path.read_text(encoding="utf-8"))
        done[merged["claim"]] = merged["account"]["account_id"]
        read.update(reading["id"] for reading in merged["findings"])
    for path in sorted((root / batch.FOLDER).glob("*.jsonl")):
        lines = path.read_text(encoding="utf-8").splitlines()
        read.update(json.loads(line)["id"] for line in lines if line.strip())
    releases: dict[str, str | None] = {}
    offered: dict[str, list[Json]] = {}
    for country, oldest in config["oldest"].items():
        releases[country] = tag = newest(country, tags, oldest)
        if tag is None:
            print(f"no release of {country} is as new as {oldest}, so its claims wait")
            continue
        offered[country] = [f for f in findings.of_release(tag).values() if findings.offered(f)]
    limits = {int(account): most for account, most in config["limits"].items()}
    return World(releases, offered, frozenset(read), done, limits)


def claim_of(issue: Json, now: datetime) -> Claim:
    """Read a claim, with its comments where they matter.

    Those of a claim closed before today say nothing that a decision reads.
    """
    matter = issue["state"] == "open" or issue["updated_at"][:10] == claims.day(now)
    comments = github.listed(f"issues/{issue['number']}/comments") if matter else []
    who = issue["user"]["id"]
    own = [comment for comment in comments if comment["user"] and comment["user"]["id"] == who]
    return Claim(
        number=issue["number"],
        title=issue["title"],
        account_id=who,
        created_at=claims.parse_time(issue["created_at"]),
        is_open=issue["state"] == "open",
        labels=frozenset(grant.labels_of(issue)),
        grant=grant.grant_of(comments),
        comments=tuple(claims.parse_time(comment["created_at"]) for comment in own),
    )


def claims_of(now: datetime) -> tuple[list[Claim], dict[int, str]]:
    """Return the open claims and those closed lately, and the login of each one's account."""
    since = claims.stamp(now - RECENT)
    issues = github.listed("issues?state=open&per_page=100")
    issues += github.listed(f"issues?state=closed&labels={grant.CLAIM}&since={since}&per_page=100")
    found = [
        issue
        for issue in issues
        if "pull_request" not in issue
        and issue["user"]
        and (issue["title"].startswith("Claim: ") or grant.CLAIM in grant.labels_of(issue))
    ]
    return [claim_of(i, now) for i in found], {i["number"]: i["user"]["login"] for i in found}


def failures(rollup: Iterable[Json]) -> list[Json]:
    """Return the checks whose newest run failed."""
    latest: dict[str, Json] = {}
    for check in sorted(rollup, key=lambda check: check.get("startedAt") or "9999"):
        latest[check.get("name") or ""] = check
    return [c for name, c in latest.items() if name in CHECKS and c.get("conclusion") in FAILED]


def pull_of(item: Json, holders: dict[int, str]) -> Pull | None:
    """Read an open pull request, or return None where it adds no batch of its account's claim."""
    paths = [batch.PATH.fullmatch(file["path"]) for file in item["files"]]
    login = (item["author"] or {}).get("login")
    held = [int(m["claim"]) for m in paths if m and holders.get(int(m["claim"])) == login]
    if not held:
        return None
    failed = failures(item["statusCheckRollup"] or [])
    commit = github.read(f"commits/{item['headRefOid']}")
    drafted = []
    if item["isDraft"]:
        events = github.listed(f"issues/{item['number']}/timeline")
        drafted = [e["created_at"] for e in events if e.get("event") == "convert_to_draft"]
    return Pull(
        number=item["number"],
        claim=held[0],
        created_at=claims.parse_time(item["createdAt"]),
        head_date=claims.parse_time(commit["commit"]["committer"]["date"]),
        failed_at=tuple(claims.parse_time(c["completedAt"]) for c in failed if c["completedAt"]),
        failed=bool(failed),
        draft=item["isDraft"],
        drafted_at=claims.parse_time(max(drafted)) if drafted else None,
    )


def pulls_of(holders: dict[int, str]) -> list[Pull]:
    """Return the open pull requests that add a batch of their own account's claim."""
    where = ("--repo", github.REPOSITORY, "--state", "open", "--limit", "500")
    items = json.loads(github.gh("pr", "list", *where, "--json", PULL_FIELDS))
    return [pull for item in items if (pull := pull_of(item, holders))]


def apply(action: Action) -> None:
    """Carry out one action: the comment, then the labels, then the close.

    The comment comes first, since it is what records a grant: a run that stops after it leaves
    a claim that the next run reads as granted.
    """
    issue = f"issues/{action.number}"
    if action.comment:
        github.send("POST", f"{issue}/comments", {"body": action.comment})
    if action.add:
        github.send("POST", f"{issue}/labels", {"labels": list(action.add)})
    for label in action.remove:
        github.send("DELETE", f"{issue}/labels/{label.replace(' ', '%20')}", {})
    if action.close:
        github.send("PATCH", issue, {"state": "closed", "state_reason": action.close})


def run(now: datetime, *, on: bool, write: Callable[[Action], None] = apply) -> None:
    """Decide everything that waits, print it, and write it where claims are on."""
    world = world_of(findings.ROOT)
    found, holders = claims_of(now)
    actions = claims.plan(found, pulls_of(holders), world, now)
    for action in actions:
        print(f"{'' if on else 'would '}{action.what} #{action.number}")
        if on:
            write(action)
    print(f"{len(actions)} decisions")


def main() -> int:
    """Run the job, and return the exit status."""
    on = os.environ.get(SWITCH) == "on"
    if not on:
        print(f"{SWITCH} is not 'on', so claims are not open: deciding without writing")
    try:
        run(datetime.now(UTC), on=on)
    except github.GitHubError as error:
        print(f"the claim job failed: {batch.shown(str(error))}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
