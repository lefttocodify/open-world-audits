"""The adapter for the consolidated legislation of Spain's official gazette, the BOE.

The Agencia Estatal Boletín Oficial del Estado publishes each norm of its collection of
consolidated legislation through its open data API. A raw copy of a norm is the API's answer for
it in XML, byte for byte: the document at
https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/<norm>, where <norm> is the
norm's id, such as BOE-A-2015-10565. It holds the norm's metadata, the publisher's analysis of
its relations to other norms, and its text as blocks, each with every version the publisher
keeps of it. The mirror also records a few norms that the publisher's collection does not hold,
each by its page in the gazette that first published it. That page gives no versions, so such a
norm is left out.

The adapter takes the publisher's data as it is:

- the relations, from the analysis of the norm's relations to earlier norms: CITA (code 330) as
  cites; MODIFICA (270 to 272), SUSTITUYE (245) and AÑADE (407) as amends; DEROGA (210 to 217),
  DEJA SIN EFECTO (230) and SUPRIME (235) as repeals; each kind of relation to a norm once, in
  the publisher's order. Every other relation is left out.
- the provisions: each block of the type precepto, in the publisher's order, with the block's id
  as its anchor on the norm's page, and the versions of each in the order they were published
  (fecha_publicacion), each with the day it came into force (fecha_vigencia) and the norm that
  made it (id_norma). The rule for the order, below, says what is read where a version published
  later comes into force earlier. A block may give the day from which the publisher stops showing it
  (fecha_caducidad): the provision expires on that day, as when the publisher replaces the
  blocks of articles 58 to 73 with one block "Artículos 58 a 73. (Derogados)". A few give digits
  that are no day of the calendar there, such as 00000015: the provision is read with no such
  day, with a remark. A version whose day in force is 99999999 is not in force and has no day
  yet: it is left out, with a remark, and so is a provision with no other version. Its heading
  still counts for the rule of ids, below. Where a provision's last version only records that it
  is repealed, annulled or left without content, the two say one thing, the end of the provision,
  if that version comes into force on the day the provision expires or on the day after, or was
  published on the day it expires: the publisher often stops showing a provision on the day its
  repeal is published, though it holds until the repeal takes effect. The provision then expires
  on the day that version starts. The same day of publication is given, too, where a norm changes a
  provision and does not end it: a day that is the one on which a last version that is still a
  text was published is no end of that text. The provision then expires on the day that version
  starts only if its text ends with "(Suprimido)" or the like, or the publisher's note on it says
  that the norm repeals the provision; otherwise it has no end day, with a remark. A provision
  whose end day falls after it was published and before it was ever in force was dropped before it
  took effect: it is left out, with a remark. Otherwise the two days disagree, and are read as
  they are.
- the parts of a norm: a block of the type encabezado whose title starts with ANEXO, NUEVO
  ANEXO, TEXTO REFUNDIDO, REGLAMENTO or ESTATUTO opens a part, such as the regulation a royal
  decree approves, and every provision after it belongs to that part. A part is named by those
  words and the numeral after them, as in anexo-ii; parts whose titles give one name, such as
  ANEXO III A) and ANEXO III B), share it. For the numbers the checks compare, and only for
  them, a heading whose title starts with TEXTO or ANEJO opens a part too, as the heading
  "TEXTO" before the texto refundido a royal decree approves does: the decree's "Disposición
  final" and the text's are not one provision numbered twice. So does any heading after which a
  part's numbers begin again, at article 1 or at "Primera." or "Única.", as in the technical
  instructions a decree approves one after another, or in the agreement that follows a treaty:
  such parts are named parte-2, parte-3 and so on. The rule of ids, below, does not read those
  headings, so they change no id.

The publisher lists the versions of a block in an order that is mostly, and not always, that of
their publication, and a norm can amend a wording that is not in force yet. So the adapter orders
them by the day they were published, then by the day they came into force, then as listed, and
where a version comes into force before the one ahead of it:

- if it was published on or before the day the one ahead was due to come into force, it replaced
  that one before it took effect: the one ahead was never in force and is left out, and the
  version is compared with the next one ahead, as several can be replaced in a row. But a version
  whose note says that it holds "con vigencia exclusivamente" for a time is an interim one, which
  the one ahead follows: both are read, the interim one first.
- if it was published later, it is retroactive: the one ahead did apply, and the version is read
  from the day it was published, as no reader could know it before.
- if it comes into force before the provision's first version was even published, no reading makes
  sense of its day: it is read as it is, and makes a finding.

A remark counts each provision read in another order than the publisher's, and each version left
out or read from another day.

It reads from the text of each version, as a reader would:

- the numbers, from its heading, the paragraph of the class articulo, or from the block's title
  where the version has none. "Artículo 5 bis." carries articulo-5-bis; an article numbered in
  words carries its number in digits, so "Artículo cuarto." and "Artículo décimo cuarto."
  carry articulo-4 and articulo-14, and one numbered in Roman numerals keeps them, so
  "Artículo IX." carries articulo-ix; "Artículos 123 a 134." carries each number of the range.
  A disposition carries its words up to its ordinal as they are written, so "Disposición
  adicional vigesimoprimera." carries disposicion-adicional-vigesimoprimera and "Disposición
  primera." carries disposicion-primera; so does an ordinal alone, so "Vigésima primera."
  carries vigesima-primera. A heading that writes its title's number short, as "Primera." does
  under the title "Disposición final primera", carries the title's number. A number that a
  provision of a part carries, and that a provision outside the part also carries, counting
  each heading's numbers as written, is written after the part's name, as in anexo.articulo-1.
  The rule of ids, below, reads no more than that. For the numbers the checks compare, and only
  for them, the whole of a longer number is read, so that two provisions it tells apart do not
  share one: "Artículo 112 undecies", "Artículo 40.bis", "Artículo 104. Bis", "Artículo 56 bis
  1", "Artículo 588 bis c)", "Artículo 28 A", "Artículo 64 quinto", "Artículo treinta uno",
  "Disposición adicional sexagésima primera", "Disposición adicional bis" and "Disposición final
  2" each carry it all, as in articulo-588-bis-c. A heading that names no provision by a number
  carries none: "Sección 1.ª", "Disposición transitoria", or a heading or caption such as
  "CAPÍTULO IV" under a title that carries a range. Where the publisher shows one provision in two
  blocks, with the same heading and text, its number counts once, for the block that shows it
  longer, with a remark.
- whether it only records that the provision is repealed, annulled or left without content:
  its text after the heading is only "(Derogado)", "(Anulado)", "(Suprimido)" or "(Sin
  contenido)", in any gender or number.
- its references, read outside the publisher's notes and outside any text quoted between « and
  », which is the text of another norm: "artículo 5", "artículos 5 y 6" and each article of
  "artículos 5 a 7", "disposición adicional primera"; each followed by nothing that names a
  norm, or by "de esta ley", "del presente real decreto" and the like, for the citing norm; or
  by a norm's name, such as "de la Ley 39/2015", for that norm; and a norm named as a whole.
  Paragraphs and letters may stand between the numbers and the norm's name, as in "artículo
  veinte, apartados uno, a) y d), y cinco de la Constitución", "artículo 108.4 bis",
  "artículo 4.1.(86)", "artículo 34.1.g) 3." or "artículo 2.2, in fine,". Items joined by
  "y", "y en", "o" or "o en" share the norm named after the last of them, as in "el artículo
  129 y en el artículo 130 de la Ley 30/2007", but words that name a piece of a norm name no
  norm: in "el artículo 69 y el apartado 3 del artículo 70", both are the citing norm's.
  Numbers that carry the ordinal
  indicator may be listed with spaces alone, as in "artículos 3.º 4.º y 7.º". A singular
  "artículo" cites one article: in "artículo 4.1 y 2" the 2 is a paragraph. From a provision
  of a part, a reference to the citing norm cites the part's number, where the part has one.
  Numbers in words are read as in headings, an article's ordinal in the masculine and a
  disposition's in the feminine; an article's number in Roman numerals is not read. In a
  sentence that names another norm, a later reference that names none may be that norm's or
  the citing norm's, as "artículo 5" is in "el artículo 1.3 de la Ley 43/2006, (...), así como
  los requisitos regulados en el artículo 5": it is read as text outside the collection,
  unless an exception, as in "excepto el artículo 8", takes it out of what the sentence says of
  the citing norm. A sentence ends at a semicolon, or at a full stop after anything but a
  number or an abbreviation such as "art.", or after the year of a norm's number. What stands in
  the title of a norm the text names is that title's, and not a reference: "el Real Decreto
  5/1997, por el que se desarrolla la Ley 10/1992" cites the royal decree and not the law, and so
  does "el Reglamento de la Ley 10/1992, aprobado por el Real Decreto 5/1997". The norm entry of
  the decree gives its official title: the law's number must stand in it, and most words the text
  gives of the title must be the title's, in its order, so that a word written otherwise changes
  nothing. In "el Real Decreto 5/1997 y la Ley 10/1992" the law is a reference. Only for a norm
  outside the collection, which has no entry, is its title told by the words that open one.

A norm that amends or repeals another names what it changes, as in "Se modifica el artículo 5 de
la Ley 39/2015" or "Quedan derogados los artículos 9 y 11 de la Ley 10/2016": that is what the
sentence does, not text the reader is sent to. Such a reference is left out where the publisher
records that the norm amends or repeals the one it cites, and the reference is itself the object
of the change: only words that name pieces of a norm, or the texto refundido a decree approves,
stand between it and the verb, or before it where the verb follows, or where it opens an item of a
repealing disposition. The words of the name of that text, which the decree's title gives, tie the
reference to nothing else, as the "sobre" of "Ley del Impuesto sobre Sociedades" might. Every other
reference to that norm is kept, in the same sentence too.

A provision that amends another norm often names it once, and then only the articles it changes: "Se
introducen las siguientes modificaciones en la Ley 35/2006: Uno. Se suprime la letra d) del artículo
33." Where the first paragraph of a version, or else its heading, names as the object of the change
one norm that the publisher records as amended or repealed, and a sentence changes a provision that
it ties to no norm, the provision is that norm's, and is left out as the change itself; where that
norm is outside the collection, so is the provision. One followed by "de esta ley" is the citing
norm's, and so is one that no sentence changes, or that an exception takes out. Where no such norm
is named by its number, as in "Reforma del Código de Comercio", or more than one is, the provision
is still read as the citing norm's.

A regulation that applies a law goes on citing that law's articles by number alone. In a real
decreto, a decreto or an orden that does not itself approve a law or a code, one article cited with
no norm is read as text outside the collection, as the text does not say whose it is, where one of
two signs shows that it may be another norm's:

- the words name a part of it that no wording of the regulation's own article has, as "la regla 12
  del artículo 131" does where its article 131 has no rules. A paragraph cited by its ordinal, as
  "párrafo segundo", is no sign, and there is none where the publisher keeps no text of the article.
- the same wording cites the article of that number of a norm it names, as in "el artículo 38 de la
  Ley 11/2015". "Del Reglamento" names no other norm in a regulation whose title has that word.

No number is given to the other norm. A list or a range of articles is still the citing norm's.

A name is a kind of norm (Ley, Ley Orgánica, Ley Foral, Real Decreto, Real Decreto-ley, Real
Decreto Legislativo, Decreto, Decreto-ley, Decreto Legislativo, Decreto Foral, Orden) and a
number, such as 39/2015 or TMA/245/2020, or "la Constitución"; it names the norm of the
collection whose title starts with it. The state and each region number their laws apart, so a
name can fit more than one norm. A date after the name, as in "de 1 de octubre", keeps only the
norm that bears it, and so does the date the citing norm gives the same name elsewhere in its
text. A name that fits no norm of the collection, or more than one, is text outside the
collection; so is a reference followed by any other "de" or "del", as in "de la citada Ley" or
"del Estatuto". A norm's mention of its own name is not a reference, and a version that only
records a repeal makes none.

Each provision's id is the norm's id in lower case, a slash, and the number its block's title
carries, read as above: boe-a-2015-3178/articulo-5-bis, or boe-a-2015-3178/anexo.articulo-1. A
title that carries a range is named by its first and last numbers, as in articulo-123-a-134,
and a title that carries no number by the block's anchor. Blocks whose titles would give them
one id are each named by their anchors instead, so that no id depends on the order of the
blocks; blocks that still share an id are left out, with a remark. The text mirror's contract 1
states this rule, and tests/test_es_provision_ids.py runs its test vectors, read at the pinned
commit of the mirror, against the adapter.

The status and dates of the norm come from its norm entry in the text mirror. The official page a
finding links to is the norm's page for readers, https://www.boe.es/buscar/act.php?id=<norm>, on
which each block has its anchor: the entry gives the address of the raw copy.
"""

