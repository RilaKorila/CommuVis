import json
import shutil
import subprocess
import unittest

from dashboard_pipeline.dashboard.dashboard_interactions import build_dashboard_interaction_script


@unittest.skipUnless(shutil.which("node"), "Node.jsがない環境では実JavaScript runtime testをskipする")
class DashboardInteractionsRuntimeTest(unittest.TestCase):
    def _run_node_assertions(self, assertions: str) -> None:
        interaction_script = build_dashboard_interaction_script()
        harness = f"""
const assert = require('assert');
global.document = {{
  getElementById: () => null,
  querySelectorAll: () => [],
  readyState: 'complete',
}};
global.Plotly = {{restyle() {{ throw new Error('auto initialization must not run'); }}}};
eval({json.dumps(interaction_script)});

function makeEmitter() {{
  const handlers = new Map();
  return {{
    handlers,
    on(name, handler) {{ handlers.set(name, handler); }},
    removeListener(name, handler) {{ if (handlers.get(name) === handler) handlers.delete(name); }},
    emit(name, data) {{ const handler = handlers.get(name); if (handler) handler(data); }},
  }};
}}
function makeCard(timestamp, graphView, windowId = 'window-0') {{
  const classes = new Set();
  const attributes = new Map();
  return {{
    dataset: {{timestamp: String(timestamp), windowId}},
    scrollCalls: [],
    classList: {{
      add(value) {{ classes.add(value); }},
      remove(value) {{ classes.delete(value); }},
      contains(value) {{ return classes.has(value); }},
    }},
    setAttribute(name, value) {{ attributes.set(name, String(value)); }},
    removeAttribute(name) {{ attributes.delete(name); }},
    getAttribute(name) {{ return attributes.get(name) ?? null; }},
    contains(candidate) {{ return candidate === graphView; }},
    scrollIntoView(options) {{ this.scrollCalls.push(options); }},
  }};
}}
function makeSection(windowId) {{
  return {{dataset: {{windowId}}, hidden: true}};
}}
function makeEdgeModeButton(mode) {{
  const handlers = new Map();
  const attributes = new Map();
  return {{
    dataset: {{alluvialEdgeMode: mode}},
    handlers,
    addEventListener(name, handler) {{ handlers.set(name, handler); }},
    removeEventListener(name, handler) {{ if (handlers.get(name) === handler) handlers.delete(name); }},
    click() {{ const handler = handlers.get('click'); if (handler) handler({{currentTarget: this}}); }},
    setAttribute(name, value) {{ attributes.set(name, String(value)); }},
    getAttribute(name) {{ return attributes.get(name) ?? null; }},
  }};
}}
function graphNode(nodeId, dynamicCommunityId, eventGroupIds = []) {{
  return {{kind: 'graph-nodes', nodeId, communityId: 'community-' + nodeId,
           dynamicCommunityId, eventGroupIds}};
}}
{assertions}
"""
        completed = subprocess.run(
            [shutil.which("node") or "node", "-e", harness],
            text=True,
            capture_output=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_event_source_timestamp_switches_only_the_selected_window_in_node(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
const windowCatalog = {
  canonicalTimestamps: [0, 1, 2, 3, 4, 5, 6],
  windows: [
    {windowId: 'window-0', startIndex: 0},
    {windowId: 'window-1', startIndex: 1},
    {windowId: 'window-2', startIndex: 2},
  ],
};
const windowSections = ['window-0', 'window-1', 'window-2'].map(makeSection);
const graphViews = [];
const graphCards = [];
for (const [windowId, timestamps] of [
  ['window-0', [0, 1, 2, 3, 4]],
  ['window-1', [1, 2, 3, 4, 5]],
  ['window-2', [2, 3, 4, 5, 6]],
]) {
  for (const timestamp of timestamps) {
    const graphView = {data: [{meta: {kind: 'graph-nodes'}, customdata: [graphNode('n' + timestamp, 'dyn')]}]};
    graphViews.push(graphView);
    graphCards.push(makeCard(timestamp, graphView, windowId));
  }
}
const plotly = {Plots: {resize() {}}, restyle() {}};
const interactions = createDashboardInteractions({
  plotly, alluvialView, graphViews, graphCards, windowSections, windowCatalog,
});
interactions.attach();
const event = (sourceTimestamp) => ({
  kind: 'alluvial-event', eventGroupId: 'event-' + sourceTimestamp, eventType: 'split',
  sourceTimestamp, targetTimestamp: sourceTimestamp + 1,
  sourceCommunityIds: ['source'], targetCommunityIds: ['target'],
  dynamicCommunityIds: ['dyn'], transitionIds: [],
});
assert.strictEqual(interactions.select(event(0)), true);
assert.deepStrictEqual(windowSections.map((section) => section.hidden), [false, true, true]);
assert.strictEqual(interactions.select(event(3)), true);
assert.deepStrictEqual(windowSections.map((section) => section.hidden), [true, false, true]);
assert.strictEqual(interactions.select(event(6)), true);
assert.deepStrictEqual(windowSections.map((section) => section.hidden), [true, true, false]);
assert.strictEqual(graphCards.filter((card) => card.hidden === false).length, 5);
console.log('NODE_WINDOW_SELECTION_GREEN assertions=7');
""")

    def test_eventless_timestamp_and_community_clicks_select_manifest_windows(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
const canonicalTimestamps = Array.from({length: 10}, (_, index) => index);
const windows = Array.from({length: 6}, (_, startIndex) => ({
  windowId: 'window-' + startIndex, startIndex,
}));
const windowSections = windows.map((window) => makeSection(window.windowId));
const graphViews = [];
const graphCards = [];
for (const window of windows) {
  for (const timestamp of canonicalTimestamps.slice(window.startIndex, window.startIndex + 5)) {
    const graphView = {data: [{meta: {kind: 'graph-nodes'}, customdata: [
      graphNode('selected', 'selected-dynamic'), graphNode('other', 'other-dynamic'),
    ]}]};
    graphViews.push(graphView);
    graphCards.push(makeCard(timestamp, graphView, window.windowId));
  }
}
const updates = [];
const interactions = createDashboardInteractions({
  plotly: {Plots: {resize() {}}, restyle(view, update) { updates.push({view, update}); }},
  alluvialView, graphViews, graphCards, windowSections,
  windowCatalog: {canonicalTimestamps, windows},
});
interactions.attach();
assert.ok(windowSections.every((section) => section.hidden));
for (const [timestamp, expectedStartIndex] of [[0, 0], [4, 2], [9, 5]]) {
  const payload = {kind: 'alluvial-timestamp', timestamp};
  alluvialView.emit('plotly_click', {points: [{data: {meta: {kind: payload.kind}}, customdata: payload}]});
  assert.strictEqual(windowSections.findIndex((section) => !section.hidden), expectedStartIndex);
  assert.ok(graphCards.filter((card) => !card.hidden).every(
    (card) => card.dataset.windowId === 'window-' + expectedStartIndex,
  ));
  assert.strictEqual(graphCards.filter((card) => !card.hidden).length, 5);
  assert.strictEqual(interactions.getSelection().kind, 'alluvial-timestamp');
  assert.ok(graphCards.some((card) => !card.hidden && card.dataset.timestamp === String(timestamp)
    && card.getAttribute('aria-selected') === 'true'));
  assert.deepStrictEqual(updates.filter((update) => update.update['marker.opacity']).at(-1).update['marker.opacity'], [[1, 1]]);
}
const community = {kind: 'alluvial-community', timestamp: 4,
  communityId: 'community-selected', dynamicCommunityId: 'selected-dynamic'};
alluvialView.emit('plotly_click', {points: [{data: {meta: {kind: community.kind}}, customdata: community}]});
assert.strictEqual(windowSections.findIndex((section) => !section.hidden), 2);
assert.strictEqual(interactions.getSelection().communityId, community.communityId);
assert.deepStrictEqual(updates.findLast((update) => update.update['marker.opacity']
  && graphCards[graphViews.indexOf(update.view)].dataset.windowId === 'window-2'
  && graphCards[graphViews.indexOf(update.view)].dataset.timestamp === '4'
).update['marker.opacity'], [[1, 0.8]]);
alluvialView.emit('plotly_doubleclick');
assert.ok(windowSections.every((section) => section.hidden));
assert.strictEqual(interactions.getSelection(), null);
assert.strictEqual(interactions.select({kind: 'alluvial-timestamp', timestamp: 99}), false);
assert.ok(windowSections.every((section) => section.hidden));
console.log('NODE_EVENTLESS_TIMESTAMP_GREEN');
""")

    def test_short_timestamp_series_uses_its_only_window(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
const windowSections = [makeSection('only-window')];
const graphViews = [0, 1, 2].map(() => ({data: []}));
const graphCards = graphViews.map((view, timestamp) => makeCard(timestamp, view, 'only-window'));
const interactions = createDashboardInteractions({
  plotly: {Plots: {resize() {}}, restyle() {}}, alluvialView,
  graphViews, graphCards, windowSections,
  windowCatalog: {canonicalTimestamps: [0, 1, 2], windows: [{windowId: 'only-window', startIndex: 0}]},
});
assert.strictEqual(interactions.select({kind: 'alluvial-timestamp', timestamp: 2}), true);
assert.strictEqual(windowSections[0].hidden, false);
assert.strictEqual(graphCards[2].getAttribute('aria-selected'), 'true');
console.log('NODE_SHORT_SERIES_GREEN');
""")

    def test_all_event_types_highlight_without_rewriting_graph_coordinates_in_node(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
const graphViews = [0, 1].map((timestamp) => ({data: [
  {meta: {kind: 'graph-nodes'}, x: [timestamp], y: [timestamp + 10], customdata: [
    graphNode('participant-' + timestamp, 'participant-dynamic', ['event-all']),
    graphNode('unrelated-' + timestamp, 'unrelated-dynamic', []),
  ]},
  {meta: {kind: 'graph-community-envelope'}, x: [], y: [], customdata: []},
]}));
const graphCards = graphViews.map((view, timestamp) => makeCard(timestamp, view, 'window-0'));
const windowSections = [makeSection('window-0')];
const updates = [];
const plotly = {Plots: {resize() {}}, restyle(view, update, indices) { updates.push({view, update, indices}); }};
const interactions = createDashboardInteractions({
  plotly, alluvialView, graphViews, graphCards, windowSections,
  windowCatalog: {canonicalTimestamps: [0, 1], windows: [{windowId: 'window-0', startIndex: 0}]},
});
interactions.attach();
for (const [eventType, sourceCommunityIds, targetCommunityIds] of [
  ['split', ['source'], ['target-a', 'target-b']],
  ['merge', ['source-a', 'source-b'], ['target']],
  ['complex', ['source'], ['target']],
  ['birth', [], ['target']],
  ['death', ['source'], []],
]) {
  assert.strictEqual(interactions.select({
    kind: 'alluvial-event', eventGroupId: 'event-all', eventType,
    sourceTimestamp: 0, targetTimestamp: 1,
    sourceCommunityIds, targetCommunityIds,
    dynamicCommunityIds: ['participant-dynamic'], transitionIds: [],
  }), true);
  assert.strictEqual(windowSections[0].hidden, false);
  assert.deepStrictEqual(graphViews[0].data[0].x, [0]);
  assert.deepStrictEqual(graphViews[0].data[0].y, [10]);
  assert.deepStrictEqual(graphViews[1].data[0].x, [1]);
  assert.deepStrictEqual(graphViews[1].data[0].y, [11]);
  for (const [viewIndex, hasEventContext] of [[0, sourceCommunityIds.length > 0], [1, targetCommunityIds.length > 0]]) {
    const opacity = updates.findLast((call) => call.view === graphViews[viewIndex]
      && call.update['marker.opacity']).update['marker.opacity'];
    assert.deepStrictEqual(opacity, [[1, hasEventContext ? 0.8 : 1]]);
  }
}
assert.ok(updates.filter((call) => call.update['marker.opacity']).length >= 5);
console.log('NODE_ALL_EVENT_HIGHLIGHT_GREEN assertions=26');
""")

    def test_event_selection_centers_the_source_timestamp_card_in_node(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
const graphViews = [1, 2, 3, 4, 5].map((timestamp) => ({data: [
  {meta: {kind: 'graph-nodes'}, customdata: [graphNode('n' + timestamp, 'dyn')]},
]}));
const graphCards = graphViews.map((view, index) => makeCard(index + 1, view, 'window-1'));
const windowSections = [makeSection('window-0'), makeSection('window-1'), makeSection('window-2')];
const interactions = createDashboardInteractions({
  plotly: {Plots: {resize() {}}, restyle() {}},
  alluvialView, graphViews, graphCards, windowSections,
  windowCatalog: {
    canonicalTimestamps: [0, 1, 2, 3, 4, 5, 6],
    windows: [
      {windowId: 'window-0', startIndex: 0},
      {windowId: 'window-1', startIndex: 1},
      {windowId: 'window-2', startIndex: 2},
    ],
  },
});
assert.strictEqual(interactions.select({
  kind: 'alluvial-event', eventGroupId: 'event-3', eventType: 'split',
  sourceTimestamp: 3, targetTimestamp: 4,
  sourceCommunityIds: ['source'], targetCommunityIds: ['target'],
  dynamicCommunityIds: ['dyn'], transitionIds: [],
}), true);
assert.deepStrictEqual(graphCards.map((card) => card.scrollCalls.length), [0, 0, 1, 0, 0]);
assert.deepStrictEqual(graphCards[2].scrollCalls[0], {
  behavior: 'smooth', block: 'nearest', inline: 'center',
});
console.log('NODE_SOURCE_CARD_CENTER_GREEN assertions=3');
""")

    def test_clear_and_reselect_do_not_restyle_hidden_window_views_in_node(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
const graphViews = [];
const graphCards = [];
for (const [windowId, timestamps] of [['window-0', [0, 1]], ['window-1', [1, 2]]]) {
  for (const timestamp of timestamps) {
    const graphView = {data: [{meta: {kind: 'graph-nodes'}, customdata: [graphNode('n' + timestamp, 'dyn')]}]};
    graphViews.push(graphView);
    graphCards.push(makeCard(timestamp, graphView, windowId));
  }
}
const windowSections = [makeSection('window-0'), makeSection('window-1')];
const hiddenStatesDuringRestyle = [];
const plotly = {
  Plots: {resize() {}},
  restyle(view) { hiddenStatesDuringRestyle.push(graphCards[graphViews.indexOf(view)].hidden); },
};
const interactions = createDashboardInteractions({
  plotly, alluvialView, graphViews, graphCards, windowSections,
  windowCatalog: {
    canonicalTimestamps: [0, 1, 2, 3, 4, 5],
    windows: [{windowId: 'window-0', startIndex: 0}, {windowId: 'window-1', startIndex: 1}],
  },
});
interactions.attach();
const event = (sourceTimestamp) => ({
  kind: 'alluvial-event', eventGroupId: 'event-' + sourceTimestamp, eventType: 'split',
  sourceTimestamp, targetTimestamp: sourceTimestamp + 1,
  sourceCommunityIds: ['source'], targetCommunityIds: ['target'],
  dynamicCommunityIds: ['dyn'], transitionIds: [],
});
assert.strictEqual(interactions.select(event(0)), true);
interactions.clear();
assert.deepStrictEqual(windowSections.map((section) => section.hidden), [true, true]);
assert.strictEqual(interactions.select(event(3)), true);
assert.deepStrictEqual(windowSections.map((section) => section.hidden), [true, false]);
assert.ok(hiddenStatesDuringRestyle.every((hidden) => hidden === false));
console.log('NODE_CLEAR_RESELECT_GREEN assertions=6');
""")

    def test_alluvial_edge_mode_buttons_update_transition_visibility_in_node(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
alluvialView.data = [
  {meta: {kind: 'alluvial-transition'}, line: {color: 'rgba(169,169,169,0.95)'}, customdata: [{
    kind: 'alluvial-transition', transitionId: 'no-event', eventGroupIds: [],
    sourceTimestamp: 0, targetTimestamp: 1,
    sourceCommunityId: 'source-a', targetCommunityId: 'target-a',
    sourceDynamicCommunityId: 'dyn-a', targetDynamicCommunityId: 'dyn-a',
    hasEvent: false, sourceColor: '#2E91E5',
  }]},
  {meta: {kind: 'alluvial-transition'}, line: {color: 'rgba(169,169,169,0.95)'}, customdata: [{
    kind: 'alluvial-transition', transitionId: 'event', eventGroupIds: ['event-split'],
    sourceTimestamp: 0, targetTimestamp: 1,
    sourceCommunityId: 'source-b', targetCommunityId: 'target-b',
    sourceDynamicCommunityId: 'dyn-b', targetDynamicCommunityId: 'dyn-c',
    hasEvent: true, sourceColor: '#E15F99',
  }]},
  {meta: {kind: 'alluvial-event'}, customdata: []},
];
const allButton = makeEdgeModeButton('all');
const eventOnlyButton = makeEdgeModeButton('event-only');
const restyleCalls = [];
const plotly = {restyle(view, update, indices) { restyleCalls.push({view, update, indices}); }};
const interactions = createDashboardInteractions({
  plotly, alluvialView, graphViews: [], graphCards: [],
  edgeModeButtons: [allButton, eventOnlyButton],
});
assert.strictEqual(interactions.attach(), true);
assert.strictEqual(allButton.getAttribute('aria-pressed'), 'true');
assert.strictEqual(eventOnlyButton.getAttribute('aria-pressed'), 'false');
eventOnlyButton.click();
assert.strictEqual(allButton.getAttribute('aria-pressed'), 'false');
assert.strictEqual(eventOnlyButton.getAttribute('aria-pressed'), 'true');
assert.deepStrictEqual(restyleCalls.at(-1), {
  view: alluvialView,
  update: {'line.color': ['rgba(169,169,169,0.02)', 'rgba(169,169,169,0.95)']},
  indices: [0, 1],
});
assert.strictEqual(interactions.setEdgeMode('unknown'), false);
assert.strictEqual(eventOnlyButton.getAttribute('aria-pressed'), 'true');
allButton.click();
assert.strictEqual(allButton.getAttribute('aria-pressed'), 'true');
assert.strictEqual(eventOnlyButton.getAttribute('aria-pressed'), 'false');
assert.deepStrictEqual(restyleCalls.at(-1).update, {'line.color': ['rgba(169,169,169,0.95)', 'rgba(169,169,169,0.95)']});
interactions.destroy();
assert.strictEqual(allButton.handlers.size, 0);
assert.strictEqual(eventOnlyButton.handlers.size, 0);
console.log('NODE_EDGE_MODE_GREEN assertions=12');
""")

    def test_alluvial_community_selection_highlights_related_ribbons_in_node(self) -> None:
        self._run_node_assertions(r"""
const alluvialView = makeEmitter();
alluvialView.data = [
  {meta: {kind: 'alluvial-transition'}, line: {color: 'rgba(169,169,169,0.95)'}, customdata: [{
    kind: 'alluvial-transition', transitionId: 'outgoing', eventGroupIds: [],
    sourceTimestamp: 0, targetTimestamp: 1,
    sourceCommunityId: 'selected-community', targetCommunityId: 'target-community',
    sourceDynamicCommunityId: 'selected-dynamic', targetDynamicCommunityId: 'target-dynamic',
    hasEvent: false, sourceColor: '#2E91E5',
  }]},
  {meta: {kind: 'alluvial-transition'}, line: {color: 'rgba(169,169,169,0.95)'}, customdata: [{
    kind: 'alluvial-transition', transitionId: 'incoming', eventGroupIds: [],
    sourceTimestamp: -1, targetTimestamp: 0,
    sourceCommunityId: 'source-community', targetCommunityId: 'selected-community',
    sourceDynamicCommunityId: 'source-dynamic', targetDynamicCommunityId: 'selected-dynamic',
    hasEvent: false, sourceColor: '#E15F99',
  }]},
  {meta: {kind: 'alluvial-transition'}, line: {color: 'rgba(169,169,169,0.95)'}, customdata: [{
    kind: 'alluvial-transition', transitionId: 'unrelated', eventGroupIds: [],
    sourceTimestamp: 0, targetTimestamp: 1,
    sourceCommunityId: 'other-community', targetCommunityId: 'other-target',
    sourceDynamicCommunityId: 'other-dynamic', targetDynamicCommunityId: 'other-target-dynamic',
    hasEvent: false, sourceColor: '#1CA71C',
  }]},
];
const restyleCalls = [];
const interactions = createDashboardInteractions({
  plotly: {restyle(view, update, indices) { restyleCalls.push({view, update, indices}); }},
  alluvialView, graphViews: [], graphCards: [],
  windowCatalog: {canonicalTimestamps: [0, 1], windows: [{windowId: 'window-0', startIndex: 0}]},
});
interactions.attach();
assert.strictEqual(interactions.select({
  kind: 'alluvial-community', timestamp: 0,
  communityId: 'selected-community', dynamicCommunityId: 'selected-dynamic',
}), true);
assert.deepStrictEqual(restyleCalls.at(-1), {view: alluvialView, update: {'line.color': ['#2E91E5', '#E15F99', 'rgba(169,169,169,0.65)']}, indices: [0, 1, 2]});
interactions.clear();
assert.deepStrictEqual(restyleCalls.at(-1).update, {'line.color': ['rgba(169,169,169,0.95)', 'rgba(169,169,169,0.95)', 'rgba(169,169,169,0.95)']});
console.log('NODE_SELECTION_RIBBONS_GREEN assertions=4');
""")


if __name__ == "__main__":
    unittest.main()
