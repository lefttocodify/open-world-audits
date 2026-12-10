"""Tests of the ids the BOE's adapter gives provisions, over the text mirror's test vectors.

vectors/es-provision-ids.json is a copy, byte for byte, of schemas/vectors/es-provision-ids.json
in the text mirror, lefttocodify/open-world-texts, at commit
170d43146e1a4b6c2366342e90e5796f673ceb96 of its pull request 7. The mirror's contract 1 states
the rule the vectors test, in its schemas/README.md under "Provision ids from Spain's gazette".
The copy stands in for the mirror's file until texts-pin.toml names a commit that holds it.

Each case is the blocks of one norm's page. The test writes them as a raw copy, reads it with the
adapter, and compares the part and the id of each precepto with the case's. The adapter holds no
annexes, so it reads a block of kind annex as a heading.
"""

from __future__ import annotations

import hashlib
import json
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import NotRequired, TypedDict, cast

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import es_boe

VECTORS = Path(__file__).resolve().parent / "vectors" / "es-provision-ids.json"
VECTORS_SHA256 = "99c304450ddbf75e963b5a6e6e60f461a2d7c5343bb7410e22761dc0e0e9b5ab"


class Block(TypedDict):
    """One block of a case: a heading, a precepto or an annex."""

    kind: str
    title: str
    part: str
    anchor: NotRequired[str]
    provision: NotRequired[str | None]
    headings: NotRequired[list[str | None]]


class Case(TypedDict):
    """The blocks of one norm's page, in order."""

    name: str
    norm: str
    blocks: list[Block]


def cases() -> list[Case]:
    """Return the cases of the vectors."""
    return cast(list[Case], json.loads(VECTORS.read_text(encoding="utf-8"))["cases"])


def raw_copy(case: Case) -> bytes:
    """Return an answer of the API that holds a case's blocks.

    A heading and an annex are blocks of kind encabezado. A precepto has a version for each of
    its headings, or one version without a heading where it lists none.
    """
    response = ET.Element("response")
    ET.SubElement(ET.SubElement(response, "status"), "code").text = "200"
    data = ET.SubElement(response, "data")
    ET.SubElement(ET.SubElement(data, "metadatos"), "identificador").text = case["norm"]
    text = ET.SubElement(data, "texto")
    for block in case["blocks"]:
        precepto = block["kind"] == "precepto"
        attributes = {"tipo": "precepto" if precepto else "encabezado", "titulo": block["title"]}
        if "anchor" in block:
            attributes["id"] = block["anchor"]
        element = ET.SubElement(text, "bloque", attributes)
        if not precepto:
            continue
        for heading in block.get("headings") or [None]:
            days = {"fecha_publicacion": "20200101", "fecha_vigencia": "20200101"}
            version = ET.SubElement(element, "version", {"id_norma": case["norm"], **days})
            if heading is not None:
                ET.SubElement(version, "p", {"class": "articulo"}).text = heading
            ET.SubElement(version, "p", {"class": "parrafo"}).text = "Texto."
    return ET.tostring(response, encoding="unicode").encode()


class Vectors(unittest.TestCase):
    def test_the_copy_is_the_mirrors_file(self) -> None:
        self.assertEqual(hashlib.sha256(VECTORS.read_bytes()).hexdigest(), VECTORS_SHA256)

    def test_each_precepto_has_the_part_and_the_id_of_its_case(self) -> None:
        for case in cases():
            with self.subTest(case=case["name"], norm=case["norm"]):
                read = es_boe.blocks_of(es_boe.document(raw_copy(case)), case["norm"])
                es_boe.renumber(read)
                ids, _ = es_boe.provision_ids(case["norm"].lower(), read)
                expected = [
                    (block.get("anchor"), block["part"], block.get("provision"))
                    for block in case["blocks"]
                    if block["kind"] == "precepto"
                ]
                found = [(b.anchor, b.part, i) for b, i in zip(read, ids, strict=True)]
                self.assertEqual(found, expected)


if __name__ == "__main__":
    unittest.main()
