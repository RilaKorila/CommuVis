"""Compare the temporal stability of saved layouts for conditions A and B."""

from __future__ import annotations

import argparse
from pathlib import Path

from evaluation.analyses.run import run_ab_stability, run_bc_transition
from evaluation.common.display_coordinates import PixelViewport


def _source_paths(values: list[str], *, kind: str) -> dict:
    paths = {}
    for value in values:
        identity, separator, path_text = value.partition("=")
        if not separator or not identity or not path_text:
            raise ValueError(f"--{kind}-record must be KEY=PATH")
        if kind == "a":
            if not identity.isdecimal():
                raise ValueError("A record key must be a nonnegative timestamp")
            key = int(identity)
        else:
            window, delimiter, mode = identity.partition(":")
            if not delimiter or not window or not mode:
                raise ValueError(f"{kind.upper()} record key must be WINDOW:MODE")
            key = (window, mode)
        if key in paths:
            raise ValueError(f"duplicate {kind.upper()} record key: {key}")
        paths[key] = Path(path_text)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description="条件A・Bのレイアウトの時刻間安定性、または条件B・Cのtransition効果を比較する")
    parser.add_argument("--layout-root", required=True, type=Path)
    parser.add_argument("--dataset", required=True)
    parser.add_argument("--a-record", action="append", metavar="TIMESTAMP=PATH")
    parser.add_argument("--b-record", required=True, action="append", metavar="WINDOW:MODE=PATH")
    parser.add_argument("--viewport-left", type=float, default=0)
    parser.add_argument("--viewport-top", type=float, default=0)
    parser.add_argument("--viewport-width", type=float)
    parser.add_argument("--viewport-height", type=float)
    parser.add_argument("--marker-diameter-px", type=float, default=6.0)
    parser.add_argument("--output-directory", required=True, type=Path)
    parser.add_argument("--c-verification-record", action="append", metavar="WINDOW:MODE=PATH")
    parser.add_argument("--display-settings", type=Path,
                        help="B/C比較の全cardで固定する実表示軸・plot領域のpixel寸法・marker径を記録したJSON")
    arguments = parser.parse_args()
    try:
        a_paths = _source_paths(arguments.a_record or [], kind="a")
        b_paths = _source_paths(arguments.b_record, kind="b")
        c_paths = _source_paths(arguments.c_verification_record or [], kind="c")
    except ValueError as error:
        parser.error(str(error))
    if c_paths:
        if a_paths:
            parser.error("B/C transition analysis does not accept --a-record")
        if arguments.display_settings is None:
            parser.error("B/C transition analysis requires --display-settings")
        pair_path, summary_path = run_bc_transition(
            arguments.layout_root, dataset=arguments.dataset, b_paths=b_paths,
            c_paths=c_paths, display_settings_path=arguments.display_settings,
            output_directory=arguments.output_directory,
        )
        print(pair_path)
        print(summary_path)
    else:
        if not a_paths:
            parser.error("A/B stability analysis requires --a-record")
        if arguments.viewport_width is None or arguments.viewport_height is None:
            parser.error("A/B stability analysis requires --viewport-width and --viewport-height")
        try:
            viewport = PixelViewport(arguments.viewport_left, arguments.viewport_top,
                                     arguments.viewport_width, arguments.viewport_height)
        except ValueError as error:
            parser.error(str(error))
        pair_path, auxiliary_path, summary_path = run_ab_stability(
            arguments.layout_root, dataset=arguments.dataset, a_paths=a_paths,
            b_paths=b_paths, viewport=viewport, output_directory=arguments.output_directory,
            marker_diameter_px=arguments.marker_diameter_px,
        )
        print(pair_path)
        print(auxiliary_path)
        print(summary_path)


if __name__ == "__main__":
    main()
