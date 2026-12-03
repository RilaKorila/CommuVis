"""Compute Graph View readability metrics via python -m evaluation.metrics."""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.metrics.run import create_readability_record, write_readability_record


def main() -> None:
    parser = argparse.ArgumentParser(description="A/B/Cに共通の最終Graph View幾何指標")
    parser.add_argument("--condition", choices=("A", "B", "C"), required=True)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--window")
    parser.add_argument("--mode")
    parser.add_argument("--display-settings", required=True, type=Path)
    parser.add_argument("--canonical-graph", type=Path, help="Cではcommunity-transition-graph.jsonを指定")
    parser.add_argument("--snapshot", required=True, action="append", metavar="TIMESTAMP=PATH",
                        help="A/Bはrun record、Cは通常graph-<timestamp>.json。繰り返し指定可")
    parser.add_argument("--output", required=True, type=Path)
    arguments = parser.parse_args()
    sources = {}
    for item in arguments.snapshot:
        timestamp_text, separator, path_text = item.partition("=")
        if not separator or not timestamp_text.isdecimal() or not path_text:
            parser.error("--snapshot must be TIMESTAMP=PATH")
        timestamp = int(timestamp_text)
        if timestamp in sources:
            parser.error(f"duplicate timestamp: {timestamp}")
        sources[timestamp] = Path(path_text)
    record = create_readability_record(
        sources, condition=arguments.condition, dataset=arguments.dataset,
        display_settings_path=arguments.display_settings, window=arguments.window, mode=arguments.mode,
        canonical_graph_path=arguments.canonical_graph,
    )
    write_readability_record(record, arguments.output)
    print(arguments.output)


if __name__ == "__main__":
    main()
