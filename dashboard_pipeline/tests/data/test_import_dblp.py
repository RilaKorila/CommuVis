import tempfile
import textwrap
import unittest
from pathlib import Path

from dashboard_pipeline.data.import_DBLP import build_node_ids, export_tsv, parse_dblp


class DBLPEgoNetworkExtractionTest(unittest.TestCase):
    def write_dblp_xml(self, body: str) -> Path:
        temp_dir = Path(tempfile.mkdtemp())
        path = temp_dir / "dblp.xml"
        path.write_text(
            "<dblp>\n" + textwrap.dedent(body).strip() + "\n</dblp>\n",
            encoding="latin-1",
        )
        return path

    def test_parse_dblp_builds_year_local_one_hop_induced_graph(self) -> None:
        path = self.write_dblp_xml(
            """
            <article>
              <author>Paul</author><author>Alice</author><year>2010</year>
            </article>
            <article>
              <author>Paul</author><author>Bob</author><year>2010</year>
            </article>
            <article>
              <author>Alice</author><author>Bob</author><year>2010</year>
            </article>
            <article>
              <author>Alice</author><author>Carol</author><year>2010</year>
            </article>
            <article>
              <author>Carol</author><author>Dave</author><year>2010</year>
            </article>
            """
        )

        nodes_by_year, edges_by_year = parse_dblp(str(path), "Paul", 2010, 2010)

        self.assertEqual(nodes_by_year[2010], {"Paul", "Alice", "Bob"})
        self.assertEqual(
            edges_by_year[2010],
            {("Alice", "Bob"), ("Alice", "Paul"), ("Bob", "Paul")},
        )

    def test_export_tsv_can_preserve_snapshot_nodes_that_have_no_edges(self) -> None:
        temp_dir = Path(tempfile.mkdtemp())
        nodes_by_year = {2010: {"Paul"}}
        edges_by_year = {2010: set()}
        node_map = build_node_ids(nodes_by_year)

        export_tsv(edges_by_year, node_map, temp_dir, nodes_by_year=nodes_by_year)

        self.assertEqual((temp_dir / "2010.tsv").read_text(encoding="utf-8"), "")
        self.assertEqual(
            (temp_dir / "nodes" / "2010.tsv").read_text(encoding="utf-8"),
            f"{node_map['Paul']}\n",
        )

    def test_parse_dblp_skips_invalid_year_and_keeps_years_separate(self) -> None:
        path = self.write_dblp_xml(
            """
            <article>
              <author>Paul</author><author>Alice</author><year>2010</year>
            </article>
            <article>
              <author>Paul</author><author>Bob</author><year>not-a-year</year>
            </article>
            <article>
              <author>Paul</author><author>Carol</author><year>2011</year>
            </article>
            """
        )

        nodes_by_year, edges_by_year = parse_dblp(str(path), "Paul", 2010, 2011)

        self.assertEqual(nodes_by_year[2010], {"Paul", "Alice"})
        self.assertEqual(nodes_by_year[2011], {"Paul", "Carol"})
        self.assertEqual(edges_by_year[2010], {("Alice", "Paul")})
        self.assertEqual(edges_by_year[2011], {("Carol", "Paul")})

    def test_parse_dblp_deduplicates_authors_and_skips_year_without_ego(self) -> None:
        path = self.write_dblp_xml(
            """
            <article>
              <author>Paul</author><author>Paul</author><author>Alice</author><year>2010</year>
            </article>
            <article>
              <author>Alice</author><author>Bob</author><year>2011</year>
            </article>
            """
        )

        nodes_by_year, edges_by_year = parse_dblp(str(path), "Paul", 2010, 2011)

        self.assertEqual(nodes_by_year[2010], {"Paul", "Alice"})
        self.assertNotIn(2011, nodes_by_year)
        self.assertEqual(edges_by_year[2010], {("Alice", "Paul")})
        self.assertNotIn(("Paul", "Paul"), edges_by_year[2010])

    def test_parse_dblp_ignores_www_author_metadata_records(self) -> None:
        path = self.write_dblp_xml(
            """
            <www>
              <author>Paul</author><author>Alias Person</author><year>2010</year>
            </www>
            <article>
              <author>Paul</author><author>Alice</author><year>2010</year>
            </article>
            """
        )

        nodes_by_year, edges_by_year = parse_dblp(str(path), "Paul", 2010, 2010)

        self.assertEqual(nodes_by_year[2010], {"Paul", "Alice"})
        self.assertEqual(edges_by_year[2010], {("Alice", "Paul")})


if __name__ == "__main__":
    unittest.main()
