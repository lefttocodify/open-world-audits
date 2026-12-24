"""Read the norm entries of a text mirror checkout, through its manifest.

The manifest is contract 1 of the text mirror: manifest.json gives the SHA-256 of each
jurisdiction's part, manifest/<folder>.json; each part gives the SHA-256 and the number of
lines of each file of norm entries, manifest/<folder>/norms/<xx>.jsonl. Reading follows that
chain and checks every hash on the way, so the entries read are the ones the SHA-256 of
manifest.json, which texts-pin.toml records, covers. A norm can have several entries, one per
fetch of its raw copy; the one with the latest fetched_at is current.

A part's version says which version the lines of its files follow. This reader knows the
versions 1 to 6 of the part, texts-manifest-jurisdiction. Up to the fourth, its norm files hold
texts-norm-entry/1 lines, and from the fifth texts-norm-entry/2 lines, which differ only in that
the entry of a norm as its gazette first published it says so, with first_published and related.
The norm files are all the audit reads: the snapshot, capture, cut and note files that a part
also lists are left alone. A manifest or a part of a version not named here is refused, as its
norm files may no longer mean what this reader takes them to mean.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

Entry = dict[str, Any]

MANIFEST = "texts-manifest/1"
PARTS = tuple(f"texts-manifest-jurisdiction/{version}" for version in range(1, 7))


class ManifestError(ValueError):
    """A manifest whose files do not match its hashes and counts, or of an unknown version."""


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


def require_version(name: str, data: dict[str, Any], versions: Sequence[str]) -> None:
    """Refuse a document of the manifest whose schema is not one of the versions given."""
    if data.get("schema") not in versions:
        raise ManifestError(f"{name}: schema {data.get('schema')!r} is not one this reader knows")


def current_entries(root: Path, folders: Sequence[str]) -> list[Entry]:
    """Return the current norm entry of each norm in the mirror's folders, sorted by norm."""
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    require_version("manifest.json", manifest, [MANIFEST])
    parts = {item["folder"]: item for item in manifest["jurisdictions"]}
    current: dict[str, Entry] = {}
    for folder in folders:
        if folder not in parts:
            continue
        part = json.loads(checked(root, parts[folder]).read_text(encoding="utf-8"))
        require_version(parts[folder]["path"], part, PARTS)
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
