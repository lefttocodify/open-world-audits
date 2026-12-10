"""The structure a parser reads from one norm, and the Lean file that holds it.

Every adapter turns a raw copy and the norm entry that names it into a `Norm`; `check` refuses
a norm the model cannot hold, and `lean_module` writes it as the Lean data file the audit
builds, in the types of AuditCore/Model.lean. The file holds structure only: ids, numbers,
dates, relations and references, never the text of a law. The same norm always gives the same
bytes, and no line of the file is longer than the Lean style allows.
"""

from __future__ import annotations

import datetime
import json
import re
import textwrap
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Literal, TypedDict, cast

LINE_MAX = 100
# A provision id of contract 1: lowercase levels separated by slashes, at most 200 characters.
PROVISION_ID = re.compile(r"[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*(?:/[a-z0-9]+(?:[.-][a-z0-9]+)*)*")
PROVISION_MAX = 200
# One level of a provision id. A number is one, so that a provision cited by its number has an
# id of contract 1 even when the cited norm has no such provision.
LEVEL = re.compile(r"[a-z0-9]+(?:[.-][a-z0-9]+)*")
# The longest norm id and number the files are laid out for: AuditCore.Prove relies on these.
NORM_MAX = 56
NUMBER_MAX = 64
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
WORD = re.compile(r"\S+")
SHA256 = re.compile(r"[0-9a-f]{64}")
# The most terms a file gives in one list: the norms of Collection.lean, and the provisions of a
# norm. With its default limit of recursion, Lean 4.36 elaborates a list of 2,500 norms or 3,000
# provisions, and stops at 5,000 norms or 6,000 provisions.
LIST_PART = 1000

RelationKind = Literal["cites", "amends", "repeals"]
Notice = Literal["repealed", "annulled", "emptied"]

STATUSES = {
    "in-force": ".inForce",
    "repealed": ".repealed",
    "annulled": ".annulled",
    "spent": ".spent",
    "not-yet-in-force": ".notYetInForce",
}


class ParseError(ValueError):
    """A raw copy that an adapter cannot read, or a norm the model cannot hold."""


class NormEntry(TypedDict):
    """One norm entry of the text mirror's manifest, contract texts-norm-entry/1."""

    jurisdiction: str
    norm: str
    title: str
    rank: str
    dated: str | None
    published: str | None
    in_force_from: str | None
    ended: str | None
    updated: str | None
    status: str
    publisher: str
    url: str
    raw_sha256: str
    fetched_at: str
    licence: str
    licence_class: str


def entry_from_json(line: str) -> NormEntry:
    """Read one norm entry from its JSON."""
    return cast(NormEntry, json.loads(line))


@dataclass(frozen=True)
class Target:
    """What a reference points at.

    A norm as a whole (no number), the provision of a norm that carries a number, or text the
    parser could not tie to a norm (no norm).
    """

    norm: str = ""
    number: str = ""

    def lean(self, column: int = 0) -> str:
        """The target as AuditCore writes it, starting at column, with room for a comma."""
        if not self.norm:
            return ".outside"
        if not self.number:
            return f".norm {lean_string(self.norm)}"
        line = f".provision {lean_string(self.norm)} {lean_string(self.number)}"
        if column + len(line) + 1 <= LINE_MAX:
            return line
        pad = " " * (column + 2)
        return f".provision {lean_string(self.norm)}\n{pad}{lean_string(self.number)}"


@dataclass(frozen=True)
class Version:
    """One wording of a provision, from the day it came into force."""

    start: str
    made_by: str
    numbers: tuple[str, ...]
    refs: tuple[Target, ...] = ()
    notice: Notice | None = None


@dataclass(frozen=True)
class Article:
    """A provision, with its versions in the order they were made."""

    id: str
    anchor: str | None
    expires: str | None
    versions: tuple[Version, ...]


@dataclass(frozen=True)
class Relation:
    """A relation the publisher records from a norm to another norm."""

    kind: RelationKind
    norm: str


@dataclass(frozen=True)
class Norm:
    """One norm, as a parser read its raw copy and its norm entry."""

    jurisdiction: str
    id: str
    slug: str
    status: str
    published: str | None
    in_force_from: str | None
    ended: str | None
    relations: tuple[Relation, ...]
    articles: tuple[Article, ...]
    raw_sha256: str
    url: str
    language: str
    authentic: bool


def is_day(text: str) -> bool:
    """Say whether text is a date of the calendar written as YYYY-MM-DD."""
    if not DAY.fullmatch(text):
        return False
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


