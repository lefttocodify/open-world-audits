"""Run the audit of one country: parse, build, join, check, prove, validate.

    python tools/audit/run_audit.py <country> --out <folder> (--fixture <folder> | --texts <folder>)

Countries/<country>/audit.toml says which mirror folders make the collection, which parser
reads them, which executable runs the checks, how to describe the collection, and which checks
the country publishes: publish lists them, and held_back gives each other check that finds
faults with the reason it is held back. A check held back still runs, and the summary counts its
findings, but faults.jsonl leaves them out. The run has six steps, which --step runs one at a
time, so that they can run in separate jobs:

- parse: read the current norm entries through the mirror's manifest, gather the raw copies
  they name, and write the Lean file of each norm to Countries/<country>/Norms/ with
  tools/parser/parse.py, and what it made of each norm to the work folder. --shard i/n parses
  the i-th of n shares of the norms, every n-th norm by id from the i-th, and gathers only
  their raw copies, so that n jobs share the parse of a whole collection.
- build: build the Lean files of the norms that a share of the parse read, with the object
  files the executable links. Each imports AuditCore.Model alone, so with --shard i/n, after
  the parse of the same share, n jobs share the compiler's work; check then finds each norm
  built, wherever its build ran, as Lake knows a build by the hashes of its inputs.
- join: join the shares of the parse with tools/parser/join.py, which writes
  Collection.lean, and write the run's inputs, which the next step reads, into the work
  folder: --date and --audit-commit apply here. The files are the same however many shares
  the parse was split into.
- check: build the country's executable, which builds whatever is not built yet, and run it:
  it writes the three files of the run into --out and a file of theorems into
  Countries/<country>/Findings/ for each norm that a finding starts from. The checks need the
  whole collection, so they run once, over every norm.
- prove: build those files of theorems, so that the kernel checks them. --shard i/n builds
  the i-th of n shares of the files, so that the proofs of a whole country can be split
  across jobs; each file imports only the norms its findings involve.
- validate: check the three files with tools/schemas/check_output.py, which needs
  check-jsonschema on PATH.

The steps parse and join read the texts: --texts reads a checkout of the text mirror at the
commit texts-pin.toml names, and checks that its manifest has the SHA-256 the pin gives.
--fixture reads a fixture of this repository instead, through a small mirror that
tools/audit/fixture.py builds from it, and names this repository and its commit as the texts
the run read. Raw copies come from --evidence folders, then from the evidence store at
--evidence-address, if one is given; none is by default, so a run reads no network unless it
is told where the store is.
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
import tomllib
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import evidence
import fixture
import mirror

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "parser"))

import normdata  # noqa: E402

SUMMARY_SCHEMA = ROOT / "schemas" / "audit-summary.schema.json"
THIS_REPOSITORY = "lefttocodify/open-world-audits"
# The day a run over a fixture is dated unless --date says another, so that the files it writes,
# which name the day, are the same whenever it runs.
FIXTURE_DATE = "2026-12-09"
STEPS = ("parse", "build", "join", "check", "prove", "validate")
# The steps that --shard splits; the others run over the whole collection.
SPLIT = ("parse", "build", "prove")
# The answer of a batch that leaves its finding a candidate.
UNSURE = "unsure"

Json = dict[str, Any]


def run(command: Sequence[str]) -> None:
    """Run a command in the repository, and stop the run if it fails."""
    print(f"$ {' '.join(command)}", flush=True)
    if subprocess.run(list(command), cwd=ROOT, check=False).returncode != 0:
        raise SystemExit(f"failed: {' '.join(command)}")


def git_head() -> str:
    """Return the commit the repository has checked out."""
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def config_of(country: str, root: Path = ROOT) -> Json:
    """Return a country's audit.toml."""
    with (root / "Countries" / country / "audit.toml").open("rb") as file:
        return tomllib.load(file)


def shard_numbers(shard: str) -> tuple[int, int]:
    """Return i and n of a share given as i/n, and stop the run if it is not one."""
    try:
        index, count = (int(part) for part in shard.split("/"))
    except ValueError:
        raise SystemExit(f"--shard {shard}: expected i/n, such as 2/8") from None
    if not 1 <= index <= count:
        raise SystemExit(f"--shard {shard}: expected i/n with 1 <= i <= n")
    return index, count


def shard_of(items: Sequence[str], shard: str) -> list[str]:
    """Return the share i/n of items: every n-th item, from the i-th."""
    index, count = shard_numbers(shard)
    return list(items[index - 1 :: count])


def batch_reviews(path: Path) -> list[Json]:
    """Return the reviews that a batch of readings makes, one for each answer but unsure.

    The file follows contract finding-batch/1. Its quotes stay there: a review holds none.
    """
    batch = json.loads(path.read_text(encoding="utf-8"))
    read = {"account": batch["account"]["login"], "model": batch["model"], "at": batch["read_at"]}
    return [
        {
            "id": reading["id"],
            "state": reading["answer"],
            "review": {**read, "note": reading["note"]},
        }
        for reading in batch["findings"]
        if reading["answer"] != UNSURE
    ]


