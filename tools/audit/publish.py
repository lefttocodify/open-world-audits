"""Plan the scheduled audit, and publish the run of each country as a release.

.github/workflows/publish.yml runs it in its first two jobs and in its last:

    python tools/audit/publish.py plan [--trial <country>] [--daily true --repo <owner/name>]
    python tools/audit/publish.py tag <country> --repo <owner/name> --commit <sha>
        --date <date> --run <number>
    python tools/audit/publish.py release <country> <folder> --repo <owner/name> --run <number>

plan reads publish.toml, which lists the countries to run and publish, gives the address of
the evidence store, and says how many jobs share the parse and the build of one country's
norms, and how many its proofs; and texts-pin.toml, which names the mirror commit to read. It
writes what the later jobs need as the outputs of its job, to the file that GITHUB_OUTPUT
names, or prints them where that is not set. No country runs while publish.toml lists none, or
while texts-pin.toml names no commit.

plan --trial <country> plans a trial instead: a run of that one country, whether or not
publish.toml lists it, whose files are kept and not published. An empty country is no trial. The
output publish says whether the last job may make releases: it is true only for a run that is no
trial and has a country to run. The output date is the day the run is dated, set here once, so
that the tag and the files agree where a run passes midnight.

plan --daily true plans the daily run, which keeps a country only where its reviews,
reviews/<country>/ or reviews/<country>.jsonl, are not those of the commit its newest release was
made from. A country with no release is compared with no reviews. It reads the releases and not
the tags alone, since a run that failed or has not ended leaves a tag too. Where it cannot compare,
it fails. --daily false is no daily run.

tag creates the tag of one country's release, <jurisdiction>-<date>-<run>, on the commit the run
audits, before the audit starts. GitHub refuses the workflow's token a release that targets
a commit whose workflows differ from those of main, as after a merge during the run, and a release
on a tag that exists targets no commit. A tag alone is no release: one whose run failed says
only which commit that run audited.

release reads the three files of one country's run from a folder, and creates the release
<jurisdiction>-<date>-<run> with the GitHub CLI, gh: on the tag made at the start, which must
be on the commit the run audited, with a title and notes made from audit-summary.json, and the
three files as its assets. <run> is the number of the workflow run, so two runs on one day make
two releases, and a job that runs again finds its release made and makes no other. A run that
read no norm publishes nothing: that is what happens while the evidence store does not hold the
raw copies of the pinned mirror.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import tomllib
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[2]
CONFIG = "publish.toml"
PIN = "texts-pin.toml"
KEYS = {"evidence_address", "countries", "parse_shards", "proof_shards"}
NO_COMMIT = "0" * 40
FILES = ("audit-summary.json", "faults.jsonl", "complexity.json")
COUNTRY = re.compile(r"[A-Z]{2}")
ADDRESS = re.compile(r"https://\S+/")
# What git compares with where a country has no release: the tree with nothing in it.
NOTHING = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
COMMIT = re.compile(r"[0-9a-f]{40}")
RUN_NUMBER = re.compile(r"[1-9][0-9]*")
JOB_LIMIT = 256  # the most jobs GitHub makes from one matrix

Json = dict[str, Any]
Runner = Callable[[Sequence[str]], int]
Reader = Callable[[Sequence[str]], str]


class ConfigError(ValueError):
    """A publish.toml that does not say clearly what to run."""


class Release(NamedTuple):
    """One country's run to publish: its folder of files, the repository and the run number."""

    country: str
    folder: Path
    repo: str
    run: str


class Tag(NamedTuple):
    """One country's tag to make: the repository, the commit, the date and the run number."""

    country: str
    repo: str
    commit: str
    date: str
    run: str


def call(command: Sequence[str]) -> int:
    """Run a command, showing it and its output, and return its exit code."""
    print(f"$ {' '.join(command)}", flush=True)
    return subprocess.run(list(command), check=False).returncode


def read(command: Sequence[str]) -> str:
    """Run a command and return what it prints.

    Raises:
        SystemExit: it failed.
    """
    result = subprocess.run(list(command), stdout=subprocess.PIPE, text=True, check=False)
    if result.returncode != 0:
        raise SystemExit(f"failed: {' '.join(command)}")
    return result.stdout


def escape(text: str) -> str:
    """Return text made safe to print as the data of a GitHub workflow command."""
    return text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")


def notice(text: str, env: Mapping[str, str]) -> None:
    """Print a notice, which a workflow run shows on its summary page."""
    print(f"::notice::{escape(text)}" if env.get("GITHUB_ACTIONS") == "true" else text, flush=True)


