"""Install elan at a pinned version, then the Lean toolchain this repository names.

    python tools/ci/install_elan.py

For CI on Linux. It downloads elan's release archive for this machine, checks
its SHA-256 against the value pinned below, runs the installer inside it with
no default toolchain, and installs the toolchain named in lean-toolchain. When
GITHUB_PATH is set, elan's folder is added to the PATH of later workflow steps.
To move to a newer elan, change ELAN_VERSION and both hashes together.
"""

from __future__ import annotations

import hashlib
import io
import os
import platform
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ELAN_VERSION = "4.5.0"
# The release archive for each machine, with its SHA-256 as GitHub lists it.
ARCHIVES = {
    "x86_64": (
        "elan-x86_64-unknown-linux-gnu.tar.gz",
        "797beeb1244d07a6887942f85b32b5c03339c5a69adbb24ffa6ca747eb6bd5e4",
    ),
    "aarch64": (
        "elan-aarch64-unknown-linux-gnu.tar.gz",
        "bcbd317af7c5b6a14c55cbaa601045f4bd2513ec36ae38cc0764bd894e270695",
    ),
}
RELEASES = "https://github.com/leanprover/elan/releases/download"
INSTALLER = "elan-init"
TIMEOUT_SECONDS = 300


def archive_for(system: str, machine: str) -> tuple[str, str]:
    """Return the archive name and its SHA-256 for an operating system and a machine."""
    if system != "Linux" or machine not in ARCHIVES:
        message = f"no pinned elan archive for {system} on {machine}; install elan by hand"
        raise ValueError(message)
    return ARCHIVES[machine]


def download(url: str) -> bytes:
    """Return the bytes served at an https address."""
    if not url.startswith("https://"):
        message = f"refusing to download {url}: only https is allowed"
        raise ValueError(message)
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:  # noqa: S310 (https only)
        data: bytes = response.read()
    return data


def check_digest(data: bytes, expected: str) -> None:
    """Raise an error when the SHA-256 of the data is not the expected one."""
    actual = hashlib.sha256(data).hexdigest()
    if actual != expected:
        message = f"the archive's SHA-256 is {actual}, not the pinned {expected}"
        raise ValueError(message)


def write_installer(archive: bytes, folder: Path) -> Path:
    """Write the installer held in a release archive into a folder and return its path."""
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        try:
            member = tar.getmember(INSTALLER)
        except KeyError as error:
            message = f"the archive holds no file named {INSTALLER}"
            raise ValueError(message) from error
        source = tar.extractfile(member) if member.isfile() else None
        if source is None:
            message = f"{INSTALLER} in the archive is not a regular file"
            raise ValueError(message)
        data = source.read()
    path = folder / INSTALLER
    path.write_bytes(data)
    path.chmod(0o755)
    return path


def toolchain(root: Path) -> str:
    """Return the toolchain named in a repository's lean-toolchain file."""
    return (root / "lean-toolchain").read_text(encoding="utf-8").strip()


def elan_folder() -> Path:
    """Return the folder that holds the elan, lean and lake commands."""
    return Path(os.environ.get("ELAN_HOME", Path.home() / ".elan")) / "bin"


def main() -> int:
    """Install elan and the pinned toolchain, and return the exit status."""
    name, digest = archive_for(platform.system(), platform.machine())
    archive = download(f"{RELEASES}/v{ELAN_VERSION}/{name}")
    check_digest(archive, digest)
    with tempfile.TemporaryDirectory() as folder:
        installer = write_installer(archive, Path(folder))
        subprocess.run(
            [str(installer), "-y", "--default-toolchain", "none", "--no-modify-path"], check=True
        )
    bin_folder = elan_folder()
    subprocess.run([str(bin_folder / "elan"), "toolchain", "install", toolchain(ROOT)], check=True)
    github_path = os.environ.get("GITHUB_PATH")
    if github_path:
        with Path(github_path).open("a", encoding="utf-8") as file:
            file.write(f"{bin_folder}\n")
    print(f"elan {ELAN_VERSION} and {toolchain(ROOT)} are installed in {bin_folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