def days_of(norm: Norm) -> Iterator[str | None]:
    """Yield every date a norm holds."""
    yield from (norm.published, norm.in_force_from, norm.ended)
    for article in norm.articles:
        yield article.expires
        yield from (version.start for version in article.versions)


def norms_of(norm: Norm) -> Iterator[str]:
    """Yield every norm id a norm holds: its own, and those it names."""
    yield norm.id
    yield from (relation.norm for relation in norm.relations)
    for article in norm.articles:
        for version in article.versions:
            yield version.made_by
            yield from (target.norm for target in version.refs if target.norm)


def numbers_of(norm: Norm) -> Iterator[str]:
    """Yield every number a norm holds: those its provisions carry, and those it cites."""
    for article in norm.articles:
        for version in article.versions:
            yield from version.numbers
            yield from (target.number for target in version.refs if target.number)


def check_ids(norm: Norm) -> None:
    """Raise ParseError if an id, a number or a word of a norm cannot be written as data."""
    words = [norm.jurisdiction, norm.language, *(a.anchor for a in norm.articles if a.anchor)]
    for word in words:
        if not (WORD.fullmatch(word) and word.isprintable()):
            raise ParseError(f"empty, or with a space: {word!r}")
    for norm_id in norms_of(norm):
        if not (WORD.fullmatch(norm_id) and norm_id.isprintable()) or len(norm_id) > NORM_MAX:
            raise ParseError(f"not a norm id of at most {NORM_MAX} characters: {norm_id!r}")
    for number in numbers_of(norm):
        if not LEVEL.fullmatch(number) or len(number) > NUMBER_MAX:
            raise ParseError(f"not a number of at most {NUMBER_MAX} characters: {number!r}")
    if not SHA256.fullmatch(norm.raw_sha256):
        raise ParseError(f"not a SHA-256: {norm.raw_sha256!r}")


def check_provisions(norm: Norm) -> None:
    """Raise ParseError unless a norm's slug and provision ids are ids of contract 1."""
    if not PROVISION_ID.fullmatch(norm.slug):
        raise ParseError(f"not a slug: {norm.slug!r}")
    ids = [article.id for article in norm.articles]
    if len(set(ids)) != len(ids):
        raise ParseError("two provisions share an id")
    for article in norm.articles:
        if len(article.id) > PROVISION_MAX or not PROVISION_ID.fullmatch(article.id):
            raise ParseError(f"not a provision id: {article.id!r}")
        if not article.versions:
            raise ParseError(f"{article.id}: no version")


def check(norm: Norm) -> Norm:
    """Return a norm once the model can hold it, or raise ParseError.

    Its status is one the model knows, every date is a real day, its slug and provision ids
    are ids of contract 1 and its provision ids are distinct, every provision has a version,
    every number is one level of a provision id, and no id or number is empty, holds a space,
    or is longer than the files are laid out for.
    """
    if norm.status not in STATUSES:
        raise ParseError(f"unknown status {norm.status!r}")
    for day in days_of(norm):
        if day is not None and not is_day(day):
            raise ParseError(f"not a day: {day!r}")
    check_ids(norm)
    check_provisions(norm)
    return norm


def module_name(norm_id: str) -> str:
    """Return the Lean name of a norm's module, as AuditCore.Export.moduleName forms it.

    Each character that cannot be in a Lean name becomes an underscore, and an id that starts
    with a digit gets an N before it.
    """
    name = "".join(c if c.isascii() and c.isalnum() else "_" for c in norm_id)
    return "N" + name if name[:1].isdigit() else name


def escape(char: str) -> str:
    """Return one character as a Lean string literal writes it."""
    return {"\\": "\\\\", '"': '\\"', "\n": "\\n", "\r": "\\r", "\t": "\\t"}.get(char, char)


def lean_string(text: str, column: int = 0, tail: int = 0) -> str:
    r"""Return a Lean string literal for text, whose opening quote is at column.

    A literal too long for its line, with tail more characters after it, is cut with string
    gaps: each piece but the last ends with a backslash, and the next starts its own line at
    column. A gap skips the spaces that start a line, so a piece that starts with a space
    writes it as \x20. An address, holding ://, is never cut: the Lean style lets its line be
    long. AuditCore.Prove.literal cuts the same way.
    """
    whole = "".join(escape(char) for char in text)
    room = LINE_MAX - column - 2 - tail
    if len(whole) <= room or "://" in text:
        return f'"{whole}"'
    pieces = [""]
    for char in text:
        if len(pieces[-1]) + len(escape(char)) <= room:
            pieces[-1] += escape(char)
        else:
            pieces.append("\\x20" if char == " " else escape(char))
    return '"' + ("\\\n" + " " * column).join(pieces) + '"'


