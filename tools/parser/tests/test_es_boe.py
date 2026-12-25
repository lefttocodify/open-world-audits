"""Tests for the adapter of the BOE's consolidated legislation, over the fixture and small texts.

The fixture, fixtures/ES, holds ten raw copies as the BOE's open data API gives them. The small
texts are written here in the same form, with phrases of the kinds the fixture and the BOE's
collection use.
"""

from __future__ import annotations

import dataclasses
import hashlib
import sys
import unittest
from pathlib import Path
from typing import ClassVar

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import es_boe
import normdata
from normdata import Norm, NormEntry, ParseError, Relation, Target

FIXTURE = Path(__file__).resolve().parents[3] / "fixtures" / "ES"
OWN = "BOE-A-2015-3178"
PROCEDURE = "BOE-A-2015-10565"
CONSTITUTION = "BOE-A-1978-31229"
ALARM = "BOE-A-1981-12774"
# Two norms under one name, as the state and a region number their laws apart.
STATE_2006 = "BOE-A-2006-5755"
REGION_2006 = "BOE-A-2006-13360"


def fixture_entries() -> list[NormEntry]:
    """Return the fixture's norm entries, each with the SHA-256 of its raw copy."""
    entries = []
    for line in (FIXTURE / "entries.jsonl").read_text(encoding="utf-8").splitlines():
        entry = normdata.entry_from_json(line)
        raw = (FIXTURE / "sources" / f"{entry['norm']}.xml").read_bytes()
        entry["raw_sha256"] = hashlib.sha256(raw).hexdigest()
        entries.append(entry)
    return entries


def parse_fixture(entries: list[NormEntry]) -> dict[str, Norm]:
    """Return every norm of the fixture, as the adapter reads it, by id."""
    adapter = es_boe.Adapter(entries)
    norms = {}
    for entry in entries:
        raw = (FIXTURE / "sources" / f"{entry['norm']}.xml").read_bytes()
        norms[entry["norm"]] = normdata.check(adapter.parse(raw, entry))
    return norms


def entry(norm: str, title: str, dated: str | None = None) -> NormEntry:
    """Return the norm entry of one norm of a small collection."""
    return {
        "jurisdiction": "ES",
        "norm": norm,
        "title": title,
        "rank": "statute",
        "dated": dated,
        "published": "2015-03-25",
        "in_force_from": "2015-03-26",
        "ended": None,
        "updated": None,
        "status": "in-force",
        "publisher": "Agencia Estatal Boletín Oficial del Estado",
        "url": f"https://www.boe.es/buscar/act.php?id={norm}",
        "raw_sha256": "0" * 64,
        "fetched_at": "2026-12-10T00:00:00Z",
        "licence": "es-boe-2024",
        "licence_class": "open",
    }


COLLECTION = [
    entry(OWN, "Ley 1/2015, de 24 de marzo, de una materia.", "2015-03-24"),
    entry(PROCEDURE, "Ley 39/2015, de 1 de octubre, del Procedimiento Administrativo Común."),
    entry(CONSTITUTION, "Constitución Española.", "1978-12-27"),
    entry(ALARM, "Ley Orgánica 4/1981, de 1 de junio, de los estados de alarma.", "1981-06-01"),
    entry(STATE_2006, "Ley 4/2006, de 29 de marzo, de una materia.", "2006-03-29"),
    entry(REGION_2006, "Ley 4/2006, de 23 de junio, de otra materia.", "2006-06-23"),
]
# Norms whose official titles name others, as the norm entries of the mirror give them.
MINISTRIES, MINISTRY = "BOE-A-2020-1246", "BOE-A-2020-3512"
SCHOOLS, SCHOOLS_DELAY = "BOE-A-2013-12886", "BOE-A-2016-11733"
TELECOMS, TELECOMS_RULES = "BOE-A-2003-20253", "BOE-A-2008-9855"
TRAFFIC, TRAFFIC_RULES = "BOE-A-1990-6396", "BOE-A-2003-23514"
TITLED = [
    entry(OWN, "Ley 1/2015, de 24 de marzo, de una materia."),
    entry(
        MINISTRIES,
        "Real Decreto 139/2020, de 28 de enero, por el que se establece la estructura orgánica "
        "básica de los departamentos ministeriales.",
    ),
    entry(
        MINISTRY,
        "Real Decreto 452/2020, de 10 de marzo, por el que se desarrolla la estructura orgánica "
        "básica del Ministerio de Derechos Sociales y Agenda 2030, y se modifica el Real Decreto "
        "139/2020, de 28 de enero, por el que se establece la estructura orgánica básica de los "
        "departamentos ministeriales.",
    ),
    entry(SCHOOLS, "Ley Orgánica 8/2013, de 9 de diciembre, para la mejora de la calidad."),
    entry(
        SCHOOLS_DELAY,
        "Real Decreto-ley 5/2016, de 9 de diciembre, de medidas urgentes para la ampliación del "
        "calendario de implantación de la Ley Orgánica 8/2013, de 9 de diciembre, para la mejora "
        "de la calidad educativa.",
    ),
    entry(TELECOMS, "Ley 32/2003, de 3 de noviembre, General de Telecomunicaciones."),
    entry(
        TELECOMS_RULES,
        "Real Decreto 863/2008, de 23 de mayo, por el que se aprueba el Reglamento de desarrollo "
        "de la Ley 32/2003, de 3 de noviembre, General de Telecomunicaciones, en lo relativo al "
        "uso del dominio público radioeléctrico.",
    ),
    entry(
        TRAFFIC,
        "Real Decreto Legislativo 339/1990, de 2 de marzo, por el que se aprueba el texto "
        "articulado de la Ley sobre Tráfico, Circulación de Vehículos a Motor y Seguridad Vial.",
    ),
    entry(
        TRAFFIC_RULES,
        "Real Decreto 1428/2003, de 21 de noviembre, por el que se aprueba el Reglamento General "
        "de Circulación para la aplicación y desarrollo del texto articulado de la Ley sobre "
        "tráfico, circulación de vehículos a motor y seguridad vial, aprobado por el Real Decreto "
        "Legislativo 339/1990, de 2 de marzo.",
    ),
]


def version(
    heading: str | None,
    *paragraphs: str,
    start: str = "20150326",
    made_by: str = OWN,
    published: str | None = None,
    note: str = "",
) -> str:
    """Return one version of a provision, as the API writes it, published on start by default."""
    head = f'<p class="articulo">{heading}</p>' if heading is not None else ""
    body = "".join(f'<p class="parrafo">{p}</p>' for p in paragraphs)
    days = (
        f'fecha_publicacion="{start if published is None else published}" fecha_vigencia="{start}"'
    )
    notes = f"<blockquote><p>{note}</p></blockquote>" if note else ""
    return f'<version id_norma="{made_by}" {days}>{head}{body}{notes}</version>'


def block(
    anchor: str, title: str, *versions: str, kind: str = "precepto", expires: str | None = None
) -> str:
    """Return one block of a norm's text, with the day the publisher stops showing it, if any."""
    shown = f' fecha_caducidad="{expires}"' if expires is not None else ""
    return (
        f'<bloque id="{anchor}" tipo="{kind}" titulo="{title}"{shown}>{"".join(versions)}</bloque>'
    )


def relation(norm: str, code: str) -> str:
    """Return one relation from the analysis of a norm's relations to earlier norms."""
    return f'<anterior><id_norma>{norm}</id_norma><relacion codigo="{code}">X</relacion></anterior>'


def raw_copy(*blocks: str, norm: str = OWN, relations: str = "", code: str = "200") -> bytes:
    """Return an answer of the API that holds a norm with the blocks given."""
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f"<response><status><code>{code}</code><text>ok</text></status><data>"
        f"<metadatos><identificador>{norm}</identificador></metadatos>"
        f"<analisis><referencias><anteriores>{relations}</anteriores></referencias></analisis>"
        f"<texto>{''.join(blocks)}</texto></data></response>"
    ).encode()


