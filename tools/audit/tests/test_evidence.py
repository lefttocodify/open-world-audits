"""Tests for gathering raw copies from local folders and from the evidence store."""

from __future__ import annotations

import hashlib
import http.client
import io
import sys
import tempfile
import unittest
import urllib.error
from collections.abc import Callable
from email.message import Message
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
        urlopen.assert_called_once()
        self.assertEqual(urlopen.call_args.args[0].full_url, STORE + digest)
        self.assertEqual(urlopen.call_args.kwargs, {"timeout": evidence.TIMEOUT})
        self.assertEqual(evidence.stored(self.into, digest).read_bytes(), b"raw")

    def test_a_request_does_not_give_the_name_the_store_refuses(self) -> None:
        with mock.patch("urllib.request.urlopen", return_value=io.BytesIO(b"raw")) as urlopen:
            evidence.download(STORE, sha256(b"raw"))
        agent = urlopen.call_args.args[0].get_header("User-agent")
        self.assertTrue(agent)
        self.assertNotIn("urllib", agent.lower())

    def answers(self, *answers: object) -> mock.Mock:
        """Give urlopen these answers, one for each call, and let no test wait between them."""
        sleep = mock.patch("time.sleep")
        sleep.start()
        self.addCleanup(sleep.stop)
        opened = mock.patch("urllib.request.urlopen", side_effect=list(answers))
        self.addCleanup(opened.stop)
        return opened.start()

    def failure(self, code: int) -> urllib.error.HTTPError:
        """Return the store's answer with an HTTP status that is not a success."""
        return urllib.error.HTTPError(STORE, code, "failed", Message(), None)

    def test_a_copy_the_store_does_not_hold_is_missing(self) -> None:
        digest = sha256(b"raw")
        urlopen = self.answers(self.failure(404))
        self.assertEqual(evidence.gather([digest], self.into, [], STORE), [digest])
        urlopen.assert_called_once()

    def test_a_download_that_fails_is_tried_again(self) -> None:
        digest = sha256(b"raw")
        self.answers(
            self.failure(503),
            http.client.IncompleteRead(b"r"),
            io.BytesIO(b"r"),
            io.BytesIO(b"raw"),
        )
        self.assertEqual(evidence.gather([digest], self.into, [], STORE), [])
        self.assertEqual(evidence.stored(self.into, digest).read_bytes(), b"raw")

    def test_a_store_that_keeps_failing_stops_the_run(self) -> None:
        tries = len(evidence.WAITS) + 1
        cases: dict[str, Callable[[], object]] = {
            "a refusal": lambda: self.failure(403),
            "no answer": lambda: urllib.error.URLError("no such host"),
            "another hash": lambda: io.BytesIO(b"other"),
        }
        for case, answer in cases.items():
            with self.subTest(case=case):
                urlopen = self.answers(*(answer() for _ in range(tries)))
                with self.assertRaises(evidence.StoreError):
                    evidence.gather([sha256(b"raw")], self.into, [], STORE)
                self.assertEqual(urlopen.call_count, tries)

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