def lean_day(day: str) -> str:
    """Return a YYYY-MM-DD date as an AuditCore Day."""
    return "⟨" + day.replace("-", "") + "⟩"


def lean_option_day(day: str | None) -> str:
    """Return an optional date as an AuditCore Option Day."""
    return "none" if day is None else f"some {lean_day(day)}"


def lean_list(items: Sequence[str], column: int, item_column: int) -> str:
    """Return a Lean list whose bracket is at column.

    It goes on one line if it fits; or else each item goes on a line of its own, at
    item_column. Each item must fit there, with a comma after it.
    """
    line = "[" + ", ".join(items) + "]"
    if column + len(line) <= LINE_MAX and "\n" not in line:
        return line
    pad = "\n" + " " * item_column
    return "[" + pad + ("," + pad).join(items) + "]"


def field(name: str, indent: int, value: str) -> str:
    """Return one field of a structure instance, as `name := value` after indent spaces."""
    return f"{' ' * indent}{name} := {value}"


def column(name: str, indent: int) -> int:
    """Return the column where the value of a field starts."""
    return indent + len(name) + len(" := ")


def version_lean(version: Version) -> str:
    """Return a version as a structure instance whose fields start at column 6."""
    numbers = [lean_string(n) for n in version.numbers]
    refs = [target.lean(8) for target in version.refs]
    notice = "none" if version.notice is None else f"some .{version.notice}"
    return "\n".join(
        [
            "    { " + field("start", 0, lean_day(version.start)),
            field("madeBy", 6, lean_string(version.made_by, column("madeBy", 6))),
            field("numbers", 6, lean_list(numbers, column("numbers", 6), 8)),
            field("refs", 6, lean_list(refs, column("refs", 6), 8)),
            field("notice", 6, notice) + " }",
        ]
    )


def article_doc(article: Article) -> str:
    """Return the doc comment of a provision: its id, if the line can hold it."""
    doc = f"/-- Provision `{article.id}`. -/"
    return (
        doc if len(doc) <= LINE_MAX else "/-- A provision, whose id is too long for this line. -/"
    )


def article_lean(article: Article, name: str) -> str:
    """Return the definition of one provision."""
    anchor = "none"
    if article.anchor is not None:
        anchor = "some " + lean_string(article.anchor, column("anchor", 2) + len("some "))
    versions = ",\n".join(version_lean(v) for v in article.versions)
    return "\n".join(
        [
            article_doc(article),
            f"def {name} : Article where",
            field("id", 2, lean_string(article.id, column("id", 2))),
            field("anchor", 2, anchor),
            field("expires", 2, lean_option_day(article.expires)),
            field("versions", 2, f"[\n{versions}]" if versions else "[]"),
        ]
    )


def fill(prefix: str, items: Sequence[str], suffix: str, indent: int) -> str:
    """Return prefix, the items joined by commas, and suffix, broken into lines that fit.

    A line that is full goes on with the next item after indent spaces.
    """
    if not items:
        return prefix + suffix
    lines: list[str] = []
    line = prefix
    for number, item in enumerate(items, start=1):
        piece = item + ("," if number < len(items) else suffix)
        if line == prefix:
            line += piece
        elif len(line) + 1 + len(piece) > LINE_MAX:
            lines.append(line)
            line = " " * indent + piece
        else:
            line += " " + piece
    lines.append(line)
    return "\n".join(lines)


def wrapped(text: str, indent: str = "") -> str:
    """Return text wrapped to the line limit."""
    return textwrap.fill(
        text,
        width=LINE_MAX,
        initial_indent=indent,
        subsequent_indent=indent,
        break_long_words=False,
        break_on_hyphens=False,
    )


def articles_of(names: Sequence[str]) -> tuple[list[str], str]:
    """Return the definitions of the parts of a norm's provisions, and the field that lists them.

    The provisions are named by their definitions. Lean cannot elaborate one list of many
    thousands of terms, in one definition or joined in one, so a norm of more than LIST_PART
    provisions gives parts of at most that many, each a definition of its own, and the field
    joins them.
    """
    if len(names) <= LIST_PART:
        return [], fill("  articles := [", names, "]", 4)
    parts = [names[i : i + LIST_PART] for i in range(0, len(names), LIST_PART)]
    definitions = []
    for number, part in enumerate(parts, start=1):
        definitions += [
            f"/-- Part {number} of {len(parts)} of the provisions. -/",
            fill(f"def part{number} : List Article := [", part, "]", 2),
            "",
        ]
    names_of_parts = [f"part{number}" for number in range(1, len(parts) + 1)]
    return definitions, fill("  articles := List.flatten [", names_of_parts, "]", 4)