class Fixture(unittest.TestCase):
    norms: ClassVar[dict[str, Norm]]

    @classmethod
    def setUpClass(cls) -> None:
        cls.norms = parse_fixture(fixture_entries())

    def articles(self, norm: str) -> dict[str, normdata.Article]:
        return {a.id.split("/", 1)[1]: a for a in self.norms[norm].articles}

    def test_reads_every_norm(self) -> None:
        self.assertEqual(len(self.norms), 10)
        for norm in self.norms.values():
            self.assertEqual(norm.language, "es")
            self.assertFalse(norm.authentic)
            self.assertEqual(norm.slug, norm.id.lower())

    def test_relations_come_from_the_publishers_analysis(self) -> None:
        self.assertEqual(
            self.norms[OWN].relations,
            (
                Relation("repeals", "BOE-A-1990-31180"),
                Relation("cites", "BOE-A-2009-17893"),
                Relation("cites", "BOE-A-2007-12351"),
            ),
        )
        # DE CONFORMIDAD con and EN RELACIÓN con are left out.
        self.assertEqual(self.norms["BOE-A-2020-3821"].relations, (Relation("cites", ALARM),))

    def test_status_and_dates_come_from_the_entry(self) -> None:
        repealed = self.norms["BOE-A-2009-17893"]
        self.assertEqual((repealed.status, repealed.ended), ("repealed", "2016-12-20"))
        spent = self.norms["BOE-A-2020-3692"]
        self.assertEqual((spent.status, spent.ended), ("spent", None))

    def test_the_official_page_is_the_one_for_readers(self) -> None:
        # The mirror's entry gives the address of the raw copy, which is XML.
        api = "https://www.boe.es/datosabiertos/api/legislacion-consolidada/id/" + ALARM
        first = next(e for e in fixture_entries() if e["norm"] == ALARM)
        raw = (FIXTURE / "sources" / f"{ALARM}.xml").read_bytes()
        read = es_boe.Adapter([first]).parse(raw, {**first, "url": api})
        self.assertEqual(read.url, f"https://www.boe.es/buscar/act.php?id={ALARM}")

    def test_numbers_written_in_words(self) -> None:
        articles = self.articles(ALARM)
        self.assertEqual(list(articles)[:3], ["articulo-1", "articulo-2", "articulo-3"])
        self.assertEqual(articles["articulo-31"].anchor, "atreintayuno")
        self.assertEqual(articles["articulo-31"].versions[0].numbers, ("articulo-31",))
        self.assertEqual(len(articles), 38)

    def test_dispositions_and_numbers_in_ordinals(self) -> None:
        self.assertIn("disposicion-transitoria-unica", self.articles(OWN))
        self.assertIn("disposicion-final-quinta", self.articles(OWN))
        self.assertEqual(
            list(self.articles("BOE-A-2020-5081")), ["primero", "segundo", "tercero", "cuarto"]
        )

    def test_versions_in_the_order_they_were_published(self) -> None:
        # The publisher lists the version of September before the one of May.
        fifth = self.articles("BOE-A-2021-5771")["articulo-5"]
        self.assertEqual(
            [(v.start, v.made_by) for v in fifth.versions],
            [
                ("2021-04-13", "BOE-A-2021-5771"),
                ("2021-05-28", "BOE-A-2021-8877"),
                ("2021-09-29", "BOE-A-2021-15768"),
            ],
        )
        self.assertIsNone(fifth.expires)

    def test_a_wording_that_records_a_repeal_cites_nothing(self) -> None:
        third = self.articles("BOE-A-1988-28709")["articulo-3"]
        self.assertEqual([v.notice for v in third.versions], [None, "repealed"])
        self.assertEqual(third.versions[1].start, "2006-06-02")
        self.assertEqual(third.versions[1].refs, ())
        second = self.articles("BOE-A-2020-5081")["segundo"]
        self.assertEqual(second.versions[-1].notice, "annulled")
        self.assertEqual(second.versions[-1].start, "2021-11-19")

    def test_references_to_other_norms_of_the_collection(self) -> None:
        state_of_alarm = self.articles("BOE-A-2020-3692")
        self.assertEqual(
            state_of_alarm["articulo-1"].versions[0].refs, (Target(ALARM, "articulo-4"),)
        )
        final = self.articles(OWN)["disposicion-final-segunda"]
        self.assertEqual(final.versions[0].refs, (Target("BOE-A-2009-17893"),))

    def test_references_within_a_norm(self) -> None:
        articles = self.articles("BOE-A-2011-17402")
        own = "BOE-A-2011-17402"
        self.assertEqual(
            articles["articulo-4"].versions[0].refs,
            (Target(), Target(own, "disposicion-transitoria-cuarta")),
        )
        self.assertIn(
            Target(own, "articulo-4"), articles["disposicion-transitoria-cuarta"].versions[0].refs
        )

    def test_a_reference_with_letters_before_the_name_of_its_norm(self) -> None:
        # "artículo veinte, apartados uno, a) y d), y cinco de la Constitución", which the
        # fixture does not hold.
        self.assertEqual(self.articles(ALARM)["articulo-21"].versions[0].refs, (Target(),))

    def test_a_list_of_numbers_with_the_ordinal_indicator(self) -> None:
        # "los artículos 3.º 4.º y 7.º"
        marks = "BOE-A-1984-9093"
        self.assertEqual(
            self.articles(marks)["articulo-6"].versions[0].refs[1:],
            tuple(Target(marks, f"articulo-{n}") for n in (3, 4, 7)),
        )

    def test_a_part_keeps_numbers_nothing_else_carries(self) -> None:
        regulation = self.articles("BOE-A-2009-17893")
        self.assertIn("articulo-unico", regulation)
        self.assertIn("articulo-1", regulation)
        self.assertIn(
            Target("BOE-A-2009-17893", "articulo-10"), regulation["articulo-5"].versions[0].refs
        )

    def test_the_order_of_the_entries_changes_nothing(self) -> None:
        entries = fixture_entries()
        self.assertEqual(parse_fixture(entries[::-1]), self.norms)


class Numbers(unittest.TestCase):
    def numbers(self, heading: str) -> tuple[str, ...]:
        return es_boe.heading_numbers(es_boe.fold(heading))

    def test_articles(self) -> None:
        self.assertEqual(self.numbers("Artículo 5 bis. Objeto."), ("articulo-5-bis",))
        self.assertEqual(self.numbers("Artículo cuarto."), ("articulo-4",))
        self.assertEqual(self.numbers("Artículo cuarenta y cinco."), ("articulo-45",))
        self.assertEqual(self.numbers("Artículo único."), ("articulo-unico",))
        self.assertEqual(self.numbers("Artículo décimo cuarto."), ("articulo-14",))
        self.assertEqual(self.numbers("Artículo vigesimoctavo."), ("articulo-28",))
        # An article numbered in Roman numerals keeps them.
        self.assertEqual(self.numbers("Artículo IX. Dividendos."), ("articulo-ix",))
        # A heading numbers no paragraph: "160.1" is the article 160-1.
        self.assertEqual(self.numbers("Artículo 160.1."), ("articulo-160-1",))

    def test_a_range_carries_each_number(self) -> None:
        numbers = self.numbers("Artículos 123 a 134.")
        self.assertEqual(len(numbers), 12)
        self.assertEqual((numbers[0], numbers[-1]), ("articulo-123", "articulo-134"))

    def test_dispositions_and_ordinals(self) -> None:
        self.assertEqual(
            self.numbers("Disposición adicional primera."), ("disposicion-adicional-primera",)
        )
        self.assertEqual(
            self.numbers("Disposición derogatoria única."), ("disposicion-derogatoria-unica",)
        )
        self.assertEqual(self.numbers("Disposición final."), ("disposicion-final",))
        self.assertEqual(
            self.numbers("Disposición adicional vigesimoprimera."),
            ("disposicion-adicional-vigesimoprimera",),
        )
        self.assertEqual(self.numbers("Disposición primera."), ("disposicion-primera",))
        self.assertEqual(self.numbers("Disposición."), ())
        self.assertEqual(self.numbers("Primero."), ("primero",))
        self.assertEqual(self.numbers("Vigésima primera."), ("vigesima-primera",))
        self.assertEqual(self.numbers("Decimoctavo."), ("decimoctavo",))
        self.assertEqual(self.numbers("Preámbulo"), ())

    def test_notices(self) -> None:
        self.assertEqual(es_boe.notice_of(["(Derogado)."]), "repealed")
        self.assertEqual(es_boe.notice_of(["(Anuladas)"]), "annulled")
        self.assertEqual(es_boe.notice_of(["(Suprimido)"]), "emptied")
        self.assertEqual(es_boe.notice_of(["(Sin contenido)."]), "emptied")
        self.assertIsNone(es_boe.notice_of(["Se deroga el artículo 5."]))
        self.assertIsNone(es_boe.notice_of([]))


