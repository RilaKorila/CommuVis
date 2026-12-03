"""Apply to the condition A graph for a single snapshot."""

from __future__ import annotations

import subprocess
import tempfile
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from evaluation.conditions.independent.community_graph import IndependentCommunityGraph


KOTLIN_PROJECT = Path(__file__).resolve().parents[3] / "visualizeDynamicGraph"
RUNNER_INIT_SCRIPT = Path(__file__).with_name("gephi_forceatlas.init.gradle")


@dataclass(frozen=True)
class IndependentLayoutSettings:
    """Fixed LayoutService settings. This Gephi implementation does not expose a seed."""

    initial_iterations: int = 300
    scaling_ratio: float = 0.8
    gravity: float = 1.5
    edge_weight_influence: float = 1.2
    meta_node_base_size: float = 1.2
    adjust_sizes: bool = True

    def __post_init__(self) -> None:
        expected = (300, 0.8, 1.5, 1.2, 1.2, True)
        actual = (
            self.initial_iterations, self.scaling_ratio, self.gravity,
            self.edge_weight_influence, self.meta_node_base_size, self.adjust_sizes,
        )
        if actual != expected or any(type(value) is not type(reference) for value, reference in zip(actual, expected)):
            raise ValueError("A initial layout must use the normal LayoutService settings")


def _validate_identifier(identifier: str) -> None:
    if not identifier or "\t" in identifier or "\n" in identifier or "\r" in identifier:
        raise ValueError("community IDs must be nonblank and contain no tabs or newlines")


def generate_community_coordinates(
    graph: IndependentCommunityGraph,
    *,
    seed: int,
    settings: IndependentLayoutSettings = IndependentLayoutSettings(),
) -> dict[str, tuple[float, float]]:
    """Build a Bone from all local communities and use the standard LayoutService for initial positions.

    Record the seed as a run identifier. The standard Gephi ForceAtlas2 path offers
    no way to set the seed. Record this reproducibility limitation in the run metadata.
    """

    if type(seed) is not int:
        raise ValueError("seed must be an integer")
    if not isinstance(settings, IndependentLayoutSettings):
        raise TypeError("settings must be IndependentLayoutSettings")
    if not graph.communities:
        return {}
    expected_ids = {community.community_id for community in graph.communities}
    if len(expected_ids) != len(graph.communities):
        raise ValueError("community IDs must be unique")

    input_rows: list[str] = []
    for community in graph.communities:
        _validate_identifier(community.community_id)
        input_rows.append(f"node\t{community.community_id}\t{community.layout_weight!r}")
    for edge in graph.structural_edges:
        if edge.source_community_id not in expected_ids or edge.target_community_id not in expected_ids or edge.weight <= 0:
            raise ValueError("structural edges must connect local communities with positive weight")
        input_rows.append(f"edge\t{edge.source_community_id}\t{edge.target_community_id}\t{edge.weight}")
    with tempfile.TemporaryDirectory(prefix="independent-gephi-") as temporary:
        input_path = Path(temporary) / "graph.tsv"
        output_path = Path(temporary) / "coordinates.tsv"
        input_path.write_text("\n".join(input_rows) + "\n", encoding="utf-8")
        process = subprocess.run(
            [
                str(KOTLIN_PROJECT / "gradlew"), "-I", str(RUNNER_INIT_SCRIPT),
                "runIndependentGephiRunner", "--quiet",
                f"-PindependentGephiInput={input_path}", f"-PindependentGephiOutput={output_path}",
            ],
            cwd=KOTLIN_PROJECT,
            capture_output=True,
            text=True,
            check=False,
        )
        if process.returncode != 0:
            raise RuntimeError(f"Gephi ForceAtlas2 failed: {process.stderr[-2000:]}")
        coordinates: dict[str, tuple[float, float]] = {}
        for row in output_path.read_text(encoding="utf-8").splitlines():
            fields = row.split("\t")
            if len(fields) != 3 or fields[0] in coordinates:
                raise ValueError("invalid Gephi ForceAtlas2 coordinate row")
            coordinates[fields[0]] = (float(fields[1]), float(fields[2]))
    if set(coordinates) != expected_ids or any(
        not all(isfinite(value) for value in point) for point in coordinates.values()
    ):
        raise ArithmeticError("Gephi ForceAtlas2 returned incomplete or nonfinite coordinates")
    return coordinates
