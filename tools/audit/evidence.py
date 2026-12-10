"""Gather the raw copies a run reads, from local folders or from the evidence store.

The evidence store serves each raw copy at <address><raw_sha256>, where the address is
configuration, such as https://evidence.lefttocodify.com/sha256/. A local folder holds raw
copies the same way, at sha256/<raw_sha256>. gather puts each raw copy a run needs into one
folder, taking it from the first place that has it, and keeps it only if its bytes have the
SHA-256 that names it. A raw copy that no place has is reported, not fatal: the parser leaves
its norm out, and the run counts it as a norm not read.
"""

from __future__ import annotations

import hashlib
import shutil
import urllib.error
import urllib.request
from collections.abc import Iterable, Sequence
from pathlib import Path

TIMEOUT = 60


def stored(folder: Path, sha256: str) -> Path:
    """Return where a folder of raw copies holds the one with this SHA-256."""
    return folder / "sha256" / sha256


def holds(path: Path, sha256: str) -> bool:
    """Say whether a file exists and has this SHA-256."""
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def download(address: str, sha256: str) -> bytes | None:
    """Return the raw copy with this SHA-256 from the evidence store, or None."""
    if not address.startswith("https://"):
        return None
    try:
        with urllib.request.urlopen(address + sha256, timeout=TIMEOUT) as response:  # noqa: S310
            data: bytes = response.read()
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    return data if hashlib.sha256(data).hexdigest() == sha256 else None


def gather(
    hashes: Iterable[str], into: Path, folders: Sequence[Path], address: str | None
) -> list[str]:
    """Put each raw copy into the folder into; return the hashes that no place has."""
    missing = []
    for sha256 in sorted(set(hashes)):
        target = stored(into, sha256)
        if holds(target, sha256):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        source = next(
            (stored(f, sha256) for f in folders if holds(stored(f, sha256), sha256)), None
        )
        if source is not None:
            shutil.copyfile(source, target)
            continue
        data = download(address, sha256) if address else None
        if data is None:
            missing.append(sha256)
        else:
            target.write_bytes(data)
    return missing
