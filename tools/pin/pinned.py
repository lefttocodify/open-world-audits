"""Read a file of the text mirror at the commit texts-pin.toml names.

A run reads the mirror's manifest from a checkout whose manifest.json has the SHA-256 the pin
gives. A file the manifest does not list, such as the test vectors under schemas/vectors/, is
read here at the pinned commit itself, with git: the commit is fetched alone, at depth 1 and
without the contents of its files, into a bare repository, and git fetches a file's content the
first time it is read. What is read is what the pinned commit holds, as git names a commit by
the hash of its tree and a file by the hash of its content.

The bare repository is kept in the folder TEXTS_CACHE names, or else in .lake/texts of this
repository, so each commit is fetched once. It is fetched from the address TEXTS_URL gives, or
else from the pin's repository on GitHub.
"""

from __future__ import annotations

import os
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PIN = ROOT / "texts-pin.toml"
NO_COMMIT = "0" * 40
# What git reads from the environment to find a repository other than the one it is given.
REDIRECTS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_COMMON_DIR",
)


class PinError(ValueError):
    """A file that cannot be read at the pinned commit."""


@dataclass(frozen=True)
class Pin:
    """A commit of the text mirror, and where to fetch it from."""

    repo: str
    commit: str
    url: str


def load(path: Path = PIN) -> Pin:
    """Return the commit a pin names, and the address to fetch it from."""
    with path.open("rb") as file:
        data = tomllib.load(file)
    repo, commit = str(data["repo"]), str(data["commit"])
    return Pin(repo, commit, os.environ.get("TEXTS_URL") or f"https://github.com/{repo}.git")


def cache() -> Path:
    """Return the folder that keeps the fetched commits."""
    configured = os.environ.get("TEXTS_CACHE")
    return Path(configured) if configured else ROOT / ".lake" / "texts"


def git(git_dir: Path | None, *arguments: str) -> bytes:
    """Run git, on a bare repository when one is named, and return what it prints."""
    command = ["git", *([f"--git-dir={git_dir}"] if git_dir is not None else []), *arguments]
    environment = {k: v for k, v in os.environ.items() if k not in REDIRECTS}
    environment["GIT_TERMINAL_PROMPT"] = "0"
    result = subprocess.run(command, capture_output=True, check=False, env=environment)
    if result.returncode != 0:
        message = result.stderr.decode("utf-8", "replace").strip()
        raise PinError(f"git {arguments[0]} failed: {message}")
    return result.stdout


def has_commit(git_dir: Path, commit: str) -> bool:
    """Say whether a bare repository holds a commit, fetched under refs/pins/<commit>.

    Only the reference is read: asking for an object that is missing would make git fetch it,
    with all its history.
    """
    try:
        found = git(git_dir, "rev-parse", "--verify", "--quiet", f"refs/pins/{commit}")
    except PinError:
        return False
    return found.decode("ascii").strip() == commit


def repository(pin: Pin, folder: Path) -> Path:
    """Return the bare repository in a folder that holds the pinned commit, fetching it if needed.

    The commit is kept under refs/pins/<commit>, so that git's housekeeping never removes it.
    """
    if pin.commit == NO_COMMIT:
        raise PinError("texts-pin.toml pins no commit of the text mirror yet")
    git_dir = folder / f"{pin.repo.replace('/', '--')}.git"
    if not (git_dir / "HEAD").is_file():
        git_dir.mkdir(parents=True, exist_ok=True)
        git(None, "init", "--bare", "--quiet", str(git_dir))
        git(git_dir, "remote", "add", "texts", pin.url)
    git(git_dir, "remote", "set-url", "texts", pin.url)
    if not has_commit(git_dir, pin.commit):
        git(
            git_dir,
            "fetch",
            "--quiet",
            "--no-tags",
            "--depth=1",
            "--filter=blob:none",
            "texts",
            f"+{pin.commit}:refs/pins/{pin.commit}",
        )
    if not has_commit(git_dir, pin.commit):
        raise PinError(f"{pin.url} did not give commit {pin.commit}")
    return git_dir


def read(path: str, pin: Pin | None = None, folder: Path | None = None) -> bytes:
    """Return the bytes of a file of the mirror at the pinned commit."""
    pinned = pin or load()
    git_dir = repository(pinned, folder or cache())
    try:
        return git(git_dir, "cat-file", "blob", f"{pinned.commit}:{path}")
    except PinError as error:
        raise PinError(
            f"{path} at commit {pinned.commit[:12]} of {pinned.repo}: {error}"
        ) from error