def read_toml(path: Path) -> Json:
    """Return a TOML file's table."""
    with path.open("rb") as file:
        return tomllib.load(file)


def shards_of(config: Json, key: str, countries: Sequence[str]) -> int:
    """Return how many jobs share one country's parse and build, or its proofs, as given.

    Raises:
        ConfigError: where the count is not a whole number, 1 or more, or makes more jobs in
            all than one matrix makes.
    """
    shards = config[key]
    if isinstance(shards, bool) or not isinstance(shards, int) or shards < 1:
        raise ConfigError(f"{key}: expected a whole number, 1 or more")
    if len(countries) * shards > JOB_LIMIT:
        raise ConfigError(f"{key}: more than {JOB_LIMIT} jobs in all")
    return shards


def checked(config: Json, root: Path, trial: str = "") -> tuple[list[str], str, int, int]:
    """Return the countries, the evidence address, the parse shards and the proof shards.

    The countries are those publish.toml lists, or the one of a trial, checked the same way.

    Raises:
        ConfigError: where publish.toml leaves out a key or gives one it should not, lists a
            country with no audit.toml, or gives an address or a count that cannot be used.
    """
    if set(config) != KEYS:
        raise ConfigError(f"expected exactly the keys {', '.join(sorted(KEYS))}")
    countries = [trial] if trial else config["countries"]
    if not isinstance(countries, list) or not all(isinstance(c, str) for c in countries):
        raise ConfigError('countries: expected a list of country codes, such as ["ES"]')
    for country in countries:
        if not COUNTRY.fullmatch(country):
            raise ConfigError(f"countries: {country!r} is not a country code, such as ES")
        if not (root / "Countries" / country / "audit.toml").is_file():
            raise ConfigError(f"countries: {country} has no Countries/{country}/audit.toml")
    if len(set(countries)) != len(countries):
        raise ConfigError("countries: a country is listed twice")
    address = config["evidence_address"]
    if not isinstance(address, str) or not ADDRESS.fullmatch(address):
        raise ConfigError("evidence_address: expected an https address that ends in /")
    parse = shards_of(config, "parse_shards", countries)
    proof = shards_of(config, "proof_shards", countries)
    return countries, address, parse, proof


def shares(count: int) -> str:
    """Return the shares 1/n to n/n of n jobs, as a JSON list for a matrix."""
    return json.dumps([f"{i}/{count}" for i in range(1, count + 1)], separators=(",", ":"))


def newest_release(jurisdiction: str, tags: Iterable[str]) -> str | None:
    """Return the tag of a jurisdiction's release that the latest run made, or None."""
    form = re.compile(re.escape(jurisdiction) + r"-\d{4}-\d{2}-\d{2}-([1-9]\d*)", re.ASCII)
    runs = {int(match[1]): tag for tag in tags if (match := form.fullmatch(tag))}
    return runs[max(runs)] if runs else None


def with_new_reviews(
    countries: Iterable[str], repo: str, runner: Runner, reader: Reader, root: Path = ROOT
) -> tuple[list[str], list[str]]:
    """Return the countries whose reviews changed since their newest release, and the notices.

    Raises:
        SystemExit: where the releases cannot be read, or the reviews not compared.
    """
    published = ".[] | select(.draft | not) | .tag_name"
    path = f"repos/{repo}/releases?per_page=100"
    tags = reader(["gh", "api", "--paginate", path, "--jq", published]).splitlines()
    git = ["git", "-C", str(root)]
    kept, notices = [], []
    for country in countries:
        config = read_toml(root / "Countries" / country / "audit.toml")
        tag = newest_release(config["jurisdiction"], tags)
        if tag and runner([*git, "fetch", "--quiet", "origin", f"refs/tags/{tag}"]) != 0:
            raise SystemExit(f"failed to fetch {tag}, the newest release of {country}")
        since = ["FETCH_HEAD" if tag else NOTHING, "HEAD"]
        reviews = [f"reviews/{country}", f"reviews/{country}.jsonl"]
        code = runner([*git, "diff", "--quiet", *since, "--", *reviews])
        if code not in (0, 1):
            raise SystemExit(f"failed to compare the reviews of {country} with {tag or 'none'}")
        if code == 1:
            kept.append(country)
        else:
            than = f"since its release {tag}" if tag else "and no release"
            notices.append(f"{country} has no new review {than}, so it does not run today")
    return kept, notices


