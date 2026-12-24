"""What a claim grants: the findings of a release that one account answers for.

The claim job writes a grant down in a comment on the claim's issue, in a marker. The marker is
read only from a comment of the account the job writes as, told by its numeric id, so nobody
else's comment and no edit of the title changes what a claim holds. The holder is the account
that opened the issue, told by its numeric id too, so an account that renames itself keeps its
claim.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass

from github import Json

# The account that GitHub Actions comments as, github-actions[bot].
JOB_ACCOUNT = 41898282
CLAIM = "claim"
GRANTED = "claim: granted"
MARKER = re.compile(r"<!-- owl-findings: (\{[^\n]*\}) -->")


@dataclass(frozen=True)
class Grant:
    """The findings a claim holds, the release they come from, and when it was granted."""

    release: str
    ids: tuple[str, ...]
    granted_at: str


def marker(grant: Grant) -> str:
    """Return the marker that records a grant in the job's comment."""
    data = {"release": grant.release, "ids": list(grant.ids), "granted_at": grant.granted_at}
    return f"<!-- owl-findings: {json.dumps(data, separators=(',', ':'))} -->"


def grant_of(comments: Iterable[Json]) -> Grant | None:
    """Return what a claim holds, from the job's own comments on it, or None."""
    for comment in comments:
        if comment["user"] and comment["user"]["id"] == JOB_ACCOUNT:
            match = MARKER.search(comment["body"])
            if match:
                data = json.loads(match[1])
                return Grant(data["release"], tuple(data["ids"]), data["granted_at"])
    return None


def labels_of(issue: Json) -> set[str]:
    """Return the names of an issue's labels."""
    return {label["name"] for label in issue["labels"]}


def stands(issue: Json) -> bool:
    """Say whether a claim is granted and open."""
    return issue["state"] == "open" and GRANTED in labels_of(issue)