from __future__ import annotations

import bisect
import dataclasses
import datetime
import re
import unicodedata

# The standard library's parser, given only a document without a DOCTYPE, so that no entity can
# be declared, fetched or expanded.
import xml.etree.ElementTree as ET
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import NamedTuple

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
    is_day,
)

NAME = "es-boe-consolidada"
VERSION = "0.1.0"
# The page of a norm for readers, before the norm's id.
PAGE = "https://www.boe.es/buscar/act.php?id="
# The page of a norm as the state gazette first published it.
GAZETTE = "https://www.boe.es/diario_boe/txt.php?id="
# Stands in a wording's lines where the publisher shows something that is no paragraph.
LEFT_OUT = "[A table or an image is left out here. The official link shows it.]"

RELATIONS: dict[str, RelationKind] = {
    "330": "cites",
    **dict.fromkeys(("245", "270", "271", "272", "407"), "amends"),
    **dict.fromkeys(("210", "211", "212", "213", "214", "215", "216", "217"), "repeals"),
    **dict.fromkeys(("230", "235"), "repeals"),
}
NOTICE = re.compile(
    r"\((?P<word>derogad|anulad|suprimid)[oa]s?\)\.?|\((?P<empty>sin contenido)\)\.?"
)
ENDING = re.compile(rf"(?:{NOTICE.pattern})$")
NOTICES: dict[str, Notice] = {
    "derogad": "repealed",
    "anulad": "annulled",
    "suprimid": "emptied",
    "sin contenido": "emptied",
}

# Numbers written in words, folded: in lower case and without accents. An ordinal is written
# here without its ending, o in the masculine and a in the feminine.
ORDINAL_UNITS = {
    "primer": 1,
    "segund": 2,
    "tercer": 3,
    "cuart": 4,
    "quint": 5,
    "sext": 6,
    "septim": 7,
    "octav": 8,
    "noven": 9,
}
ORDINAL_TENS = {"decim": 10, "vigesim": 20, "trigesim": 30, "cuadragesim": 40, "quincuagesim": 50}
# The tens that the rule of ids does not read.
HIGH_TENS = {
    "sexagesim": 60,
    "septuagesim": 70,
    "octogesim": 80,
    "nonagesim": 90,
    "centesim": 100,
}
ALL_TENS = ORDINAL_TENS | HIGH_TENS
ORDINAL_TEENS = {"undecim": 11, "duodecim": 12}
UNITS = {
    "uno": 1,
    "dos": 2,
    "tres": 3,
    "cuatro": 4,
    "cinco": 5,
    "seis": 6,
    "siete": 7,
    "ocho": 8,
    "nueve": 9,
}
TEENS = {
    "diez": 10,
    "once": 11,
    "doce": 12,
    "trece": 13,
    "catorce": 14,
    "quince": 15,
    "dieciseis": 16,
    "diecisiete": 17,
    "dieciocho": 18,
    "diecinueve": 19,
    "veinte": 20,
    "veintiuno": 21,
    "veintidos": 22,
    "veintitres": 23,
    "veinticuatro": 24,
    "veinticinco": 25,
    "veintiseis": 26,
    "veintisiete": 27,
    "veintiocho": 28,
    "veintinueve": 29,
}
TENS = {
    "treinta": 30,
    "cuarenta": 40,
    "cincuenta": 50,
    "sesenta": 60,
    "setenta": 70,
    "ochenta": 80,
    "noventa": 90,
}
MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}
KINDS = (
    "ley organica",
    "ley foral",
    "ley",
    "real decreto-ley",
    "real decreto ley",
    "real decreto legislativo",
    "real decreto",
    "decreto-ley",
    "decreto ley",
    "decreto legislativo",
    "decreto foral legislativo",
    "decreto foral",
    "decreto",
    "orden",
)
# The day in force the publisher gives a version that has none yet.
NO_DAY_YET = "99999999"
# The start of the note on a version that holds for a set time, before the first norm it names: the
# notes on the versions before it follow.
INTERIM = re.compile(r"(?:(?!\bref\. ).)*\bcon vigencia exclusiva(?:mente)?\b")
# The start of the note on a version by which a norm repeals the whole provision.
GONE = re.compile(r"se (?:deroga|suprime) por\b")
PARTS = ("nuevo anexo", "anexo", "texto refundido", "reglamento", "estatuto")
# A day after every day a norm gives.
NEVER = "9999-12-31"
# The numbers that begin a part.
FIRST = frozenset({"articulo-1", "primero", "primera", "unico", "unica"})
# The widest range of articles read as citing each article in it.
RANGE_MAX = 50


def alternatives(words: Iterable[str]) -> str:
    """Return a regular expression that matches any of the words, trying the longest first."""
    return "|".join(re.escape(w) for w in sorted(words, key=lambda word: (-len(word), word)))


def ordinal(ending: str, tens_known: Iterable[str] = ORDINAL_TENS) -> str:
    """Return a regular expression that matches an ordinal in words with the ending given.

    The ending is o for the masculine, a for the feminine, or [oa] for either. An ordinal above
    ten is one word or two, as in decimocuarto, décimo cuarto or decimoctava. tens_known are the
    tens it reads: those the rule of ids reads, by default.
    """
    tens, units = alternatives(tens_known), alternatives(ORDINAL_UNITS)
    return (
        rf"(?:(?:{tens})(?:[oa] ?(?:{units})|octav){ending}"
        rf"|(?:{tens}|{alternatives(ORDINAL_TEENS)}){ending}|(?:{units}){ending}|unic{ending})\b"
    )


SUFFIX = r"(?:bis|ter|quater|quinquies|sexies|septies|octies|nonies|decies)\b"
# Every suffix that references and the numbers the checks compare are read with.
SUFFIXES = (
    r"(?:bis|ter|quater|quinquies|quinques|sexies|sexties|septies|octies|nonies|novies|decies|undecies"
    r"|duodecies|terdecies|quaterdecies|quindecies|quinquiesdecies|sexdecies|sexiesdecies|septdecies"
    r"|septendecies|septiesdecies|octodecies|octiesdecies|novodecies|noniesdecies|vicies)\b"
)
CARDINAL = (
    rf"(?:(?:{alternatives(TENS)})(?: y (?:{alternatives(UNITS)}))?"
    rf"|{alternatives([*TEENS, *UNITS])})\b"
)
# A title or heading reads an ordinal of either gender; a reference reads an article's ordinal in
# the masculine and a disposition's in the feminine.
ORDINAL = ordinal("[oa]")
ORDINAL_VALUE = re.compile(
    rf"(?:(?P<ten>{alternatives(ALL_TENS)}|{alternatives(ORDINAL_TEENS)})[oa]?)?"
    rf" ?(?:(?P<unit>{alternatives(ORDINAL_UNITS)})[oa])?"
)
# A number in Roman numerals: a whole word, its letters in the usual order.
ROMAN = (
    r"(?=[ivxlcdm]+\b)m{0,4}(?:cm|cd|d?c{0,3})(?:xc|xl|l?x{0,3})(?:ix|iv|v?i{0,3})"
    r"(?<=[ivxlcdm])\b"
)
# A number that a word such as párrafo follows numbers a paragraph, as in "artículo 52, segundo
# párrafo", and is not an article's.
ARTICLE = (
    rf"(?:\d+(?:-\d+)*|{CARDINAL}|{ordinal('o', ALL_TENS)})(?: ?{SUFFIXES})?"
    r"(?! (?:parrafos?|apartados?|incisos?|puntos?|letras?)\b)"
)
HEADING_NUMBER = rf"(?:[0-9]+(?:[-.][0-9]+)*|{CARDINAL}|{ORDINAL}|{ROMAN})(?: ?{SUFFIX})?"
# What follows an article's number and is not part of it: its paragraphs, letters and items, as
# in 5.2.a), 149.1.28.ª, 4.ocho.dos.a, 45.i.a).a), "26, g)", 108.4 bis, 4.1.146) or 4.1.(86).
SUBNUMBER = alternatives(
    ["uno", "dos", "tres", "cuatro", "cinco", "seis", "siete", "ocho", "nueve", "diez"]
    + [f"{unit}o" for unit in ORDINAL_UNITS]
    + ["decimo"]
)
DETAIL = (
    rf"(?:\.(?:\d+|{SUBNUMBER})\b(?:\)| ?{SUFFIX})?|\.[a-z]\b\)?|\.?\(\d+\))*"
    r"\.?(?:,? ?[a-z]\)\.?)*"
)
# What sets the numbers of a list apart. Numbers that carry the ordinal indicator may be set apart
# by a space alone, as in "artículos 3.º 4.º y 7.º", which folds to "3. 4. y 7.".
JOINT = r"(?:,? y |,? e |,? o |,? u | a | al |, |(?<=\d\.) (?=\d+\.))"
DISPOSITION = rf"(?:centesima (?={ordinal('a')}))?{ordinal('a', ALL_TENS)}(?: {SUFFIXES})?"
NAME_PATTERN = (
    rf"(?P<kind>{alternatives(KINDS)}) (?P<number>(?:[a-z]{{2,5}}/)?\d+/\d{{4}})\b"
    rf"(?:,? de (?P<day>\d{{1,2}}) de (?P<month>{alternatives(MONTHS)})\b)?"
)

