# CommuVis

CommuVis visualizes community evolution in dynamic graphs. The Kotlin implementation builds a canonical community transition graph and computes a reference layout for each sliding window. The Python pipeline renders the layouts as an interactive Dashboard with linked Graph and Alluvial Views.

## Requirements

- JDK 24 and a Bash shell
- Python 3.12
- Node.js for the JavaScript interaction tests

Run the following commands from the repository root. The Gradle Wrapper uses Gradle 9.0.0 and downloads the JVM dependencies on the first run.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

For the optional `--generate` mode of the dashboard pipeline, install the compatibility dependency needed by TNetwork.

```bash
python -m pip install 'setuptools<81'
```

## Quick start

Create a small example with two communities at each of two timestamps, then run the standard pipeline.

```bash
mkdir -p outputs/quick-start-input
printf 'a\tb\nb\tc\nc\td\nd\te\te\tf\n' > outputs/quick-start-input/graph-0.txt
printf 'a\tb\nb\tc\nc\td\nd\te\ne\tf\n' > outputs/quick-start-input/graph-1.txt
printf '0\t[a, b, c]\n1\t[d, e, f]\n' > outputs/quick-start-input/communities-0.txt
printf '0\t[a, b, d]\n1\t[c, e, f]\n' > outputs/quick-start-input/communities-1.txt

PYTHON_BIN="$(command -v python)" \
  ./dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh \
  --input-dir outputs/quick-start-input
```

Open `step3_python_visualizations/dashboard/dashboard-overview.html` or `dashboard-long-lived.html` under the run directory printed by the pipeline. The HTML embeds its JavaScript and can be opened offline. The Kotlin artifacts, including `community-transition-graph.json` and `window-manifest.json`, are under `step2_window_layout/`.

## Input format

Provide a pair of files for each non-negative integer timestamp. Use identical timestamp suffixes for the graph and community files.

| File | Contents |
| --- | --- |
| `graph-<timestamp>.txt` | An undirected edge list with one tab-separated endpoint pair per line |
| `communities-<timestamp>.txt` | One community per line, with its ID followed by a tab and a bracketed, comma-separated list of node IDs |

Use the same node ID for a node across snapshots. Each node can belong to at most one community at a timestamp.

## Run the Kotlin implementation

For layout and transition artifacts alone, run the app from `visualizeDynamicGraph/`. Supply an existing input directory and a new or empty output directory.

```bash
cd visualizeDynamicGraph
./gradlew run --args="../outputs/quick-start-input ../outputs/kotlin-only"
```

## Tests

```bash
(cd visualizeDynamicGraph && ./gradlew test)
python -m pytest --import-mode=importlib dashboard_pipeline/tests evaluation/tests test_main_window_contract.py
```

The Python suite includes an end-to-end run of the Kotlin and Python pipeline.

## Paper reproduction

See [Paper reproduction](reproduction/README.md) for the datasets, the A/B/C layout commands, the verified measurements, and the user study materials.
