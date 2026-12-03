"""Check that each run follows the predetermined dataset, seed and final-iteration rules."""

from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from math import isfinite, sqrt
from pathlib import Path
from typing import Any, Mapping

from evaluation.common.run_metadata import sha256_file


def _object(value: Any, label: str) -> Mapping[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a nonempty string")
    return value


def validate_plan(value: Any) -> Mapping[str, Any]:
    """Prevent settings from being chosen after inspecting the hold-out."""

    plan = _object(value, "evaluation plan")
    if plan.get("schema_version") != "layout-evaluation-plan/v1":
        raise ValueError("unsupported evaluation plan schema_version")
    _text(plan.get("plan_id"), "plan_id")
    datasets = plan.get("datasets")
    if not isinstance(datasets, list) or not datasets:
        raise ValueError("datasets must be a nonempty array")
    identities = set()
    roles = set()
    domains_by_role: dict[str, set[str]] = {}
    for value in datasets:
        entry = _object(value, "dataset entry")
        dataset = _text(entry.get("dataset"), "dataset ID")
        domain = _text(entry.get("domain"), "dataset domain")
        role = entry.get("role")
        kind = entry.get("kind")
        if dataset in identities or role not in ("development", "holdout", "external", "synthetic"):
            raise ValueError("dataset IDs must be unique and roles must be recognized")
        if kind not in ("real", "synthetic") or (role == "synthetic") != (kind == "synthetic"):
            raise ValueError("dataset kind and role differ")
        identities.add(dataset)
        roles.add(role)
        domains_by_role.setdefault(role, set()).add(domain)
    if roles != {"development", "holdout", "external", "synthetic"}:
        raise ValueError("development, holdout, external and synthetic datasets are required")
    if domains_by_role["external"] & (domains_by_role["development"] | domains_by_role["holdout"]):
        raise ValueError("external domain must differ from development and holdout")
    seeds = plan.get("seeds")
    if (not isinstance(seeds, list) or len(seeds) < 2 or
            any(type(seed) is not int or seed < 0 for seed in seeds) or len(set(seeds)) != len(seeds)):
        raise ValueError("seeds must contain at least two distinct nonnegative integers")
    if plan.get("comparisons") != ["AB", "BC"]:
        raise ValueError("comparisons must be AB and BC in fixed order")
    primary_metrics = _object(plan.get("primary_metrics"), "primary_metrics")
    if set(primary_metrics) != {"AB", "BC"}:
        raise ValueError("primary metrics must cover both comparisons")
    for comparison, metrics in primary_metrics.items():
        values = _object(metrics, f"primary_metrics.{comparison}")
        if not values or any(not isinstance(name, str) or not name or direction not in ("lower", "higher")
                             for name, direction in values.items()):
            raise ValueError("primary metric names and directions are invalid")
    expected_digest = plan.get("expected_run_units_sha256")
    if expected_digest is not None and (not isinstance(expected_digest, str)
                                        or re.fullmatch(r"[0-9a-f]{64}", expected_digest) is None):
        raise ValueError("expected_run_units_sha256 must be SHA-256 or null before input freeze")
    if (plan.get("representative_window_only") is not True
            or plan.get("optimizer_iterations") != 200
            or plan.get("adoption_rule") != "final_iteration"
            or plan.get("best_iteration_selection") != "forbidden"
            or plan.get("c_artifact_rule") != "normal_run_per_seed_replicate"
            or plan.get("summary_unit") != "dataset_then_seed_then_event_group"
            or type(plan.get("minimum_complete_seeds_per_dataset")) is not int
            or plan["minimum_complete_seeds_per_dataset"] < 2
            or plan["minimum_complete_seeds_per_dataset"] > len(seeds)):
        raise ValueError("fixed comparison, optimizer or summary rules are invalid")
    return plan


def load_plan(path: Path) -> tuple[Mapping[str, Any], str]:
    """Return the configuration and its SHA-256 digest for integrity checks."""

    return validate_plan(json.loads(path.read_text(encoding="utf-8"))), sha256_file(path)


def validate_run_manifest(plan: Mapping[str, Any], rows: list[Mapping[str, Any]], plan_sha256: str) -> list[Mapping[str, Any]]:
    """Reject runs outside the plan, post hoc iteration selection and duplicate records."""

    validate_plan(plan)
    datasets = {entry["dataset"] for entry in plan["datasets"]}
    seen: set[tuple[str, str, str, str, int]] = set()
    for value in rows:
        row = _object(value, "run manifest row")
        if row.get("plan_id") != plan["plan_id"] or row.get("plan_sha256") != plan_sha256:
            raise ValueError("run uses a different frozen plan")
        dataset, window, mode = (row.get(name) for name in ("dataset", "window", "mode"))
        if dataset not in datasets or not isinstance(window, str) or not window or mode not in ("overview", "long-lived"):
            raise ValueError("run dataset, window or mode is outside the plan")
        comparison, seed = row.get("comparison"), row.get("seed")
        if comparison not in plan["comparisons"] or type(seed) is not int or seed not in plan["seeds"]:
            raise ValueError("run comparison or seed is outside the plan")
        identity = (dataset, window, mode, comparison, seed)
        if identity in seen:
            raise ValueError("duplicate dataset/window/mode/comparison/seed run")
        seen.add(identity)
        status = row.get("status")
        if status not in ("success", "failed", "diverged"):
            raise ValueError("run status must be success, failed or diverged")
        if status == "success":
            if row.get("final_iteration") != plan["optimizer_iterations"] or row.get("adopted_iteration") != row["final_iteration"]:
                raise ValueError("successful run did not adopt the fixed final iteration")
            best_iteration = row.get("best_iteration")
            if type(best_iteration) is not int or not 0 <= best_iteration <= row["final_iteration"]:
                raise ValueError("best_iteration is invalid")
            for name in ("final_loss", "best_loss"):
                value = row.get(name)
                if type(value) not in (int, float) or not isfinite(value):
                    raise ValueError(f"{name} must be finite")
            if row["best_loss"] > row["final_loss"]:
                raise ValueError("best_loss cannot exceed final_loss")
            _text(row.get("result_jsonl"), "result_jsonl")
            if row.get("failure_reason") is not None:
                raise ValueError("successful run cannot have a failure reason")
        else:
            _text(row.get("failure_reason"), "failure_reason")
            if row.get("result_jsonl") is not None or row.get("adopted_iteration") is not None:
                raise ValueError("failed or diverged run cannot be adopted")
    return rows


def audit_runs(plan: Mapping[str, Any], rows: list[Mapping[str, Any]], plan_sha256: str) -> dict[str, Any]:
    """Report final loss dispersion across seeds and include failed or divergent runs in the accounting."""

    validate_run_manifest(plan, rows, plan_sha256)
    by_unit: dict[tuple[str, str, str, str], list[Mapping[str, Any]]] = defaultdict(list)
    for row in rows:
        by_unit[(row["dataset"], row["window"], row["mode"], row["comparison"])].append(row)
    units = []
    for (dataset, window, mode, comparison), replicates in sorted(by_unit.items()):
        successful = [row for row in replicates if row["status"] == "success"]
        losses = [row["final_loss"] for row in successful]
        average = sum(losses) / len(losses) if losses else None
        units.append({"dataset": dataset, "window": window, "mode": mode, "comparison": comparison,
                      "planned_seed_count": len(plan["seeds"]), "observed_seed_count": len(replicates),
                      "missing_seeds": sorted(set(plan["seeds"]) - {row["seed"] for row in replicates}),
                      "status_counts": dict(Counter(row["status"] for row in replicates)),
                      "complete": len(successful) >= plan["minimum_complete_seeds_per_dataset"]
                      and len(replicates) == len(plan["seeds"]),
                      "final_loss_mean": average,
                      "final_loss_population_sd": sqrt(sum((loss - average) ** 2 for loss in losses) / len(losses))
                      if losses else None,
                      "final_minus_best_loss": [row["final_loss"] - row["best_loss"] for row in successful]})
    return {"plan_id": plan["plan_id"], "plan_sha256": plan_sha256, "units": units,
            "status_counts": dict(Counter(row["status"] for row in rows))}
