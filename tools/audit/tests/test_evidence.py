"""Tests for gathering raw copies from local folders and from the evidence store."""

from __future__ import annotations

import hashlib
import io
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import evidence

STORE = "https://evidence.example/sha256/"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Gather(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.into = self.root / "into"
        self.local = self.root / "local"

    def keep(self, folder: Path, data: bytes, name: str | None = None) -> str:
        path = evidence.stored(folder, name or sha256(data))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return sha256(data)

    def test_takes_a_raw_copy_from_a_folder(self) -> None:
        digest = self.keep(self.local, b"raw")
        missing = evidence.gather([digest, digest], self.into, [self.local], None)
        self.assertEqual(missing, [])
        self.assertEqual(evidence.stored(self.into, digest).read_bytes(), b"raw")

    def test_a_copy_with_another_hash_is_not_taken(self) -> None:
        digest = sha256(b"raw")
        self.keep(self.local, b"altered", digest)
        self.assertEqual(evidence.gather([digest], self.into, [self.local], None), [digest])
        self.assertFalse(evidence.stored(self.into, digest).exists())

    def test_without_a_store_nothing_is_downloaded(self) -> None:
        with mock.patch("urllib.request.urlopen") as urlopen:
            missing = evidence.gather([sha256(b"raw")], self.into, [], None)
        self.assertEqual(missing, [sha256(b"raw")])
        urlopen.assert_not_called()

    def test_downloads_from_the_store_and_checks_the_hash(self) -> None:
        digest = sha256(b"raw")
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"raw")) as urlopen:
            self.assertEqual(evidence.gather([digest], self.into, [], STORE), [])
        urlopen.assert_called_once_with(STORE + digest, timeout=evidence.TIMEOUT)
        self.assertEqual(evidence.stored(self.into, digest).read_bytes(), b"raw")

    def test_a_download_with_another_hash_is_missing(self) -> None:
        digest = sha256(b"raw")
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"other")):
            self.assertEqual(evidence.gather([digest], self.into, [], STORE), [digest])

    def test_a_store_that_does_not_answer_is_not_fatal(self) -> None:
        digest = sha256(b"raw")
        error = urllib.error.URLError("no such host")
        with mock.patch("urllib.request.urlopen", side_effect=error):
            self.assertEqual(evidence.gather([digest], self.into, [], STORE), [digest])

    def test_only_https_is_read(self) -> None:
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertIsNone(evidence.download("http://evidence.example/sha256/", "0" * 64))
            self.assertIsNone(evidence.download("file:///etc/", "0" * 64))
        urlopen.assert_not_called()

    def test_a_copy_already_gathered_is_kept(self) -> None:
        digest = self.keep(self.into, b"raw")
        with mock.patch("urllib.request.urlopen") as urlopen:
            self.assertEqual(evidence.gather([digest], self.into, [], STORE), [])
        urlopen.assert_not_called()


if __name__ == "__main__":
    unittest.main()