def reviews_of(path: Path) -> list[Json]:
    """Return the reviews recorded for a country, one for each finding, sorted by id.

    They are a maintainer's own, in the JSON Lines file at path, and those of each batch, in the
    folder of the same name beside it. Either may be missing. Where both review a finding, the
    maintainer's stands. Two batches never hold the same finding, so that stops the run.
    """
    batched: dict[str, Json] = {}
    for file in sorted(path.with_suffix("").glob("*.json")):
        for review in batch_reviews(file):
            if review["id"] in batched:
                raise SystemExit(f"{file}: another batch reviews {review['id']} too")
            batched[review["id"]] = review
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    own = {review["id"]: review for review in map(json.loads, filter(str.strip, lines))}
    return sorted({**batched, **own}.values(), key=lambda review: str(review["id"]))


def fault_checks(schema: Path = SUMMARY_SCHEMA) -> list[str]:
    """Return the checks that find faults, in the order contract 4 gives them."""
    data = json.loads(schema.read_text(encoding="utf-8"))
    return list(data["$defs"]["check_counts"]["properties"]["check"]["enum"])


def held_back_of(config: Json, checks: Sequence[str]) -> list[Json]:
    """Return the checks a country holds back, each with its reason, in the order of checks.

    audit.toml must name every check once, in publish or in held_back, and give a reason for
    each check it holds back.
    """
    publish, held = list(config.get("publish", [])), dict(config.get("held_back", {}))
    named = [*publish, *held]
    for check in named:
        if check not in checks:
            raise SystemExit(f"audit.toml names {check}, which is not a check that finds faults")
    for check in checks:
        if named.count(check) != 1:
            raise SystemExit(f"audit.toml must name {check} once, in publish or in held_back")
    for check, reason in held.items():
        if not isinstance(reason, str) or not reason.strip():
            raise SystemExit(f"audit.toml holds {check} back with no reason")
    return [{"check": check, "reason": held[check]} for check in checks if check in held]


def inputs_of(run_data: Json, config: Json, norms: int, reviews: list[Json]) -> Json:
    """Return the run's inputs, which the country's executable reads."""
    collection = {
        "description": config["description"],
        "authentic": config["authentic"],
        "norms": norms,
    }
    return {
        "run": run_data,
        "collection": collection,
        "reviews": reviews,
        "publish": list(config.get("publish", [])),
        "held_back": held_back_of(config, fault_checks()),
    }


def texts_of(options: argparse.Namespace, work: Path, commit: str) -> tuple[Path, Json, list[Path]]:
    """Return the mirror to read, the identity of the texts, and the folders of raw copies."""
    if options.fixture:
        texts: Path = work / "texts"
        fixture.build(options.fixture, texts)
        identity = {
            "repo": THIS_REPOSITORY,
            "commit": commit,
            "manifest_sha256": mirror.sha256_of(texts / "manifest.json"),
        }
        return texts, identity, [texts / "evidence", *options.evidence]
    texts = options.texts
    with (ROOT / "texts-pin.toml").open("rb") as file:
        pin = tomllib.load(file)
    if mirror.sha256_of(texts / "manifest.json") != pin["manifest_sha256"]:
        raise SystemExit(f"{texts}: its manifest is not the one texts-pin.toml names")
    identity = {key: pin[key] for key in ("repo", "commit", "manifest_sha256")}
    return texts, identity, list(options.evidence)


def shares_folder(work: Path) -> Path:
    """Return the folder where the parse writes what it made of each share of the norms."""
    return work / "shares"


def parse_step(options: argparse.Namespace, config: Json, work: Path) -> None:
    """Read the texts, gather the raw copies of a share of the norms, and parse the share.

    The parse of a whole collection in one share, --shard 1/1, first removes every share that
    earlier parses left in the work folder; a share of n removes those of parses split otherwise.
    """
    commit = options.audit_commit or git_head()
    texts, _, folders = texts_of(options, work, commit)
    entries = mirror.current_entries(texts, config["folders"])
    listed = work / "entries.jsonl"
    listed.write_text(
        "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries), encoding="utf-8"
    )
    share = set(shard_of([entry["norm"] for entry in entries], options.shard))
    store = work / "evidence"
    hashes = [entry["raw_sha256"] for entry in entries if entry["norm"] in share]
    for sha256 in evidence.gather(hashes, store, folders, options.evidence_address):
        print(f"no raw copy found for {sha256}", file=sys.stderr)
    shares = shares_folder(work)
    shares.mkdir(exist_ok=True)
    count = shard_numbers(options.shard)[1]
    for earlier in shares.glob("*.json"):
        if count == 1 or not earlier.stem.endswith(f"-of-{count}"):
            earlier.unlink()
    summary = share_file(work, options.shard)
    parser = [sys.executable, str(ROOT / "tools" / "parser" / "parse.py"), config["parser"]]
    target = ROOT / "Countries" / options.country
    arguments = [options.country, str(listed), str(store), str(target), "--summary", str(summary)]
    run([*parser, *arguments, "--shard", options.shard])


