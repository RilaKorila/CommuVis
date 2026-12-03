"""Screen-space order reversals and supplementary rigid alignment diagnostics."""

from __future__ import annotations

from itertools import combinations
from math import atan2, cos, degrees, hypot, isfinite, sin, sqrt
from statistics import mean

from evaluation.analyses.temporal_geometry import GraphSnapshot
from evaluation.common.display_coordinates import DisplayCoordinateTransform


def _centroids(snapshot: GraphSnapshot, transform: DisplayCoordinateTransform) -> dict[str, tuple[float, float]]:
    result = {}
    for dynamic_id, community in snapshot.communities.items():
        points = [transform.to_pixel(snapshot.nodes[node_id].x, snapshot.nodes[node_id].y)
                  for node_id in community.node_ids]
        if not points:
            raise ValueError(f"community {dynamic_id} has no displayed members")
        result[dynamic_id] = (mean(x for x, _ in points), mean(y for _, y in points))
    return result


def _reversal_rate(before: dict[str, tuple[float, float]], after: dict[str, tuple[float, float]],
                   dynamic_ids: set[str], axis: int, tie_threshold_px: float) -> dict[str, object]:
    reversed_pairs = 0
    eligible_pairs = 0
    excluded_ties = 0
    for left, right in combinations(sorted(dynamic_ids), 2):
        first_difference = before[left][axis] - before[right][axis]
        second_difference = after[left][axis] - after[right][axis]
        if abs(first_difference) <= tie_threshold_px or abs(second_difference) <= tie_threshold_px:
            excluded_ties += 1
            continue
        eligible_pairs += 1
        reversed_pairs += first_difference * second_difference < 0
    return {
        "value": reversed_pairs / eligible_pairs if eligible_pairs else None,
        "count": reversed_pairs,
        "denominator": eligible_pairs,
        "excluded_tie_pairs": excluded_ties,
        "missing_reason": None if eligible_pairs else "no_eligible_pairs",
    }


def _fit_rigid_alignment(before: dict[str, tuple[float, float]], after: dict[str, tuple[float, float]],
                         anchor_ids: set[str], diagonal: float, *, reflection: bool) -> dict[str, object]:
    ids = sorted(anchor_ids)
    first_center = (mean(before[key][0] for key in ids), mean(before[key][1] for key in ids))
    second_center = (mean(after[key][0] for key in ids), mean(after[key][1] for key in ids))
    first = [(before[key][0] - first_center[0], before[key][1] - first_center[1]) for key in ids]
    second = [(after[key][0] - second_center[0], after[key][1] - second_center[1]) for key in ids]
    if reflection:
        second = [(x, -y) for x, y in second]
    cosine_term = sum(qx * px + qy * py for (qx, qy), (px, py) in zip(second, first))
    sine_term = sum(qx * py - qy * px for (qx, qy), (px, py) in zip(second, first))
    angle = atan2(sine_term, cosine_term)
    rotated = [(cos(angle) * x - sin(angle) * y, sin(angle) * x + cos(angle) * y) for x, y in second]
    residuals = [hypot(px - qx, py - qy) / diagonal for (px, py), (qx, qy) in zip(first, rotated)]
    first_radius = sqrt(mean(x * x + y * y for x, y in first))
    second_radius = sqrt(mean(x * x + y * y for x, y in second))
    return {
        "value": mean(residuals),
        "denominator": len(ids),
        "missing_reason": None,
        "rotation_degrees": degrees(angle),
        "reflection_applied": reflection,
        "scale_ratio_diagnostic": first_radius / second_radius,
        "residual_by_dynamic_id": dict(zip(ids, residuals)),
    }


def _anchor_geometry_is_stable(points: list[tuple[float, float]], minimum_span_px: float,
                               minimum_area_ratio: float) -> bool:
    if len(points) < 3:
        return False
    center_x = mean(x for x, _ in points)
    center_y = mean(y for _, y in points)
    xx = sum((x - center_x) ** 2 for x, _ in points)
    yy = sum((y - center_y) ** 2 for _, y in points)
    xy = sum((x - center_x) * (y - center_y) for x, y in points)
    trace = xx + yy
    determinant = xx * yy - xy * xy
    return trace >= minimum_span_px ** 2 and determinant / (trace * trace) >= minimum_area_ratio


def measure_temporal_diagnostics(
    before: GraphSnapshot,
    after: GraphSnapshot,
    eligible_dynamic_ids: set[str],
    stable_anchor_ids: set[str],
    transform: DisplayCoordinateTransform,
    *,
    order_tie_threshold_px: float = 1.0,
    minimum_anchor_span_px: float = 2.0,
    minimum_anchor_area_ratio: float = 1e-3,
) -> dict[str, object]:
    """Use screen-space reversals as the primary result and rigid alignment without rescaling as a diagnostic."""

    if not all(isfinite(value) and value > 0 for value in
               (order_tie_threshold_px, minimum_anchor_span_px, minimum_anchor_area_ratio)):
        raise ValueError("diagnostic thresholds must be finite and positive")
    if not stable_anchor_ids.issubset(eligible_dynamic_ids):
        raise ValueError("anchors must be a subset of eligible dynamic IDs")
    if not eligible_dynamic_ids.issubset(before.communities) or not eligible_dynamic_ids.issubset(after.communities):
        raise ValueError("eligible dynamic IDs must occur at both timestamps")
    before_centroids = _centroids(before, transform)
    after_centroids = _centroids(after, transform)
    x_reversal = _reversal_rate(before_centroids, after_centroids, eligible_dynamic_ids, 0, order_tie_threshold_px)
    y_reversal = _reversal_rate(before_centroids, after_centroids, eligible_dynamic_ids, 1, order_tie_threshold_px)
    anchor_ids = sorted(stable_anchor_ids)
    if (not _anchor_geometry_is_stable([before_centroids[key] for key in anchor_ids], minimum_anchor_span_px,
                                       minimum_anchor_area_ratio)
            or not _anchor_geometry_is_stable([after_centroids[key] for key in anchor_ids], minimum_anchor_span_px,
                                              minimum_anchor_area_ratio)):
        reason = "insufficient_or_collinear_anchors"
        rigid = {"value": None, "denominator": len(anchor_ids), "missing_reason": reason}
        reflected = {"value": None, "denominator": len(anchor_ids), "missing_reason": reason}
    else:
        diagonal = hypot(transform.viewport.width, transform.viewport.height)
        rigid = _fit_rigid_alignment(before_centroids, after_centroids, stable_anchor_ids, diagonal, reflection=False)
        reflected = _fit_rigid_alignment(before_centroids, after_centroids, stable_anchor_ids, diagonal, reflection=True)
    return {
        "metrics": {
            "left_right_reversal_rate": x_reversal,
            "up_down_reversal_rate": y_reversal,
            "rigid_alignment_residual": rigid,
            "reflected_alignment_residual": reflected,
        },
        "settings": {
            "order_tie_threshold_px": order_tie_threshold_px,
            "minimum_anchor_span_px": minimum_anchor_span_px,
            "minimum_anchor_area_ratio": minimum_anchor_area_ratio,
            "scale_adjustment_applied": False,
        },
        "anchor_dynamic_community_ids": anchor_ids,
        "reflection_improves_residual": (
            reflected["value"] < rigid["value"] if rigid["value"] is not None else None
        ),
    }
