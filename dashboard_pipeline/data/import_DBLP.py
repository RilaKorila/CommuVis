import xml.etree.ElementTree as ET
import gzip
import argparse
from collections import defaultdict
import os
import re
import tempfile
from itertools import combinations
from html.entities import name2codepoint
import networkx as nx


def open_dblp(path):
    if path.endswith(".gz"):
        return gzip.open(path, "rb")
    return open(path, "rb")


_ENTITY_RE = re.compile(r"&([A-Za-z][A-Za-z0-9]+);")
DBLP_COAUTHOR_PUBLICATION_TAGS = (
    "article",
    "inproceedings",
    "proceedings",
    "book",
    "incollection",
    "phdthesis",
    "mastersthesis",
)


def _parse_publication_year(year_text):
    """
    Parse the year string of a DBLP record as an integer.

    Return None for unexpected or invalid years in DBLP XML so the caller can skip those records.
    This lets a long extraction continue past malformed entries.
    """
    if year_text is None:
        return None
    try:
        return int(year_text)
    except (TypeError, ValueError):
        return None


def _normalize_named_entities_to_numeric(src_path: str) -> str:
    """
    Convert named entities in the DBLP XML, such as &auml;,
    to numeric entities, such as &#228;, and write the result to a temporary file.
    """
    fd, tmp_path = tempfile.mkstemp(suffix=".xml", prefix="dblp_normalized_")
    os.close(fd)

    with open_dblp(src_path) as src, open(tmp_path, "wb") as dst:
        for raw_line in src:
            line = raw_line.decode("latin-1")

            def repl(m: re.Match) -> str:
                name = m.group(1)
                codepoint = name2codepoint.get(name)
                if codepoint is None:
                    return m.group(0)
                return f"&#{codepoint};"

            normalized = _ENTITY_RE.sub(repl, line)
            dst.write(normalized.encode("latin-1"))

    return tmp_path


def _iter_dblp_publication_authors_by_year(dblp_path, start_year, end_year):
    """
    Stream DBLP XML and yield a record for each publication in the requested period.
    Each record is a year and its authors.

    Deduplicate authors within each publication so its coauthorship edges
    contain neither self-loops nor duplicate insertions.
    """
    normalized_xml = _normalize_named_entities_to_numeric(dblp_path)
    try:
        with open(normalized_xml, "rb") as f:
            context = ET.iterparse(f, events=("end",))
            for event, elem in context:
                if elem.tag not in DBLP_COAUTHOR_PUBLICATION_TAGS:
                    continue

                year = _parse_publication_year(elem.findtext("year"))
                if year is None:
                    elem.clear()
                    continue

                if year < start_year or year > end_year:
                    elem.clear()
                    continue

                authors = sorted({a.text for a in elem.findall("author") if a.text})
                if authors:
                    yield year, authors

                elem.clear()
    finally:
        if os.path.exists(normalized_xml):
            os.remove(normalized_xml)


def build_yearly_coauthor_graphs(dblp_path, start_year, end_year):
    """
    Build the full coauthorship graph for each year from all publications in the period.
    """
    year_graph = {y: nx.Graph() for y in range(start_year, end_year + 1)}
    for year, authors in _iter_dblp_publication_authors_by_year(
        dblp_path, start_year, end_year
    ):
        graph = year_graph[year]
        graph.add_nodes_from(authors)
        for u, v in combinations(authors, 2):
            graph.add_edge(u, v)
    return year_graph


def parse_dblp(dblp_path, ego_name, start_year, end_year):
    """
    Extract year-local, one-hop ego-induced graphs from DBLP XML.

    Build the full coauthorship graph for each year and collect all nodes within one hop of the ego.
    Use the subgraph induced by those nodes as the snapshot.
    An edge between two neighbors can come from a paper without the ego as an author.
    It is retained whenever both neighbors are present in the induced graph for that year.
    """
    nodes_by_year = defaultdict(set)
    edges_by_year = defaultdict(set)

    year_graph = build_yearly_coauthor_graphs(dblp_path, start_year, end_year)
    for year in range(start_year, end_year + 1):
        graph = year_graph[year]
        if ego_name not in graph:
            continue

        ego_node_set = {ego_name}
        ego_node_set.update(graph.neighbors(ego_name))
        ego_graph = graph.subgraph(ego_node_set).copy()

        nodes_by_year[year].update(ego_graph.nodes())
        for u, v in ego_graph.edges():
            a, b = sorted((u, v))
            edges_by_year[year].add((a, b))

    return nodes_by_year, edges_by_year


