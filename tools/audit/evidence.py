"""Gather the raw copies a run reads, from local folders or from the evidence store.

The evidence store serves each raw copy at <address><raw_sha256>, where the address is
configuration, such as https://evidence.lefttocodify.com/sha256/. A local folder holds raw
copies the same way, at sha256/<raw_sha256>. gather puts each raw copy a run needs into one
folder, taking it from the first place that has it, and keeps it only if its bytes have the
SHA-256 that names it. A raw copy that no place has is reported, not fatal: the parser leaves
its norm out, and the run counts it as a norm not read.

Only the store's answer that it has no such copy, a 404, counts as that. Any other failure, such
as a refusal, a time-out or a copy cut short, is tried again a few times and then stops the run:
it says nothing about what the store holds, and a run that went on would leave norms out for a
reason that is not theirs. The requests name their client, as the store refuses the name that
Python's library gives by default.
"""

from __future__ import annotations

import hashlib
import http.client
import shutil
import time
import urllib.error
import urllib.request
from collections.abc import Iterable, Sequence
from pathlib import Path

TIMEOUT = 60
HEADERS = {"User-Agent": "corpus-audit/1.0"}
# The seconds to wait before each new try of a download that failed.
WAITS = (2, 10, 30)
NOT_FOUND = 404


class StoreError(RuntimeError):
    """A raw copy that the evidence store did not say it lacks, and did not give either."""


def stored(folder: Path, sha256: str) -> Path:
    """Return where a folder of raw copies holds the one with this SHA-256."""
    return folder / "sha256" / sha256


def holds(path: Path, sha256: str) -> bool:
    """Say whether a file exists and has this SHA-256."""
    return path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha256


def fetch(url: str) -> bytes | None:
    """Return what the store serves at an address, or None where it says it holds nothing."""
    request = urllib.request.Request(url, headers=HEADERS)  # noqa: S310
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:  # noqa: S310
            data: bytes = response.read()
    except urllib.error.HTTPError as error:
        if error.code == NOT_FOUND:
            return None
        raise
    return data


def download(address: str, sha256: str) -> bytes | None:
    """Return the raw copy with this SHA-256 from the evidence store, or None if it has none.

    Raises:
        StoreError: where every try failed, or gave bytes with another SHA-256.
    """
    if not address.startswith("https://"):
        return None
    problem = ""
    for wait in (0, *WAITS):
        time.sleep(wait)
        try:
            data = fetch(address + sha256)
        except (http.client.HTTPException, OSError) as error:
            problem = str(error)
            continue
        if data is None or hashlib.sha256(data).hexdigest() == sha256:
            return data
        problem = "what it served has another SHA-256"
    raise StoreError(f"{address}{sha256}: {problem}")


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
