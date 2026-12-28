"""How the files in src/ connect: one tree, and link tables that say the same as the Turtle made from them."""
import csv

import pytest
from rdflib import Graph, URIRef
from rdflib.namespace import SKOS

from conftest import AECO, ROOT

SRC = ROOT / "src"
MATCH = {"exact": SKOS.exactMatch, "close": SKOS.closeMatch, "broad": SKOS.broadMatch, "narrow": SKOS.narrowMatch}
SOURCES = sorted(p.stem for p in SRC.glob("mappings-*.ttl"))


def table(name):
    with open(SRC / f"{name}.tsv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader((line for line in fh if not line.startswith("#")), delimiter="\t"))


def test_every_concept_reaches_a_top_branch_of_the_scheme(taxonomy):
    base = Graph().parse(SRC / "aeco-base.ttl", format="turtle")
    tops = {str(o).rsplit("/", 1)[1] for o in base.objects(AECO.base, SKOS.hasTopConcept)}
    assert tops == {code for code, c in taxonomy.items() if not c["parent"]}
    for code in taxonomy:
        seen, at = set(), code
        while taxonomy[at]["parent"]:
            assert at not in seen, f"{code} sits in a loop"
            seen.add(at)
            at = taxonomy[at]["parent"]
        assert at in tops, code


def test_the_related_links_match_their_table_and_go_both_ways(taxonomy):
    pairs = {(r["code_a"], r["code_b"]) for r in table("related")}
    links = {(str(s).rsplit("/", 1)[1], str(o).rsplit("/", 1)[1])
             for s, o in Graph().parse(SRC / "related.ttl", format="turtle").subject_objects(SKOS.related)}
    assert links == pairs | {(b, a) for a, b in pairs}
    assert {code for pair in links for code in pair} <= set(taxonomy)


@pytest.mark.parametrize("name", SOURCES)
def test_the_mappings_match_their_table_and_start_at_a_concept_in_use(name, taxonomy):
    rows, links = table(name), Graph().parse(SRC / f"{name}.ttl", format="turtle")
    assert {r["code"] for r in rows} <= set(taxonomy)
    assert len(links) == len(rows)
    for r in rows:
        ends = links.objects(URIRef(AECO[r["code"]]), MATCH[r["relation"]])
        assert any(str(o).endswith(r["target"]) for o in ends), (r["code"], r["target"])