def compute_author_stats_for_year(dblp_path, target_year):
    """
    Compute per-author statistics from coauthorship data for the specified year.
    Dimension is the number of unique coauthors for the year, or the author degree.
    """
    paper_count = defaultdict(int)
    coauthor_graph = nx.Graph()

    normalized_xml = _normalize_named_entities_to_numeric(dblp_path)
    try:
        with open(normalized_xml, "rb") as f:
            context = ET.iterparse(f, events=("end",))

            for event, elem in context:
                if elem.tag not in DBLP_COAUTHOR_PUBLICATION_TAGS:
                    continue

                year = _parse_publication_year(elem.findtext("year"))
                if year is None:
                    elem.clear()
                    continue
                if year != target_year:
                    elem.clear()
                    continue

                # Count duplicate occurrences of a name within one publication only once.
                authors = sorted({a.text for a in elem.findall("author") if a.text})
                if not authors:
                    elem.clear()
                    continue

                coauthor_graph.add_nodes_from(authors)
                for a in authors:
                    paper_count[a] += 1

                for u, v in combinations(authors, 2):
                    if u != v:
                        coauthor_graph.add_edge(u, v)

                elem.clear()
    finally:
        if os.path.exists(normalized_xml):
            os.remove(normalized_xml)

    rows = []
    for author in coauthor_graph.nodes():
        neighbors = coauthor_graph.degree(author)
        ego = nx.ego_graph(coauthor_graph, author, radius=1)
        rows.append({
            "author": author,
            "dimension": int(neighbors),
            "paper_count": int(paper_count.get(author, 0)),
            "ego_nodes": int(ego.number_of_nodes()),
            "ego_edges": int(ego.number_of_edges()),
        })

    rows.sort(key=lambda r: (-r["dimension"], -r["paper_count"], r["author"]))
    return rows


def compute_ego_candidate_stats_for_period(
    dblp_path, start_year, end_year, candidate_topk_first_year=1000
):
    """
    Compute author statistics for selecting ego candidates over the requested period.
    - Candidates are the top candidate_topk_first_year authors by dimension in start_year.
    - Rank first by active_years, the number of years with a publication,
                  then by total_paper_count, the publication count over the period.
    """
    years = list(range(start_year, end_year + 1))
    year_author_set = {y: set() for y in years}
    year_graph = {y: nx.Graph() for y in years}
    total_paper_count = defaultdict(int)

    normalized_xml = _normalize_named_entities_to_numeric(dblp_path)
    try:
        with open(normalized_xml, "rb") as f:
            context = ET.iterparse(f, events=("end",))
            for event, elem in context:
                if elem.tag not in DBLP_COAUTHOR_PUBLICATION_TAGS:
                    continue

                year = _parse_publication_year(elem.findtext("year"))
                if year is None:
                    elem.clear()
                    continue
                if year < start_year or year > end_year:
                    elem.clear()
                    continue

                authors = sorted({a.text for a in elem.findall("author") if a.text})
                if not authors:
                    elem.clear()
                    continue

                year_author_set[year].update(authors)
                year_graph[year].add_nodes_from(authors)
                for a in authors:
                    total_paper_count[a] += 1
                for u, v in combinations(authors, 2):
                    if u != v:
                        year_graph[year].add_edge(u, v)

                elem.clear()
    finally:
        if os.path.exists(normalized_xml):
            os.remove(normalized_xml)

    first_graph = year_graph[start_year]
    first_year_degree = {a: int(first_graph.degree(a)) for a in first_graph.nodes()}
    first_year_sorted = sorted(
        first_year_degree.items(), key=lambda kv: (-kv[1], kv[0])
    )
    candidates = [a for a, _ in first_year_sorted[:candidate_topk_first_year]]

    rows = []
    n_years = len(years)
    for author in candidates:
        active_years = sum(1 for y in years if author in year_author_set[y])
        rows.append({
            "author": author,
            "first_year_dimension": int(first_year_degree.get(author, 0)),
            "active_years": int(active_years),
            "active_ratio": float(active_years / n_years if n_years > 0 else 0.0),
            "appears_all_years": int(active_years == n_years),
            "total_paper_count": int(total_paper_count.get(author, 0)),
        })

    rows.sort(
        key=lambda r: (
            -r["active_years"],
            -r["total_paper_count"],
            -r["first_year_dimension"],
            r["author"],
        )
    )
    return rows


def build_node_ids(nodes_by_year):
    """
    Map author names to node IDs.
    """
    all_nodes = set()
    for s in nodes_by_year.values():
        all_nodes.update(s)

    node_map = {name: i for i, name in enumerate(sorted(all_nodes))}

    return node_map