class References(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = es_boe.Adapter(COLLECTION)
        self.citing = es_boe.Citing(OWN, "", {"": {"articulo-5", "articulo-131-8"}}, {})

    def refs(self, text: str, citing: es_boe.Citing | None = None) -> tuple[Target, ...]:
        return self.adapter.references([text], citing or self.citing)

    def test_numbers_of_the_citing_norm(self) -> None:
        self.assertEqual(self.refs("de acuerdo con el artículo 5"), (Target(OWN, "articulo-5"),))
        self.assertEqual(
            self.refs("los artículos 5, 6 y 7 de esta ley"),
            (Target(OWN, "articulo-5"), Target(OWN, "articulo-6"), Target(OWN, "articulo-7")),
        )
        self.assertEqual(
            self.refs("los artículos 1, 2, y 3"),
            (Target(OWN, "articulo-1"), Target(OWN, "articulo-2"), Target(OWN, "articulo-3")),
        )
        self.assertEqual(
            self.refs("las disposiciones transitorias primera y segunda de la presente ley"),
            (
                Target(OWN, "disposicion-transitoria-primera"),
                Target(OWN, "disposicion-transitoria-segunda"),
            ),
        )

    def test_a_range_and_a_singular_word(self) -> None:
        self.assertEqual(
            self.refs("los artículos 5 a 7"),
            (Target(OWN, "articulo-5"), Target(OWN, "articulo-6"), Target(OWN, "articulo-7")),
        )
        # A singular "artículo" cites one article: the 2 is a paragraph of article 4.
        self.assertEqual(self.refs("el artículo 4.1 y 2"), (Target(OWN, "articulo-4"),))

    def test_numbers_of_a_named_norm(self) -> None:
        cases = {
            "el artículo 52, segundo párrafo, de la Ley 39/2015": "articulo-52",
            "el artículo 20.2.a) de la Ley 39/2015, de 1 de octubre": "articulo-20",
            "el artículo 45.i.a).a) de la Ley 39/2015": "articulo-45",
            "el artículo 3, apartado 2, de la Ley 39/2015": "articulo-3",
        }
        for text, number in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.refs(text), (Target(PROCEDURE, number),))
        self.assertEqual(
            self.refs("los artículos 10 a 12, ambos inclusive, de la Ley 39/2015"),
            tuple(Target(PROCEDURE, f"articulo-{n}") for n in (10, 11, 12)),
        )
        self.assertEqual(
            self.refs("los artículos 5 y 6, respectivamente, de la Ley 39/2015"),
            (Target(PROCEDURE, "articulo-5"), Target(PROCEDURE, "articulo-6")),
        )

    def test_numbers_written_in_words_with_their_paragraphs(self) -> None:
        self.assertEqual(
            self.refs("el artículo cuarto, apartados b) y d), de la Ley Orgánica 4/1981"),
            (Target(ALARM, "articulo-4"),),
        )
        self.assertEqual(
            self.refs("el artículo octavo.dos de la Ley Orgánica 4/1981"),
            (Target(ALARM, "articulo-8"),),
        )

    def test_letters_and_paragraphs_before_the_name_of_a_norm(self) -> None:
        cases = {
            "el artículo veinte, apartados uno, a) y d), y cinco de la Constitución": (
                Target(CONSTITUTION, "articulo-20"),
            ),
            "el artículo 4.octavo. dos a) de la Ley del Impuesto sobre el Patrimonio": (Target(),),
            "el artículo 5 a) y b) de la Ley 39/2015": (Target(PROCEDURE, "articulo-5"),),
            "los artículos 26, g), y 33, e), de la Ley 39/2015": (
                Target(PROCEDURE, "articulo-26"),
                Target(PROCEDURE, "articulo-33"),
            ),
            "el artículo 33, a), de la mencionada ley": (Target(),),
        }
        for text, targets in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.refs(text), targets)

    def test_paragraphs_and_items_before_the_name_of_a_norm(self) -> None:
        cases = {
            "el artículo 108.4 bis de la Ley 39/2015": "articulo-108",
            "el artículo 71 bis 4 de la Ley 39/2015": "articulo-71-bis",
            "el artículo 16. nueve de la Ley 39/2015": "articulo-16",
            "el artículo 34.1.g) 3. de la Ley 39/2015": "articulo-34",
            "el artículo 4.1.(86) de la Ley 39/2015": "articulo-4",
            "el artículo 4.1.146) de la Ley 39/2015": "articulo-4",
            "el artículo 2.2, in fine, de la Ley 39/2015": "articulo-2",
        }
        for text, number in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.refs(text), (Target(PROCEDURE, number),))

    def test_numbers_with_the_ordinal_indicator_listed_with_spaces(self) -> None:
        self.assertEqual(
            self.refs("a que se refieren los artículos 3.º 4.º y 7.º, a cuyo efecto"),
            (Target(OWN, "articulo-3"), Target(OWN, "articulo-4"), Target(OWN, "articulo-7")),
        )
        # A number after the end of a sentence is not one of the list.
        self.assertEqual(
            self.refs("según los artículos 3 y 4. 5 solicitudes"),
            (Target(OWN, "articulo-3"), Target(OWN, "articulo-4")),
        )

    def test_ordinals_above_ten(self) -> None:
        self.assertEqual(
            self.refs("el artículo décimo cuarto de la Ley Orgánica 4/1981"),
            (Target(ALARM, "articulo-14"),),
        )
        self.assertEqual(
            self.refs("las disposiciones adicionales decimoctava y vigésima primera"),
            (
                Target(OWN, "disposicion-adicional-decimoctava"),
                Target(OWN, "disposicion-adicional-vigesima-primera"),
            ),
        )
        # An article's number in Roman numerals is not read.
        self.assertEqual(self.refs("el artículo IX"), ())

    def test_the_constitution(self) -> None:
        self.assertEqual(
            self.refs("el artículo 149.1.28.ª de la Constitución"),
            (Target(CONSTITUTION, "articulo-149"),),
        )
        # The competences of article 149.1, cited without naming the Constitution.
        self.assertEqual(
            self.refs("al amparo del artículo 149.1.13.ª y 25.ª"),
            (Target(CONSTITUTION, "articulo-149"),),
        )
        self.assertEqual(self.refs("conforme a la Constitución"), (Target(CONSTITUTION),))
        self.assertEqual(self.refs("la constitución de los órganos colegiados"), ())

    def test_long_suffixes_and_high_ordinals(self) -> None:
        self.assertEqual(
            self.refs("los artículos 112 undecies y 14 duodecies de la Ley 39/2015"),
            (
                Target(PROCEDURE, "articulo-112-undecies"),
                Target(PROCEDURE, "articulo-14-duodecies"),
            ),
        )
        self.assertEqual(
            self.refs("la disposición adicional sexagésima primera de la Ley 39/2015"),
            (Target(PROCEDURE, "disposicion-adicional-sexagesima-primera"),),
        )

    def test_a_norm_named_before(self) -> None:
        self.assertEqual(self.refs("en su artículo 23"), (Target(),))
        self.assertEqual(self.refs("el citado artículo 23"), (Target(),))
        self.assertEqual(self.refs("el artículo 3 de la citada ley"), (Target(),))
        self.assertEqual(self.refs("el artículo 3 del Estatuto"), (Target(),))

    def test_items_joined_share_the_norm_named_after_them(self) -> None:
        self.assertEqual(
            self.refs(
                "los artículos 25 a 27 y las disposiciones finales primera y segunda"
                " de la Ley 39/2015"
            ),
            (
                Target(PROCEDURE, "articulo-25"),
                Target(PROCEDURE, "articulo-26"),
                Target(PROCEDURE, "articulo-27"),
                Target(PROCEDURE, "disposicion-final-primera"),
                Target(PROCEDURE, "disposicion-final-segunda"),
            ),
        )

    def test_references_joined_by_y_en_or_o(self) -> None:
        cases = {
            "el artículo 129 y en el artículo 130 de la Ley 39/2015": (129, 130),
            "el artículo 25 o en el artículo 36 de la Ley 39/2015": (25, 36),
            "el artículo 11.6 o el artículo 22 de la Ley 39/2015": (11, 22),
        }
        for text, numbers in cases.items():
            with self.subTest(text=text):
                self.assertEqual(
                    self.refs(text), tuple(Target(PROCEDURE, f"articulo-{n}") for n in numbers)
                )
        # Only an article or a disposition with its numbers is joined after "y en".
        self.assertEqual(
            self.refs(
                "el artículo 5 y en la disposición adicional primera resultará de aplicación"
            ),
            (Target(OWN, "articulo-5"), Target(OWN, "disposicion-adicional-primera")),
        )

    def test_a_piece_of_a_norm_names_no_norm(self) -> None:
        self.assertEqual(
            self.refs(
                "en el artículo 5 y el apartado 3 del artículo 70, el director de la agencia"
            ),
            (Target(OWN, "articulo-5"), Target(OWN, "articulo-70")),
        )
        self.assertEqual(
            self.refs(
                "el artículo 5 y el artículo 4 al amparo del artículo 149.1.1.ª de la Constitución"
            ),
            (
                Target(OWN, "articulo-5"),
                Target(OWN, "articulo-4"),
                Target(CONSTITUTION, "articulo-149"),
            ),
        )

    def test_a_reference_after_another_norm_in_its_sentence(self) -> None:
        # Article 5 may be the Ley 39/2015's or the citing norm's.
        self.assertEqual(
            self.refs(
                "lo establecido en el artículo 1.3 de la Ley 39/2015, así como los requisitos"
                " regulados en el artículo 5"
            ),
            (Target(PROCEDURE, "articulo-1"), Target()),
        )
        # An exception is the citing norm's.
        self.assertEqual(
            self.refs("al amparo del artículo 40.2 de la Ley 39/2015, excepto el artículo 8"),
            (Target(PROCEDURE, "articulo-40"), Target(OWN, "articulo-8")),
        )
        # The citing norm's own name names no other norm.
        self.assertEqual(
            self.refs("Esta Ley 1/2015 regula el procedimiento del artículo 5"),
            (Target(OWN, "articulo-5"),),
        )

    def test_a_reference_in_the_next_sentence(self) -> None:
        cases = (
            "según la Ley 39/2015; el artículo 5 dispone",
            "regulada por la Ley 39/2015. En este caso, el artículo 5 dispone",
        )
        for text in cases:
            with self.subTest(text=text):
                self.assertEqual(self.refs(text), (Target(PROCEDURE), Target(OWN, "articulo-5")))

    def test_whole_norms(self) -> None:
        self.assertEqual(
            self.refs("lo dispuesto en la Ley 39/2015, de 1 de octubre"), (Target(PROCEDURE),)
        )
        self.assertEqual(self.refs("la Ley 40/2015, de 1 de octubre"), (Target(),))
        # A norm's mention of its own name is not a reference.
        self.assertEqual(self.refs("Esta Ley 1/2015 entra en vigor mañana."), ())

    def titled(self, text: str) -> tuple[Target, ...]:
        """Return the references of a text, read against the norms whose titles name others."""
        return es_boe.Adapter(TITLED).references([text], self.citing)

    def test_a_norm_named_in_the_official_title_of_another(self) -> None:
        texts = {
            # The repealing disposition of BOE-A-2024-3795.
            "Queda derogado el Real Decreto 452/2020, de 10 de marzo, por el que se desarrolla la "
            "estructura orgánica básica del Ministerio de Derechos Sociales y Agenda 2030, y se "
            "modifica el Real Decreto 139/2020, de 28 de enero.": MINISTRY,
            # Article 1 of BOE-A-2019-2782.
            "Conforme al Real Decreto-ley 5/2016, de 9 de diciembre, de medidas urgentes para la "
            "ampliación del calendario de implantación de la Ley Orgánica 8/2013.": SCHOOLS_DELAY,
            # An additional disposition of BOE-A-2011-5936: the decree comes after the name.
            "según el Reglamento de desarrollo de la Ley 32/2003, de 3 de noviembre, General de "
            "Telecomunicaciones, en lo relativo al uso del dominio público radioeléctrico, "
            "aprobado por el Real Decreto 863/2008, de 23 de mayo.": TELECOMS_RULES,
            # Article 4 of BOE-A-2014-655, which words the title otherwise in two places.
            "previstos en el Real decreto 1428/2003, de 21 de noviembre, por el que se aprueba el "
            "Reglamento general de circulación para la aplicación y el desarrollo del texto "
            "articulado de la Ley sobre tráfico, circulación de vehículos de motor y seguridad "
            "vial, aprobado por el Real decreto legislativo 339/1990, de 2 de "
            "marzo.": TRAFFIC_RULES,
            # The title cut short, and the regulation's name.
            "el Real Decreto 863/2008, que desarrolla la Ley 32/2003": TELECOMS_RULES,
            "el Reglamento de la Ley 32/2003, aprobado por Real Decreto 863/2008": TELECOMS_RULES,
        }
        for text, norm in texts.items():
            with self.subTest(text=text):
                self.assertEqual(self.titled(text), (Target(norm),))

    def test_a_norm_named_beside_one_whose_title_names_it(self) -> None:
        texts = {
            "el Real Decreto 452/2020 y el Real Decreto 139/2020": (MINISTRY, MINISTRIES),
            "el Real Decreto 452/2020, por el que se desarrolla la estructura orgánica básica del "
            "Ministerio de Derechos Sociales, y el Real Decreto 139/2020": (MINISTRY, MINISTRIES),
            "la Ley 32/2003 y el Reglamento aprobado por el Real Decreto 863/2008": (
                TELECOMS,
                TELECOMS_RULES,
            ),
            # A title that names no other norm holds none.
            "la Ley 32/2003, de modificación de la Ley Orgánica 8/2013": (TELECOMS, SCHOOLS),
        }
        for text, norms in texts.items():
            with self.subTest(text=text):
                self.assertEqual(self.titled(text), tuple(Target(norm) for norm in norms))
        self.assertEqual(
            self.titled("el artículo 5 de la Ley 32/2003 y el Real Decreto 863/2008"),
            (Target(TELECOMS, "articulo-5"), Target(TELECOMS_RULES)),
        )

    def test_a_norm_named_in_the_title_of_one_outside_the_collection(self) -> None:
        # As in article 5 of BOE-A-2010-9186 and an additional disposition of BOE-A-2021-20730.
        for text in (
            "la Ley Orgánica 9/1999, de 1 de junio, de modificación de la Ley 39/2015",
            "la Ley Orgánica 9/1999, por la que se desarrolla el artículo 5 de la Ley 39/2015",
            "la Ley Orgánica 9/1999, de 1 de junio, por la que se modifica la Ley 39/2015",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.refs(f"Según {text}, de 1 de octubre."), (Target(),))
        # What follows the title, or may, is the text's.
        for text in (
            "la Ley Orgánica 9/1999, de los estados de alarma, y la Ley 39/2015",
            "la Ley Orgánica 9/1999, por la que se aprueba el Reglamento y la Ley 39/2015",
            "la Ley Orgánica 9/1999, por la que se regula la alarma, la Ley 39/2015",
        ):
            with self.subTest(text=text):
                self.assertEqual(self.refs(f"Según {text}."), (Target(), Target(PROCEDURE)))

    def test_a_date_tells_two_norms_of_one_name_apart(self) -> None:
        self.assertEqual(self.refs("la Ley 4/2006"), (Target(),))
        self.assertEqual(self.refs("la Ley 4/2006, de 23 de junio"), (Target(REGION_2006),))
        dated = dataclasses.replace(self.citing, dated={("ley", "4/2006"): {(29, 3)}})
        self.assertEqual(
            self.refs("el artículo 2 de la Ley 4/2006", dated), (Target(STATE_2006, "articulo-2"),)
        )

    def test_text_quoted_from_another_norm_is_left_out(self) -> None:
        self.assertEqual(self.refs("queda redactado así: «el artículo 7 de esta ley»."), ())

    def test_a_number_written_with_a_point_in_a_norm_numbered_with_hyphens(self) -> None:
        self.assertEqual(self.refs("el artículo 131.8"), (Target(OWN, "articulo-131-8"),))
        self.assertEqual(self.refs("el artículo 5.2"), (Target(OWN, "articulo-5"),))


