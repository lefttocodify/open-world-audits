"""Parse a collection's raw copies into the Lean data files of one country.

    python tools/parser/parse.py <adapter> <country> <entries> <evidence> <folder>
    python tools/parser/parse.py <adapter> <country> <entries> <evidence> <folder> --shard i/n

<entries> is a JSON Lines file of norm entries of the text mirror, the current one of each norm
of the collection. <evidence> is a folder that holds raw copies as the evidence store does,
each at sha256/<raw_sha256>. The parser reads each norm's raw copy with the adapter for its
publisher's format, checks its SHA-256, and writes one Lean file for each norm it reads to
<folder>/Norms/, named by AuditCore's rule for module names, and <folder>/Collection.lean,
which lists them. It removes any other Lean file from <folder>/Norms/. A norm whose raw copy is
missing or has another hash, that the adapter cannot read, or whose structure normdata.check
refuses is reported and left out, and so is each remark of the adapter on what it left out of
a norm it read. The same inputs always give the same files.

With --shard i/n, it parses only the i-th of n shares of the norms: every n-th norm, in the
order of their ids, from the i-th. The adapter still knows every norm of <entries>, by which
it reads the names a text cites, so each norm reads as it does in a parse of the whole
collection. It writes the Lean files of the share's norms and nothing else, and --summary,
which it then needs, writes what it made of each norm of the share. join.py joins the
summaries of the n shares into the files a parse of the whole collection writes.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, NamedTuple, Protocol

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

Json = dict[str, Any]


class Adapter(Protocol):
    """What every adapter offers: its name, its version, and a parse of one raw copy.

    Its remarks say, one line each, what it left out of the norms it read, or read in another way
    than the publisher gives it: the norm's id, the kind of remark, and any details, set apart by
    a colon and a space.
    """

    name: str
    version: str
    remarks: list[str]

    def parse(self, raw: bytes, entry: NormEntry) -> Norm:
        """Read a raw copy and the norm entry that names it."""
        ...


class Result(NamedTuple):
    """What the parser made of one norm: why it left the norm out, if it did, and its remarks.

    left_out is the line that reports the norm left out, which starts with its id, or None for
    a norm read; remarks are the adapter's remarks on the norm, in the order it made them.
    """

    norm: str
    left_out: str | None
    remarks: list[str]


ADAPTERS: dict[str, Callable[[Sequence[NormEntry]], Adapter]] = {
    es_boe.NAME: es_boe.Adapter,
    zz_consolidated.NAME: zz_consolidated.Adapter,
}


def read_entries(path: Path) -> list[NormEntry]:
    """Read a JSON Lines file of norm entries."""
    lines = path.read_text(encoding="utf-8").splitlines()
    return [entry_from_json(line) for line in lines if line.strip()]


def shard_numbers(shard: str) -> tuple[int, int]:
    """Return i and n of a share given as i/n, with 1 <= i <= n.

    Raises:
        ValueError: where shard is not of that form.
    """
    index, count = (int(part) for part in shard.split("/"))
    if not 1 <= index <= count:
        raise ValueError(f"{shard}: expected i/n with 1 <= i <= n")
    return index, count


def share_of(entries: Sequence[NormEntry], shard: str) -> list[NormEntry]:
    """Return the i-th of n shares of the entries: every n-th norm by id, from the i-th."""
    index, count = shard_numbers(shard)
    return sorted(entries, key=lambda e: e["norm"])[index - 1 :: count]


def raw_copy(evidence: Path, sha256: str) -> bytes:
    """Return the raw copy with this SHA-256 from an evidence folder, checking its hash."""
    raw = (evidence / "sha256" / sha256).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256:
        raise ParseError(f"the raw copy at sha256/{sha256} has another hash")
    return raw


def parse_all(
    adapter: Adapter, entries: Sequence[NormEntry], evidence: Path, write: Callable[[Norm], None]
) -> list[Result]:
    """Parse each norm, in the order of their ids; write each one read as soon as it is read.

    As it holds no norm once it is written, a parse needs memory for one norm at a time.
    """
    results: list[Result] = []
    for entry in sorted(entries, key=lambda e: e["norm"]):
        known = len(adapter.remarks)
        try:
            norm = check(adapter.parse(raw_copy(evidence, entry["raw_sha256"]), entry))
        except (ParseError, OSError) as error:
            line = f"{entry['norm']}: {error}"
            results.append(Result(entry["norm"], line, adapter.remarks[known:]))
            continue
        write(norm)
        results.append(Result(entry["norm"], None, adapter.remarks[known:]))
    return results


def write_norm(folder: Path, country: str, norm: Norm, parser: str) -> None:
    """Write the Lean file of one norm to the folder's Norms/."""
    text = lean_module(norm, country, parser)
    (folder / "Norms" / f"{module_name(norm.id)}.lean").write_text(text, encoding="utf-8")


