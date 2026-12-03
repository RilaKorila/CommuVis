def build_dashboard_interaction_script() -> str:
    """Generate linked highlighting JavaScript with a standalone API and automatic initialization."""
    return r'''
(() => {
  "use strict";
  const KNOWN_SELECTION_KINDS = new Set([
    "alluvial-transition", "alluvial-event", "alluvial-community", "alluvial-timestamp", "graph-nodes",
  ]);
  const isPlainObject = (value) => {
    if (value === null || typeof value !== "object" || Array.isArray(value)) return false;
    const prototype = Object.getPrototypeOf(value);
    return prototype === Object.prototype || prototype === null;
  };
  const isNonEmptyString = (value) => typeof value === "string" && value.length > 0;
  const isStringArray = (value) => Array.isArray(value) && value.every(isNonEmptyString);
  const isTimestamp = (value) => Number.isInteger(value);
  const isBoolean = (value) => typeof value === "boolean";
  const EDGE_MODE_ALL = "all";
  const EDGE_MODE_EVENT_ONLY = "event-only";
  const FILTERED_TRANSITION_COLOR = "rgba(169,169,169,0.02)";
  const UNRELATED_SELECTION_TRANSITION_COLOR = "rgba(169,169,169,0.65)";
  const UNRELATED_GRAPH_NODE_OPACITY = 0.8;
  const SUPPORTED_EDGE_MODES = new Set([EDGE_MODE_ALL, EDGE_MODE_EVENT_ONLY]);
  const cloneSelection = (selection) => selection === null
    ? null
    : JSON.parse(JSON.stringify(selection));

  const isWindowCatalog = (value) => isPlainObject(value)
    && Array.isArray(value.canonicalTimestamps)
    && value.canonicalTimestamps.every(isTimestamp)
    && Array.isArray(value.windows)
    && value.windows.every((window) => isPlainObject(window)
      && isNonEmptyString(window.windowId) && isTimestamp(window.startIndex));
  const selectWindowIdForFocusTimestamp = (windowCatalog, focusTimestamp) => {
    if (!isWindowCatalog(windowCatalog) || !isTimestamp(focusTimestamp)) return null;
    const focusIndex = windowCatalog.canonicalTimestamps.indexOf(focusTimestamp);
    if (focusIndex < 0) return null;
    const maximumStartIndex = Math.max(0, windowCatalog.canonicalTimestamps.length - 5);
    const selectedStartIndex = Math.min(Math.max(focusIndex - 2, 0), maximumStartIndex);
    const matchedWindows = windowCatalog.windows.filter(
      (window) => window.startIndex === selectedStartIndex,
    );
    return matchedWindows.length === 1 ? matchedWindows[0].windowId : null;
  };

  const normalizeSelection = (payload) => {
    if (!isPlainObject(payload) || !KNOWN_SELECTION_KINDS.has(payload.kind)) return null;
    if (payload.kind === "alluvial-timestamp") {
      if (!isTimestamp(payload.timestamp)) return null;
      return {
        kind: payload.kind,
        sourceTimestamp: payload.timestamp,
        contexts: [{timestamp: payload.timestamp, communityIds: [],
                    dynamicCommunityIds: [], eventGroupIds: []}],
      };
    }
    if (payload.kind === "alluvial-transition") {
      if (!isNonEmptyString(payload.transitionId)
          || !isStringArray(payload.eventGroupIds)
          || !isTimestamp(payload.sourceTimestamp)
          || !isTimestamp(payload.targetTimestamp)
          || !isNonEmptyString(payload.sourceCommunityId)
          || !isNonEmptyString(payload.targetCommunityId)
          || !isNonEmptyString(payload.sourceDynamicCommunityId)
          || !isNonEmptyString(payload.targetDynamicCommunityId)
          || !isBoolean(payload.hasEvent)
          || !isNonEmptyString(payload.sourceColor)) return null;
      return {
        kind: payload.kind,
        transitionId: payload.transitionId,
        transitionIds: [payload.transitionId],
        contexts: [
          {timestamp: payload.sourceTimestamp,
           communityIds: [payload.sourceCommunityId],
           dynamicCommunityIds: [payload.sourceDynamicCommunityId], eventGroupIds: []},
          {timestamp: payload.targetTimestamp,
           communityIds: [payload.targetCommunityId],
           dynamicCommunityIds: [payload.targetDynamicCommunityId], eventGroupIds: []},
        ],
      };
    }
    if (payload.kind === "alluvial-community") {
      if (!isTimestamp(payload.timestamp)
          || !isNonEmptyString(payload.communityId)
          || !isNonEmptyString(payload.dynamicCommunityId)) return null;
      const contexts = [{timestamp: payload.timestamp,
                         communityIds: [payload.communityId],
                         dynamicCommunityIds: [payload.dynamicCommunityId], eventGroupIds: []}];
      if (payload.linkedSourceCommunityIds !== undefined
          || payload.linkedSourceDynamicCommunityIds !== undefined
          || payload.linkedSourceTimestamp !== undefined) {
        if (!isTimestamp(payload.linkedSourceTimestamp)
            || !isStringArray(payload.linkedSourceCommunityIds)
            || !isStringArray(payload.linkedSourceDynamicCommunityIds)) return null;
        if (payload.linkedSourceCommunityIds.length > 0) {
          contexts.unshift({timestamp: payload.linkedSourceTimestamp,
                            communityIds: payload.linkedSourceCommunityIds.slice(),
                            dynamicCommunityIds: payload.linkedSourceDynamicCommunityIds.slice(),
                            eventGroupIds: []});
        }
      }
      if (payload.linkedTargetCommunityIds !== undefined
          || payload.linkedTargetDynamicCommunityIds !== undefined
          || payload.linkedTargetTimestamp !== undefined) {
        if (!isTimestamp(payload.linkedTargetTimestamp)
            || !isStringArray(payload.linkedTargetCommunityIds)
            || !isStringArray(payload.linkedTargetDynamicCommunityIds)) return null;
        if (payload.linkedTargetCommunityIds.length > 0) {
          contexts.push({timestamp: payload.linkedTargetTimestamp,
                         communityIds: payload.linkedTargetCommunityIds.slice(),
                         dynamicCommunityIds: payload.linkedTargetDynamicCommunityIds.slice(),
                         eventGroupIds: []});
        }
      }
      return {
        kind: payload.kind,
        communityId: payload.communityId,
        transitionIds: isStringArray(payload.transitionIds) ? payload.transitionIds.slice() : [],
        contexts,
      };
    }
    if (payload.kind === "graph-nodes") {
      if (!isTimestamp(payload.timestamp)
          || !isNonEmptyString(payload.nodeId)
          || !isNonEmptyString(payload.communityId)
          || !isNonEmptyString(payload.dynamicCommunityId)
          || !isStringArray(payload.eventGroupIds)) return null;
      return {
        kind: payload.kind,
        nodeId: payload.nodeId,
        contexts: [{timestamp: payload.timestamp,
                    communityIds: [payload.communityId],
                    dynamicCommunityIds: [payload.dynamicCommunityId],
                    eventGroupIds: payload.eventGroupIds.slice()}],
      };
    }
    if (!isNonEmptyString(payload.eventGroupId)
        || !isNonEmptyString(payload.eventType)
        || !isTimestamp(payload.sourceTimestamp)
        || !isTimestamp(payload.targetTimestamp)
        || !isStringArray(payload.sourceCommunityIds)
        || !isStringArray(payload.targetCommunityIds)
        || !isStringArray(payload.transitionIds)
        || !isStringArray(payload.dynamicCommunityIds)) return null;
    const contexts = [];
    if (payload.sourceCommunityIds.length > 0) {
      contexts.push({timestamp: payload.sourceTimestamp,
                     communityIds: payload.sourceCommunityIds.slice(),
                     dynamicCommunityIds: payload.dynamicCommunityIds.slice(),
                     eventGroupIds: [payload.eventGroupId]});
    }
    if (payload.targetCommunityIds.length > 0) {
      contexts.push({timestamp: payload.targetTimestamp,
                     communityIds: payload.targetCommunityIds.slice(),
                     dynamicCommunityIds: payload.dynamicCommunityIds.slice(),
                     eventGroupIds: [payload.eventGroupId]});
    }
    if (contexts.length === 0) return null;
    return {
      kind: payload.kind,
      eventGroupId: payload.eventGroupId,
      sourceTimestamp: payload.sourceTimestamp,
      transitionIds: payload.transitionIds.slice(),
      contexts,
    };
  };

  globalThis.createDashboardInteractions = ({plotly, alluvialView, graphViews, graphCards, windowSections, windowCatalog, edgeModeButtons}) => {
    const views = Array.from(graphViews || []);
    const cards = Array.from(graphCards || []);
    const sections = Array.from(windowSections || []);
    const buttons = Array.from(edgeModeButtons || []);
    const transitionBaselines = [];
    let selection = null;
    let edgeMode = EDGE_MODE_ALL;
    let attached = false;
    let selectedWindowId = null;

    const readTransitionBaselines = () => {
      transitionBaselines.length = 0;
      if (!alluvialView || !Array.isArray(alluvialView.data)) return;
      alluvialView.data.forEach((trace, traceIndex) => {
        if (!trace || !trace.meta || trace.meta.kind !== "alluvial-transition") return;
        const metadata = Array.isArray(trace.customdata) && isPlainObject(trace.customdata[0])
          ? trace.customdata[0] : null;
        const line = isPlainObject(trace.line) ? trace.line : {};
        transitionBaselines.push({
          traceIndex,
          metadata,
          color: isNonEmptyString(line.color) ? line.color : "rgba(169,169,169,0.95)",
        });
      });
    };

    const updateEdgeModeButtons = () => {
      buttons.forEach((button) => {
        if (!button || !button.dataset || typeof button.setAttribute !== "function") return;
        button.setAttribute(
          "aria-pressed",
          button.dataset.alluvialEdgeMode === edgeMode ? "true" : "false",
        );
      });
    };

    const graphNodeTrace = (graphView) => {
      if (!graphView || !Array.isArray(graphView.data)) return null;
      const nodeTraceIndex = graphView.data.findIndex(
        (trace) => trace && trace.meta && trace.meta.kind === "graph-nodes",
      );
      if (nodeTraceIndex < 0) return null;
      return {nodeTraceIndex, trace: graphView.data[nodeTraceIndex]};
    };
    const graphEnvelopeTrace = (graphView) => {
      if (!graphView || !Array.isArray(graphView.data)) return null;
      const envelopeTraceIndex = graphView.data.findIndex(
        (trace) => trace && trace.meta && trace.meta.kind === "graph-community-envelope",
      );
      if (envelopeTraceIndex < 0) return null;
      return {envelopeTraceIndex, trace: graphView.data[envelopeTraceIndex]};
    };
    const graphCardForView = (graphView, viewIndex) => cards.find(
      (card) => card && typeof card.contains === "function" && card.contains(graphView),
    ) || cards[viewIndex] || null;
    const timestampForCard = (card) => {
      if (!card || !card.dataset) return null;
      const timestamp = Number(card.dataset.timestamp);
      return Number.isInteger(timestamp) ? timestamp : null;
    };
    const windowIdForCard = (card) => card && card.dataset && isNonEmptyString(card.dataset.windowId)
      ? card.dataset.windowId : null;
    const windowIdForSection = (section) => section && section.dataset
      && isNonEmptyString(section.dataset.windowId) ? section.dataset.windowId : null;
    const validGraphNodePayload = (payload) => isPlainObject(payload)
      && payload.kind === "graph-nodes"
      && isNonEmptyString(payload.nodeId)
      && isNonEmptyString(payload.communityId)
      && isNonEmptyString(payload.dynamicCommunityId)
      && isStringArray(payload.eventGroupIds);

    const axisRange = (axis) => {
      if (!axis || !Array.isArray(axis.range) || axis.range.length < 2) return null;
      const start = Number(axis.range[0]);
      const end = Number(axis.range[1]);
      if (!Number.isFinite(start) || !Number.isFinite(end) || start === end) return null;
      return [start, end];
    };
    const plotScale = (graphView) => {
      const layout = graphView && graphView._fullLayout ? graphView._fullLayout : null;
      if (!layout) return null;
      const xRange = axisRange(layout.xaxis);
      const yRange = axisRange(layout.yaxis);
      if (xRange === null || yRange === null) return null;
      const margin = isPlainObject(layout.margin) ? layout.margin : {};
      const plotWidth = Number(layout.width) - Number(margin.l || 0) - Number(margin.r || 0);
      const plotHeight = Number(layout.height) - Number(margin.t || 0) - Number(margin.b || 0);
      if (!Number.isFinite(plotWidth) || !Number.isFinite(plotHeight) || plotWidth <= 0 || plotHeight <= 0) return null;
      return Math.min(plotWidth / Math.abs(xRange[1] - xRange[0]), plotHeight / Math.abs(yRange[1] - yRange[0]));
    };
    const communityEnvelopePoints = (nodeTrace, context, graphView) => {
      if (context === null || !Array.isArray(nodeTrace.x) || !Array.isArray(nodeTrace.y)
          || !Array.isArray(nodeTrace.customdata)) {
        return {x: [], y: [], sizes: [], customdata: []};
      }
      const coordinatesByCommunityId = new Map();
      nodeTrace.customdata.forEach((metadata, index) => {
        if (!validGraphNodePayload(metadata) || !context.communityIds.includes(metadata.communityId)) return;
        const x = Number(nodeTrace.x[index]);
        const y = Number(nodeTrace.y[index]);
        if (!Number.isFinite(x) || !Number.isFinite(y)) return;
        if (!coordinatesByCommunityId.has(metadata.communityId)) {
          coordinatesByCommunityId.set(metadata.communityId, []);
        }
        coordinatesByCommunityId.get(metadata.communityId).push({x, y});
      });
      const scale = plotScale(graphView) || 24;
      const points = {x: [], y: [], sizes: [], customdata: []};
      coordinatesByCommunityId.forEach((coordinates, communityId) => {
        if (coordinates.length === 0) return;
        const centerX = coordinates.reduce((total, coordinate) => total + coordinate.x, 0) / coordinates.length;
        const centerY = coordinates.reduce((total, coordinate) => total + coordinate.y, 0) / coordinates.length;
        const radius = coordinates.reduce((maximum, coordinate) => Math.max(
          maximum,
          Math.hypot(coordinate.x - centerX, coordinate.y - centerY),
        ), 0);
        points.x.push(centerX);
        points.y.push(centerY);
        points.sizes.push(Math.max(28, radius * scale * 2 + 24));
        points.customdata.push({communityId, timestamp: context.timestamp});
      });
      return points;
    };

    const resizeVisibleGraphViews = () => {
      if (!plotly || !plotly.Plots || typeof plotly.Plots.resize !== "function") return;
      views.forEach((graphView, viewIndex) => {
        const card = graphCardForView(graphView, viewIndex);
        if (card && card.hidden === false) plotly.Plots.resize(graphView);
      });
    };

    const centerSelectedSourceCard = () => {
      if (selection === null || !isTimestamp(selection.sourceTimestamp)) return;
      const sourceCard = cards.find((card) => card && card.hidden === false
        && timestampForCard(card) === selection.sourceTimestamp);
      if (!sourceCard || typeof sourceCard.scrollIntoView !== "function") return;
      sourceCard.scrollIntoView({behavior: "smooth", block: "nearest", inline: "center"});
    };

    const applySectionState = () => {
      sections.forEach((section) => {
        if (!section) return;
        section.hidden = selectedWindowId === null || windowIdForSection(section) !== selectedWindowId;
      });
      cards.forEach((card) => {
        if (!card || !card.classList) return;
        card.hidden = selectedWindowId === null || windowIdForCard(card) !== selectedWindowId;
        card.classList.remove("graph-card--selected-context");
        if (typeof card.removeAttribute === "function") card.removeAttribute("aria-selected");
      });
      if (selection === null) return;
      const selectedTimestamps = new Set(selection.contexts.map((context) => context.timestamp));
      cards.forEach((card) => {
        if (!card || !card.classList || card.hidden
            || !selectedTimestamps.has(timestampForCard(card))) return;
        card.classList.add("graph-card--selected-context");
        if (typeof card.setAttribute === "function") card.setAttribute("aria-selected", "true");
      });
    };

    const applyGraphStyles = () => {
      applySectionState();
      resizeVisibleGraphViews();
      views.forEach((graphView, viewIndex) => {
        const card = graphCardForView(graphView, viewIndex);
        const timestamp = timestampForCard(card);
        if (!card || card.hidden) return;
        const found = graphNodeTrace(graphView);
        if (!found || !Array.isArray(found.trace.customdata)
            || !plotly || typeof plotly.restyle !== "function") return;
        const envelope = graphEnvelopeTrace(graphView);
        const context = selection === null || selection.kind === "alluvial-timestamp"
          ? null
          : selection.contexts.find((candidate) => candidate.timestamp === timestamp) || null;
        const markerOpacity = found.trace.customdata.map((metadata) => {
          if (context === null || !validGraphNodePayload(metadata)) return 1.0;
          const identityMatches = context.dynamicCommunityIds.includes(metadata.dynamicCommunityId);
          const eventMatches = metadata.eventGroupIds.some(
            (eventGroupId) => context.eventGroupIds.includes(eventGroupId),
          );
          const communityMatches = context.communityIds.includes(metadata.communityId);
          return communityMatches || identityMatches || eventMatches ? 1.0 : UNRELATED_GRAPH_NODE_OPACITY;
        });
        plotly.restyle(
          graphView, {"marker.opacity": [markerOpacity]}, [found.nodeTraceIndex],
        );
        if (envelope !== null) {
          const envelopePoints = communityEnvelopePoints(found.trace, context, graphView);
          plotly.restyle(
            graphView,
            {x: [envelopePoints.x], y: [envelopePoints.y],
             "marker.size": [envelopePoints.sizes], customdata: [envelopePoints.customdata]},
            [envelope.envelopeTraceIndex],
          );
        }
      });
      centerSelectedSourceCard();
    };

    const transitionVisibleInEdgeMode = (baseline) => {
      if (edgeMode !== EDGE_MODE_EVENT_ONLY) return true;
      return baseline.metadata && baseline.metadata.hasEvent === true;
    };

    const transitionMatchesSelection = (metadata) => {
      if (selection === null || !metadata) return false;
      if (isStringArray(selection.transitionIds) && selection.transitionIds.length > 0) {
        return selection.transitionIds.includes(metadata.transitionId);
      }
      return selection.contexts.some((context) => (
        (context.timestamp === metadata.sourceTimestamp
          && context.communityIds.includes(metadata.sourceCommunityId))
        || (context.timestamp === metadata.targetTimestamp
          && context.communityIds.includes(metadata.targetCommunityId))
      ));
    };

    const transitionColorForCurrentState = (baseline) => {
      if (!transitionVisibleInEdgeMode(baseline)) {
        return FILTERED_TRANSITION_COLOR;
      }
      if (selection !== null && selection.kind !== "alluvial-timestamp") {
        if (transitionMatchesSelection(baseline.metadata)) {
          return baseline.metadata && isNonEmptyString(baseline.metadata.sourceColor)
            ? baseline.metadata.sourceColor
            : baseline.color;
        }
        return UNRELATED_SELECTION_TRANSITION_COLOR;
      }
      return baseline.color;
    };

    const applyAlluvialStyles = () => {
      if (!plotly || typeof plotly.restyle !== "function") return;
      const traceIndices = [];
      const lineColors = [];
      transitionBaselines.forEach((baseline) => {
        traceIndices.push(baseline.traceIndex);
        lineColors.push(transitionColorForCurrentState(baseline));
      });
      if (traceIndices.length > 0) {
        plotly.restyle(alluvialView, {"line.color": lineColors}, traceIndices);
      }
    };

    const setEdgeMode = (nextMode) => {
      if (!SUPPORTED_EDGE_MODES.has(nextMode)) return false;
      edgeMode = nextMode;
      updateEdgeModeButtons();
      applyAlluvialStyles();
      return true;
    };

    const handleEdgeModeButtonClick = (event) => {
      const button = event && event.currentTarget;
      if (!button || !button.dataset) return;
      setEdgeMode(button.dataset.alluvialEdgeMode);
    };

    const clear = () => {
      selection = null;
      selectedWindowId = null;
      applyGraphStyles();
      applyAlluvialStyles();
    };
    const select = (payload) => {
      const normalized = normalizeSelection(payload);
      if (normalized === null) return false;
      if (normalized.kind === "alluvial-event"
          || normalized.kind === "alluvial-community"
          || normalized.kind === "alluvial-timestamp") {
        const focusTimestamp = normalized.kind === "alluvial-community"
          ? payload.timestamp : normalized.sourceTimestamp;
        const windowId = selectWindowIdForFocusTimestamp(
          windowCatalog, focusTimestamp,
        );
        if (windowId === null) return false;
        selectedWindowId = windowId;
      } else if (isNonEmptyString(payload.windowId)) {
        selectedWindowId = payload.windowId;
      }
      selection = normalized;
      applyGraphStyles();
      applyAlluvialStyles();
      return true;
    };
    const handlePlotlyClick = (eventData) => {
      const points = isPlainObject(eventData) && Array.isArray(eventData.points)
        ? eventData.points : null;
      if (points === null || points.length === 0) {
        clear();
        return;
      }
      const point = points[0];
      if (!isPlainObject(point) || !isPlainObject(point.data)
          || !isPlainObject(point.data.meta) || !isPlainObject(point.customdata)) return;
      if (point.data.meta.kind !== point.customdata.kind) return;
      select(point.customdata);
    };
    const payloadWithGraphTimestamp = (payload, graphView) => {
      const card = graphCardForView(graphView, views.indexOf(graphView));
      const timestamp = timestampForCard(card);
      if (timestamp === null || !validGraphNodePayload(payload)) return null;
      const windowId = windowIdForCard(card);
      return windowId === null ? null : {...payload, timestamp, windowId};
    };
    const handleGraphPlotlyClick = (graphView) => (eventData) => {
      const points = isPlainObject(eventData) && Array.isArray(eventData.points)
        ? eventData.points : null;
      if (points === null || points.length === 0) {
        clear();
        return;
      }
      const point = points[0];
      if (!isPlainObject(point) || !isPlainObject(point.data)
          || !isPlainObject(point.data.meta) || !isPlainObject(point.customdata)) return;
      if (point.data.meta.kind !== "graph-nodes" || point.customdata.kind !== "graph-nodes") return;
      const payload = payloadWithGraphTimestamp(point.customdata, graphView);
      if (payload !== null) select(payload);
    };
    const handlePlotlyDoubleClick = () => clear();
    const graphClickHandlers = new Map();
    const attach = () => {
      if (attached || !alluvialView || typeof alluvialView.on !== "function") return false;
      readTransitionBaselines();
      updateEdgeModeButtons();
      alluvialView.on("plotly_click", handlePlotlyClick);
      alluvialView.on("plotly_doubleclick", handlePlotlyDoubleClick);
      views.forEach((graphView) => {
        if (!graphView || typeof graphView.on !== "function") return;
        const graphClickHandler = handleGraphPlotlyClick(graphView);
        graphClickHandlers.set(graphView, graphClickHandler);
        graphView.on("plotly_click", graphClickHandler);
        graphView.on("plotly_doubleclick", handlePlotlyDoubleClick);
      });
      buttons.forEach((button) => {
        if (!button || typeof button.addEventListener !== "function") return;
        button.addEventListener("click", handleEdgeModeButtonClick);
      });
      attached = true;
      return true;
    };
    const destroy = () => {
      if (!attached) return;
      const remove = typeof alluvialView.removeListener === "function"
        ? alluvialView.removeListener.bind(alluvialView)
        : (typeof alluvialView.off === "function" ? alluvialView.off.bind(alluvialView) : null);
      if (remove) {
        remove("plotly_click", handlePlotlyClick);
        remove("plotly_doubleclick", handlePlotlyDoubleClick);
      }
      views.forEach((graphView) => {
        const graphClickHandler = graphClickHandlers.get(graphView);
        const removeGraphListener = graphView && typeof graphView.removeListener === "function"
          ? graphView.removeListener.bind(graphView)
          : (graphView && typeof graphView.off === "function" ? graphView.off.bind(graphView) : null);
        if (removeGraphListener && graphClickHandler) {
          removeGraphListener("plotly_click", graphClickHandler);
          removeGraphListener("plotly_doubleclick", handlePlotlyDoubleClick);
        }
      });
      graphClickHandlers.clear();
      buttons.forEach((button) => {
        if (!button || typeof button.removeEventListener !== "function") return;
        button.removeEventListener("click", handleEdgeModeButtonClick);
      });
      attached = false;
    };
    const getSelection = () => cloneSelection(selection);
    return {attach, select, clear, destroy, getSelection, setEdgeMode};
  };

  const initializeDashboardInteractions = () => {
    const alluvialView = document.getElementById("alluvial-view");
    if (!alluvialView || typeof alluvialView.on !== "function" || !globalThis.Plotly) return;
    const graphViews = Array.from(document.querySelectorAll('[id^="graph-view-"]'));
    const graphCards = Array.from(document.querySelectorAll(".graph-card"));
    const windowSections = Array.from(document.querySelectorAll(".dashboard-window-section"));
    const edgeModeButtons = Array.from(document.querySelectorAll("[data-alluvial-edge-mode]"));
    const payloadElement = document.getElementById("dashboard-event-window-payload");
    let windowCatalog = null;
    try {
      windowCatalog = payloadElement ? JSON.parse(payloadElement.textContent) : null;
    } catch (_) {
      return;
    }
    globalThis.dashboardInteractions = globalThis.createDashboardInteractions({
      plotly: globalThis.Plotly, alluvialView, graphViews, graphCards, windowSections,
      windowCatalog, edgeModeButtons,
    });
    globalThis.dashboardInteractions.attach();
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeDashboardInteractions, {once: true});
  } else {
    initializeDashboardInteractions();
  }
})();
'''.strip()
