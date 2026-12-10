"""Join the shares of a parse into the files that one parse of the whole collection writes.

    python tools/parser/join.py <country> <folder> <share>... --summary <file>

parse.py --shard i/n parses the i-th of n shares of a collection's norms: it writes their Lean
files to <folder>/Norms/, and to its --summary, a <share> file, what it made of each norm of
the share. Given the files of all n shares of one parse, with the Lean files of their norms in
<folder>/Norms/, join.py writes <folder>/Collection.lean, which lists every norm the shares
read, removes any other Lean file from <folder>/Norms/, and writes to <file> the summary that
parse.py writes when it parses the whole collection at once. The files are the same, byte for
byte, however many shares the parse was split into. It refuses shares that are not the n
shares of one parse of one collection: a share missing or given twice, shares of different
counts, parsers or entries, a norm in two shares, results that do not add up to the norms of
the collection, or a norm read whose Lean file is not in <folder>/Norms/.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from normdata import module_name
from parse import Json, Result, read_norms, shard_numbers, summary_of, write_collection, write_json

SAME = ("parser", "norms", "entries_sha256")


class JoinError(ValueError):
    """Shares that are not the shares of one parse of one collection."""


def results_of(shares: Sequence[Json]) -> list[Result]:
    """Return every norm's result from the n shares of one parse, in the order of their ids.

    Raises:
        JoinError: where the shares are not the n shares of one parse of one collection.
    """
    if not shares:
        raise JoinError("no share to join")
    for share in shares:
        if set(share) != {*SAME, "shard", "results"}:
            raise JoinError("a share is not what parse.py --shard writes")
    for key in SAME:
        if len({json.dumps(share[key], sort_keys=True) for share in shares}) != 1:
            raise JoinError(f"the shares do not have the same {key}")
    try:
        numbers = sorted(shard_numbers(share["shard"]) for share in shares)
    except ValueError as error:
        raise JoinError(f"a share is not of the form i/n: {error}") from None
    count = numbers[0][1]
    if numbers != [(index, count) for index in range(1, count + 1)]:
        given = ", ".join(share["shard"] for share in shares)
        raise JoinError(f"expected the shares 1/{count} to {count}/{count} once each, not {given}")
    try:
        results = [Result(**item) for share in shares for item in share["results"]]
    except TypeError:
        raise JoinError("a share's results are not what parse.py --shard writes") from None
    norms = [result.norm for result in results]
    if len(set(norms)) != len(norms):
        raise JoinError("a norm is in two shares")
    if len(norms) != shares[0]["norms"]:
        raise JoinError(f"the shares hold {len(norms)} norms, not the {shares[0]['norms']} given")
    return sorted(results, key=lambda r: r.norm)


def main(argv: Sequence[str] | None = None) -> int:
    """Join the shares of a parse as the module docstring says, and return the exit status."""
    arguments = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    arguments.add_argument("country")
    arguments.add_argument("folder", type=Path)
    arguments.add_argument("shares", type=Path, nargs="+")
    arguments.add_argument("--summary", type=Path, required=True)
    options = arguments.parse_args(argv)
    shares = [json.loads(path.read_text(encoding="utf-8")) for path in options.shares]
    try:
        results = results_of(shares)
    except JoinError as error:
        print(f"join.py: {error}", file=sys.stderr)
        return 1
    read = read_norms(results)
    norms = options.folder / "Norms"
    missing = [norm for norm in read if not (norms / f"{module_name(norm)}.lean").is_file()]
    if missing:
        print(f"join.py: {norms} has no Lean file for {', '.join(missing)}", file=sys.stderr)
        return 1
    write_collection(options.folder, options.country, read)
    write_json(options.summary, summary_of(shares[0]["parser"], shares[0]["norms"], results))
    print(f"joined {len(shares)} shares: {len(read)} of {shares[0]['norms']} norms parsed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