def plan(
    root: Path = ROOT,
    trial: str = "",
    keep: Callable[[list[str]], tuple[list[str], list[str]]] | None = None,
) -> tuple[dict[str, str], list[str]]:
    """Return the outputs of the first job, and the notices to show with them.

    keep says which of the countries a daily run keeps, with its notices; None keeps them all.

    The outputs are countries, parse_shards and proof_shards, each a JSON list for a matrix,
    publish, true or false, evidence_address, texts_repo, texts_commit, and date, today in UTC.
    """
    countries, address, parse, proof = checked(read_toml(root / CONFIG), root, trial)
    pin = read_toml(root / PIN)
    notices = []
    if trial:
        notices.append(f"a trial of {trial}: its files are kept, and nothing is published")
    if not countries:
        notices.append(f"{CONFIG} lists no country, so nothing runs and nothing is published")
    elif pin["commit"] == NO_COMMIT:
        notices.append(f"{PIN} names no mirror commit, so no country runs")
        countries = []
    if keep and countries:
        countries, dropped = keep(countries)
        notices += dropped
    outputs = {
        "countries": json.dumps(countries, separators=(",", ":")),
        "publish": "true" if countries and not trial else "false",
        "parse_shards": shares(parse),
        "proof_shards": shares(proof),
        "evidence_address": address,
        "texts_repo": pin["repo"],
        "texts_commit": pin["commit"],
        "date": datetime.datetime.now(datetime.UTC).date().isoformat(),
    }
    return outputs, notices


def write_outputs(outputs: Mapping[str, str], path: str | None) -> None:
    """Add outputs to the file a workflow step writes them to, or print them if none is given."""
    if any("\n" in value or "\r" in value for value in outputs.values()):
        raise SystemExit("an output holds a line break")
    lines = "".join(f"{name}={value}\n" for name, value in outputs.items())
    if path:
        with Path(path).open("a", encoding="utf-8") as file:
            file.write(lines)
    else:
        print(lines, end="")


def tag_of(jurisdiction: str, date: str, run: str) -> str:
    """Return the tag of a run's release: <jurisdiction>-<date>-<run>.

    Raises:
        SystemExit: where run is not the number of a workflow run.
    """
    if not RUN_NUMBER.fullmatch(run):
        raise SystemExit(f"--run {run}: expected the number of the workflow run")
    return f"{jurisdiction}-{date}-{run}"


def stands_on(tag: str, commit: str, repo: str, runner: Runner) -> bool:
    """Return whether a tag exists and is on a commit.

    Raises:
        SystemExit: where commit is not a full commit hash.
    """
    if not COMMIT.fullmatch(commit):
        raise SystemExit(f"{commit}: expected the 40 characters of a commit")
    test = f'if .sha == "{commit}" then .sha else error("the tag is on another commit") end'
    return runner(["gh", "api", f"repos/{repo}/commits/tags/{tag}", "--jq", test]) == 0


def make_tag(item: Tag, env: Mapping[str, str], runner: Runner, root: Path = ROOT) -> int:
    """Tag the commit a run audits, unless an earlier attempt of the run did."""
    config = read_toml(root / "Countries" / item.country / "audit.toml")
    tag = tag_of(config["jurisdiction"], item.date, item.run)
    if stands_on(tag, item.commit, item.repo, runner):
        notice(f"{tag} is on {item.commit} already", env)
        return 0
    fields = ["-f", f"ref=refs/tags/{tag}", "-f", f"sha={item.commit}"]
    if runner(["gh", "api", f"repos/{item.repo}/git/refs", "--silent", *fields]) != 0:
        raise SystemExit(
            f"failed to tag {item.commit} as {tag}: if main's workflows changed after that "
            "commit, start a new run"
        )
    notice(f"tagged {item.commit} as {tag}", env)
    return 0


def title_of(summary: Json) -> str:
    """Return the title of a run's release."""
    return f"Audit of {summary['jurisdiction']}, {summary['run']['date']}"


def notes_of(summary: Json, repo: str) -> str:
    """Return the notes of a run's release, made from its audit-summary.json alone."""
    run = summary["run"]
    texts = run["texts"]
    parser = run["parser"]
    collection = summary["collection"]
    findings = summary["findings"]
    states = findings["by_state"]
    return "\n".join(
        [
            f"The audit of {summary['jurisdiction']} run on {run['date']}: the three files of "
            "contract 4, which schemas/README.md explains.",
            "",
            collection["description"],
            "",
            f"- Texts read: {texts['repo']} at {texts['commit']}, whose manifest.json has the "
            f"SHA-256 {texts['manifest_sha256']}.",
            f"- Code run: {repo} at {run['audit_commit']}, with the parser {parser['name']} "
            f"{parser['version']} and the model {run['model_version']}.",
            f"- Norms: {collection['norms']} in the collection, {collection['norms_parsed']} "
            f"parsed, with {collection['provisions_parsed']} provisions.",
            f"- Findings: {findings['total']}, of which {states['candidate']} candidates, "
            f"{states['confirmed']} confirmed and {states['withdrawn']} withdrawn.",
            "",
            summary["notice"],
            "",
            "The files are under CC BY 4.0, as LICENSE-DATA says: credit them as "
            '"Open World Laws contributors, lefttocodify.com".',
            "",
        ]
    )


