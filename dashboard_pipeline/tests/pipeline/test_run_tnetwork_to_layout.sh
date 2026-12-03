#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
TMP_ROOT="$(mktemp -d "${TMPDIR:-/tmp}/transition-shell-test.XXXXXX")"
trap 'rm -rf "$TMP_ROOT"' EXIT

expected_output_dir() {
  local case_root="$1"
  python3 - "$case_root" <<'PY'
import sys
from pathlib import Path
root = Path(sys.argv[1]) / "outputs"
pipeline = next(root.iterdir())
print(pipeline / "step2_window_layout")
PY
}

run_capture_case() {
  local case_name="$1"
  local root_name="$2"
  local min_jaccard="$3"
  local case_root="$TMP_ROOT/$root_name"
  local input_dir="$case_root/input data"
  local capture_file="$case_root/gradle-args.bin"

  mkdir -p "$case_root/visualizeDynamicGraph" "$input_dir"
  mkdir -p "$case_root/dashboard_pipeline/pipeline"
  mkdir -p "$case_root/dashboard_pipeline/dashboard"
  cp "$REPO_DIR/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh" "$case_root/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh"
  cat > "$case_root/visualizeDynamicGraph/gradlew" <<'STUB'
#!/usr/bin/env bash
printf '%s\0' "$@" > "$GRADLE_CAPTURE_FILE"
exit 42
STUB
  chmod +x "$case_root/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh" "$case_root/visualizeDynamicGraph/gradlew"

  set +e
  GRADLE_CAPTURE_FILE="$capture_file" \
    "$case_root/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh" \
      --input-dir "$input_dir" \
      --min-overlap-count 3 \
      --min-directional-inclusion 0.25 \
      --min-jaccard "$min_jaccard" >/dev/null 2>&1
  local status=$?
  set -e
  [[ $status -eq 42 ]] || { echo "not ok - $case_name: unexpected status $status"; return 1; }

  local output_dir
  output_dir="$(expected_output_dir "$case_root")"
  python3 - "$capture_file" "$input_dir" "$output_dir" "$min_jaccard" <<'PY'
import os
import sys
from pathlib import Path

capture, input_dir, output_dir, min_jaccard = sys.argv[1:]
args = [item.decode() for item in Path(capture).read_bytes().split(b"\0") if item]
assert not any(item.startswith("--args=") for item in args), args
expected = [
    "run",
    f"-PtransitionInputPath={os.path.normpath(input_dir)}",
    f"-PtransitionOutputPath={output_dir}",
    "-PtransitionMinOverlapCount=3",
    "-PtransitionMinDirectionalInclusion=0.25",
    f"-PtransitionMinJaccard={min_jaccard}",
    "-PboneBudget=0.9",
    "-PboneBoundaryPolicy=strict",
]
assert args == expected, (args, expected, [actual == wanted for actual, wanted in zip(args, expected)])
PY
  echo "ok - $case_name"
}

run_real_gradle_case() {
  local case_name="$1"
  local min_jaccard="$2"
  local sentinel="$TMP_ROOT/SENTINEL"
  local root_name='space '\''single'\'' "double" back\slash glob* literal$ $(touch SENTINEL)'
  local case_root="$TMP_ROOT/$case_name-$root_name"
  local input_dir="$case_root/input data"
  local run_log="$case_root/pipeline.log"

  mkdir -p "$input_dir"
  mkdir -p "$case_root/dashboard_pipeline/pipeline"
  cp "$REPO_DIR/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh" "$case_root/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh"
  ln -s "$REPO_DIR/visualizeDynamicGraph" "$case_root/visualizeDynamicGraph"
  chmod +x "$case_root/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh"
  printf 'c1\t["n1"]\n' > "$input_dir/communities-0.txt"
  : > "$input_dir/graph-0.txt"
  mkdir -p "$case_root/dashboard_pipeline/pipeline"
  mkdir -p "$case_root/dashboard_pipeline/dashboard"
  touch "$case_root/dashboard_pipeline/__init__.py" "$case_root/dashboard_pipeline/pipeline/__init__.py"
  touch "$case_root/dashboard_pipeline/dashboard/__init__.py"
  printf '# downstream stub for shell integration test\n' > "$case_root/dashboard_pipeline/pipeline/generate_window_visualizations.py"
  printf '# dashboard stub for shell integration test\n' > "$case_root/dashboard_pipeline/dashboard/visualize_dashboard.py"

  (
    cd "$TMP_ROOT"
    PYTHON_BIN=python3 "$case_root/dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh" \
      --input-dir "$input_dir" \
      --min-overlap-count 1 \
      --min-directional-inclusion 0.25 \
      --min-jaccard "$min_jaccard" >"$run_log"
  )

  local output_dir
  output_dir="$(expected_output_dir "$case_root")"
  python3 - "$output_dir/community-transition-graph.json" "$input_dir" "$output_dir" "$min_jaccard" "$run_log" <<'PY'
import json
import os
import sys
from pathlib import Path

output_file, input_dir, output_dir, min_jaccard, run_log = sys.argv[1:]
payload = json.loads(Path(output_file).read_text(encoding="utf-8"))
policy = payload["metadata"]["transitionEdgePolicy"]
assert policy["minOverlapCount"] == 1
assert policy["minDirectionalInclusion"] == 0.25
assert policy["minJaccard"] == (None if min_jaccard == "null" else float(min_jaccard))
# Main can read the fixture at this special path only if it receives the full path as one argument.
assert Path(input_dir).resolve().is_dir()
lines = Path(run_log).read_text(encoding="utf-8").splitlines()
assert f"      dataset: {os.path.normpath(input_dir)}" in lines, lines
assert f"[layout] output_root: {output_dir}" in lines, lines
PY
  [[ ! -e "$sentinel" ]] || { echo "not ok - $case_name: sentinel was created"; return 1; }
  [[ ! -e "$case_root/SENTINEL" ]] || { echo "not ok - $case_name: case sentinel was created"; return 1; }
  [[ ! -e "$REPO_DIR/visualizeDynamicGraph/SENTINEL" ]] || { echo "not ok - $case_name: project sentinel was created"; return 1; }
  echo "ok - $case_name"
}

run_direct_cli_case() {
  local input_dir="$TMP_ROOT/direct-cli-input"
  local output_dir="$TMP_ROOT/direct-cli-output"
  mkdir -p "$input_dir"
  printf 'c1\t["n1"]\n' > "$input_dir/communities-0.txt"
  : > "$input_dir/graph-0.txt"

  (
    cd "$REPO_DIR/visualizeDynamicGraph"
    ./gradlew run --args="$input_dir $output_dir --min-overlap-count 1 --min-directional-inclusion 0.2 --min-jaccard null" >/dev/null
  )
  python3 - "$output_dir/community-transition-graph.json" <<'PY'
import json
import sys
from pathlib import Path

policy = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["metadata"]["transitionEdgePolicy"]
assert policy["minOverlapCount"] == 1
assert policy["minDirectionalInclusion"] == 0.2
assert policy["minJaccard"] is None
PY
  echo "ok - existing direct CLI"
}

run_capture_case "project properties null" "ordinary" "null"
run_capture_case "quoted individual properties numeric" 'root with '\''single'\'' and "double" back\slash glob* literal$' "0.4"
run_real_gradle_case "real-main-null" "null"
run_real_gradle_case "real-main-numeric" "0.4"
run_direct_cli_case
