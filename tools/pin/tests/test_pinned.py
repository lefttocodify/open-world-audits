"""Tests for reading a file of the text mirror at the pinned commit, from a local repository."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pinned

VECTORS = "schemas/vectors/es-provision-ids.json"
# Git with none of the machine's settings, such as hooks or signing, and a made-up author.
GIT_ENVIRONMENT = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Ada Example",
    "GIT_AUTHOR_EMAIL": "ada@example.org",
    "GIT_COMMITTER_NAME": "Ada Example",
    "GIT_COMMITTER_EMAIL": "ada@example.org",
}


def git(folder: Path, *arguments: str) -> str:
    """Run git in a folder and return what it prints."""
    environment = {k: v for k, v in os.environ.items() if k not in pinned.REDIRECTS}
    result = subprocess.run(
        ["git", "-C", str(folder), *arguments],
        capture_output=True,
        check=True,
        text=True,
        env=environment,
    )
    return result.stdout.strip()


class Read(unittest.TestCase):
    def setUp(self) -> None:
        patcher = mock.patch.dict(os.environ, GIT_ENVIRONMENT)
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.source = self.folder / "texts"
        self.cache = self.folder / "cache"
        git(self.folder, "init", "--quiet", str(self.source))
        # What GitHub allows, and a local repository does not unless told: a fetch of one
        # commit by its hash, without the contents of its files.
        git(self.source, "config", "uploadpack.allowFilter", "true")
        git(self.source, "config", "uploadpack.allowAnySHA1InWant", "true")
        self.first = self.commit(b'{"cases": []}\n')
        self.second = self.commit(b'{"cases": [1]}\n')

    def commit(self, data: bytes) -> str:
        path = self.source / VECTORS
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        git(self.source, "add", "--all")
        git(self.source, "commit", "--quiet", "--message", "Add the vectors")
        return git(self.source, "rev-parse", "HEAD")

    def pin(self, commit: str) -> pinned.Pin:
        return pinned.Pin("lefttocodify/open-world-texts", commit, self.source.as_uri())

    def test_reads_the_file_at_the_pinned_commit(self) -> None:
        self.assertEqual(pinned.read(VECTORS, self.pin(self.first), self.cache), b'{"cases": []}\n')
        later = pinned.read(VECTORS, self.pin(self.second), self.cache)
        self.assertEqual(later, b'{"cases": [1]}\n')

    def test_a_commit_is_fetched_once(self) -> None:
        pinned.read(VECTORS, self.pin(self.first), self.cache)
        shutil.rmtree(self.source)
        self.assertEqual(pinned.read(VECTORS, self.pin(self.first), self.cache), b'{"cases": []}\n')

    def test_only_the_pinned_commit_is_fetched(self) -> None:
        git_dir = pinned.repository(self.pin(self.second), self.cache)
        self.assertEqual(pinned.git(git_dir, "rev-list", "--all").decode().split(), [self.second])

    def test_a_file_the_commit_lacks_is_an_error(self) -> None:
        with self.assertRaisesRegex(pinned.PinError, "schemas/vectors/none.json at commit"):
            pinned.read("schemas/vectors/none.json", self.pin(self.first), self.cache)

    def test_a_commit_the_mirror_lacks_is_an_error(self) -> None:
        with self.assertRaisesRegex(pinned.PinError, "git fetch failed"):
            pinned.read(VECTORS, self.pin("1" * 40), self.cache)

    def test_a_pin_with_no_commit_is_an_error(self) -> None:
        with self.assertRaisesRegex(pinned.PinError, "pins no commit"):
            pinned.read(VECTORS, self.pin(pinned.NO_COMMIT), self.cache)


class Load(unittest.TestCase):
    def test_fetches_the_pinned_commit_from_github(self) -> None:
        with mock.patch.dict(os.environ, {"TEXTS_URL": ""}):
            pin = pinned.load()
        self.assertEqual(pin.repo, "lefttocodify/open-world-texts")
        self.assertRegex(pin.commit, r"^[0-9a-f]{40}$")
        self.assertEqual(pin.url, "https://github.com/lefttocodify/open-world-texts.git")

    def test_texts_url_gives_another_address(self) -> None:
        with mock.patch.dict(os.environ, {"TEXTS_URL": "file:///srv/texts"}):
            self.assertEqual(pinned.load().url, "file:///srv/texts")

    def test_texts_cache_gives_another_folder(self) -> None:
        with mock.patch.dict(os.environ, {"TEXTS_CACHE": "/srv/cache"}):
            self.assertEqual(pinned.cache(), Path("/srv/cache"))
        with mock.patch.dict(os.environ, {"TEXTS_CACHE": ""}):
            self.assertEqual(pinned.cache(), pinned.ROOT / ".lake" / "texts")


if __name__ == "__main__":
    unittest.main()