def write_collection(folder: Path, country: str, read: Sequence[str]) -> None:
    """Write the collection's file, which lists the norms read, and remove other norms' files."""
    written = {f"{module_name(norm)}.lean" for norm in read}
    for path in (folder / "Norms").glob("*.lean"):
        if path.name not in written:
            path.unlink()
    collection = collection_module(country, read)
    (folder / "Collection.lean").write_text(collection, encoding="utf-8")


def summary_of(parser: Json, norms: int, results: Sequence[Result]) -> Json:
    """Return the summary of a parse of a whole collection of norms, from each norm's result.

    It counts the remarks of each kind, then gives each remark.
    """
    ordered = sorted(results, key=lambda r: r.norm)
    remarks = [remark for r in ordered for remark in r.remarks]
    return {
        "parser": parser,
        "norms": norms,
        "parsed": sum(r.left_out is None for r in ordered),
        "left_out": [r.left_out for r in ordered if r.left_out is not None],
        "remark_counts": dict(sorted(Counter(r.split(": ")[1] for r in remarks).items())),
        "remarks": remarks,
    }


def read_norms(results: Sequence[Result]) -> list[str]:
    """Return the norms that were read, in the order of their ids."""
    return sorted(r.norm for r in results if r.left_out is None)


def report(results: Sequence[Result]) -> None:
    """Print each norm left out, and each remark, as a line of its own."""
    for result in results:
        if result.left_out is not None:
            print(f"left out {result.left_out}", file=sys.stderr)
    for result in results:
        for remark in result.remarks:
            print(f"remark: {remark}", file=sys.stderr)


def write_json(path: Path, data: Json) -> None:
    """Write a JSON file, indented, with a newline at its end."""
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main(argv: Sequence[str] | None = None) -> int:
    """Parse a collection as the module docstring says, and return the exit status."""
    arguments = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    arguments.add_argument("adapter", choices=sorted(ADAPTERS))
    arguments.add_argument("country")
    arguments.add_argument("entries", type=Path)
    arguments.add_argument("evidence", type=Path)
    arguments.add_argument("folder", type=Path)
    arguments.add_argument("--summary", type=Path, help="write what was parsed here, as JSON")
    arguments.add_argument("--shard", help="parse only the i-th of n shares of the norms, i/n")
    options = arguments.parse_args(argv)
    if options.shard is not None:
        try:
            shard_numbers(options.shard)
        except ValueError:
            arguments.error(f"--shard {options.shard}: expected i/n, such as 2/8")
        if options.summary is None:
            arguments.error("--shard needs --summary, which join.py reads")
    entries = read_entries(options.entries)
    adapter = ADAPTERS[options.adapter](entries)
    parser = {"name": adapter.name, "version": adapter.version}
    label = f"{adapter.name} {adapter.version}"
    (options.folder / "Norms").mkdir(parents=True, exist_ok=True)
    chosen = entries if options.shard is None else share_of(entries, options.shard)
    results = parse_all(
        adapter,
        chosen,
        options.evidence,
        lambda norm: write_norm(options.folder, options.country, norm, label),
    )
    report(results)
    read = read_norms(results)
    if options.shard is None:
        write_collection(options.folder, options.country, read)
        if options.summary:
            write_json(options.summary, summary_of(parser, len(entries), results))
        print(f"parsed {len(read)} of {len(entries)} norms into {options.folder}")
        return 0
    share = {
        "parser": parser,
        "shard": options.shard,
        "norms": len(entries),
        "entries_sha256": hashlib.sha256(options.entries.read_bytes()).hexdigest(),
        "results": [result._asdict() for result in results],
    }
    write_json(options.summary, share)
    print(
        f"parsed {len(read)} of the {len(chosen)} norms of share {options.shard}, "
        f"of {len(entries)} in all, into {options.folder}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