ARTICLES = re.compile(
    rf"\b(?P<word>articulos?|arts?\.?) (?P<numbers>{ARTICLE}{DETAIL}(?:{JOINT}{ARTICLE}{DETAIL})*)"
)
DISPOSITIONS = re.compile(
    r"\bdisposicion(?P<plural>es)? (?P<kind>adicional|transitoria|final|derogatoria)(?:es|s)? "
    rf"(?P<numbers>{DISPOSITION}(?:(?:, | y | e ){DISPOSITION})*)"
)
ARTICLE_NUMBER = re.compile(rf"(?P<number>{ARTICLE})(?P<detail>{DETAIL})")
DISPOSITION_NUMBER = re.compile(rf"(?P<number>{DISPOSITION})")
SEPARATOR = re.compile(JOINT)
DISPOSITION_SEPARATOR = re.compile(r", | y | e ")
# What may stand between the numbers of a reference and the words that name its norm: words such
# as apartado and what they number, letters, and a paragraph with its letter, as in "artículo
# veinte, apartados uno, a) y d), y cinco de la Constitución" or "artículo 4.octavo. dos a) de la
# Ley del Impuesto sobre el Patrimonio". A last paragraph alone, as the "y cinco" there or the
# "nueve" of "artículo 16. nueve de la Ley Orgánica", is read only before the words that name a
# norm.
QUALIFIER = re.compile(
    r"(?:,? (?:apartados?|parrafos?|letras?|numeros?|puntos?|incisos?|reglas?|subapartados?"
    r"|grupos?|epigrafes?|tarifas?) [^,;:]{1,40}?(?=,? (?:de|del) |[,;:]|\.(?: |$)|$)"
    r"|,? (?:primer|segundo|tercer|cuarto|quinto|ultimo) (?:parrafo|apartado|inciso)"
    r"|,? respectivamente|,? ambos inclusive|,? in fine| y (?:siguientes|ss\.)"
    rf"|,? (?:[yeo] )?[a-z]\)| (?:\d+|{SUBNUMBER}) [a-z]\)"
    rf"| (?:\d+|{SUBNUMBER})\.?(?=,? (?:de|del) ))+"
    rf"(?:,? y (?:\d+|{SUBNUMBER})(?=,? (?:de|del) ))?,?"
)
# Words before a reference that tie it to a norm named before: "su artículo 23", "el citado
# artículo 20".
ANAPHORA = re.compile(
    r"(?:^| )(?:su|sus|(?:pre)?citad[oa]s?|mencionad[oa]s?|referid[oa]s?|dich[oa]s?) $"
)
OWN = re.compile(r",? (?:de|del) (?:la |el |los |las )?(?:presentes?|esta|este|estas|estos)\b")
NAMED = re.compile(rf",? (?:de|del) (?:la |el |los |las )?{NAME_PATTERN}")
CONSTITUTION = re.compile(r",? de la constitucion\b")
OTHER = re.compile(r",? (?:de|del) (?!acuerdo\b|conformidad\b)")
# Words that name a piece of a norm, not a norm: "del artículo 70" names no norm.
STRUCTURE = (
    r"(?:articulos?|disposicion(?:es)?|apartados?|parrafos?|letras?|numeros?|anexos?|capitulos?"
    r"|titulos?|secciones|seccion)\b"
)
# Items joined to a reference share the words that name its norm, as in "los artículos 25 a 51
# y las disposiciones finales de la Ley 45/1959". After "y en", "o" or "o en", the item is an
# article or a disposition with its numbers, right before those words, as in "el artículo 129 y
# en el artículo 130 de la Ley 30/2007". The first "de" or "del" after the items names a norm
# only where it is not followed by words that name a piece of one, as in "y el apartado 3 del
# artículo 70".
JOINED = re.compile(
    r",? y (?:el |la |los |las |sus )?(?:articulos?|disposicion(?:es)?|anexos?|capitulos?"
    r"|titulos?|secciones|seccion|apartados?)\b(?:(?!,? (?:de|del) )[^.;:]){0,160}"
    rf"(?=,? (?:de|del) (?!(?:la |el |los |las )?{STRUCTURE}))"
    r"|,? (?:y en|o|o en) (?:el |la |los |las )?"
    rf"(?:articulos? {ARTICLE}{DETAIL}(?:{JOINT}{ARTICLE}{DETAIL})*"
    rf"|disposicion(?:es)? (?:adicional|transitoria|final|derogatoria)(?:es|s)? {DISPOSITION}"
    rf"(?:(?:, | y | e ){DISPOSITION})*)"
    rf"(?=,? (?:de|del) (?!(?:la |el |los |las )?{STRUCTURE}))"
)
# A version that amends another norm names it in its heading or its first paragraph, and the
# numbers it cites without naming a norm are that norm's.
AMENDING = re.compile(
    rf"\b(?:modificacion (?:de|del)|se modifican?) [^.;:]{{0,200}}?{NAME_PATTERN}"
)
# Article 149.1 of the Constitution lists the State's exclusive competences, and a norm that
# states the one it rests on often cites it without naming the Constitution.
COMPETENCE = re.compile(r"149\.1(?:\.\d|\b)")
# The title of a norm outside the collection, up to the first article or norm the title itself
# names, as in "Ley 4/1999, de 13 de enero, de modificación de la Ley 30/1992". Words after a comma
# may be the title's or the text's, and are read as the text's.
IN_TITLE = re.compile(
    rf"\b{NAME_PATTERN},? (?:por (?:el|la) que se"
    r"|de (?:modificacion|reforma|desarrollo)(?: parcial)? (?=de))[^,.;:]{0,160}$"
)
JOINED_BEFORE = re.compile(r" [yeo] (?:(?:el|la|los|las|del|de|al|a) )*$")
MENTION = re.compile(rf"\b{NAME_PATTERN}")
# The words that tell one title from another, longer than "de", "por" or "que", each by its first
# letters: "por la que se modifica" and "de modificación de" open one title.
TELLING = re.compile(r"\b(?=[a-z0-9/]{4})[a-z0-9/]{1,6}")
# Words that open another item of a list, not the next words of a title: "..., y en el".
LISTED_BEFORE = re.compile(r"(?:,| [yeo]) (?:[a-z]{1,3} )*$")
# The share of the telling words a text gives of a title that must be the title's, in its order.
TITLE_SHARE = 0.75
# The first word of the name of a text that a norm approves.
NAME_HEAD = re.compile(r"\b(?:textos?|reglamentos?|estatutos?|codigos?|normas?|plan(?:es)?)\b")
# What stands between the name of a text and the norm that approves it: "Reglamento de desarrollo
# de la Ley 32/2003, aprobado por el Real Decreto 863/2008".
APPROVED_BY = re.compile(r",? (?:aprobad[oa]s? (?:por|mediante) (?:el |la )?|\()$")
# A sentence ends at a semicolon, or at a full stop and a space after anything but a digit or an
# abbreviation such as "art.", or after the year that ends a norm's number, as in "13/1998.".
SENTENCE_END = re.compile(
    r"(?:(?<![0-9])(?<!\bart)(?<!\barts)(?<!\bnum)(?<!\bapdo)|(?<=/[0-9]{4}))\. |; "
)
# An exception, as in "salvo el artículo 8", takes provisions out of what a sentence says of the
# citing norm: they are its own.
EXCEPTION = re.compile(r"(?:^| )(?:excepto|salvo|excepcion de)(?: (?:el|la|los|las))? $")
# "La constitución de los órganos" is the forming of the bodies, not the Constitution.
CONSTITUTION_MENTION = re.compile(
    r"\bla constitucion\b(?! de (?:los|las|la|el|un|una|sus)\b| del\b)"
)
# The words by which a norm says that it changes another, before what it changes, and after it.
CHANGES = re.compile(
    r"(?<!no )\b(?:se (?:modific|sustituy|suprim|derog|anad|introduc|incorpor|elimin|adicion)"
    r"[a-z]{1,5}"
    r"|se da (?:una )?nueva redaccion"
    r"|qued[a-z]{1,3} (?:expresamente |asimismo |tambien )?(?:derogad|modificad|suprimid)[oa]s?)\b"
)
# The words by which a heading says the same: "Modificaciones de la Ley 2/2001".
HEADED = re.compile(r"\b(?:modificacion(?:es)?|reforma)\b")
CHANGED = re.compile(
    r"[^.;:]{0,400}?\b(?:qued[a-z]{1,3} (?:expresamente |asimismo |tambien )?"
    r"(?:redactad|modificad|derogad|suprimid|sin (?:efecto|contenido)|como sigue|con la sig)"
    r"|se (?:modific|suprim|derog|sustituy)[a-z]{1,5}\b|pasan? a |tendran? la siguiente redaccion)"
)
# Words that join a reference to something else than the change: "se modifica el importe previsto
# en el artículo 5" does not change article 5.
JOINING = re.compile(
    r"\b(?:previst|establecid|regulad|dispuest|recogid|contemplad|senalad|referid|citad)[oa]s?\b"
    r"|\b(?:conforme|acuerdo|refieren?|referencias?|segun|arreglo|que|virtud|para|por|perjuicio"
    r"|con|aplica[a-z]*|competencias?|no|es|son|sera|seran|sobre|entre|desde|hasta)\b"
)
# The name of a text that a norm approves, before the norm: "el texto refundido de la Ley de
# Procedimiento Laboral, aprobado por el Real Decreto Legislativo 2/1995".
APPROVED = re.compile(
    r"\b(?:texto|reglamento|ley|estatuto|codigo|normas?|plan)\b(?P<name>[^.;:]{0,250}?)"
    r",? aprobad[oa]s? por (?:el |la )?$"
)
# Words that only name pieces of a norm, with the mark of an item before them.
PIECES = re.compile(
    r"(?:(?:el|la|los|las|lo|un|una|al|a|del|de|en|y|o|e|asi|como"
    r"|apartados?|parrafos?|letras?|numeros?|puntos?|incisos?|articulos?|disposicion(?:es)?"
    r"|adicional(?:es)?|transitorias?|final(?:es)?|derogatorias?|titulos?|rubrica|texto|redaccion"
    r"|contenido|anexos?|capitulos?|secciones|seccion|epigrafes?|subapartados?|ordinal(?:es)?"
    r"|guion(?:es)?|encabezamiento|enunciado|ultim[oa]s?|nuev[oa]s?|actual(?:es)?|siguientes?"
    rf"|modificacion(?:es)?|\d+(?:[.-]\d+)*|[ivxl]+|[a-z]|{CARDINAL}|{ORDINAL}|{SUFFIX})\b"
    r"|[ ,.)(])*"
)
BOUNDARY = re.compile(r"[;:] ")
# The title of a regulation, after its kind, that approves or publishes a law or a code.
APPROVES_LAW = re.compile(
    r"\b(?:apr[ou]eba|aprobando|publica)n? (?:el |la )?"
    r"(?:(?:texto|nueva redaccion)\b[^,;]{0,60}? )?(?:ley|codigo)\b"
)
REGULATIONS = ("real decreto", "decreto", "orden")
# A part of an article, and the number or letter it carries.
PART_WORD = r"(?:sub)?apartado|regla|norma|numero|punto|epigrafe|letra"
PART_NUMBER = rf"(?:\d+|{ordinal('[oa]', ALL_TENS)}|{CARDINAL}|[a-z]\b)"
# The part named just before an article, as in "la regla quinta del" or "la primera regla del".
PART_BEFORE = re.compile(
    rf"\b(?:(?:{PART_WORD}) (?P<number>{PART_NUMBER})[.)]?|parrafo (?P<letter>[a-z])\)"
    rf"|(?P<first>{ordinal('[oa]', ALL_TENS)}) (?:{PART_WORD})),? del $"
)
# The parts named after its number: "apartado 6", "letras b), e) y f)", and in its detail ".6" and
# "d)".
PART_AFTER = re.compile(rf"\b(?:(?:{PART_WORD})s? (?P<number>{PART_NUMBER})|(?P<letter>[a-z])\))")
PART_DETAIL = re.compile(r"^\.(?P<number>\d+)\b|\b(?P<letter>[a-z])\)")
# The mark that opens a part in an article's text: the number or letter at the start of a paragraph,
# as in "Primera", "a)" or "11.3", or one that a point or the like follows in it, as in "12.".
PART_MARK = re.compile(
    rf"^(?:\d+\.)*(?P<first>{PART_NUMBER})|[ (](?P<number>{PART_NUMBER})(?=[.)\]:,-])"
)
# Words that name a norm after an article, with or without its number. A regulation may call itself
# by the second kind.
OTHER_NORM = re.compile(
    r",? (?:de|del) (?:la |el |los |las )?(?:(?:citad|mencionad|referid|propi)[oa]s? |dich[oa]s? )?"
    rf"(?:{NAME_PATTERN}|(?P<law>ley|constitucion|directiva|convenio)\b"
    r"|(?P<text>reglamento|estatuto|codigo|texto refundido|ordenanzas?)\b"
    r"(?P<union> \((?:ue|ce))?)"
)
TITLE = re.compile(rf"^{NAME_PATTERN}")

