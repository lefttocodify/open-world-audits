"""Tests for the elan installer. None of them uses the network."""

from __future__ import annotations

import hashlib
import io
import os
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import install_elan


def archive(*members: tarfile.TarInfo) -> bytes:
    """Return a gzipped tar archive holding the members, each file holding b"elan"."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
        for member in members:
            tar.addfile(member, io.BytesIO(b"elan") if member.isfile() else None)
    return buffer.getvalue()


def file_member(name: str) -> tarfile.TarInfo:
    member = tarfile.TarInfo(name)
    member.size = len(b"elan")
    return member


class ArchiveFor(unittest.TestCase):
    def test_pins_an_archive_for_each_linux_machine(self) -> None:
        for machine in ("x86_64", "aarch64"):
            name, digest = install_elan.archive_for("Linux", machine)
            self.assertEqual(name, f"elan-{machine}-unknown-linux-gnu.tar.gz")
            self.assertRegex(digest, r"\A[0-9a-f]{64}\Z")

    def test_refuses_other_systems_and_machines(self) -> None:
        for system, machine in (("Darwin", "arm64"), ("Linux", "riscv64")):
            with self.assertRaises(ValueError):
                install_elan.archive_for(system, machine)


class CheckDigest(unittest.TestCase):
    def test_accepts_the_pinned_digest(self) -> None:
        install_elan.check_digest(b"elan", hashlib.sha256(b"elan").hexdigest())

    def test_refuses_any_other_digest(self) -> None:
        with self.assertRaises(ValueError):
            install_elan.check_digest(b"elan", "0" * 64)


class Download(unittest.TestCase):
    def test_refuses_anything_but_https(self) -> None:
        for url in ("http://example.org/elan.tar.gz", "file:///etc/passwd"):
            with self.assertRaises(ValueError):
                install_elan.download(url)


class WriteInstaller(unittest.TestCase):
    def test_writes_an_executable_installer(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = install_elan.write_installer(archive(file_member("elan-init")), Path(folder))
            self.assertEqual(path.read_bytes(), b"elan")
            self.assertTrue(os.access(path, os.X_OK))

    def test_refuses_an_archive_without_the_installer(self) -> None:
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
            install_elan.write_installer(archive(file_member("README")), Path(folder))

    def test_refuses_an_installer_that_is_a_link(self) -> None:
        link = tarfile.TarInfo("elan-init")
        link.type = tarfile.SYMTYPE
        link.linkname = "/bin/sh"
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ValueError):
            install_elan.write_installer(archive(link), Path(folder))


class Toolchain(unittest.TestCase):
    def test_reads_the_toolchain_named_in_lean_toolchain(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "lean-toolchain").write_text("leanprover/lean4:v4.36.0\n")
            self.assertEqual(install_elan.toolchain(Path(folder)), "leanprover/lean4:v4.36.0")

    def test_this_repository_pins_a_lean_release(self) -> None:
        self.assertRegex(install_elan.toolchain(install_elan.ROOT), r"\Aleanprover/lean4:v\d")

    def test_elan_home_moves_the_folder(self) -> None:
        with mock.patch.dict(os.environ, {"ELAN_HOME": "/opt/elan"}):
            self.assertEqual(install_elan.elan_folder(), Path("/opt/elan/bin"))


if __name__ == "__main__":
    unittest.main()
