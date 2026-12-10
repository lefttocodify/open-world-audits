"""Build a small text mirror from a fixture, for a run that reads no network.

A fixture is a folder under fixtures/ that holds raw copies and the norm entries that name
them:

    entries.jsonl      one norm entry of contract 1 on each line, without raw_sha256
    sources/<norm>.*   the raw copy of each norm, byte for byte as its publisher served it

build writes, into another folder, what a run reads from the text mirror and the evidence
store: the manifest of contract 1, with each entry's raw_sha256 filled in, and each raw copy
under evidence/sha256/<raw_sha256>. The same fixture always gives the same bytes.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

Entry = dict[str, Any]

LICENCES = [
    {
        "licence": "cc-by-4.0",
        "name": "Creative Commons Attribution 4.0 International",
        "url": "https://creativecommons.org/licenses/by/4.0/",
        "licence_class": "open",
    },
    {
        "licence": "es-boe-2024",
        "name": (
            "Condiciones de reutilización de la Agencia Estatal Boletín Oficial del Estado "
            "(licencia tipo de 27 de junio de 2024)"
        ),
        "url": "https://www.boe.es/informacion/aviso_legal/index.php#reutilizacion",
        "licence_class": "open",
    },
]


def document(data: Any) -> bytes:  # noqa: ANN401
    """Return a JSON document as the mirror writes one: indented by two spaces, ending in LF."""
    return (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def line(entry: Entry) -> str:
    """Return a norm entry as one line of a manifest file."""
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def folder_of(jurisdiction: str) -> str:
    """Return the mirror folder of a jurisdiction, such as ZZ--harbour for ZZ/harbour."""
    return jurisdiction.replace("/", "--")


def source_of(fixture: Path, norm: str) -> Path:
    """Return the one file in the fixture's sources that holds the norm's raw copy."""
    found = [path for path in (fixture / "sources").iterdir() if path.stem == norm]
    if len(found) != 1:
        raise ValueError(f"{fixture}: not one raw copy of {norm} in sources/")
    return found[0]


def norm_file(out: Path, folder: str, shard: str, entries: list[Entry]) -> dict[str, Any]:
    """Write one file of norm entries, sorted by norm and fetch, and return its manifest item."""
    path = f"manifest/{folder}/norms/{shard}.jsonl"
    ordered = sorted(entries, key=lambda e: (e["norm"], e["fetched_at"]))
    data = "".join(line(e) + "\n" for e in ordered).encode("utf-8")
    (out / path).parent.mkdir(parents=True, exist_ok=True)
    (out / path).write_bytes(data)
    return {"path": path, "file_sha256": hashlib.sha256(data).hexdigest(), "entries": len(ordered)}


def part(out: Path, jurisdiction: str, shards: dict[str, list[Entry]]) -> dict[str, Any]:
    """Write the manifest's part for one jurisdiction and return its item in manifest.json."""
    folder = folder_of(jurisdiction)
    items = [norm_file(out, folder, shard, shards[shard]) for shard in sorted(shards)]
    data = document(
        {
            "schema": "texts-manifest-jurisdiction/2",
            "jurisdiction": jurisdiction,
            "folder": folder,
            "snapshot_files": [],
            "norm_files": items,
            "capture_files": [],
        }
    )
    path = f"manifest/{folder}.json"
    (out / path).parent.mkdir(parents=True, exist_ok=True)
    (out / path).write_bytes(data)
    return {
        "jurisdiction": jurisdiction,
        "folder": folder,
        "path": path,
        "file_sha256": hashlib.sha256(data).hexdigest(),
        "snapshots": 0,
        "norms": sum(len(entries) for entries in shards.values()),
    }


def build(fixture: Path, out: Path) -> None:
    """Write the manifest and the evidence folder of a fixture into out."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    lines = (fixture / "entries.jsonl").read_text(encoding="utf-8").splitlines()
    shards: dict[str, dict[str, list[Entry]]] = {}
    for text in lines:
        entry: Entry = json.loads(text)
        raw = source_of(fixture, entry["norm"]).read_bytes()
        entry["raw_sha256"] = hashlib.sha256(raw).hexdigest()
        store = out / "evidence" / "sha256" / entry["raw_sha256"]
        store.parent.mkdir(parents=True, exist_ok=True)
        store.write_bytes(raw)
        shard = hashlib.sha256(entry["norm"].encode("utf-8")).hexdigest()[:2]
        shards.setdefault(entry["jurisdiction"], {}).setdefault(shard, []).append(entry)
    jurisdictions = [part(out, j, shards[j]) for j in sorted(shards, key=folder_of)]
    manifest = {"schema": "texts-manifest/1", "licences": LICENCES, "jurisdictions": jurisdictions}
    (out / "manifest.json").write_bytes(document(manifest))
