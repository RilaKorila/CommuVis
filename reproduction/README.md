# Paper reproduction

The repository includes the layout implementation, frozen graph inputs, and measurement inputs for *CommuVis: Visualizing Community Events in Dynamic Graphs with Layout Optimization*. Use the [repository setup](../README.md) before running these commands from the repository root.

## Usage scenarios

| Paper reference | Frozen input | Overview window and event |
| --- | --- | --- |
| Figure 9 and Supplement S4.1 | [Harry Shum, DBLP 2001–2012](datasets/dblp-harry-shum-2001-2012/) | 2002–2006, complex event from 2004 to 2005 |
| Figure 10 and Supplement S4.2 | [Cotton trade, Atlas 2010–2019](datasets/atlas-cotton-2010-2019/) | 2015–2019, merge from 2018 to 2019 |

~~~bash
export PYTHON_BIN="$(command -v python)"
./dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh \
  --input-dir reproduction/datasets/dblp-harry-shum-2001-2012
./dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh \
  --input-dir reproduction/datasets/atlas-cotton-2010-2019
~~~

Open the Overview Dashboard under each run's output and select the event in the Alluvial View. The commands generate interactive views. The paper panels also include author or country labels and editorial annotations.

The Harry Shum data contains year-local induced ego graphs with normalized DBLP author aliases. The frozen partitions were produced independently by TNetwork Louvain. [The extraction script](scripts/extract_harry_shum.py) reads an uncompressed DBLP XML dump. [The preparation script](scripts/prepare_harry_shum.py) validates a saved TNetwork export against the extracted graph and restores calendar-year filenames. The 2004 graph has 59 nodes and 183 edges, and the 2005 graph has 73 nodes and 250 edges. DBLP bibliography metadata is provided by Schloss Dagstuhl under [CC0 1.0](https://dblp.org/db/about/copyright.html).

The cotton input preserves the November 14, 2026 snapshot of [The Atlas of Economic Complexity](https://atlas.hks.harvard.edu/data-downloads/) data from the Growth Lab at Harvard University, derived from UN Comtrade. It uses HS92 chapter 52, 100 selected countries, and an undirected edge when exports exceed USD 50 million in either direction. The frozen memberships use TNetwork 1.1 Smoothed Graph, alpha 0.9, matching threshold 0.3, and Python, NumPy, and hash seed 42 over the full sequence. The optional [Atlas exporter](../evaluation/communityfabric_atlas/export_pipeline_input.py) reproduces the graph construction from the frozen trade inputs and uses Edge Betweenness at its intermediate partitioning step. To inspect the paper event, use the included Smoothed Graph input above. Credit the Atlas and the underlying data sources when reusing this dataset.

## Quantitative layouts

The three inputs for Table 2 and Figure 13 are [Hai Jin](datasets/dblp-hai-jin-2005-2019/), [Jiawei Han](datasets/dblp-jiawei-han-2005-2019/), and [Wen Gao](datasets/dblp-wen-gao-2005-2019/). They are annual DBLP ego graphs with the frozen TNetwork 1.1 Smoothed Graph assignments, using alpha 0.9, matching threshold 0.3, and Python, NumPy, and hash seed 42.

This example generates A at one timestamp, C using the standard pipeline, and B from C's saved initial coordinates in the Hai Jin 2008–2012 window. Set the input and window for each comparison, and generate C separately for each of the ten initializations in the reported experiment. B and C must use the same initial layout within a pair. Gephi ForceAtlas2 initialization is stochastic. The seed argument in the A command is a run identifier.

~~~bash
input=reproduction/datasets/dblp-hai-jin-2005-2019
export PYTHON_BIN="$(command -v python)"
mkdir -p evaluation_outputs/hai-jin
revision="$(git rev-parse HEAD)"

python -m evaluation.conditions.independent --input-dir "$input" \
  --timestamp 2010 --dataset hai-jin --seed 1 --commit "$revision" \
  --output evaluation_outputs/hai-jin/a-2010.json

./dashboard_pipeline/pipeline/run_tnetwork_to_layout.sh --input-dir "$input"
~~~

Set C's layout root to the generated run directory's step2_window_layout directory, then generate the matched condition B.

~~~bash
layout_root=/path/to/run/step2_window_layout
window=window-index-3__range-2008-2012
python -m evaluation.conditions.shared_window --input-dir "$input" \
  --layout-root "$layout_root" --window "$window" --mode overview \
  --dataset hai-jin --fallback-seed 42 --commit "$revision" \
  --output evaluation_outputs/hai-jin/b-2008-2012.json
~~~

The paper uses five snapshots per window, 200 gradient iterations, learning rate 0.001, a Bone budget of 0.9, the strict boundary policy, and minimum overlap and directional inclusion of 2 and 0.1. The Jaccard filter is disabled. See Supplement S1 for the layout loss settings and Supplement S2 for the event-to-window mapping and aggregation.

The B/C replay can verify the Global Layout even when the Graph View differs. Local placement can draw an unseeded offset for a community outside the Bone. The reported displacement analysis uses the original saved Graph Views.

## Figure 13 measurements

Recompute the displacement statistics from the 1,410 saved community centroids. The command produces one row per event, window initialization and window, as well as the displacement plot and distribution summary.

~~~bash
python -m evaluation.analyses.r3_displacement \
  --centroids reproduction/measurements/community-centroids.csv \
  --output-dir evaluation_outputs/paper-displacement
~~~

The [transition pair distances](measurements/transition-pair-trials.csv) and [window summaries](measurements/transition-window-summary.csv) are the saved inputs and values for the transition-distance comparison. For each condition, average the pair distances equally within each event, then the events within each window and initialization, and finally the ten initializations in each window. The window reduction in percent is 100 times the difference between the B and C means divided by the B mean.

## User study

[User study materials](user-study/) contains the application source, 19 verified stimuli, and the question and layout assignments from Supplement S3. The graph inputs for Q6 and the two RDyn questions are available alongside the DBLP inputs.

| Question | Frozen input | Display window |
| --- | --- | --- |
| Q6 | [Victor C. M. Leung](datasets/dblp-victor-leung-2005-2019/) | 2008–2012 |
| Q4 | [RDyn, q = 0.4](datasets/rdyn-q0.4-seed42/) | 15, 16, 19, 20, 26 |
| Q5 | [RDyn, q = 0.3](datasets/rdyn-q0.3-seed42/) | 163, 241, 299, 311, 319 |

The RDyn inputs preserve the first 15 stable snapshots and independent NetworkX Louvain assignments used in the study. The [RDyn generation script](scripts/generate_rdyn.py) was used with RDyn 0.3.1, Python 3.10.19, and Python, NumPy, and hash seed 42. The generator stores its planted memberships alongside its graph outputs. The bundled study inputs contain the detected memberships.
