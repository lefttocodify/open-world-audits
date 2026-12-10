"""Read the norm entries of a text mirror checkout, through its manifest.

The manifest is contract 1 of the text mirror: manifest.json gives the SHA-256 of each
jurisdiction's part, manifest/<folder>.json; each part gives the SHA-256 and the number of
lines of each file of norm entries, manifest/<folder>/norms/<xx>.jsonl. Reading follows that
chain and checks every hash on the way, so the entries read are the ones the SHA-256 of
manifest.json, which texts-pin.toml records, covers. A norm can have several entries, one per
fetch of its raw copy; the one with the latest fetched_at is current.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

Entry = dict[str, Any]


class ManifestError(ValueError):
    """A manifest whose files do not match the hashes and counts it gives."""


def sha256_of(path: Path) -> str:
    """Return the SHA-256 of a file's bytes."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def checked(root: Path, item: dict[str, Any]) -> Path:
    """Return the file an item of the manifest names, once its SHA-256 matches."""
    path = root / str(item["path"])
    if not path.is_file():
        raise ManifestError(f"{item['path']}: missing")
    if sha256_of(path) != item["file_sha256"]:
        raise ManifestError(f"{item['path']}: its SHA-256 is not the one the manifest gives")
    return path


def current_entries(root: Path, folders: Sequence[str]) -> list[Entry]:
    """Return the current norm entry of each norm in the mirror's folders, sorted by norm."""
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    parts = {item["folder"]: item for item in manifest["jurisdictions"]}
    current: dict[str, Entry] = {}
    for folder in folders:
        if folder not in parts:
            continue
        part = json.loads(checked(root, parts[folder]).read_text(encoding="utf-8"))
        count = 0
        for item in part["norm_files"]:
            lines = checked(root, item).read_text(encoding="utf-8").splitlines()
            if len(lines) != item["entries"]:
                raise ManifestError(f"{item['path']}: not {item['entries']} entries")
            for line in lines:
                entry: Entry = json.loads(line)
                count += 1
                known = current.get(entry["norm"])
                if known is None or entry["fetched_at"] > known["fetched_at"]:
                    current[entry["norm"]] = entry
        if count != parts[folder]["norms"]:
            raise ManifestError(f"{folder}: not {parts[folder]['norms']} norm entries")
    return [current[norm] for norm in sorted(current)]