# A title or heading numbers no paragraph, so its "160.1" is the article 160-1.
HEADING_ARTICLES = re.compile(
    rf"^(?:articulos?|arts?\.?) (?P<first>{HEADING_NUMBER})"
    rf"(?: (?P<joint>a|al|y) (?P<last>{HEADING_NUMBER}))?"
)
HEADING_DISPOSITION = re.compile(
    r"^disposicion\b(?: (?P<kind>adicional|transitoria|final|derogatoria)\b)?"
    rf"(?: (?P<number>{ORDINAL})(?: ?{SUFFIX})?)?"
)
HEADING_ORDINAL = re.compile(rf"^{ORDINAL}(?: ?{SUFFIX})?")
# The same for the numbers the checks compare, each with all that is part of it.
WIDE_ORDINAL = rf"(?:centesim[oa] (?={ordinal('[oa]')}))?{ordinal('[oa]', ALL_TENS)}"
LETTER = r"(?:[ .-]?[a-z](?=\)|\.|$)|/[0-9]+)?"
# What may stand between a number and its suffix, as in "16-bis", "104. Bis" and "59 (bis)", and
# other suffixes, which a number and a full stop hold in place, as in "197 sexiens.".
GAP = r"(?:\.? ?| ?-| [(\[])"
ODD_SUFFIX = r" [a-z]{2,12}(?:ies|iens|arter|tum)(?=\.)"
FULL_ARTICLE = re.compile(
    rf"^(?:articulos?|arts?\.?) (?P<number>[0-9]+(?:[-.][0-9]+)*"
    rf"|(?:{alternatives(TENS)})(?: y)? (?:{alternatives(UNITS)})\b"
    rf"|{CARDINAL}|{WIDE_ORDINAL}|{ROMAN})"
    rf"(?P<rest>(?:{GAP}{SUFFIXES}(?:[ .](?:[0-9]+(?:-[0-9]+)*|(?:{alternatives(UNITS)})\b)"
    rf"|\. (?:{alternatives(UNITS)})(?=\.))?|{ODD_SUFFIX})?(?: {ordinal('o', ALL_TENS)})?{LETTER})"
)
FULL_DISPOSITION = re.compile(
    r"^disposicion\b(?: (?:adicional|transitoria|final|derogatoria)\b)?"
    rf"(?P<number>(?: (?:{WIDE_ORDINAL}|[0-9]+|{ROMAN}))?(?:{GAP}{SUFFIXES}(?: [0-9]+)?)?{LETTER})"
)
FULL_ORDINAL = re.compile(rf"^{WIDE_ORDINAL}(?: ?{SUFFIXES})?")
HEADING_SECTION = re.compile(r"^seccion (?P<number>[0-9]+)\b")
PART = re.compile(
    rf"^(?P<part>{alternatives(PARTS)})s?\b(?: (?P<numeral>[ivxlcd]+|[0-9]+|unico)\b)?"
)
# Headings that open a part for the numbers the checks compare, and not for the rule of ids.
TEXT = re.compile(r"^(?P<part>texto|anejo)s?\b(?: (?P<numeral>[ivxlcd]+|[0-9]+|unico)\b)?")


def fold(text: str) -> str:
    """Return text as the adapter matches it: lower case, without accents, spaces made single.

    The ordinal indicators of "1.º" and "23.ª" are dropped, and every kind of space, the
    no-break space included, becomes one space.
    """
    text = text.casefold().replace("º", "").replace("ª", "").replace("°", "")
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.split())


def slug(text: str) -> str:
    """Return folded text as one level of a provision id: its words joined by hyphens."""
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def day_of(text: str | None) -> str | None:
    """Return a day written YYYYMMDD as YYYY-MM-DD, or None for none."""
    if text is None or not text.strip():
        return None
    if not re.fullmatch(r"\d{8}", text.strip()):
        raise ParseError(f"not a day: {text!r}")
    text = text.strip()
    return f"{text[:4]}-{text[4:6]}-{text[6:]}"


def day_after(day: str) -> str:
    """Return the day after a day of the calendar, both written YYYY-MM-DD."""
    return (datetime.date.fromisoformat(day) + datetime.timedelta(days=1)).isoformat()


def words_value(words: str) -> int | None:
    """Return the value of a number in words, cardinal or ordinal, or None for other words.

    Único, the only one, has no value.
    """
    for table in (UNITS, TEENS):
        if words in table:
            return table[words]
    tens, _, unit = words.replace(" y ", " ").partition(" ")
    if tens in TENS and (not unit or unit in UNITS):
        return TENS[tens] + UNITS.get(unit, 0)
    if re.fullmatch(WIDE_ORDINAL, words) is None or words in ("unico", "unica"):
        return None
    match = ORDINAL_VALUE.fullmatch(words)
    if match is None:
        return None
    ten = {**ALL_TENS, **ORDINAL_TEENS}.get(match.group("ten") or "", 0)
    return ten + ORDINAL_UNITS.get(match.group("unit") or "", 0)


def article_number(text: str) -> str:
    """Return the number of an article from its folded number: articulo-5-bis for 5 bis."""
    match = re.fullmatch(rf"(?P<base>.+?)(?: ?(?P<suffix>{SUFFIXES}))?", text)
    base, suffix = (match.group("base"), match.group("suffix")) if match else (text, None)
    value = words_value(base)
    number = "articulo-" + (str(value) if value is not None else slug(base))
    return f"{number}-{suffix}" if suffix else number


def number_range(a: str, b: str) -> list[str] | None:
    """Return the numbers from a to b when they differ only in a last part of digits."""
    head_a, _, low = a.rpartition("-")
    head_b, _, high = b.rpartition("-")
    digits = head_a == head_b and low.isdigit() and high.isdigit()
    if digits and 0 < int(high) - int(low) <= RANGE_MAX:
        return [f"{head_a}-{n}" for n in range(int(low), int(high) + 1)]
    return None


def article_range(first: str, last: str) -> list[str]:
    """Return the numbers of the articles from first to last, or of the two alone."""
    a, b = article_number(first), article_number(last)
    return number_range(a, b) or [a, b]


Listed = tuple[str, str | None]


def compound(match: re.Match[str]) -> str | None:
    """Return the number that a cited number such as 131.8 has in a norm numbered 131-8."""
    sub = re.match(r"\.(\d+)\b", match.group("detail"))
    return f"{article_number(match.group('number'))}-{sub.group(1)}" if sub else None


def cited_range(first: re.Match[str], last: re.Match[str]) -> list[Listed]:
    """Return the articles of a cited range, such as 5 a 7, or 132.1 a 132.5."""
    a, b = article_number(first.group("number")), article_number(last.group("number"))
    ca, cb = compound(first), compound(last)
    if a == b and ca and cb and (numbers := number_range(ca, cb)):
        return [(a, n) for n in numbers]
    if numbers := number_range(a, b):
        return [(n, None) for n in numbers]
    return [(a, ca), (b, cb)]


def disposition_number(kind: str, ordinal: str | None) -> str:
    """Return the number of a disposition, such as disposicion-adicional-primera."""
    return slug(f"disposicion {kind} {ordinal or ''}")


