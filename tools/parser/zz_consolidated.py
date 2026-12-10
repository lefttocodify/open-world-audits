"""The adapter for zz-consolidated/1, the format of the invented publisher of Zedland (ZZ).

Zedland is the jurisdiction the project reserves for invented law, and its publisher, the
Zedland Office of Legislation, is invented too. Its raw copy of a norm is one JSON document:

    format        "zz-consolidated/1"
    norm          the norm's id, such as ZZ-A-2025-7
    title         its title, such as "Wage Act 2025"
    short_title   the first level of its provision ids, such as "wage-act"
    relations     what the norm does to other norms: kind (cites, amends or repeals) and norm
    sections      its provisions, in order, each with an anchor on the norm's page, the day the
                  publisher stops showing it (expires, or null), and its wordings: the day each
                  came into force (in_force_from), the day the text that made it was published,
                  the id of that norm (made_by), and the wording's text

The relations, dates, makers and expiry are the publisher's data, read as they are. From each
wording's text the adapter reads three things, as a reader would:

- the number, from the heading on its first line, such as "5. Payment of wages";
- whether the wording only records that the provision is repealed, annulled or left without
  content: its text, after the heading, starts with "Repealed", "Annulled" or "Left without
  content";
- its references: "section 5" or "sections 5 and 6", of this Act, of the norm whose title
  follows ("section 6 of the Wages Act 2019"), or of the citing norm when nothing follows; and
  a norm cited as a whole by its title ("the Wages Act 2019"). A title that no norm of the
  collection has is text outside the collection. A wording that only records a repeal makes no
  reference, and a norm's mention of its own title is not one.

The status and dates of the norm come from its norm entry in the text mirror.
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from typing import Any

from normdata import (
    Article,
    Norm,
    NormEntry,
    Notice,
    ParseError,
    Relation,
    RelationKind,
    Target,
    Version,
)

NAME = "zz-consolidated"
VERSION = "0.1.0"
FORMAT = "zz-consolidated/1"

HEADING = re.compile(r"(?P<number>\d+[A-Za-z]?)\.\s+\S")
SECTIONS = re.compile(r"\b[Ss]ections? (?P<numbers>\d+[A-Za-z]?(?:(?:, | and | or )\d+[A-Za-z]?)*)")
NUMBER = re.compile(r"\d+[A-Za-z]?")
THIS = re.compile(r" of this (?:Act|Code|Decree)\b")
NOTICES: tuple[tuple[str, Notice], ...] = (
    ("Repealed", "repealed"),
    ("Annulled", "annulled"),
    ("Left without content", "emptied"),
)
RELATIONS: dict[str, RelationKind] = {"cites": "cites", "amends": "amends", "repeals": "repeals"}


def field(data: dict[str, Any], key: str, kind: type) -> Any:  # noqa: ANN401
    """Return data[key], or raise ParseError when it is missing or of another kind."""
    value = data.get(key)
    if not isinstance(value, kind):
        raise ParseError(f"{key}: expected {kind.__name__}, found {value!r}")
    return value


class Adapter:
    """The zz-consolidated/1 adapter, with the titles of the collection it reads."""

    name = NAME
    version = VERSION

    def __init__(self, entries: Sequence[NormEntry]) -> None:
        """Index the titles of every norm of the collection, longest first."""
        self.remarks: list[str] = []
        titles = {entry["title"]: entry["norm"] for entry in entries}
        self.titles = sorted(titles.items(), key=lambda item: (-len(item[0]), item[0]))

    def title_at(self, text: str, start: int) -> tuple[str, int] | None:
        """Return the norm whose title starts text at start, and where the title ends."""
        for title, norm in self.titles:
            if text.startswith(title, start):
                return norm, start + len(title)
        return None

    def references(self, text: str, own: str) -> tuple[Target, ...]:
        """Return the references a wording's text makes, in the order of the text."""
        found: list[tuple[int, Target]] = []
        covered: list[tuple[int, int]] = []
        for match in SECTIONS.finditer(text):
            end = match.end()
            norm = own
            if this := THIS.match(text, end):
                end = this.end()
            elif text.startswith(" of the ", end):
                titled = self.title_at(text, end + len(" of the "))
                if titled is None:
                    norm = ""
                else:
                    norm, end = titled
            covered.append((match.start(), end))
            for number in NUMBER.findall(match.group("numbers")):
                found.append((match.start(), Target(norm, number.lower() if norm else "")))
        for title, norm in self.titles:
            for match in re.finditer(r"\bthe " + re.escape(title) + r"\b", text):
                inside = any(a <= match.start() < b for a, b in covered)
                if not inside and norm != own:
                    found.append((match.start(), Target(norm)))
        return tuple(target for _, target in sorted(found, key=lambda item: item[0]))

    def wording(self, data: dict[str, Any], own: str) -> tuple[str, str, Version]:
        """Return a wording's publication day, its number and its version."""
        text = field(data, "text", str)
        heading, _, body = text.partition("\n")
        match = HEADING.match(heading)
        if match is None:
            raise ParseError(f"no numbered heading: {heading!r}")
        number = match.group("number").lower()
        body = body.strip()
        notice = next((kind for word, kind in NOTICES if body.startswith(word)), None)
        version = Version(
            start=field(data, "in_force_from", str),
            made_by=field(data, "made_by", str),
            numbers=(number,),
            refs=() if notice else self.references(body, own),
            notice=notice,
        )
        return field(data, "published", str), number, version

    def parse(self, raw: bytes, entry: NormEntry) -> Norm:
        """Read a raw copy and the norm entry that names it."""
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ParseError(f"not JSON: {error}") from error
        if not isinstance(data, dict) or data.get("format") != FORMAT:
            raise ParseError(f"not {FORMAT}")
        own = field(data, "norm", str)
        if own != entry["norm"]:
            raise ParseError(f"the raw copy is of {own}, not {entry['norm']}")
        slug = field(data, "short_title", str)
        relations = []
        for relation in field(data, "relations", list):
            kind = RELATIONS.get(field(relation, "kind", str))
            if kind is None:
                raise ParseError(f"unknown relation {relation.get('kind')!r}")
            relations.append(Relation(kind, field(relation, "norm", str)))
        articles: list[Article] = []
        ids: set[str] = set()
        for section in field(data, "sections", list):
            wordings = [self.wording(w, own) for w in field(section, "wordings", list)]
            if not wordings:
                raise ParseError("a section with no wording")
            ordered = [v for _, _, v in sorted(wordings, key=lambda w: w[0])]
            base = f"{slug}/{wordings[0][1]}"
            provision = base
            copy = 1
            while provision in ids:
                copy += 1
                provision = f"{base}-{copy}"
            ids.add(provision)
            expires = section.get("expires")
            articles.append(
                Article(
                    id=provision,
                    anchor=field(section, "anchor", str),
                    expires=expires if isinstance(expires, str) else None,
                    versions=tuple(ordered),
                )
            )
        return Norm(
            jurisdiction=entry["jurisdiction"],
            id=own,
            slug=slug,
            status=entry["status"],
            published=entry["published"],
            in_force_from=entry["in_force_from"],
            ended=entry["ended"],
            relations=tuple(relations),
            articles=tuple(articles),
            raw_sha256=entry["raw_sha256"],
            url=entry["url"],
            language="en",
            authentic=False,
        )