class RawCopies(unittest.TestCase):
    def setUp(self) -> None:
        self.adapter = es_boe.Adapter(COLLECTION)
        self.entry = COLLECTION[0]

    def parse(self, *blocks: str, **changes: str) -> Norm:
        return normdata.check(self.adapter.parse(raw_copy(*blocks, **changes), self.entry))

    def test_a_small_raw_copy_reads(self) -> None:
        norm = self.parse(
            block("a1", "Artículo 1", version("Artículo 1. Objeto.", "Texto.")),
            block("pr", "Preámbulo", version(None, "Texto."), kind="preambulo"),
            block("dd", "Disposición derogatoria única", version(None, "(Derogada).")),
        )
        self.assertEqual(
            [a.id for a in norm.articles],
            ["boe-a-2015-3178/articulo-1", "boe-a-2015-3178/disposicion-derogatoria-unica"],
        )
        self.assertEqual(norm.articles[1].versions[0].notice, "repealed")

    def test_the_relations_kept(self) -> None:
        relations = "".join(
            [
                relation(PROCEDURE, "330"),
                relation(ALARM, "270"),
                relation(ALARM, "271"),
                relation(STATE_2006, "210"),
                relation(REGION_2006, "440"),
            ]
        )
        norm = self.parse(
            block("a1", "Artículo 1", version("Artículo 1.", "Texto.")), relations=relations
        )
        self.assertEqual(
            norm.relations,
            (
                Relation("cites", PROCEDURE),
                Relation("amends", ALARM),
                Relation("repeals", STATE_2006),
            ),
        )

    def test_a_version_that_amends_a_norm_cites_its_numbers(self) -> None:
        norm = self.parse(
            block(
                "au",
                "Artículo único",
                version(
                    "Artículo único. Modificación de la Ley 39/2015, de 1 de octubre.",
                    "Se modifica el artículo 3, que queda redactado como sigue:",
                    "«Artículo 3. Lo previsto en el artículo 9.»",
                ),
            )
        )
        self.assertEqual(norm.articles[0].versions[0].refs, (Target(PROCEDURE, "articulo-3"),))

    def test_what_a_norm_amends_or_repeals_is_no_reference(self) -> None:
        law = "la Ley 39/2015, de 1 de octubre"
        fifth, own = Target(PROCEDURE, "articulo-5"), Target(OWN, "articulo-5")
        changes = [
            f"Se modifica el apartado 2 del artículo 5 de {law}, que queda redactado así:",
            f"Uno. El apartado 2 del artículo 5 de {law}, queda redactado como sigue:",
            f"Se añade un apartado 3 al artículo 5 de {law}, con el siguiente contenido:",
            f"Quedan derogados los artículos 5 y 6 de {law}.",
            f"El texto refundido de la Ley de una materia, aprobado por {law}, se modifica así:",
        ]
        kept = {
            f"Conforme al artículo 5 de {law}.": (fifth,),
            f"Se modifica el importe previsto en el artículo 5 de {law}.": (fifth,),
            f"No se modifica el artículo 5 de {law}.": (fifth,),
            f"Lo dispuesto en el artículo 5 de {law}, queda derogado.": (fifth,),
            # Another reference of the same provision still counts.
            f"Se modifica el artículo 6 de {law}. Según el artículo 5 de {law}.": (fifth,),
            "Se modifica el artículo 5 de esta ley.": (own,),
        }
        amends = relation(PROCEDURE, "270")
        for text in changes:
            with self.subTest(text=text):
                first = block("a1", "Artículo 1", version("Artículo 1.", text))
                self.assertEqual(
                    self.parse(first, relations=amends).articles[0].versions[0].refs, ()
                )
                # The publisher records no amendment.
                self.assertTrue(self.parse(first).articles[0].versions[0].refs)
        for text, refs in kept.items():
            with self.subTest(text=text):
                first = block("a1", "Artículo 1", version("Artículo 1.", text))
                read = self.parse(first, relations=amends).articles[0].versions[0].refs
                self.assertEqual(read, refs)

    def test_words_of_the_name_of_a_law_join_nothing(self) -> None:
        tax = "BOE-A-2004-4456"
        title = (
            "Real Decreto Legislativo 4/2004, de 5 de marzo, por el que se aprueba el texto "
            "refundido de la Ley del Impuesto sobre Sociedades."
        )
        self.adapter = es_boe.Adapter([*COLLECTION, entry(tax, title)])
        named = (
            "del Texto Refundido de la Ley del Impuesto sobre Sociedades, aprobado por el Real "
            "Decreto Legislativo 4/2004, de 5 de marzo"
        )
        texts: dict[str, tuple[Target, ...]] = {
            # Article 67 of BOE-A-2013-13616, and the same change with the verb after it.
            f"Se añade un párrafo al apartado 1 del artículo 17 {named}, que quedará así:": (),
            f"El artículo 17 {named}, queda redactado como sigue:": (),
            f"Se modifica el importe previsto en el artículo 17 {named}.": (Target(tax),),
            "Se modifica la norma sobre sociedades aprobada por el Real Decreto Legislativo "
            "4/2004.": (Target(tax),),
        }
        for text, refs in texts.items():
            with self.subTest(text=text):
                first = block("a1", "Artículo 1", version("Artículo 1.", text))
                read = self.parse(first, relations=relation(tax, "270")).articles[0].versions[0]
                self.assertEqual([t for t in read.refs if t.norm], list(refs))

    def test_an_article_changed_in_a_list_is_the_norms_that_the_provision_amends(self) -> None:
        tax, contracts, local = "BOE-A-2006-20764", "BOE-A-2007-18874", "BOE-A-2004-4214"
        titles = {
            tax: "Ley 35/2006, de 28 de noviembre, del Impuesto sobre la Renta de las Personas "
            "Físicas y de modificación parcial de las leyes de los Impuestos sobre Sociedades.",
            contracts: "Ley 30/2007, de 30 de octubre, de Contratos del Sector Público.",
            local: "Real Decreto Legislativo 2/2004, de 5 de marzo, por el que se aprueba el "
            "texto refundido de la Ley Reguladora de las Haciendas Locales.",
        }
        self.adapter = es_boe.Adapter([*COLLECTION, *(entry(n, t) for n, t in titles.items())])
        income = (
            "Se introducen las siguientes modificaciones en la Ley 35/2006, de 28 de noviembre, "
            "del Impuesto sobre la Renta de las Personas Físicas y de modificación parcial de las "
            "Leyes de los Impuestos sobre Sociedades, sobre la Renta de no Residentes y sobre el "
            "Patrimonio:"
        )
        haciendas = (
            "Artículo 42. Reforma del texto refundido de la Ley Reguladora de las Haciendas "
            "Locales, aprobado por el Real Decreto Legislativo 2/2004, de 5 de marzo."
        )
        added = "Cuatro. Se añade un nuevo apartado 1 al artículo 68, que queda redactado así:"
        quoted = "«1. Deducción prevista en el artículo 67 de esta Ley.»"
        own = Target(OWN, "articulo-68")
        plain = "Artículo 27. Incentivos fiscales."
        cases: list[tuple[str, str, tuple[str, ...], tuple[Target, ...]]] = [
            # Those that must go. Article 27 of BOE-A-2013-10074.
            ("a list", plain, (income, "Uno. Se suprime la letra d) del artículo 33.", added), ()),
            ("quoted text", plain, (income, added, quoted), ()),
            # Article 42 of BOE-A-2011-4117, whose heading alone names the norm.
            ("a heading", haciendas, ("Se modifica la letra i) del artículo 20.4 así:",), ()),
            (
                "a verb after the name",
                plain,
                (
                    "La Ley 30/2007, de 30 de octubre, queda modificada en los siguientes "
                    "términos:",
                    added,
                ),
                (),
            ),
            # Additional disposition 17 of BOE-A-2002-22807 names the norm after "a".
            (
                "the norm after the article",
                plain,
                ("Se añade una disposición adicional primera a la Ley 30/2007, de 30 de octubre.",),
                (),
            ),
            # Those that must stay. Final disposition 16 of BOE-A-2011-4117.
            (
                "de esta ley",
                "Disposición final decimosexta. Modificación de la Ley 30/2007, de Contratos.",
                (
                    "De acuerdo con lo previsto en el artículo 68 de esta Ley, se modifica la Ley "
                    "30/2007, de 30 de octubre, de Contratos del Sector Público:",
                ),
                (own,),
            ),
            # Article 68 is the citing norm's where the sentence does not change it.
            ("no change", plain, (income, "Según el artículo 68, se aplicará en 2013."), (own,)),
            ("no object", plain, (income, "Se modifica lo previsto en el artículo 68."), (own,)),
            ("an exception", plain, (income, "Se suprime todo, salvo el artículo 68."), (own,)),
            # No norm is named by its number, as in final disposition 2 of BOE-A-2003-13813.
            (
                "a code",
                "Disposición final segunda. Reforma del Código de Comercio.",
                ("El Código de Comercio queda modificado en los términos siguientes:", added),
                (own,),
            ),
            # Two norms are.
            (
                "two norms",
                plain,
                (
                    "Se introducen estas modificaciones en la Ley 35/2006 y en la Ley 30/2007:",
                    added,
                ),
                (own,),
            ),
        ]
        amends = "".join(relation(norm, "270") for norm in titles)
        for name, heading, body, refs in cases:
            with self.subTest(name):
                first = block("a27", "Artículo 27", version(heading, *body))
                read = self.parse(first, relations=amends).articles[0].versions[0].refs
                self.assertEqual(tuple(t for t in read if t.number), refs)

    def test_an_article_changed_in_a_norm_outside_the_collection(self) -> None:
        # Additional disposition 7 of BOE-A-1995-24262.
        def refs(paragraph: str) -> tuple[Target, ...]:
            item = "1. Se da nueva redacción al número 1 del artículo 8:"
            norm = self.parse(block("a1", "Artículo 1", version("Artículo 1.", paragraph, item)))
            return norm.articles[0].versions[0].refs

        law = "la Ley 9/1992, de 30 de abril, de Mediación en Seguros Privados"
        self.assertEqual(
            refs(f"Se introducen en {law}, las siguientes modificaciones:"), (Target(), Target())
        )
        self.assertEqual(refs(f"Conforme a {law}:"), (Target(), Target(OWN, "articulo-8")))
        # The publisher records no change to a norm of the collection, so the article is kept.
        self.assertEqual(
            refs("Se introducen en la Ley 39/2015, de 1 de octubre, estas modificaciones:"),
            (Target(PROCEDURE), Target(OWN, "articulo-8")),
        )

    def cited_by(self, title: str, own: tuple[str, ...], *body: str) -> list[str]:
        """Return the numbers that article 226 of a norm with this title cites of the norm itself.

        own is the text of the article 131 it has.
        """
        self.entry = entry(OWN, title)
        self.adapter = es_boe.Adapter([self.entry, *COLLECTION[1:]])
        norm = self.parse(
            block("a131", "Artículo 131", version("Artículo 131.", *own)),
            block("a226", "Artículo 226", version("Artículo 226.", *body)),
        )
        return [t.number for t in norm.articles[1].versions[0].refs if t.norm == OWN]

    MORTGAGES = "Decreto de 14 de febrero de 1947 por el que se aprueba el Reglamento Hipotecario."
    WITHDRAWAL = (
        "Mientras no recaiga resolución definitiva del recurso, el recurrente podrá desistir de "
        "él mediante solicitud.",
    )

    def test_a_part_that_a_regulations_own_article_does_not_have(self) -> None:
        numbered = ("1. El Comité se reunirá.", "2. Podrán asistir: a) los vocales.")
        cases: list[tuple[str, tuple[str, ...], str, list[str]]] = [
            # Those that must go. Articles 226 and 229 of BOE-A-1947-3843, findings
            # 5b42510243894b70 and ee11a427b251442a.
            (
                "regla quinta",
                self.WITHDRAWAL,
                "2. La notificación ordenada en el párrafo segundo de la regla quinta del "
                "artículo 131 no será necesaria respecto a las personas que hayan inscrito.",
                [],
            ),
            (
                "regla 12",
                self.WITHDRAWAL,
                "Cuando la tercera subasta, que determina la regla 12 del artículo 131, quedare "
                "desierta por falta de licitadores.",
                [],
            ),
            # Article 9 of BOE-A-1998-13938 and articles 4 and 17 of BOE-A-2022-16586.
            ("apartado 6", numbered, "Las contempladas en el apartado 6 del artículo 131.", []),
            ("a letter", numbered, "Dicho objetivo, previsto en el artículo 131.d), podrá.", []),
            ("letters", numbered, "Los objetivos del artículo 131, letras a), e) y f), son.", []),
            # Those that must stay: a part the article has, by its number or in words.
            ("apartado 2", numbered, "Según el apartado 2 del artículo 131.", ["articulo-131"]),
            ("letra a)", numbered, "Según el artículo 131.2.a), podrá.", ["articulo-131"]),
            (
                "regla segunda",
                ("Reglas:", "Primera. Una.", "Segunda. Otra."),
                "Según la regla 2.ª del artículo 131.",
                ["articulo-131"],
            ),
            # Transitional disposition 1 of BOE-A-1984-13859, whose article numbers its parts 11.3.
            (
                "a part numbered after its article",
                ("Exigencias:", "131.1 Carnet.", "131.3 Vestuario:", "f) Gorro."),
                "Lo establecido en el artículo 131, punto 3, apartado f), será exigible.",
                ["articulo-131"],
            ),
            # No part named, a paragraph by its ordinal, the norm's own name, or a list.
            ("no part", self.WITHDRAWAL, "En la forma del artículo 131.", ["articulo-131"]),
            ("párrafo", self.WITHDRAWAL, "El párrafo segundo del artículo 131.", ["articulo-131"]),
            (
                "de este Reglamento",
                self.WITHDRAWAL,
                "Según la regla 12 del artículo 131 de este Reglamento.",
                ["articulo-131"],
            ),
            # Article 142 of BOE-A-1994-28972.
            (
                "a list",
                self.WITHDRAWAL,
                "Las comprendidas en los artículos 131 y 226, apartados 1 y 2.",
                ["articulo-131", "articulo-226"],
            ),
            # The publisher keeps no text of the article, so nothing says what it had.
            ("no text", ("(Derogado)",), "La regla 12 del artículo 131.", ["articulo-131"]),
        ]
        for name, own, text, numbers in cases:
            with self.subTest(name):
                self.assertEqual(self.cited_by(self.MORTGAGES, own, text), numbers)

    def test_only_a_regulation_is_read_so(self) -> None:
        text = "Cuando la regla 12 del artículo 131 quedare desierta."
        titles = {
            "Orden de 4 de febrero de 1993 por la que se desarrolla el Reglamento de la Ley.": [],
            "Real Decreto 1/1998, por el que se aprueba el Reglamento General de la Ley.": [],
            "Ley 1/2015, de 24 de marzo, de una materia.": ["articulo-131"],
            "Real Decreto-ley 6/2022, de 29 de marzo, de medidas.": ["articulo-131"],
            "Decreto de 8 de febrero de 1946 por el que se aprueba la nueva redacción oficial de "
            "la Ley Hipotecaria.": ["articulo-131"],
            "Real Decreto de 24 de julio de 1889 por el que se publica el Código Civil.": [
                "articulo-131"
            ],
        }
        for title, numbers in titles.items():
            with self.subTest(title):
                self.assertEqual(self.cited_by(title, self.WITHDRAWAL, text), numbers)

    def test_an_article_that_the_wording_also_cites_of_another_norm(self) -> None:
        rules = (
            "Real Decreto 1012/2015, de 6 de noviembre, por el que se desarrolla la Ley 11/2015."
        )
        plain = "De conformidad con el artículo 131 o después de la resolución."
        cases: list[tuple[str, str, str, list[str]]] = [
            # Article 73 of BOE-A-2015-12056, and article 4 of BOE-A-2022-16586.
            ("a law", rules, "La facultad del artículo 131 de la Ley 11/2015, de 18 de junio.", []),
            ("a union act", self.MORTGAGES, "El artículo 131 del Reglamento (UE) 2021/2115.", []),
            # Those that must stay.
            ("another number", rules, "El artículo 38 de la Ley 11/2015.", ["articulo-131"]),
            # In a Reglamento, "del Reglamento" is itself.
            ("itself", self.MORTGAGES, "El artículo 131 del Reglamento.", ["articulo-131"]),
        ]
        for name, title, first, numbers in cases:
            with self.subTest(name):
                self.assertEqual(self.cited_by(title, self.WITHDRAWAL, first, plain), numbers)

    def test_the_items_of_a_repealing_disposition(self) -> None:
        def refs(title: str) -> tuple[Target, ...]:
            item = "c) Los artículos 5 y 6 de la Ley 39/2015, de 1 de octubre."
            norm = self.parse(
                block("d", title, version(f"{title}.", "Quedan derogados:", item)),
                relations=relation(PROCEDURE, "210"),
            )
            return norm.articles[0].versions[0].refs

        self.assertEqual(refs("Disposición derogatoria única"), ())
        self.assertEqual(len(refs("Disposición adicional única")), 2)

    def test_a_repealing_disposition_cites_other_norms(self) -> None:
        norm = self.parse(
            block("a3", "Artículo 3", version("Artículo 3.", "Texto.")),
            block(
                "dd",
                "Disposición derogatoria única",
                version(
                    "Disposición derogatoria única. Derogación normativa.",
                    "Quedan derogados los artículos 3 y 4.",
                    "Queda derogado el artículo 5 de esta ley.",
                ),
            ),
        )
        self.assertEqual(
            norm.articles[1].versions[0].refs,
            (Target(), Target(), Target(OWN, "articulo-5")),
        )

    def test_a_part_writes_its_name_before_a_number_carried_outside_it(self) -> None:
        norm = self.parse(
            block("a1", "Artículo 1", version("Artículo 1. Aprobación.", "Se aprueba el anexo.")),
            block("an", "ANEXO", kind="encabezado"),
            block("an-a1", "Artículo 1", version("Artículo 1. Ámbito.", "Según el artículo 1.")),
            block("an-a2", "Artículo 2", version("Artículo 2. Plazos.", "Texto.")),
        )
        self.assertEqual(
            [a.id for a in norm.articles],
            [
                "boe-a-2015-3178/articulo-1",
                "boe-a-2015-3178/anexo.articulo-1",
                "boe-a-2015-3178/articulo-2",
            ],
        )
        self.assertEqual(norm.articles[1].versions[0].refs, (Target(OWN, "anexo.articulo-1"),))

    def test_the_text_a_decree_approves_numbers_its_provisions_apart(self) -> None:
        final = "Disposición final primera"
        norm = self.parse(
            block("dfprimera", final, version(f"{final}.", "Entra en vigor mañana.")),
            block("firma", "", version(None, "Dado en Madrid."), kind="firma"),
            block("texto", "TEXTO", kind="encabezado"),
            block(
                "a1", "Artículo 1", version("Artículo 1.", "Según la disposición final primera.")
            ),
            block("dfprimera-2", final, version(f"{final}.", "Texto.")),
        )
        # The rule of ids reads no part there, so the two dispositions take their anchors.
        self.assertEqual(
            [a.id for a in norm.articles],
            [
                "boe-a-2015-3178/dfprimera",
                "boe-a-2015-3178/articulo-1",
                "boe-a-2015-3178/dfprimera-2",
            ],
        )
        self.assertEqual(
            [a.versions[0].numbers for a in norm.articles],
            [
                ("disposicion-final-primera",),
                ("articulo-1",),
                ("texto.disposicion-final-primera",),
            ],
        )
        self.assertEqual(
            norm.articles[1].versions[0].refs, (Target(OWN, "texto.disposicion-final-primera"),)
        )

    def test_the_checks_compare_the_whole_of_a_number(self) -> None:
        wholes = {
            "Artículo 112 undecies. Plazos.": "articulo-112-undecies",
            "Artículo 40.bis Plazos.": "articulo-40-bis",
            "Artículo 104. Bis. Plazos.": "articulo-104-bis",
            "Artículo 56 bis 1. Plazos.": "articulo-56-bis-1",
            "Artículo 9 bis dos. Plazos.": "articulo-9-bis-dos",
            "Artículo décimo bis. Uno. Plazos.": "articulo-10-bis-uno",
            "Artículo 588 bis c. Plazos.": "articulo-588-bis-c",
            "Artículo 28 A. Plazos.": "articulo-28-a",
            "Artículo 354 a) Plazos.": "articulo-354-a",
            "Artículo 64 quinto. Plazos.": "articulo-64-quinto",
            "Artículo 47 décimo. Plazos.": "articulo-47-decimo",
            "Artículo treinta uno. Plazos.": "articulo-31",
            "Artículo 5. A efectos de plazos.": "articulo-5",
            "Artículo 3 bis. 1. Plazos.": "articulo-3-bis",
            "Disposición adicional sexagésima primera. Plazos.": (
                "disposicion-adicional-sexagesima-primera"
            ),
            "Disposición adicional centésima décima primera. Plazos.": (
                "disposicion-adicional-centesima-decima-primera"
            ),
            "Artículo XXVI-A. Plazos.": "articulo-xxvi-a",
            "Artículo 7a. Plazos.": "articulo-7-a",
            "Artículo 10/2. Plazos.": "articulo-10-2",
            "Artículo 16-ter. Plazos.": "articulo-16-ter",
            "Artículo 59 (bis). Plazos.": "articulo-59-bis",
            "Artículo 197 sexiens. Plazos.": "articulo-197-sexiens",
            "Artículo 343 duovicies. Plazos.": "articulo-343-duovicies",
            "Artículo 58 novies. Plazos.": "articulo-58-novies",
            "Disposición adicional bis. Plazos.": "disposicion-adicional-bis",
            "Disposición final 2.ª Plazos.": "disposicion-final-2",
        }
        for heading, number in wholes.items():
            with self.subTest(heading=heading):
                self.assertEqual(es_boe.full_numbers(es_boe.fold(heading)), (number,))
        for heading in ("Sección 1.ª", "Disposición transitoria. Plazos.", "CAPÍTULO IV"):
            with self.subTest(heading=heading):
                self.assertEqual(es_boe.full_numbers(es_boe.fold(heading)), ())
        # The ids follow the mirror's rule, which reads less of a number.
        norm = self.parse(
            block("a28a", "Artículo 28 A", version("Artículo 28 A.", "Texto.")),
            block("a29", "Artículo 29", version("Artículo 29.", "Texto.")),
        )
        self.assertEqual(
            [(a.id, a.versions[0].numbers) for a in norm.articles],
            [
                ("boe-a-2015-3178/articulo-28", ("articulo-28-a",)),
                ("boe-a-2015-3178/articulo-29", ("articulo-29",)),
            ],
        )

    def test_a_caption_under_a_range_carries_no_number(self) -> None:
        # As in BOE-A-2003-13813, whose block "Artículos 227 a 230" held a chapter's heading.
        norm = self.parse(
            block(
                "a2-8",
                "Artículos 227 a 230",
                version(None, "CAPÍTULO IV"),
                version("Artículos 227 a 230.", "(Derogados)", start="20160101"),
            ),
        )
        numbers = [v.numbers for v in norm.articles[0].versions]
        self.assertEqual(numbers[0], ())
        self.assertEqual(len(numbers[1]), 4)

    def numbers(self, *blocks: str) -> list[tuple[str, ...]]:
        """Return the numbers that the first version of each provision carries."""
        return [a.versions[0].numbers for a in self.parse(*blocks).articles]

    def test_numbers_that_begin_again_after_a_heading_open_a_part(self) -> None:
        # As in the agreement that follows the treaty of BOE-A-1983-32829.
        def article(anchor: str, number: str) -> str:
            text = f"Texto de {anchor}."
            return block(anchor, f"Artículo {number}", version(f"Artículo {number}.", text))

        first, second = article("a1", "1"), article("a2", "2")
        again, last = article("a1-2", "1"), article("a2-2", "2")
        heading = block("ac", "ACUERDO ADMINISTRATIVO", kind="encabezado")
        self.assertEqual(
            self.numbers(first, second, heading, again, last),
            [("articulo-1",), ("articulo-2",), ("parte-2.articulo-1",), ("parte-2.articulo-2",)],
        )
        # With no heading between them, two provisions carry one number.
        self.assertEqual(self.numbers(first, second, again)[2], ("articulo-1",))
        # A heading after which the numbers go on opens none.
        self.assertEqual(self.numbers(first, heading, second, last)[1:], [("articulo-2",)] * 2)
        self.assertEqual(
            self.numbers(
                block("dt", "Única", version("Única.", "Texto.")),
                block("dd", "DISPOSICIÓN DEROGATORIA", kind="encabezado"),
                block("dd-2", "Única", version("Única.", "Otro.")),
            ),
            [("unica",), ("parte-2.unica",)],
        )

    def test_a_provision_shown_in_two_blocks_counts_once(self) -> None:
        # As in article 3 of BOE-A-1985-4616.
        first = block("a3", "Artículo 3", version("Artículo 3.", "Texto."))
        again = block("da", "Artículo 3", version("Artículo 3.", "Texto."))
        other = block("da", "Artículo 3", version("Artículo 3.", "Otro."))
        self.assertEqual(self.numbers(first, again), [("articulo-3",), ()])
        kind = "text that another block shows too, its number counted once"
        self.assertEqual(self.remarked(), [kind])
        self.assertEqual(self.numbers(first, other), [("articulo-3",)] * 2)
        # As in article 78 of BOE-A-2009-16839, whose second block goes on after the first ends.
        gone = block("a3", "Artículo 3", version("Artículo 3.", "Texto."), expires="20160101")
        self.assertEqual(self.numbers(gone, again), [(), ("articulo-3",)])
        self.assertEqual(self.numbers(again, gone), [("articulo-3",), ()])

    def test_a_heading_that_writes_the_titles_number_short_carries_the_titles(self) -> None:
        norm = self.parse(
            block("da1", "Disposición adicional primera", version("Primera.", "Texto.")),
            block("df1", "Disposición final primera", version("Primera.", "Texto.")),
        )
        self.assertEqual(
            [a.versions[0].numbers for a in norm.articles],
            [("disposicion-adicional-primera",), ("disposicion-final-primera",)],
        )
        # As in BOE-A-2001-8796, whose titles give no ordinal.
        norm = self.parse(block("dd", "Disposición derogatoria", version("Única.", "Texto.")))
        self.assertEqual(norm.articles[0].versions[0].numbers, ("disposicion-derogatoria-unica",))
        # The rule of ids counts the heading's number as written: the regulation's primera is
        # carried outside it too.
        norm = self.parse(
            block("df1", "Disposición final primera", version("Primera.", "Texto.")),
            block("re", "REGLAMENTO", kind="encabezado"),
            block("re-1", "Primera", version("Primera.", "Texto.")),
        )
        self.assertEqual(
            [(a.id, a.versions[0].numbers) for a in norm.articles],
            [
                ("boe-a-2015-3178/disposicion-final-primera", ("disposicion-final-primera",)),
                ("boe-a-2015-3178/reglamento.primera", ("reglamento.primera",)),
            ],
        )

    def test_a_block_expires_on_the_day_the_publisher_stops_showing_it(self) -> None:
        # As the publisher replaces the blocks of two repealed articles with one block of both.
        norm = self.parse(
            block(
                "as58a59",
                "Artículos 58 a 59",
                version("Artículos 58 a 59.", "(Derogados)", start="20060101"),
            ),
            block("a58", "Artículo 58", version("Artículo 58.", "Texto."), expires="20051202"),
            block("a59", "Artículo 59", version("Artículo 59.", "Texto."), expires="20051202"),
            block("a60", "Artículo 60", version("Artículo 60.", "Según el artículo 59.")),
        )
        self.assertEqual(
            [(a.id, a.expires) for a in norm.articles],
            [
                ("boe-a-2015-3178/articulo-58-a-59", None),
                ("boe-a-2015-3178/articulo-58", "2005-12-02"),
                ("boe-a-2015-3178/articulo-59", "2005-12-02"),
                ("boe-a-2015-3178/articulo-60", None),
            ],
        )
        self.assertEqual(norm.articles[0].versions[0].notice, "repealed")

    def ordered(self, *versions: str) -> list[tuple[str, tuple[Target, ...]]]:
        """Return the day each version of a provision is read from, with what it cites."""
        self.adapter.remarks.clear()
        norm = self.parse(block("a1", "Artículo 1", *versions))
        return [(v.start, v.refs) for v in norm.articles[0].versions]

    def remarked(self) -> list[str]:
        """Return the kinds of the remarks made."""
        return [remark.split(": ")[1] for remark in self.adapter.remarks]

    def test_a_wording_replaced_before_it_took_effect_is_left_out(self) -> None:
        # As in BOE-A-2009-805: the second was published before the first was due.
        first = version(None, "Uno.", start="20160101", published="20150326")
        second = version(None, "El artículo 2.", start="20150701", published="20150630")
        cites = (Target(OWN, "articulo-2"),)
        self.assertEqual(self.ordered(first, second), [("2015-07-01", cites)])
        self.assertEqual(self.remarked(), ["wording replaced before it took effect, left out"])
        # Published on the very day the first was due.
        second = version(None, "El artículo 2.", start="20150701", published="20160101")
        self.assertEqual(self.ordered(first, second), [("2015-07-01", cites)])

    def test_two_wordings_replaced_in_a_row(self) -> None:
        self.assertEqual(
            self.ordered(
                version(None, "Uno.", start="20150401", published="20150326"),
                version(None, "Dos.", start="20170101", published="20150601"),
                version(None, "Tres.", start="20180101", published="20150701"),
                version(None, "Cuatro.", start="20160101", published="20151230"),
            ),
            [("2015-04-01", ()), ("2016-01-01", ())],
        )
        self.assertEqual(self.remarked(), ["wording replaced before it took effect, left out"] * 2)

    def test_a_retroactive_wording_is_read_from_its_publication(self) -> None:
        self.assertEqual(
            self.ordered(
                version(None, "Uno.", start="20150401", published="20150326"),
                version(None, "Dos.", start="20160501", published="20160430"),
                version(None, "Tres.", start="20160101", published="20160615"),
            ),
            [("2015-04-01", ()), ("2016-05-01", ()), ("2016-06-15", ())],
        )
        self.assertEqual(
            self.remarked(), ["retroactive wording, read from the day it was published"]
        )

    def test_an_interim_wording_comes_before_the_one_it_stands_in_for(self) -> None:
        # As in rule 55 of BOE-A-1996-2627, whose third version holds for 2003 alone.
        due = version(None, "Dos.", start="20040101", published="20020605")
        note = "Se modifica, con vigencia exclusivamente para el ejercicio 2003, por X. Ref. Y"
        first = version(None, "Uno.", start="20011031")
        interim = version(None, "El artículo 2.", start="20021109", note=note)
        cites = (Target(OWN, "articulo-2"),)
        self.assertEqual(
            self.ordered(first, due, interim),
            [("2001-10-31", ()), ("2002-11-09", cites), ("2004-01-01", ())],
        )
        self.assertEqual(self.remarked(), ["interim wording, read before the one it stands in for"])
        # The note on an earlier version, after the first norm named, says nothing of this one.
        later = version(
            None, "El artículo 2.", start="20021109", note=f"Se modifica por Z. Ref. Z {note}"
        )
        self.assertEqual(
            self.ordered(first, due, later), [("2001-10-31", ()), ("2002-11-09", cites)]
        )

    def test_a_day_before_the_provision_was_published_stays(self) -> None:
        # As in article 22 of BOE-A-2014-12328, whose 2016 wording is dated 2006.
        self.assertEqual(
            self.ordered(
                version(None, "Uno.", start="20150401", published="20150326"),
                version(None, "Dos.", start="20060501", published="20160430"),
            ),
            [("2015-04-01", ()), ("2006-05-01", ())],
        )
        self.assertEqual(self.remarked(), [])

    def test_wordings_listed_out_of_order(self) -> None:
        self.assertEqual(
            self.ordered(
                version(None, "Uno."),
                version(None, "Tres.", start="20170101"),
                version(None, "Dos.", start="20160101"),
            ),
            [("2015-03-26", ()), ("2016-01-01", ()), ("2017-01-01", ())],
        )
        self.assertEqual(self.remarked(), ["wordings read in another order"])

    def test_a_notice_of_repeal_is_the_end_of_its_provision(self) -> None:
        def ends(expires: str, start: str, text: str = "(Derogado)") -> tuple[str | None, str]:
            norm = self.parse(
                block(
                    "a1",
                    "Artículo 1",
                    version("Artículo 1.", "Texto."),
                    version("Artículo 1.", text, start=start),
                    expires=expires,
                )
            )
            return norm.articles[0].expires, norm.articles[0].versions[-1].start

        self.assertEqual(ends("20191231", "20191231"), ("2019-12-31", "2019-12-31"))
        self.assertEqual(ends("20191231", "20200101"), ("2020-01-01", "2020-01-01"))
        # Two days that disagree, and a text that is no notice, are read as they are.
        self.assertEqual(ends("20191231", "20200102"), ("2019-12-31", "2020-01-02"))
        self.assertEqual(ends("20191231", "20200101", "Otro."), ("2019-12-31", "2020-01-01"))

    def test_a_provision_holds_until_its_repeal_takes_effect(self) -> None:
        # Article 604 of BOE-A-1882-6036: the publisher stops showing it on the day Ley 13/2009 is
        # published, six months before that law repeals it.
        def expires(published: str, text: str = "(Sin contenido)") -> str | None:
            norm = self.parse(
                block(
                    "a604",
                    "Artículo 604",
                    version("Artículo 604.", "Texto.", start="20000101"),
                    version("Artículo 604.", text, start="20100504", published=published),
                    expires="20091104",
                )
            )
            return norm.articles[0].expires

        self.assertEqual(expires("20091104"), "2010-05-04")
        # Published on another day: the two days disagree.
        self.assertEqual(expires("20091105"), "2009-11-04")

    def test_the_day_a_last_text_was_published_is_not_its_end(self) -> None:
        # As in article 46 bis of BOE-A-1986-2788, and a repealed section of BOE-A-1995-25444.
        def expires(text: str, note: str = "", published: str = "20100623") -> str | None:
            self.adapter.remarks.clear()
            last = version("Artículo 1.", text, start="20101223", published=published, note=note)
            first = version("Artículo 1.", "Texto.", start="20000101")
            norm = self.parse(block("a1", "Artículo 1", first, last, expires="20100623"))
            return norm.articles[0].expires

        remark = "end day on which the last text was published, not read"
        self.assertIsNone(expires("Otro texto."))
        self.assertEqual(self.remarked(), [remark])
        self.assertIsNone(expires("Otro texto.", "Se deroga el apartado 2 por la Ley 1/2010."))
        # The text, or the publisher's note, says that the provision ends then.
        self.assertEqual(expires("Sección 1.ª (Suprimida)"), "2010-12-23")
        self.assertEqual(expires("Otro texto.", "Se deroga por la Ley 1/2010."), "2010-12-23")
        self.assertEqual(self.remarked(), [])
        # Published on another day: the two days disagree.
        self.assertEqual(expires("Otro texto.", published="20100622"), "2010-06-23")

    def test_a_provision_dropped_before_it_took_effect_is_left_out(self) -> None:
        # As in article 80 of BOE-A-2009-805, dropped on the eve of its first day.
        kept = block("a1", "Artículo 1", version("Artículo 1.", "Texto."))
        due = version("Artículo 80.", "Texto.", start="20091216", published="20081216")
        norm = self.parse(kept, block("a80", "Artículo 80", due, expires="20091215"))
        self.assertEqual([a.id for a in norm.articles], ["boe-a-2015-3178/articulo-1"])
        self.assertEqual(self.remarked(), ["provision dropped before it took effect, left out"])
        # As in BOE-A-2011-7330: an end day before the provision was published is a finding.
        self.adapter.remarks.clear()
        norm = self.parse(kept, block("a80", "Artículo 80", due, expires="20071110"))
        self.assertEqual(norm.articles[1].expires, "2007-11-10")
        self.assertEqual(self.remarked(), [])

    def test_an_end_day_outside_the_calendar_is_not_read(self) -> None:
        # As in articles 309 and 1873 bis of the Civil Code, and 246 of BOE-A-1986-9865.
        norm = self.parse(
            block("a1", "Artículo 1", version("Artículo 1.", "Texto."), expires="00000015"),
            block("a2", "Artículo 2", version("Artículo 2.", "Texto."), expires="00001230"),
        )
        self.assertEqual([a.expires for a in normdata.check(norm).articles], [None, None])
        kind = "end day that is no day of the calendar, not read"
        self.assertEqual(self.adapter.remarks, [f"{OWN}: {kind}: a1", f"{OWN}: {kind}: a2"])

    def test_a_version_with_no_day_in_force_yet_is_left_out(self) -> None:
        # As in BOE-A-1964-7544. The heading left out still counts for the rule of ids.
        norm = self.parse(
            block(
                "a1",
                "Artículo 1",
                version("Artículo 1.", "Texto."),
                version("Artículo 1.", "Otro.", start="99999999"),
            ),
            block("a2", "Artículo 2", version("Artículo 2.", "Texto.", start="99999999")),
            block("an", "ANEXO", kind="encabezado"),
            block("a2-2", "Artículo 2", version("Artículo 2.", "Texto.")),
        )
        self.assertEqual(
            [(a.id, [v.start for v in a.versions]) for a in norm.articles],
            [
                ("boe-a-2015-3178/articulo-1", ["2015-03-26"]),
                ("boe-a-2015-3178/anexo.articulo-2", ["2015-03-26"]),
            ],
        )
        kind = "wording with no day in force yet, left out"
        self.assertEqual(self.adapter.remarks, [f"{OWN}: {kind}: a1", f"{OWN}: {kind}: a2"])

    def test_blocks_that_would_share_an_id_are_named_by_their_anchors(self) -> None:
        seventh = block("a7", "Artículo 7", version("Artículo 7.", "Texto."))
        again = block("a7-2", "Artículo 7", version("Artículo 7.", "Otro texto."))
        eighth = block("a8", "Artículo 8", version("Artículo 8.", "Texto."))
        ids = ["boe-a-2015-3178/a7", "boe-a-2015-3178/a7-2", "boe-a-2015-3178/articulo-8"]
        self.assertEqual([a.id for a in self.parse(seventh, again, eighth).articles], ids)
        reordered = self.parse(eighth, again, seventh).articles
        self.assertEqual(sorted(a.id for a in reordered), ids)
        self.assertEqual(self.adapter.remarks, [])

    def test_blocks_that_still_share_an_id_are_left_out_with_a_remark(self) -> None:
        norm = self.parse(
            block("a7", "Artículo 7", version("Artículo 7.", "Texto.")),
            block("a7", "Artículo 7", version("Artículo 7.", "Otro texto.")),
            block("a8", "Artículo 8", version("Artículo 8.", "Texto.")),
        )
        self.assertEqual([a.id for a in norm.articles], ["boe-a-2015-3178/articulo-8"])
        remark = f"{OWN}: blocks that share an id, none read: a7, a7, as boe-a-2015-3178/a7"
        self.assertEqual(self.adapter.remarks, [remark])

    def test_parts_are_named_by_their_kind_and_numeral(self) -> None:
        self.assertEqual(es_boe.part_name("ANEXO II"), "anexo-ii")
        self.assertEqual(es_boe.part_name("NUEVO ANEXO"), "nuevo-anexo")
        self.assertEqual(es_boe.part_name("ANEXO III A)"), "anexo-iii")
        self.assertEqual(es_boe.part_name("ANEXO III B)"), "anexo-iii")
        self.assertIsNone(es_boe.part_name("TÍTULO I"))
        # The parts only the checks read.
        self.assertIsNone(es_boe.part_name("TEXTO"))
        self.assertEqual(es_boe.part_name("TEXTO", es_boe.TEXT), "texto")
        self.assertEqual(es_boe.part_name("ANEJO I", es_boe.TEXT), "anejo-i")

    def test_refuses_what_it_cannot_read(self) -> None:
        one = block("a1", "Artículo 1", version("Artículo 1.", "Texto."))
        unreadable = [
            b"\xff",
            b"<response><status><code>200</code></status>",
            raw_copy(one).replace(
                b"<response>", b'<!DOCTYPE response [<!ENTITY e "x">]><response>'
            ),
            raw_copy(one, code="404"),
            raw_copy(one, norm="BOE-A-2015-3179"),
            raw_copy(block("a1", "Artículo 1", version("Artículo 1.", start=""))),
            raw_copy(block("a1", "Artículo 1", version("Artículo 1.", start="2015-03-26"))),
            raw_copy(block("a1", "Artículo 1", version("Artículo 1."), expires="2005-12-02")),
        ]
        for raw in unreadable:
            with self.subTest(raw=raw[:80]), self.assertRaises(ParseError):
                self.adapter.parse(raw, self.entry)

    def test_gives_the_text_of_each_wording_it_reads(self) -> None:
        for own, norm in parse_fixture(fixture_entries()).items():
            raw = (FIXTURE / "sources" / f"{own}.xml").read_bytes()
            article = norm.articles[-1]
            with self.subTest(norm=own):
                self.assertTrue(es_boe.wording_text(raw, article.id, article.versions[-1].start))
                self.assertIsNone(es_boe.wording_text(raw, article.id, "1800-01-01"))

    def test_the_text_of_a_wording_is_of_that_version_alone(self) -> None:
        old, new = (
            version("Artículo 1.", "Antes."),
            version("Artículo 1.", "Ahora.", start="20200101"),
        )
        raw = raw_copy(block("a1", "Artículo 1", old, new))
        self.assertEqual(
            es_boe.wording_text(raw, f"{OWN.lower()}/articulo-1", "2020-01-01"), "Ahora."
        )

    def test_says_where_a_table_or_an_image_is_left_out(self) -> None:
        text = version("Artículo 1.", "La escala será:", "Sigue.", note="Se modifica.")
        table = "<table><tr><td><p>10</p></td></tr></table>"
        old = text.replace('<p class="parrafo">Sigue', f'{table}<p class="parrafo">Sigue')
        image = version("Artículo 1.", 'Mapa:<img src="x.png" />', start="20200101")
        gone = version("Artículo 1.", "(Derogado)", start="20210101")
        raw = raw_copy(block("a1", "Artículo 1", old, image, gone))
        article, sign = f"{OWN.lower()}/articulo-1", es_boe.LEFT_OUT
        self.assertEqual(
            es_boe.marked_text(raw, article, "2015-03-26"), f"La escala será:\n{sign}\nSigue."
        )
        # The wording that quotes are looked for in has no sign.
        self.assertEqual(es_boe.wording_text(raw, article, "2015-03-26"), "La escala será:\nSigue.")
        earlier = es_boe.Earlier("2020-01-01", "2021-01-01", f"Mapa:\n{sign}")
        self.assertEqual(es_boe.before_repeal(raw, article, "2021-01-01"), earlier)
        self.assertEqual(es_boe.text_days(raw, article), ("2015-03-26", "2020-01-01"))

    def test_links_the_original_text_of_the_state_gazette_alone(self) -> None:
        page = "https://www.boe.es/diario_boe/txt.php?id=BOE-A-1962-24365"
        self.assertEqual(es_boe.gazette_page("BOE-A-1962-24365"), page)
        self.assertIsNone(es_boe.gazette_page("BOJA-b-2020-90100"))

    def test_gives_the_last_wording_before_a_repeal(self) -> None:
        days = ("20100101", "20150101", "20180101", "20200101")
        bodies = ("Antes.", "Ahora.", "(Anulado)", "(Derogado)")
        wordings = [version("Artículo 1.", b, start=d) for b, d in zip(bodies, days, strict=True)]
        raw = raw_copy(block("a1", "Artículo 1", *wordings))
        article = f"{OWN.lower()}/articulo-1"
        last = es_boe.Earlier("2015-01-01", "2018-01-01", "Ahora.")
        for day in ("2018-01-01", "2020-01-01"):
            self.assertEqual(es_boe.before_repeal(raw, article, day), last)
        for day in ("2015-01-01", "1800-01-01"):
            self.assertIsNone(es_boe.before_repeal(raw, article, day))
        gone = raw_copy(block("a1", "Artículo 1", wordings[2]))
        self.assertEqual(
            es_boe.before_repeal(gone, article, "2018-01-01"), es_boe.Earlier("", "", None)
        )

    def test_gives_the_title_of_a_law_and_what_the_publisher_records_of_its_repeal(self) -> None:
        later = "".join(
            f'<posterior><id_norma>{norm}</id_norma><relacion codigo="{code}">{what}</relacion>'
            f"<texto>{text}</texto></posterior>"
            for norm, code, what, text in (
                ("BOE-A-2020-1", "210", "SE DEROGA", ", por Ley 1/2020"),
                ("BOE-A-2019-1", "270", "SE MODIFICA", "el art. 1"),
            )
        )
        note = "<bloque tipo='nota_inicial'><version><p>Norma derogada.</p></version></bloque>"
        title = "Ley 1/2015, de prueba."
        acts = ("BOE-A-2020-1: SE DEROGA, por Ley 1/2020",)
        for repealed, law in (
            ("", es_boe.Law(title, None)),
            ("20200102", es_boe.Law(title, "2020-01-02", acts, ("Norma derogada.",))),
        ):
            data = "<titulo>Ley 1/2015,\n de prueba.</titulo>"
            data += f"<fecha_derogacion>{repealed}</fecha_derogacion></metadatos>"
            raw = raw_copy(note).decode().replace("</metadatos>", data)
            raw = raw.replace("</anteriores>", f"</anteriores><posteriores>{later}</posteriores>")
            with self.subTest(repealed=repealed):
                self.assertEqual(es_boe.law_of(raw.encode()), law)

    def test_leaves_out_a_norm_as_the_gazette_first_published_it(self) -> None:
        page = f"<documento><metadatos><identificador>{OWN}</identificador></metadatos></documento>"
        with self.assertRaisesRegex(ParseError, "first published"):
            self.adapter.parse(page.encode(), self.entry)


if __name__ == "__main__":
    unittest.main()