def heading_articles(match: re.Match[str]) -> tuple[str, ...]:
    """Return the numbers of the articles a heading names: one, two, or each of a range."""
    first = match.group("first").replace(".", "-")
    joint, last = match.group("joint", "last")
    if last is None:
        return (article_number(first),)
    last = last.replace(".", "-")
    if joint == "y":
        return (article_number(first), article_number(last))
    return tuple(article_range(first, last))


def heading_numbers(heading: str) -> tuple[str, ...]:
    """Return the numbers a folded title or heading carries: none when it names no provision.

    A disposition carries its words up to its ordinal as they are written, and so does an
    ordinal alone; a disposition needs a kind or an ordinal.
    """
    if match := HEADING_ARTICLES.match(heading):
        return heading_articles(match)
    match = HEADING_DISPOSITION.match(heading)
    if match and (match.group("kind") or match.group("number")):
        return (slug(match.group(0)),)
    if match := HEADING_ORDINAL.match(heading):
        return (slug(match.group(0)),)
    if match := HEADING_SECTION.match(heading):
        return (f"seccion-{match.group('number')}",)
    return ()


def full_numbers(heading: str) -> tuple[str, ...]:
    """Return the numbers a folded title or heading carries for the checks: each one whole.

    They are those of heading_numbers, with what that leaves out of a longer number, and none for
    a section, or for a disposition with neither ordinal nor suffix.
    """
    ranged = HEADING_ARTICLES.match(heading)
    if ranged and ranged.group("last"):
        return heading_articles(ranged)
    if match := FULL_ARTICLE.match(heading):
        number = article_number(match.group("number").replace(".", "-"))
        rest = slug(match.group("rest"))
        return (f"{number}-{rest}" if rest else number,)
    match = FULL_DISPOSITION.match(heading)
    if match and match.group("number"):
        return (slug(match.group(0)),)
    if match := FULL_ORDINAL.match(heading):
        return (slug(match.group(0)),)
    return ()


def listed_articles(numbers: str, plural: bool) -> list[Listed]:
    """Return the articles a reference lists: one, unless its word is plural.

    Each is its number, and the number it has in a norm that numbers its articles 131-8, when
    the reference cites 131.8.
    """
    found: list[Listed] = []
    last: re.Match[str] | None = None
    at = 0
    joint = ""
    while match := ARTICLE_NUMBER.match(numbers, at):
        if joint.strip() in ("a", "al") and last is not None:
            found[-1:] = cited_range(last, match)
        else:
            found.append((article_number(match.group("number")), compound(match)))
        last = match
        separator = SEPARATOR.match(numbers, match.end())
        if not plural or separator is None:
            break
        joint, at = separator.group(0), separator.end()
    return found


def listed_dispositions(kind: str, numbers: str, plural: bool) -> list[Listed]:
    """Return the dispositions a reference lists."""
    found: list[Listed] = []
    at = 0
    while match := DISPOSITION_NUMBER.match(numbers, at):
        found.append((disposition_number(kind, match.group("number")), None))
        separator = DISPOSITION_SEPARATOR.match(numbers, match.end())
        if not plural or separator is None:
            break
        at = separator.end()
    return found


def unquoted(paragraphs: Iterable[str]) -> Iterator[str]:
    """Yield the pieces of a version's paragraphs that stand outside « and »."""
    depth = 0
    for paragraph in paragraphs:
        piece = ""
        for char in paragraph:
            if char == "«":
                if depth == 0 and piece.strip():
                    yield piece
                piece = ""
                depth += 1
            elif char == "»":
                depth = max(depth - 1, 0)
            elif depth == 0:
                piece += char
        if piece.strip():
            yield piece


def follows(words: Sequence[str], title: Sequence[str]) -> bool:
    """Say whether most of the telling words a text gives are a title's, in its order."""
    blocks = SequenceMatcher(None, words, title, autojunk=False).get_matching_blocks()
    return sum(block.size for block in blocks) >= TITLE_SHARE * len(words)


def opens_title(before: str) -> bool:
    """Say whether words end inside the title of a norm outside the collection, by its opening."""
    return IN_TITLE.search(before) is not None and JOINED_BEFORE.search(before) is None


def names_after(words: str, title: str, number: str) -> bool:
    """Say whether words after a norm's name give its title up to where it names a number."""
    given, listed = TELLING.findall(words), LISTED_BEFORE.search(words) is not None
    for match in MENTION.finditer(title):
        if match.group("number") == number and given:
            told = TELLING.findall(title[: match.start()])
            if follows(given, told) and (not listed or given[-1:] == told[-1:]):
                return True
    return False


def names_before(before: str, after: str, title: str, number: str) -> bool:
    """Say whether the name of the text a norm approves names a number, as the norm's title does.

    before and after are the words that stand around the number's name, up to the approval.
    """
    heads = list(NAME_HEAD.finditer(before))
    if not heads or JOINED_BEFORE.search(before):
        return False
    given, rest = TELLING.findall(before[heads[-1].start() :]), TELLING.findall(after)
    return any(
        match.group("number") == number
        and follows(given, TELLING.findall(title[: match.start()]))
        and follows(rest, TELLING.findall(title[match.end() :]))
        for match in MENTION.finditer(title)
    )


def is_regulation(title: str) -> bool:
    """Say whether a folded title is that of a regulation that does not itself approve a law."""
    kind = next((k for k in KINDS if re.match(rf"{k}\b", title)), "")
    return kind in REGULATIONS and APPROVES_LAW.search(title) is None


def part_value(number: str) -> str:
    """Return the number of a part in digits, or its letter."""
    value = words_value(number)
    return number if value is None else str(value)


def parts_named(text: str, match: re.Match[str]) -> set[str]:
    """Return the parts that the words around a reference to one article name of it."""
    found: list[str | None] = []
    if before := PART_BEFORE.search(text, max(match.start() - 60, 0), match.start()):
        found.append(before.group("number") or before.group("letter") or before.group("first"))
    if first := ARTICLE_NUMBER.match(match.group("numbers")):
        for part in PART_DETAIL.finditer(first.group("detail")):
            found.append(part.group("number") or part.group("letter"))
    if after := QUALIFIER.match(text, match.end()):
        for part in PART_AFTER.finditer(after.group(0)):
            found.append(part.group("number") or part.group("letter"))
    return {part_value(number) for number in found if number}


def parts_held(body: Iterable[str]) -> set[str]:
    """Return the numbers and letters that the parts of an article's text carry."""
    return {
        part_value(mark.group("number") or mark.group("first"))
        for paragraph in body
        for mark in PART_MARK.finditer(fold(paragraph))
    }


def names_pieces(words: str) -> bool:
    """Say whether words name only pieces of norms, and norms whose text or name follows them."""
    if approved := APPROVED.search(words):
        if JOINING.search(approved.group("name")):
            return False
        words = words[: approved.start()]
    return PIECES.fullmatch(MENTION.sub("", words)) is not None


def without_name(words: str, title: str) -> str:
    """Return words that end before a norm's name, without the name of the text it approves.

    In "el artículo 17 del texto refundido de la Ley del Impuesto sobre Sociedades, aprobado por el"
    Real Decreto Legislativo 4/2004, "sobre" is a word of the name, as the decree's title shows.
    """
    if (approval := APPROVED_BY.search(words)) is None:
        return words
    known = set(title.replace(",", "").split())
    for head in NAME_HEAD.finditer(words, 0, approval.start()):
        name = words[head.start() : approval.start()]
        if known.issuperset(m.group(0) for m in JOINING.finditer(name)) and follows(
            TELLING.findall(name), TELLING.findall(title)
        ):
            return words[: head.start()]
    return words


def ties_nothing(gap: str, title: str) -> bool:
    """Say whether no word between a change and a reference ties the reference to something else."""
    words = re.sub(r"\baprobad[oa]s? por\b", "", without_name(gap, title))
    return JOINING.search(words) is None


def is_object(text: str, span: tuple[int, int], repealing: bool, title: str) -> bool:
    """Say whether a reference at a span of the text is the object of a change its sentence makes.

    repealing says that the text is a repealing disposition's, whose items may each name only
    what is repealed. title is that of the norm the reference cites. In doubt it is not.
    """
    start, end = span
    sentence = max((m.end() for m in SENTENCE_END.finditer(text, 0, start)), default=0)
    before = text[sentence:start]
    verbs = list(CHANGES.finditer(before))
    if verbs:
        return ties_nothing(before[verbs[-1].end() :], title)
    opening = before[max((m.end() for m in BOUNDARY.finditer(before)), default=0) :]
    if not names_pieces(opening) and not names_pieces(without_name(opening, title)):
        return False
    return repealing or CHANGED.match(text, end) is not None


def document(raw: bytes) -> ET.Element:
    """Return the data of an answer of the API that holds a norm, or raise ParseError."""
    if b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        raise ParseError("the document declares a document type")
    try:
        root = ET.fromstring(raw)  # noqa: S314
    except ET.ParseError as error:
        raise ParseError(f"not XML: {error}") from error
    if root.tag == "documento":
        raise ParseError("the norm as the gazette first published it, not a consolidated text")
    data = root.find("data")
    if root.tag != "response" or root.findtext("status/code") != "200" or data is None:
        raise ParseError("not an answer of the API that holds a norm")
    return data


def relations_of(data: ET.Element) -> tuple[Relation, ...]:
    """Return the relations the publisher records from a norm to earlier norms."""
    found: list[Relation] = []
    for earlier in data.iterfind("analisis/referencias/anteriores/anterior"):
        relation = earlier.find("relacion")
        kind = RELATIONS.get("" if relation is None else relation.get("codigo", ""))
        norm = (earlier.findtext("id_norma") or "").strip()
        if kind is not None and norm and Relation(kind, norm) not in found:
            found.append(Relation(kind, norm))
    return tuple(found)


def changed_norms(data: ET.Element, own: str) -> frozenset[str]:
    """Return the other norms that the publisher records a norm as amending or repealing."""
    return frozenset(r.norm for r in relations_of(data) if r.kind != "cites") - {own}


def part_name(title: str, pattern: re.Pattern[str] = PART) -> str | None:
    """Return the name of the part a heading's title opens, or None if it opens none.

    The pattern is PART for the rule of ids, and TEXT for the parts only the checks read.
    """
    match = pattern.match(fold(title))
    if match is None:
        return None
    return slug(" ".join(w for w in match.group("part", "numeral") if w))


def notice_of(body: Sequence[str]) -> Notice | None:
    """Return what a version's text records when it records only that its provision is gone."""
    match = NOTICE.fullmatch(fold(" ".join(body)))
    if match is None:
        return None
    return NOTICES[match.group("word") or match.group("empty")]