def share_file(work: Path, shard: str) -> Path:
    """Return the file in which the parse writes what it made of the share i/n of the norms."""
    index, count = shard_numbers(shard)
    return shares_folder(work) / f"{index}-of-{count}.json"


def build_step(options: argparse.Namespace, work: Path) -> None:
    """Build the norms that the share --shard of the parse read, with their object files.

    The facet o of a module is its object file, and building it builds the module's .olean
    first: what the executable needs of each norm.
    """
    path = share_file(work, options.shard)
    if not path.is_file():
        raise SystemExit(f"no share {options.shard} of a parse in {shares_folder(work)}")
    results = json.loads(path.read_text(encoding="utf-8"))["results"]
    read = sorted(result["norm"] for result in results if result["left_out"] is None)
    space = f"Countries.{options.country}.Norms"
    targets = [f"{space}.{normdata.module_name(norm)}:o" for norm in read]
    if targets:
        run(["lake", "build", "--wfail", *targets])
    print(f"built {len(targets)} norms of share {options.shard}")


def date_of(options: argparse.Namespace) -> str:
    """Return the day the run is dated: --date, a fixture's fixed day, or today in UTC."""
    if options.date:
        return str(options.date)
    if options.fixture:
        return FIXTURE_DATE
    return datetime.datetime.now(datetime.UTC).date().isoformat()


def join_step(options: argparse.Namespace, config: Json, work: Path) -> None:
    """Join the shares of the parse into the collection, and write the run's inputs."""
    country = options.country
    commit = options.audit_commit or git_head()
    _, identity, _ = texts_of(options, work, commit)
    shares = sorted(shares_folder(work).glob("*.json"))
    if not shares:
        raise SystemExit(f"no share of a parse to join in {shares_folder(work)}")
    summary = work / "parse.json"
    joiner = [sys.executable, str(ROOT / "tools" / "parser" / "join.py")]
    target = ROOT / "Countries" / country
    run([*joiner, country, str(target), *map(str, shares), "--summary", str(summary)])
    parsed = json.loads(summary.read_text(encoding="utf-8"))
    run_data = {
        "date": date_of(options),
        "audit_commit": commit,
        "parser": parsed["parser"],
        "texts": identity,
    }
    reviews = reviews_of(options.reviews or ROOT / "reviews" / f"{country}.jsonl")
    inputs = inputs_of(run_data, config, parsed["norms"], reviews)
    (work / "inputs.json").write_text(json.dumps(inputs, indent=2) + "\n", encoding="utf-8")


def findings_modules(country: str, root: Path = ROOT) -> list[str]:
    """Return the module of each generated file of theorems, sorted."""
    folder = root / "Countries" / country / "Findings"
    return sorted(f"Countries.{country}.Findings.{path.stem}" for path in folder.glob("*.lean"))


def arguments() -> argparse.ArgumentParser:
    """Return the parser of the command line, as the module docstring describes it."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    parser.add_argument("country")
    parser.add_argument("--out", type=Path, required=True)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--fixture", type=Path)
    source.add_argument("--texts", type=Path)
    parser.add_argument("--evidence", type=Path, action="append", default=[])
    parser.add_argument("--evidence-address")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--reviews", type=Path)
    parser.add_argument("--date")
    parser.add_argument("--audit-commit")
    parser.add_argument("--step", choices=(*STEPS, "all"), default="all")
    parser.add_argument("--shard", default="1/1")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the steps the arguments name, as the module docstring says."""
    options = arguments().parse_args(argv)
    country = options.country
    config = config_of(country)
    work = options.work or ROOT / ".lake" / "audit" / country
    work.mkdir(parents=True, exist_ok=True)
    steps = STEPS if options.step == "all" else (options.step,)
    if shard_numbers(options.shard)[1] > 1 and options.step not in SPLIT:
        raise SystemExit("--shard splits --step parse, build or prove; the others run whole")
    if {"parse", "join"} & set(steps) and not (options.fixture or options.texts):
        raise SystemExit("the steps parse and join need --fixture or --texts")
    if "parse" in steps:
        parse_step(options, config, work)
    if "build" in steps:
        build_step(options, work)
    if "join" in steps:
        join_step(options, config, work)
    if "check" in steps:
        findings = ROOT / "Countries" / country / "Findings"
        executable = ["lake", "exe", config["executable"]]
        run([*executable, str(work / "inputs.json"), str(options.out), str(findings)])
    if "prove" in steps:
        modules = shard_of(findings_modules(country), options.shard)
        if modules:
            run(["lake", "build", "--wfail", *modules])
        print(f"the kernel checked {len(modules)} files of theorems")
    if "validate" in steps:
        run([sys.executable, str(ROOT / "tools" / "schemas" / "check_output.py"), str(options.out)])
    return 0


if __name__ == "__main__":
    sys.exit(main())
