"""Extract Harry Shum's year-local induced ego graphs from the local DBLP dump."""

import argparse
import json
from collections import Counter, defaultdict
from html.entities import name2codepoint
from itertools import combinations
from pathlib import Path
from xml.etree import ElementTree

from dashboard_pipeline.data.import_DBLP import (
    DBLP_COAUTHOR_PUBLICATION_TAGS,
    _parse_publication_year,
    build_node_ids,
    export_node_map,
    export_tsv,
)

EGO_NAME = "Harry Shum"
EGO_ALIASES = {EGO_NAME, "Heung-Yeung Shum"}
EGO_DBLP_KEY = "homepages/s/HarryShum"
AUTHOR_CANONICAL_NAMES = {
    "Heung-Yeung Shum": "Harry Shum",
    "Yingqing Xu": "Ying-Qing Xu",
    "John M. Snyder": "John Snyder",
}
YEARS = range(2001, 2013)


def iter_records(xml_path):
    parser = ElementTree.XMLPullParser(events=("start", "end"))
    root = None
    depth = 0
    with xml_path.open("rb") as source:
        declaration = source.readline()
        doctype = source.readline()
        parser.feed(declaration)
        if doctype.strip() == b'<!DOCTYPE dblp SYSTEM "dblp.dtd">':
            entities = "".join(
                f'<!ENTITY {name} "&#{codepoint};">'
                for name, codepoint in name2codepoint.items()
                if name not in {"amp", "lt", "gt", "quot", "apos"}
            )
            parser.feed(f"<!DOCTYPE dblp [{entities}]>\n".encode("ascii"))
        else:
            parser.feed(doctype)

        while True:
            for record in parser.read_events():
                action, element = record
                if action == "start":
                    if depth == 0:
                        root = element
                    depth += 1
                else:
                    depth -= 1
                    if depth == 1:
                        if element.tag in DBLP_COAUTHOR_PUBLICATION_TAGS or element.tag == "www":
                            yield element
                        root.remove(element)
            block = source.read(256 * 1024)
            if not block:
                break
            parser.feed(block)
        parser.close()


def authors_of(record):
    return {element.text for element in record.findall("author") if element.text}


def canonicalize(authors):
    return {AUTHOR_CANONICAL_NAMES.get(name, name) for name in authors}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("dblp_xml", type=Path)
    parser.add_argument("output_dir", type=Path)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    nodes_by_year = defaultdict(set)
    edges_by_year = defaultdict(set)
    papers_by_year = Counter()
    publications_by_alias = Counter()
    verified_aliases = False

    print("Pass 1: collecting yearly direct coauthors", flush=True)
    for record in iter_records(args.dblp_xml):
        if record.tag == "www":
            if record.get("key") == EGO_DBLP_KEY:
                verified_aliases = authors_of(record) == EGO_ALIASES
            continue
        year = _parse_publication_year(record.findtext("year"))
        if year not in YEARS:
            continue
        authors = authors_of(record)
        aliases = authors & EGO_ALIASES
        if aliases:
            nodes_by_year[year].update(canonicalize(authors))
            papers_by_year[year] += 1
            publications_by_alias.update(aliases)

    missing_years = sorted(set(YEARS) - nodes_by_year.keys())
    if not verified_aliases or missing_years:
        raise ValueError(f"Expected the DBLP aliases and continuous coverage; missing years: {missing_years}")

    print(f"Active years: {sorted(nodes_by_year)}", flush=True)
    print("Pass 2: collecting induced edges within each year's ego nodes", flush=True)
    for record in iter_records(args.dblp_xml):
        if record.tag == "www":
            continue
        year = _parse_publication_year(record.findtext("year"))
        if year not in nodes_by_year:
            continue
        retained_authors = canonicalize(authors_of(record)) & nodes_by_year[year]
        if len(retained_authors) >= 2:
            edges_by_year[year].update(combinations(sorted(retained_authors), 2))

    for year in YEARS:
        nodes_by_year.setdefault(year, set())

    node_map = build_node_ids(nodes_by_year)
    export_tsv(edges_by_year, node_map, args.output_dir, nodes_by_year=nodes_by_year)
    export_node_map(node_map, args.output_dir)

    snapshots = []
    for year in YEARS:
        ego_neighbors = {
            second if first == EGO_NAME else first
            for first, second in edges_by_year[year]
            if EGO_NAME in (first, second)
        }
        if ego_neighbors != nodes_by_year[year] - {EGO_NAME}:
            raise ValueError(f"{year}: ego neighbors differ from the exported node set")
        snapshots.append({
            "year": year,
            "ego_publications": papers_by_year[year],
            "nodes_with_ego": len(nodes_by_year[year]),
            "edges": len(edges_by_year[year]),
            "edges_between_coauthors": len(edges_by_year[year]) - len(ego_neighbors),
        })

    metadata = {
        "source": str(args.dblp_xml),
        "source_size_bytes": args.dblp_xml.stat().st_size,
        "ego_name": EGO_NAME,
        "ego_node_id": node_map[EGO_NAME],
        "ego_dblp_key": EGO_DBLP_KEY,
        "canonical_author_names_by_alias": AUTHOR_CANONICAL_NAMES,
        "publications_by_alias": dict(sorted(publications_by_alias.items())),
        "unique_authors_including_ego": len(node_map),
        "snapshots": snapshots,
    }
    (args.output_dir / "extraction-summary.json").write_text(
        json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(metadata, indent=2), flush=True)


if __name__ == "__main__":
    main()