def paragraphs_of(version: ET.Element) -> tuple[str | None, list[str]]:
    """Return a version's heading, if it has one, and the text of its other paragraphs.

    LEFT_OUT stands where the version has a table or an image. The publisher's notes, in
    blockquote, are not the norm's text, and are left out with no sign.
    """
    heading: str | None = None
    lines: list[str] = []
    for element in version:
        if element.tag == "blockquote":
            continue
        if element.tag != "p":
            lines.append(LEFT_OUT)
            continue
        text = "".join(element.itertext())
        if heading is None and element.get("class") == "articulo":
            heading = text
            lines = []
        else:
            lines.append(text)
        if element.find(".//img") is not None:
            lines.append(LEFT_OUT)
    return heading, lines


@dataclass
class Wording:
    """One version of a provision as the adapter reads it, before its references.

    numbers are the numbers the checks compare, each one whole, and carried the numbers the rule of
    ids counts, the heading's as written.
    start is empty for a version that is not in force and has no day yet. interim says that the
    publisher's note gives the version a set time, after which the one it stands in for holds.
    ends says that the version is a text, and that its last words or the publisher's note on it say
    that the provision is gone. lines are the paragraphs of body with LEFT_OUT where it belongs.
    """

    start: str
    published: str
    interim: bool
    ends: bool
    made_by: str
    heading: str
    numbers: tuple[str, ...]
    carried: tuple[str, ...]
    notice: Notice | None
    body: list[str]
    lines: list[str]


@dataclass
class Block:
    """One provision as the adapter reads it: its part, anchor, title numbers and wordings.

    carried are the numbers the headings of all its versions carry, as the rule of ids counts
    them, those of a version left out included. expires is the day from which the publisher stops
    showing the block, its fecha_caducidad, or None when the publisher gives none. part is the
    part the rule of ids reads, and text the part the checks read, which is the same but after a
    heading titled TEXTO or ANEJO. remarks say how the block is read in another way than the
    publisher gives it.
    """

    part: str
    anchor: str | None
    label: tuple[str, ...]
    carried: tuple[str, ...]
    wordings: list[Wording]
    expires: str | None = None
    text: str = ""
    remarks: list[str] = field(default_factory=list)


def compared_numbers(heading: str, title: str, *, ends: bool) -> tuple[str, ...]:
    """Return the numbers a version carries for the checks, from its heading and block's title.

    A heading that is an ordinal alone and ends the title's one number, as "Primera." does under
    the title "Disposición final primera", writes that number short, and the version carries the
    title's; under a title that is a disposition's with no ordinal, as "Disposición derogatoria", it
    carries the title's words with its ordinal. Under a title that carries a range, a version whose
    heading carries no number is a caption, and carries none, unless ends says that it records the
    end of the range.
    """
    titled, own = full_numbers(title), full_numbers(heading)
    short = FULL_ORDINAL.match(heading)
    if short and len(titled) == 1 and titled[0].endswith(f"-{slug(short.group(0))}"):
        return titled
    if short and not titled and (disposition := FULL_DISPOSITION.match(title)):
        return (slug(f"{disposition.group(0)} {short.group(0)}"),)
    return own or (titled if len(titled) == 1 or ends else ())


def wording_of(version: ET.Element, own: str, title: str) -> Wording:
    """Read one version of a provision, whose block has the folded title given."""
    heading, lines = paragraphs_of(version)
    body = [line for line in lines if line != LEFT_OUT]
    folded = fold(heading or "")
    notice = notice_of(body)
    start = day_of(version.get("fecha_vigencia")) or day_of(version.get("fecha_publicacion"))
    if start is None:
        raise ParseError("a version with no day")
    note = fold(" ".join("".join(quote.itertext()) for quote in version.iterfind("blockquote")))
    return Wording(
        start="" if start == day_of(NO_DAY_YET) else start,
        published=day_of(version.get("fecha_publicacion")) or start,
        interim=INTERIM.match(note) is not None,
        ends=GONE.match(note) is not None or ENDING.search(fold(" ".join(body))) is not None,
        made_by=(version.get("id_norma") or own).strip(),
        heading=folded,
        numbers=compared_numbers(folded, title, ends=notice is not None),
        carried=heading_numbers(folded) or heading_numbers(title),
        notice=notice,
        body=body,
        lines=lines,
    )


def in_order(wordings: Sequence[Wording]) -> tuple[list[Wording], list[str]]:
    """Return the wordings of a provision in the order they held, and the remarks on them.

    The module docstring gives the rule.
    """
    published = sorted(wordings, key=lambda w: (w.published, w.start))
    remarks = [] if published == list(wordings) else ["wordings read in another order"]
    held: list[Wording] = []
    for wording in published:
        after: list[Wording] = []
        while held and wording.start < held[-1].start:
            ahead = held[-1]
            if wording.start < published[0].published:
                break
            if wording.published > ahead.start:
                remarks.append("retroactive wording, read from the day it was published")
                wording.start = wording.published
            elif wording.interim:
                remarks.append("interim wording, read before the one it stands in for")
                after.insert(0, held.pop())
            else:
                remarks.append("wording replaced before it took effect, left out")
                held.pop()
        held += [wording, *after]
    return held, remarks


def settle_end(block: Block) -> None:
    """Settle the end of a block whose last wording starts after the day the publisher gives.

    The module docstring gives the rule. A block dropped before it took effect keeps no wording.
    """
    if not block.wordings or block.expires is None or block.wordings[-1].start <= block.expires:
        return
    first, last = block.wordings[0], block.wordings[-1]
    if last.notice:
        if last.start == day_after(block.expires) or last.published == block.expires:
            block.expires = last.start
    elif last.published == block.expires:
        block.expires = last.start if last.ends else None
        if block.expires is None:
            block.remarks.append("end day on which the last text was published, not read")
    elif first.published < block.expires < first.start:
        block.wordings = []
        block.remarks.append("provision dropped before it took effect, left out")


def block_of(element: ET.Element, own: str) -> Block:
    """Read one provision, outside any part.

    Its wordings are the versions with a day in force: none where the publisher gives no other.
    """
    title = fold(element.get("titulo") or "")
    wordings = [wording_of(v, own, title) for v in element.iterfind("version")]
    block = Block(
        part="",
        anchor=element.get("id"),
        label=heading_numbers(title),
        carried=tuple(n for w in wordings for n in w.carried),
        wordings=[w for w in wordings if w.start],
        expires=day_of(element.get("fecha_caducidad")),
    )
    if block.expires is not None and not is_day(block.expires):
        block.expires = None
        block.remarks.append("end day that is no day of the calendar, not read")
    if len(block.wordings) < len(wordings):
        block.remarks.append("wording with no day in force yet, left out")
    block.wordings, remarks = in_order(block.wordings)
    block.remarks += remarks
    settle_end(block)
    return block


def blocks_of(data: ET.Element, own: str) -> list[Block]:
    """Read every provision of a norm, with the part each belongs to."""
    blocks: list[Block] = []
    part = text = ""
    # The first numbers of each part, and whether a heading follows the last provision read.
    begun: set[tuple[str, str]] = set()
    headed = False
    parts = 1
    for block in data.iterfind("texto/bloque"):
        kind, title = block.get("tipo"), block.get("titulo") or ""
        if kind == "encabezado":
            headed = True
            if (opened := part_name(title)) is not None:
                part = text = opened
            else:
                text = part_name(title, TEXT) or text
        elif kind == "precepto" and block.find("version") is not None:
            read = block_of(block, own)
            first = FIRST.intersection(full_numbers(fold(title)))
            if headed and any((text, number) in begun for number in first):
                parts += 1
                text = f"parte-{parts}"
            begun.update((text, number) for number in first)
            headed = False
            read.part, read.text = part, text
            blocks.append(read)
    count_once(blocks)
    return blocks


# A wording of a block, after the days it holds from and until.
Held = tuple[str, str, Block, Wording]


def longest_first(held: Sequence[Held]) -> list[Held]:
    """Return wordings by the day each starts, and the longest first where days are the same."""
    return sorted(sorted(held, key=lambda h: h[1], reverse=True), key=lambda h: h[0])


def count_once(blocks: Sequence[Block]) -> None:
    """Take its number from a wording that another block shows for as long, or longer.

    The publisher sometimes shows one provision in two blocks, or gives the block that replaces
    another the other's wordings too. Two wordings are one where they have the same numbers,
    heading and text: the number stays with the one that holds longer, or with the first.
    """
    shown: dict[tuple[str, tuple[str, ...], str, str], list[Held]] = {}
    for block in blocks:
        for at, wording in enumerate(block.wordings, start=1):
            end = block.wordings[at].start if at < len(block.wordings) else NEVER
            text = fold(" ".join(wording.body))
            if wording.numbers and text and not wording.notice:
                key = (block.text, wording.numbers, wording.heading, text)
                held = (wording.start, min(end, block.expires or NEVER), block, wording)
                shown.setdefault(key, []).append(held)
    for same in shown.values():
        kept: list[tuple[str, str, Block]] = []
        for start, end, block, wording in longest_first(same):
            if any(a <= start and end <= b and block is not other for a, b, other in kept):
                wording.numbers = ()
                block.remarks.append("text that another block shows too, its number counted once")
            else:
                kept.append((start, end, block))


def renumber(blocks: Sequence[Block]) -> dict[str, set[str]]:
    """Write a part's number after the part's name where a provision outside it carries it too.

    A title's numbers, which give the ids, follow the parts of the rule of ids; the numbers of
    each version, which the checks compare, follow the parts the checks read. Return the numbers
    the provisions of each part the checks read carry once renumbered.
    """
    by_part = naming(blocks, lambda block: block.part)
    by_text = naming(blocks, lambda block: block.text)
    carried: dict[str, set[str]] = {}
    for block in blocks:
        block.label = tuple(by_part(block, n) for n in block.label)
        for wording in block.wordings:
            wording.numbers = tuple(by_text(block, n) for n in wording.numbers)
            carried.setdefault(block.text, set()).update(wording.numbers)
    return carried


def held_parts(blocks: Sequence[Block]) -> dict[str, set[str]]:
    """Return the parts that the wordings of each provision have, by its number once renumbered.

    A number that only wordings with no text carry, as notices of a repeal, is left out.
    """
    held: dict[str, set[str]] = {}
    for block in blocks:
        for wording in block.wordings:
            if wording.body and not wording.notice:
                for number in wording.numbers:
                    held.setdefault(number, set()).update(parts_held(wording.body))
    return held