def export_tsv(edges_by_year, node_map, out_dir, nodes_by_year=None):
    os.makedirs(out_dir, exist_ok=True)

    years = set(edges_by_year.keys())
    if nodes_by_year is not None:
        years.update(nodes_by_year.keys())

    for year in sorted(years):
        edges = edges_by_year.get(year, set())
        path = os.path.join(out_dir, f"{year}.tsv")

        with open(path, "w") as f:
            for u, v in sorted(edges):
                f.write(f"{node_map[u]}\t{node_map[v]}\n")

        if nodes_by_year is not None:
            nodes_dir = os.path.join(out_dir, "nodes")
            os.makedirs(nodes_dir, exist_ok=True)
            nodes_path = os.path.join(nodes_dir, f"{year}.tsv")
            with open(nodes_path, "w") as f:
                for node in sorted(nodes_by_year.get(year, set())):
                    f.write(f"{node_map[node]}\n")


def export_node_map(node_map, out_dir):
    path = os.path.join(out_dir, "node_id_map.tsv")

    with open(path, "w") as f:
        for name, nid in node_map.items():
            f.write(f"{nid}\t{name}\n")


def export_author_stats(stats_rows, out_dir, target_year):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"author_stats_{target_year}.tsv")
    with open(path, "w", encoding="utf-8") as f:
        f.write("author\tdimension\tpaper_count\tego_nodes\tego_edges\n")
        for row in stats_rows:
            f.write(
                f"{row['author']}\t{row['dimension']}\t{row['paper_count']}\t"
                f"{row['ego_nodes']}\t{row['ego_edges']}\n"
            )
    return path


def export_ego_candidate_stats(stats_rows, out_dir, start_year, end_year):
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(
        out_dir, f"ego_candidate_stats_{start_year}_{end_year}.tsv"
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(
            "author\tfirst_year_dimension\tactive_years\tactive_ratio\t"
            "appears_all_years\ttotal_paper_count\n"
        )
        for row in stats_rows:
            f.write(
                f"{row['author']}\t{row['first_year_dimension']}\t"
                f"{row['active_years']}\t{row['active_ratio']:.4f}\t"
                f"{row['appears_all_years']}\t{row['total_paper_count']}\n"
            )
    return path


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument("--dblp", required=True,
                        help="path to dblp.xml or dblp.xml.gz")

    parser.add_argument("--ego-name",
                        help="target researcher")

    parser.add_argument("--start-year", type=int, default=2005)
    parser.add_argument("--end-year", type=int, default=2019)
    parser.add_argument("--stats-year", type=int,
                        help="指定年の author 統計を出力するモード")
    parser.add_argument(
        "--ego-candidate-stats",
        action="store_true",
        help="期間内の ego 候補統計を出力するモード",
    )
    parser.add_argument(
        "--candidate-topk-first-year",
        type=int,
        default=1000,
        help="初年度 dimension 上位から候補とする人数（デフォルト: 1000）",
    )

    parser.add_argument("--out-dir", default="dblp_output")

    args = parser.parse_args()

    if args.stats_year is not None:
        print(f"Computing author stats for year={args.stats_year}...")
        stats_rows = compute_author_stats_for_year(args.dblp, args.stats_year)
        out_path = export_author_stats(stats_rows, args.out_dir, args.stats_year)
        print(f"[INFO] wrote: {out_path}")
        print(f"[INFO] authors: {len(stats_rows)}")
        return

    if args.ego_candidate_stats:
        print(
            "Computing ego candidate stats for "
            f"{args.start_year}-{args.end_year}..."
        )
        rows = compute_ego_candidate_stats_for_period(
            args.dblp,
            args.start_year,
            args.end_year,
            candidate_topk_first_year=args.candidate_topk_first_year,
        )
        out_path = export_ego_candidate_stats(
            rows, args.out_dir, args.start_year, args.end_year
        )
        print(f"[INFO] wrote: {out_path}")
        print(f"[INFO] candidates: {len(rows)}")
        return

    if not args.ego_name:
        raise SystemExit(
            "--ego-name is required unless --stats-year or --ego-candidate-stats is specified"
        )

    print("Parsing DBLP...")

    nodes_by_year, edges_by_year = parse_dblp(
        args.dblp,
        args.ego_name,
        args.start_year,
        args.end_year
    )

    print("Building node IDs...")

    node_map = build_node_ids(nodes_by_year)

    print("Writing TSV files...")

    export_tsv(edges_by_year, node_map, args.out_dir, nodes_by_year=nodes_by_year)
    export_node_map(node_map, args.out_dir)

    print("Done")


if __name__ == "__main__":
    main()
