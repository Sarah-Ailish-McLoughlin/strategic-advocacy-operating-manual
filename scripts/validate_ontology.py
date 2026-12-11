#!/usr/bin/env python3
"""Parse ontology artefacts and test positive and negative SHACL fixtures."""
from pathlib import Path
import csv
import re
import json
import sys

from rdflib import Graph
from pyshacl import validate

ROOT = Path(__file__).resolve().parents[1]
ONTOLOGY = ROOT / "ontology" / "strategic-advocacy.ttl"
SHAPES = ROOT / "ontology" / "shapes.ttl"
CONTEXT = ROOT / "ontology" / "context.jsonld"
VALID_EXAMPLE = ROOT / "ontology" / "examples" / "minimal-valid.ttl"
INVALID_EXAMPLE = ROOT / "ontology" / "examples" / "invalid-missing-goal.ttl"


def parse_rdf(path: Path, fmt: str = "turtle") -> Graph:
    graph = Graph()
    graph.parse(path, format=fmt)
    print(f"parsed {path.relative_to(ROOT)}: {len(graph)} triples")
    return graph


def run_shacl(data_graph: Graph, shapes_graph: Graph, ontology_graph: Graph):
    return validate(
        data_graph=data_graph,
        shacl_graph=shapes_graph,
        ont_graph=ontology_graph,
        inference="rdfs",
        abort_on_first=False,
        allow_infos=True,
        allow_warnings=True,
    )


def validate_external_mappings():
    path = ROOT / "ontology" / "external-mappings.csv"
    seen = set()
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if None in row or any(not value for value in row.values()):
                raise ValueError("Malformed or incomplete mapping row")
            key = tuple(row[k] for k in ("local_term", "external_vocabulary", "external_term"))
            if key in seen:
                raise ValueError(f"Duplicate mapping: {key}")
            seen.add(key)
            if row["external_vocabulary"] != "Wikidata":
                continue
            qid = row["external_term"]
            if not re.fullmatch(r"Q[1-9][0-9]*", qid):
                raise ValueError(f"Invalid Wikidata identifier: {qid}")
            relation = row["mapping_relation"]
            status = row["status"]
            if relation not in {"none", "topic", "context", "related", "broader-alignment", "narrower-alignment"}:
                raise ValueError(f"Unsupported Wikidata relation: {relation}")
            if status not in {"proposed", "rejected-as-general"}:
                raise ValueError(f"Unapproved Wikidata mapping status: {status}")
            if status == "proposed":
                note = row["review_note"]
                if f"https://www.wikidata.org/wiki/{qid}" not in note or not re.search(r"inspected \\d{4}-\\d{2}-\\d{2}", note):
                    raise ValueError(f"Missing Wikidata provenance: {qid}")
                local = row["local_term"]
                if "/" in local and not (ROOT / local).is_file():
                    raise ValueError(f"Unresolved local artefact: {local}")
            elif relation != "none":
                raise ValueError("Rejected mapping cannot assert a relation")
    print(f"checked {len(seen)} external mapping rows; no equivalence inferred")


def main() -> int:
    validate_external_mappings()
    ontology_graph = parse_rdf(ONTOLOGY)
    shapes_graph = parse_rdf(SHAPES)

    with CONTEXT.open(encoding="utf-8") as handle:
        document = json.load(handle)
    if "@context" not in document:
        raise ValueError("ontology/context.jsonld must contain @context")
    print("parsed ontology/context.jsonld: JSON context present")

    valid_graph = parse_rdf(VALID_EXAMPLE)
    valid_conforms, _, valid_report = run_shacl(valid_graph, shapes_graph, ontology_graph)
    print(valid_report)
    if not valid_conforms:
        print("Expected valid fixture to conform, but it failed", file=sys.stderr)
        return 1
    print("positive SHACL fixture passed")

    invalid_graph = parse_rdf(INVALID_EXAMPLE)
    invalid_conforms, _, invalid_report = run_shacl(invalid_graph, shapes_graph, ontology_graph)
    print(invalid_report)
    if invalid_conforms:
        print("Expected invalid fixture to fail, but it conformed", file=sys.stderr)
        return 1
    print("negative SHACL fixture failed as expected")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