def naming(blocks: Sequence[Block], place: Callable[[Block], str]) -> Callable[[Block, str], str]:
    """Return what writes a block's part before a number that a block outside it carries too.

    place gives the part of a block that counts: the part of the rule of ids, or of the checks.
    """
    places: dict[str, set[str]] = {}
    for block in blocks:
        compared = (number for wording in block.wordings for number in wording.numbers)
        for number in (*block.label, *block.carried, *compared):
            places.setdefault(number, set()).add(place(block))

    def named(block: Block, number: str) -> str:
        part = place(block)
        return f"{part}.{number}" if part and places[number] - {part} else number

    return named


Dated = dict[tuple[str, str], set[tuple[int, int]]]


def dated_names(data: ET.Element) -> Dated:
    """Return the dates a norm's text gives with each name it cites, such as "de 1 de octubre"."""
    dated: Dated = {}
    for paragraph in data.iterfind("texto/bloque/version/p"):
        for match in MENTION.finditer(fold("".join(paragraph.itertext()))):
            if match.group("day") and match.group("month"):
                key = (match.group("kind").replace("-", " "), match.group("number"))
                dated.setdefault(key, set()).add(
                    (int(match.group("day")), MONTHS[match.group("month")])
                )
    return dated


@dataclass(frozen=True)
class Named:
    """A norm of the collection under a name, with the day and month of the date it bears."""

    norm: str
    day: int | None
    month: int | None


@dataclass
class Citing:
    """What the references of one version are read against.

    changed are the norms that the publisher records the citing norm as amending or repealing.
    altered is the norm, if any, that the first paragraph or heading of a version says it changes,
    "" when that norm is outside the collection: a provision that a sentence of the version
    changes, naming no norm, is that norm's.

    amended is the norm a version that amends another names, "" when that norm is outside the
    collection, and None for a version that amends no norm. repealing says that the provision is
    a repealing disposition, whose references name no norm only when the norm is another one.

    title is the folded title of the citing norm where it is a regulation, and "" where it is not.
    held gives the parts that the wordings of each of its articles have, by the article's number,
    and elsewhere the articles that the version cites of another norm it names.
    """

    own: str
    part: str
    carried: dict[str, set[str]]
    dated: Dated
    amended: str | None = None
    repealing: bool = False
    changed: frozenset[str] = frozenset()
    altered: str | None = None
    title: str = ""
    held: dict[str, set[str]] = field(default_factory=dict)
    elsewhere: frozenset[str] = frozenset()

    def carries(self, number: str) -> bool:
        """Say whether some provision of the citing norm carries a number."""
        return any(
            number in numbers or f"{part}.{number}" in numbers
            for part, numbers in self.carried.items()
        )

    def own_target(self, number: str, compound: str | None = None) -> Target:
        """Return a reference to the citing norm's number, in the citing part where it has it.

        A norm that numbers its articles 131-8 may cite one as 131.8: the reference cites
        131-8 when the norm has such an article and no article 131.
        """
        if compound and not self.carries(number) and self.carries(compound):
            number = compound
        named = f"{self.part}.{number}"
        if self.part and named in self.carried.get(self.part, set()):
            return Target(self.own, named)
        return Target(self.own, number)


class Adapter:
    """The adapter of the BOE's consolidated legislation, with the names of its collection."""

    name = NAME
    version = VERSION

    def __init__(self, entries: Sequence[NormEntry]) -> None:
        """Index the norms of the collection by the names a text cites them by."""
        self.remarks: list[str] = []
        self.names: dict[tuple[str, str], list[Named]] = {}
        self.titles: dict[str, str] = {}
        for entry in sorted(entries, key=lambda e: e["norm"]):
            title = fold(entry["title"])
            key: tuple[str, str] | None = None
            day = month = None
            if title.startswith("constitucion espanola"):
                key = ("constitucion", "")
            elif match := TITLE.match(title):
                key = (match.group("kind").replace("-", " "), match.group("number"))
                self.titles[entry["norm"]] = title[match.end() :]
                if match.group("day") and match.group("month"):
                    day, month = int(match.group("day")), MONTHS[match.group("month")]
            if key is None:
                continue
            if entry["dated"]:
                day, month = int(entry["dated"][8:10]), int(entry["dated"][5:7])
            named = self.names.setdefault(key, [])
            if all(n.norm != entry["norm"] for n in named):
                named.append(Named(entry["norm"], day, month))

    def resolve(self, match: re.Match[str], dated: Dated) -> str:
        """Return the norm a name cites, or "" when no norm of the collection, or several, fit."""
        key = (match.group("kind").replace("-", " "), match.group("number"))
        found = self.names.get(key, [])
        if match.group("day") and match.group("month"):
            dates = {(int(match.group("day")), MONTHS[match.group("month")])}
        else:
            dates = dated.get(key, set())
        if dates:
            found = [n for n in found if (n.day, n.month) in dates]
        return found[0].norm if len(found) == 1 else ""

    def constitution(self) -> str:
        """Return the Constitution, if the collection holds it and nothing else of that name."""
        found = self.names.get(("constitucion", ""), [])
        return found[0].norm if len(found) == 1 else ""

    def in_title(self, text: str, start: int, named: re.Match[str], dated: Dated) -> bool:
        """Say whether a reference is in the title of another norm that the text names.

        The reference starts at a place in the text, and named is the name of the norm it cites.
        """
        number = named.group("number")
        for other in MENTION.finditer(text):
            norm = self.resolve(other, dated)
            title = self.titles.get(norm)
            if other.end() <= start:
                if title is None:
                    if opens_title(text[other.start() : start]):
                        return True
                elif names_after(text[other.end() : named.start()], title, number):
                    return True
            elif title is not None and other.start() >= named.end():
                approval = APPROVED_BY.search(text, named.end(), other.start())
                if approval and names_before(
                    text[:start], text[named.end() : approval.start()], title, number
                ):
                    return True
        return False

    def is_reference(
        self, text: str, span: tuple[int, int], norm: str | None, citing: Citing
    ) -> bool:
        """Say whether words that name a norm or a provision send the reader to it.

        They do not in the title of another norm, nor as the object of a change to the norm they
        name.
        """
        title = self.titles.get(norm or "", "")
        if norm in citing.changed and is_object(text, span, citing.repealing, title):
            return False
        named = MENTION.search(text, span[0])
        if norm is None or named is None or self.resolve(named, citing.dated) != norm:
            return not opens_title(text[max(span[0] - 300, 0) : span[0]])
        return not self.in_title(text, span[0], named, citing.dated)

    def cited(self, text: str, span: tuple[int, int], citing: Citing) -> tuple[str | None, int]:
        """Return the norm cited by a reference whose words span the text, and where it ends.

        The norm is None when nothing after the reference names a norm, and "" for text outside
        the collection, as when "su" or "el citado" before it ties it to a norm named before.
        """
        start, end = span
        qualifier = QUALIFIER.match(text, end)
        at = qualifier.end() if qualifier else end
        if ANAPHORA.search(text, max(start - 20, 0), start):
            return "", at
        if named := self.named_at(text, at, citing):
            return named
        if match := JOINED.match(text, at):
            norm, _ = self.cited(text, (start, match.end()), citing)
            return norm, end
        return None, end

    def named_at(self, text: str, at: int, citing: Citing) -> tuple[str, int] | None:
        """Return the norm that words at a place in the text name, and where they end.

        None when no such words stand there; "" for a norm outside the collection.
        """
        if match := OWN.match(text, at):
            return citing.own, match.end()
        if match := NAMED.match(text, at):
            return self.resolve(match, citing.dated), match.end()
        if match := CONSTITUTION.match(text, at):
            return self.constitution(), match.end()
        if match := OTHER.match(text, at):
            return "", match.end()
        return None

    def amended(self, wording: Wording, citing: Citing) -> str | None:
        """Return the norm a version amends, as its heading or first paragraph names it."""
        texts = [wording.heading, *(fold(p) for p in unquoted(wording.body[:1]))]
        for text in texts:
            if match := AMENDING.search(text):
                norm = self.resolve(match, citing.dated)
                return None if norm == citing.own else norm
        return None

    def altered(self, wording: Wording, citing: Citing) -> str | None:
        """Return the one norm that a version's first paragraph, or else its heading, changes.

        It must be named as the object of the change, not in the title of another, and be a norm
        that the publisher records the citing norm as changing, or one outside the collection,
        which gives "". None when none fits, or several.
        """
        paragraph = " ".join(fold(p) for p in unquoted(wording.body[:1]))
        for text, headed in ((paragraph, False), (wording.heading, True)):
            found: dict[str, str] = {}
            for match in MENTION.finditer(text):
                norm = self.resolve(match, citing.dated)
                title = self.titles.get(norm, "")
                if norm == citing.own or (norm and norm not in citing.changed):
                    continue
                if headed:
                    verbs = list(HEADED.finditer(text, 0, match.start()))
                    gap = text[verbs[-1].end() : match.start()] if verbs else None
                    named = gap is not None and ties_nothing(gap, title)
                else:
                    named = is_object(text, match.span(), False, title)
                if named and not self.in_title(text, match.start(), match, citing.dated):
                    found[norm or match.group("number")] = norm
            if found:
                return next(iter(found.values())) if len(found) == 1 else None
        return None

    def unnamed(self, text: str, span: tuple[int, int], citing: Citing) -> str | None:
        """Return the norm of a provision that the text ties to none, as the version tells it."""
        if citing.amended is not None or citing.altered is None:
            return citing.amended
        if EXCEPTION.search(text, max(span[0] - 30, 0), span[0]):
            return None
        title = self.titles.get(citing.altered, "")
        return citing.altered if is_object(text, span, False, title) else None

    def elsewhere(self, body: Sequence[str], citing: Citing) -> frozenset[str]:
        """Return the articles that a version of a regulation cites of another norm it names."""
        found: set[str] = set()
        for piece in unquoted(body if citing.title else ()):
            text = fold(piece)
            for match in ARTICLES.finditer(text):
                qualifier = QUALIFIER.match(text, match.end())
                named = OTHER_NORM.match(text, qualifier.end() if qualifier else match.end())
                if named is None:
                    continue
                word = named.group("text")
                if word and word in citing.title and not named.group("union"):
                    continue
                if named.group("kind") and self.resolve(named, citing.dated) == citing.own:
                    continue
                plural = match.group("word") in ("articulos", "arts.")
                found.update(number for number, _ in listed_articles(match["numbers"], plural))
        return frozenset(found)

    def doubtful(
        self, text: str, match: re.Match[str], numbers: Sequence[Listed], citing: Citing
    ) -> bool:
        """Say whether a regulation's reference to one article may be to another norm's."""
        if not citing.title or match.re is not ARTICLES or len(numbers) != 1:
            return False
        number, alternative = numbers[0]
        if number in citing.elsewhere:
            return True
        target = citing.own_target(number, alternative).number
        held = citing.held.get(target)
        if held is None or target.rpartition(".")[2] != number:
            return False
        return not parts_named(text, match) <= held

    def piece_references(self, text: str, citing: Citing) -> list[tuple[int, Target]]:
        """Return the references one piece of folded text makes, each with where it starts."""
        found: list[tuple[int, Target]] = []
        covered: list[tuple[int, int]] = []
        listed: list[tuple[re.Match[str], list[Listed]]] = [
            (m, listed_articles(m.group("numbers"), m.group("word") in ("articulos", "arts.")))
            for m in ARTICLES.finditer(text)
        ]
        listed += [
            (m, listed_dispositions(m.group("kind"), m.group("numbers"), bool(m.group("plural"))))
            for m in DISPOSITIONS.finditer(text)
        ]
        ends = [m.end() for m in SENTENCE_END.finditer(text)]
        others = [
            (bisect.bisect_right(ends, m.start()), m.start())
            for m in MENTION.finditer(text)
            if self.resolve(m, citing.dated) != citing.own
        ]
        for match, numbers in listed:
            norm, end = self.cited(text, match.span(), citing)
            if norm is None and match.re is ARTICLES and COMPETENCE.match(match["numbers"]):
                norm = self.constitution()
            start = match.start()
            if norm is None:
                norm = self.unnamed(text, (start, end), citing)
            if norm is None and not EXCEPTION.search(text, max(start - 30, 0), start):
                sentence = bisect.bisect_right(ends, start)
                if any(s == sentence and at < start for s, at in others):
                    norm = ""
            if norm is None and (citing.repealing or self.doubtful(text, match, numbers, citing)):
                norm = ""
            covered.append((start, end))
            if not self.is_reference(text, (start, end), norm, citing):
                continue
            for number, alternative in numbers:
                if norm is None or norm == citing.own:
                    target = citing.own_target(number, alternative)
                else:
                    target = Target(norm, number) if norm else Target()
                found.append((match.start(), target))
        mentions = [(m, self.resolve(m, citing.dated)) for m in MENTION.finditer(text)]
        mentions += [(m, self.constitution()) for m in CONSTITUTION_MENTION.finditer(text)]
        for match, norm in mentions:
            inside = norm == citing.own or any(a <= match.start() < b for a, b in covered)
            if not inside and self.is_reference(text, match.span(), norm, citing):
                found.append((match.start(), Target(norm) if norm else Target()))
        return sorted(found, key=lambda item: item[0])

    def reading(self, wording: Wording, citing: Citing) -> Citing:
        """Return what one version's references are read against."""
        return dataclasses.replace(
            citing,
            amended=self.amended(wording, citing),
            altered=self.altered(wording, citing),
            elsewhere=self.elsewhere(wording.body, citing),
        )

    def references(self, body: Sequence[str], citing: Citing) -> tuple[Target, ...]:
        """Return the references a version's text makes, in the order of the text."""
        targets: list[Target] = []
        for piece in unquoted(body):
            targets += [t for _, t in self.piece_references(fold(piece), citing)]
        return tuple(targets)

    def parse(self, raw: bytes, entry: NormEntry) -> Norm:
        """Read a raw copy and the norm entry that names it."""
        data = document(raw)
        own = entry["norm"]
        identifier = (data.findtext("metadatos/identificador") or "").strip()
        if identifier != own:
            raise ParseError(f"the raw copy is of {identifier or 'no norm'}, not {own}")
        slug_ = own.lower()
        blocks = blocks_of(data, own)
        carried = renumber(blocks)
        dated = dated_names(data)
        changed = changed_norms(data, own)
        title = fold(entry["title"])
        title = title if is_regulation(title) else ""
        held = held_parts(blocks) if title else {}
        articles: list[Article] = []
        ids, remarks = provision_ids(slug_, blocks)
        self.remarks.extend(f"{own}: {remark}" for remark in remarks)
        for block, provision in zip(blocks, ids, strict=True):
            self.remarks.extend(f"{own}: {remark}: {block.anchor}" for remark in block.remarks)
            if provision is None or not block.wordings:
                continue
            repealing = any(n.startswith("disposicion-derogatoria") for n in block.label)
            citing = Citing(
                own, block.text, carried, dated, None, repealing, changed, title=title, held=held
            )
            versions = tuple(
                Version(
                    start=w.start,
                    made_by=w.made_by,
                    numbers=w.numbers,
                    refs=() if w.notice else self.references(w.body, self.reading(w, citing)),
                    notice=w.notice,
                )
                for w in block.wordings
            )
            articles.append(
                Article(
                    id=provision,
                    anchor=block.anchor,
                    expires=block.expires,
                    versions=versions,
                )
            )
        return Norm(
            jurisdiction=entry["jurisdiction"],
            id=own,
            slug=slug_,
            status=entry["status"],
            published=entry["published"],
            in_force_from=entry["in_force_from"],
            ended=entry["ended"],
            relations=relations_of(data),
            articles=tuple(articles),
            raw_sha256=entry["raw_sha256"],
            url=PAGE + own,
            language="es",
            authentic=False,
        )


