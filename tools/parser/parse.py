"""Parse a collection's raw copies into the Lean data files of one country.

    python tools/parser/parse.py <adapter> <country> <entries> <evidence> <folder>

<entries> is a JSON Lines file of norm entries of the text mirror, the current one of each norm
of the collection. <evidence> is a folder that holds raw copies as the evidence store does,
each at sha256/<raw_sha256>. The parser reads each norm's raw copy with the adapter for its
publisher's format, checks its SHA-256, and writes one Lean file for each norm it reads to
<folder>/Norms/, named by AuditCore's rule for module names, and <folder>/Collection.lean,
which lists them. It removes any other file from <folder>/Norms/. A norm whose raw copy is
missing or has another hash, that the adapter cannot read, or whose structure normdata.check
refuses is reported and left out, and so is each remark of the adapter on what it left out of
a norm it read. The same inputs always give the same files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Protocol

import es_boe
import zz_consolidated
from normdata import (
    Norm,
    NormEntry,
    ParseError,
    check,
    collection_module,
    entry_from_json,
    lean_module,
    module_name,
)


class Adapter(Protocol):
    """What every adapter offers: its name, its version, and a parse of one raw copy.

    Its remarks say, one line each, what it left out of the norms it read.
    """

    name: str
    version: str
    remarks: list[str]

    def parse(self, raw: bytes, entry: NormEntry) -> Norm:
        """Read a raw copy and the norm entry that names it."""
        ...


ADAPTERS: dict[str, Callable[[Sequence[NormEntry]], Adapter]] = {
    es_boe.NAME: es_boe.Adapter,
    zz_consolidated.NAME: zz_consolidated.Adapter,
}


def read_entries(path: Path) -> list[NormEntry]:
    """Read a JSON Lines file of norm entries."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [entry_from_json(line) for line in lines if line.strip()]


def raw_copy(evidence: Path, sha256: str) -> bytes:
    """Return the raw copy with this SHA-256 from an evidence folder, checking its hash."""
    raw = (evidence / "sha256" / sha256).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ParseError(f"the raw copy at sha256/{sha256} has another hash")
    return raw


def parse_all(
    adapter: Adapter, entries: Sequence[NormEntry], evidence: Path
) -> tuple[list[Norm], list[str]]:
    """Parse every norm of a collection; return the norms read and a line for each left out."""
    norms: list[Norm] = []
    problems: list[str] = []
    for entry in sorted(entries, key=lambda e: e["norm"]):
        try:
            norms.append(check(adapter.parse(raw_copy(evidence, entry["raw_sha256"]), entry)))
        except (ParseError, OSError) as error:
            problems.append(f"{entry['norm']}: {error}")
    return norms, problems


def write_country(folder: Path, country: str, norms: Sequence[Norm], parser: str) -> None:
    """Write the Lean file of each norm and the collection's file, and remove stale files."""
    norms_folder = folder / "Norms"
    norms_folder.mkdir(parents=True, exist_ok=True)
    written = {f"{module_name(n.id)}.lean" for n in norms}
    for path in norms_folder.glob("*.lean"):
        if path.name not in written:
            path.unlink()
    for norm in norms:
        text = lean_module(norm, country, parser)
        (norms_folder / f"{module_name(norm.id)}.lean").write_text(text, encoding="utf-8")
    collection = collection_module(country, [n.id for n in norms])
    (folder / "Collection.lean").write_text(collection, encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """Parse a collection as the module docstring says, and return the exit status."""
    arguments = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    arguments.add_argument("adapter", choices=sorted(ADAPTERS))
    arguments.add_argument("country")
    arguments.add_argument("entries", type=Path)
    arguments.add_argument("evidence", type=Path)
    arguments.add_argument("folder", type=Path)
    arguments.add_argument("--summary", type=Path, help="write what was parsed here, as JSON")
    options = arguments.parse_args(argv)
    entries = read_entries(options.entries)
    adapter = ADAPTERS[options.adapter](entries)
    norms, problems = parse_all(adapter, entries, options.evidence)
    write_country(options.folder, options.country, norms, f"{adapter.name} {adapter.version}")
    for problem in problems:
        print(f"left out {problem}", file=sys.stderr)
    for remark in adapter.remarks:
        print(f"remark: {remark}", file=sys.stderr)
    if options.summary:
        summary = {
            "parser": {"name": adapter.name, "version": adapter.version},
            "norms": len(entries),
            "parsed": len(norms),
            "left_out": problems,
            "remarks": adapter.remarks,
        }
        options.summary.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(f"parsed {len(norms)} of {len(entries)} norms into {options.folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
