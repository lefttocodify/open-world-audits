"""Read and write this repository's issues with GitHub's own client, gh.

Every value goes to gh as one argument of its own, never through a shell, so nothing in an
issue's title, a comment or a file can run as a command.
"""

from __future__ import annotations

import json
import subprocess
from typing import Any

REPOSITORY = "lefttocodify/open-world-audits"

Json = dict[str, Any]


class GitHubError(RuntimeError):
    """A call to GitHub that failed."""


def gh(*arguments: str, stdin: str | None = None) -> str:
    """Run gh and return what it prints.

    Raises:
        GitHubError: it failed.
    """
    result = subprocess.run(
        ["gh", *arguments],
        input=stdin,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0:
        raise GitHubError(f"gh {arguments[0]} failed: {result.stderr.strip()}")
    return result.stdout


def send(method: str, path: str, body: Json) -> None:
    """Write to a resource of the repository, with the body as JSON on standard input."""
    where = f"repos/{REPOSITORY}/{path}"
    gh("api", "--method", method, where, "--input", "-", stdin=json.dumps(body))


def read(path: str) -> Json:
    """Return one resource of the repository, such as commits/<commit>."""
    found: Json = json.loads(gh("api", f"repos/{REPOSITORY}/{path}"))
    return found


def listed(path: str) -> list[Json]:
    """Return every item of a list of the repository, such as issues/7/comments."""
    lines = gh("api", "--paginate", f"repos/{REPOSITORY}/{path}", "--jq", ".[] | @json")
    return [json.loads(line) for line in lines.splitlines()]


def issue(number: int) -> Json:
    """Return an issue of the repository."""
    return read(f"issues/{number}")