def wording_text(raw: bytes, provision: str, version: str) -> str | None:
    """Return the text of a provision's wording from the day version, or None if it has none.

    The provision has the id, and the wording the day, that parse gives them. The text is the
    wording's paragraphs but its heading, one per line, as parse reads the references in them.
    """
    wordings = wordings_of(document(raw), provision)
    return "\n".join("\n".join(w.body) for w in wordings if w.start == version) or None


def marked_text(raw: bytes, provision: str, version: str) -> str | None:
    """Return the text wording_text gives, with the line LEFT_OUT for each table or image."""
    wordings = wordings_of(document(raw), provision)
    return "\n".join("\n".join(w.lines) for w in wordings if w.start == version) or None


def text_days(raw: bytes, provision: str) -> tuple[str, ...]:
    """Return the days from which the wordings of a provision hold that are not only a notice."""
    return tuple(w.start for w in wordings_of(document(raw), provision) if not w.notice)


def gazette_page(norm: str) -> str | None:
    """Return the page of a norm's original text, or None if the state gazette has none."""
    return GAZETTE + norm if norm.startswith("BOE-A-") else None


def wordings_of(data: ET.Element, provision: str) -> list[Wording]:
    """Return the wordings of the provision that has the id given, in the order they held."""
    own = (data.findtext("metadatos/identificador") or "").strip()
    blocks = blocks_of(data, own)
    renumber(blocks)
    ids, _ = provision_ids(own.lower(), blocks)
    return [w for b, id_ in zip(blocks, ids, strict=True) if id_ == provision for w in b.wordings]


class Earlier(NamedTuple):
    """The last wording of a provision before its repeal: its days, from start until end, and text.

    text has LEFT_OUT for each table or image, as marked_text gives it. It is None where the raw
    copy holds no earlier wording; the days are then empty.
    """

    start: str
    end: str
    text: str | None


def before_repeal(raw: bytes, provision: str, version: str) -> Earlier | None:
    """Return the wording that held before the one from the day version, which records a repeal.

    None says that the wording from that day records no repeal of the provision.
    """
    wordings = wordings_of(document(raw), provision)
    at = next((n for n, w in enumerate(wordings) if w.start == version), None)
    if at is None or not (wordings[at].notice or wordings[at].ends):
        return None
    while at and (wordings[at].notice or wordings[at].ends):
        at -= 1
    if wordings[at].notice or wordings[at].ends:
        return Earlier("", "", None)
    return Earlier(wordings[at].start, wordings[at + 1].start, "\n".join(wordings[at].lines))


class Law(NamedTuple):
    """What the publisher records of a norm as a whole.

    repealed is the day from which it marks the norm as repealed, or None. acts are its records of
    the acts that repeal the norm or a part of it, and notes its opening notes on the norm, which
    name the act too; both are empty where the norm is not marked as repealed.
    """

    title: str
    repealed: str | None
    acts: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


def law_of(raw: bytes) -> Law:
    """Return a norm's title and its repeal, as the publisher records them."""
    data = document(raw)
    title = " ".join((data.findtext("metadatos/titulo") or "").split())
    repealed = day_of(data.findtext("metadatos/fecha_derogacion"))
    if repealed is None:
        return Law(title, None)
    acts = []
    for later in data.iterfind("analisis/referencias/posteriores/posterior"):
        relation = later.find("relacion")
        if relation is not None and RELATIONS.get(relation.get("codigo", "")) == "repeals":
            what = f"{relation.text or ''} {later.findtext('texto') or ''}"
            what = " ".join(what.split()).replace(" ,", ",")
            acts.append(f"{(later.findtext('id_norma') or '').strip()}: {what}")
    notes = (
        " ".join("".join(p.itertext()).split())
        for p in data.iterfind("texto/bloque[@tipo='nota_inicial']/version/p")
    )
    return Law(title, repealed, tuple(acts), tuple(filter(None, notes)))


def anchor_id(norm_slug: str, block: Block) -> str:
    """Return the id a block's anchor gives its provision."""
    return f"{norm_slug}/{slug(fold(block.anchor or '')) or 'precepto'}"


def provision_id(norm_slug: str, block: Block) -> str:
    """Return the id the numbers of a block's title give its provision.

    A range of articles is named by its first and last numbers; a provision whose title names
    no number is named by its anchor.
    """
    if len(block.label) == 1:
        return f"{norm_slug}/{block.label[0]}"
    if block.label:
        return f"{norm_slug}/{block.label[0]}-a-{block.label[-1].rsplit('-', 1)[-1]}"
    return anchor_id(norm_slug, block)


def provision_ids(norm_slug: str, blocks: Sequence[Block]) -> tuple[list[str | None], list[str]]:
    """Return the id of each block's provision, or None for one left out, and the remarks.

    Blocks whose titles give them one id are each named by their anchors instead; blocks that
    still share an id are left out, with a remark. So no id depends on the order of the blocks.
    """
    titled = [provision_id(norm_slug, block) for block in blocks]
    shared = Counter(titled)
    ids = [
        anchor_id(norm_slug, block) if shared[provision] > 1 else provision
        for block, provision in zip(blocks, titled, strict=True)
    ]
    shared = Counter(ids)
    remarks = []
    for provision in sorted(p for p, count in shared.items() if count > 1):
        same = (str(b.anchor) for b, i in zip(blocks, ids, strict=True) if i == provision)
        remarks.append(f"blocks that share an id, none read: {', '.join(same)}, as {provision}")
    return [provision if shared[provision] == 1 else None for provision in ids], remarks