def release(item: Release, env: Mapping[str, str], runner: Runner, root: Path = ROOT) -> int:
    """Publish one country's run as a release, unless it read no norm or is published already."""
    paths = [item.folder / name for name in FILES]
    missing = [path.name for path in paths if not path.is_file()]
    if missing:
        raise SystemExit(f"{item.folder}: no {', '.join(missing)}")
    summary: Json = json.loads(paths[0].read_text(encoding="utf-8"))
    config = read_toml(root / "Countries" / item.country / "audit.toml")
    if summary["jurisdiction"] != config["jurisdiction"]:
        raise SystemExit(f"{paths[0]}: not a run of {config['jurisdiction']}")
    if summary["collection"]["norms_parsed"] == 0:
        notice(
            f"The run of {item.country} read no norm, so nothing is published: the evidence "
            "store does not hold the raw copies of the pinned mirror, or the mirror holds no "
            "norm of the country.",
            env,
        )
        return 0
    tag = tag_of(summary["jurisdiction"], summary["run"]["date"], item.run)
    if runner(["gh", "release", "view", tag, "--repo", item.repo]) == 0:
        notice(f"{tag} is published already, so nothing more is published", env)
        return 0
    commit = summary["run"]["audit_commit"]
    if not stands_on(tag, commit, item.repo, runner):
        raise SystemExit(f"no tag {tag} on {commit}, the commit the run audited")
    # With no --target, GitHub takes the tag's commit, and does not refuse the token where
    # main's workflows changed during the run.
    command = [
        "gh",
        "release",
        "create",
        tag,
        *(str(path) for path in paths),
        "--repo",
        item.repo,
        "--verify-tag",
        "--title",
        title_of(summary),
        "--notes",
        notes_of(summary, item.repo),
    ]
    if runner(command) != 0:
        raise SystemExit(f"failed to publish {tag}")
    notice(f"published {tag}", env)
    return 0


def arguments() -> argparse.ArgumentParser:
    """Return the parser of the command line, as the module docstring describes it."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    commands = parser.add_subparsers(dest="command", required=True)
    first = commands.add_parser("plan", help="write what to run, from the two configurations")
    first.add_argument("--trial", default="", metavar="country")
    first.add_argument("--daily", default="false", choices=("true", "false"))
    first.add_argument("--repo")
    start = commands.add_parser("tag", help="tag the commit that the run of one country audits")
    start.add_argument("country")
    for option in ("--repo", "--commit", "--date", "--run"):
        start.add_argument(option, required=True)
    one = commands.add_parser("release", help="publish the run of one country as a release")
    one.add_argument("country")
    one.add_argument("folder", type=Path)
    one.add_argument("--repo", required=True)
    one.add_argument("--run", required=True)
    return parser


def main(
    argv: Sequence[str] | None = None,
    env: Mapping[str, str] | None = None,
    runner: Runner = call,
    root: Path = ROOT,
    reader: Reader = read,
) -> int:
    """Plan, tag or publish, as the module docstring says."""
    options = arguments().parse_args(argv)
    env = os.environ if env is None else env
    if options.command == "tag":
        tag = Tag(options.country, options.repo, options.commit, options.date, options.run)
        return make_tag(tag, env, runner, root)
    if options.command == "release":
        item = Release(options.country, options.folder, options.repo, options.run)
        return release(item, env, runner, root)
    keep = None
    if options.daily == "true":
        if options.trial or not options.repo:
            raise SystemExit("--daily true needs --repo, and is no trial")
        keep = partial(with_new_reviews, repo=options.repo, runner=runner, reader=reader, root=root)
    try:
        outputs, notices = plan(root, options.trial, keep)
    except ConfigError as error:
        raise SystemExit(f"{CONFIG}: {error}") from None
    for text in notices:
        notice(text, env)
    write_outputs(outputs, env.get("GITHUB_OUTPUT"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