def lean_module(norm: Norm, country: str, parser: str) -> str:
    """Return the Lean data file of one norm, for the library of country."""
    space = f"Countries.{module_name(country)}.Norms.{module_name(norm.id)}"
    names = [f"p{i}" for i in range(1, len(norm.articles) + 1)]
    relations = [f"⟨.{r.kind}, {lean_string(r.norm)}⟩" for r in norm.relations]
    header = wrapped(
        f"Generated by tools/parser/parse.py, with the adapter {parser}, from the raw copy whose "
        f"SHA-256 is {norm.raw_sha256}. Do not edit. It holds the structure the parser read, "
        "never the text of the law."
    )
    source = 6
    parts = [
        "import AuditCore.Model",
        "",
        f"/-!\n# {norm.id}\n\n{header}\n-/",
        "",
        f"namespace {space}",
        "",
        "open AuditCore",
        "",
    ]
    parts += [article_lean(a, n) + "\n" for a, n in zip(norm.articles, names, strict=True)]
    definitions, articles = articles_of(names)
    parts += definitions
    parts += [
        f"/-- `{norm.id}`, as the parser read its raw copy. -/",
        "def norm : Norm where",
        field("jurisdiction", 2, lean_string(norm.jurisdiction, column("jurisdiction", 2))),
        field("id", 2, lean_string(norm.id, column("id", 2))),
        field("slug", 2, lean_string(norm.slug, column("slug", 2))),
        field("status", 2, STATUSES[norm.status]),
        field("published", 2, lean_option_day(norm.published)),
        field("inForceFrom", 2, lean_option_day(norm.in_force_from)),
        field("ended", 2, lean_option_day(norm.ended)),
        field("relations", 2, lean_list(relations, column("relations", 2), 4)),
        articles,
        "  source :=",
        "    { " + field("rawSha256", 0, lean_string(norm.raw_sha256)),
        field("url", source, lean_string(norm.url, column("url", source))),
        field("language", source, lean_string(norm.language, column("language", source))),
        field("authentic", source, "true" if norm.authentic else "false") + " }",
        "",
        f"end {space}",
        "",
    ]
    return "\n".join(parts)


def collection_list(name: str, modules: Sequence[str]) -> str:
    """Return the definition of a list of the norms of these modules, one per line."""
    if not modules:
        return f"def {name} : AuditCore.Collection := []"
    norms = ",\n".join(f"  Norms.{m}.norm" for m in modules)
    return f"def {name} : AuditCore.Collection := [\n{norms}]"


def collection_module(country: str, norm_ids: Sequence[str]) -> str:
    """Return the Lean file that lists every norm of a country's collection.

    Lean cannot elaborate one list of many thousands of terms: past its limit of recursion, it
    stops. So a collection of more than LIST_PART norms joins parts of at most that many,
    each a list of its own.
    """
    modules = sorted(module_name(n) for n in norm_ids)
    space = f"Countries.{module_name(country)}"
    imports = "\n".join(f"import {space}.Norms.{m}" for m in modules)
    about = "Every norm the parser read, in the order of their modules' names."
    definitions = [
        "/-- Every norm of the collection that the parser read. -/",
        collection_list("collection", modules),
    ]
    if len(modules) > LIST_PART:
        parts = [modules[i : i + LIST_PART] for i in range(0, len(modules), LIST_PART)]
        about += (
            " Lean cannot elaborate one list of so many, so the collection joins parts of at most"
            f" {LIST_PART}."
        )
        definitions = []
        for number, part in enumerate(parts, start=1):
            definitions += [
                f"/-- Part {number} of {len(parts)} of the collection. -/",
                collection_list(f"part{number}", part),
                "",
            ]
        names = ",\n".join(f"  part{number}" for number in range(1, len(parts) + 1))
        definitions += [
            "/-- Every norm of the collection that the parser read: its parts, in order. -/",
            f"def collection : AuditCore.Collection := List.flatten [\n{names}]",
        ]
    return "\n".join(
        [
            imports if imports else "import AuditCore.Model",
            "",
            f"/-!\n# The collection of {country}\n",
            wrapped(f"Generated by tools/parser/parse.py. Do not edit. {about}"),
            "-/",
            "",
            f"namespace {space}",
            "",
            *definitions,
            "",
            f"end {space}",
            "",
        ]
    )
