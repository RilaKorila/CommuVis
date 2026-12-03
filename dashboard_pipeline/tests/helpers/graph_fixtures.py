from copy import deepcopy


def canonical_graph() -> dict:
    """Return a minimal valid canonical graph that each test can freely modify."""
    return {
        "timestamps": [0, 1],
        "communities": [
            {"timestamp": 0, "communityId": "c0", "dynamicCommunityId": "dyn-0", "nodeIds": ["n1", "n2"], "size": 2},
            {"timestamp": 1, "communityId": "c1", "dynamicCommunityId": "dyn-0", "nodeIds": ["n1", "n2"], "size": 2},
        ],
        "transitions": [
            {
                "transitionId": "transition:0:c0->1:c1",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityId": "c0",
                "targetCommunityId": "c1",
                "overlapCount": 2,
                "sourceInclusion": 1.0,
                "targetInclusion": 1.0,
                "jaccard": 1.0,
                "nodeIds": ["n1", "n2"],
                "eventGroupIds": [],
            }
        ],
        "events": [],
        "metadata": {
            "communityIdScope": "timestamp-local",
            "dynamicCommunityIdAvailable": True,
            "eventClassificationBasis": "accepted_transition_edges",
            "birthDeathSemantics": "no_accepted_edge_after_transition_policy",
            "transitionEdgePolicy": {
                "minOverlapCount": 1,
                "minDirectionalInclusion": 0.0,
                "directionalInclusionMode": "source_or_target",
                "minJaccard": None,
                "jaccardMode": "confidence_only",
            },
        },
    }


def copied_graph() -> dict:
    return deepcopy(canonical_graph())


def split_graph() -> dict:
    """Return a valid canonical graph with a one-to-two split."""
    graph = canonical_graph()
    graph["communities"] = [
        {"timestamp": 0, "communityId": "c0", "dynamicCommunityId": "dyn-0", "nodeIds": ["n1", "n2"], "size": 2},
        {"timestamp": 1, "communityId": "c1", "dynamicCommunityId": "dyn-0", "nodeIds": ["n1"], "size": 1},
        {"timestamp": 1, "communityId": "c2", "dynamicCommunityId": "dyn-1", "nodeIds": ["n2"], "size": 1},
    ]
    graph["transitions"] = [
        {
            "transitionId": f"transition:0:c0->1:c{index}", "sourceTimestamp": 0, "targetTimestamp": 1,
            "sourceCommunityId": "c0", "targetCommunityId": f"c{index}", "overlapCount": 1,
            "sourceInclusion": .5, "targetInclusion": 1.0, "jaccard": .5, "nodeIds": [node_id],
            "eventGroupIds": ["event:0:c0:split"],
        }
        for index, node_id in ((1, "n1"), (2, "n2"))
    ]
    graph["events"] = [{
        "eventGroupId": "event:0:c0:split", "eventType": "split", "sourceTimestamp": 0,
        "targetTimestamp": 1, "sourceCommunityIds": ["c0"], "targetCommunityIds": ["c1", "c2"],
        "transitionIds": ["transition:0:c0->1:c1", "transition:0:c0->1:c2"], "flowCount": 2,
    }]
    return graph


def filtered_birth_death_graph() -> dict:
    """Return a birth and death fixture in which the policy excludes an edge despite shared nodes."""
    graph = canonical_graph()
    graph["communities"] = [
        {"timestamp": 0, "communityId": "old", "dynamicCommunityId": "dyn-old", "nodeIds": ["shared", "old-only"], "size": 2},
        {"timestamp": 1, "communityId": "new", "dynamicCommunityId": "dyn-new", "nodeIds": ["shared", "new-only"], "size": 2},
    ]
    graph["transitions"] = []
    graph["events"] = [
        {
            "eventGroupId": "event-death", "eventType": "death", "sourceTimestamp": 0,
            "targetTimestamp": 1, "sourceCommunityIds": ["old"], "targetCommunityIds": [],
            "transitionIds": [], "flowCount": 0,
        },
        {
            "eventGroupId": "event-birth", "eventType": "birth", "sourceTimestamp": 0,
            "targetTimestamp": 1, "sourceCommunityIds": [], "targetCommunityIds": ["new"],
            "transitionIds": [], "flowCount": 0,
        },
    ]
    graph["metadata"]["transitionEdgePolicy"] = {
        "minOverlapCount": 2,
        "minDirectionalInclusion": 0.1,
        "directionalInclusionMode": "source_or_target",
        "minJaccard": None,
        "jaccardMode": "confidence_only",
    }
    return graph


def feasibility_fixture() -> tuple[dict, dict[int, dict]]:
    """Return the canonical graph and projection used by the event-centered split tests."""
    communities = []
    for timestamp, rows in {
        0: [
            ("A", "dyn-a", ["a1", "a2", "a3", "a4"]),
            ("X0", "dyn-x", ["x0"]),
            ("Y0", "dyn-y", ["y0"]),
            ("Z0", "dyn-z", ["z0"]),
        ],
        1: [
            ("B", "dyn-a", ["a1", "a2"]),
            ("C", "dyn-c", ["a3", "a4"]),
            ("X1", "dyn-x", ["x1"]),
            ("Y1", "dyn-y", ["y1"]),
            ("Q1", "dyn-q", ["q1"]),
        ],
    }.items():
        communities.extend(
            {
                "timestamp": timestamp,
                "communityId": community_id,
                "dynamicCommunityId": dynamic_community_id,
                "nodeIds": node_ids,
                "size": len(node_ids),
            }
            for community_id, dynamic_community_id, node_ids in rows
        )
    graph = {
        "timestamps": [0, 1],
        "communities": communities,
        "transitions": [
            {
                "transitionId": "a-b",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityId": "A",
                "targetCommunityId": "B",
                "overlapCount": 2,
                "sourceInclusion": .5,
                "targetInclusion": 1.0,
                "jaccard": .5,
                "nodeIds": ["a1", "a2"],
                "eventGroupIds": ["split-a"],
            },
            {
                "transitionId": "a-c",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityId": "A",
                "targetCommunityId": "C",
                "overlapCount": 2,
                "sourceInclusion": .5,
                "targetInclusion": 1.0,
                "jaccard": .5,
                "nodeIds": ["a3", "a4"],
                "eventGroupIds": ["split-a"],
            },
        ],
        "events": [
            {
                "eventGroupId": "split-a",
                "eventType": "split",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityIds": ["A"],
                "targetCommunityIds": ["B", "C"],
                "transitionIds": ["a-b", "a-c"],
                "flowCount": 4,
            }
        ],
        "metadata": {},
    }

    def projection(
        timestamp: int,
        community_nodes: dict[str, list[str]],
        edges: list[tuple[str, str]],
    ) -> dict:
        nodes = []
        for community_index, (community_id, node_ids) in enumerate(community_nodes.items()):
            dynamic_community_id = next(
                item["dynamicCommunityId"]
                for item in communities
                if item["timestamp"] == timestamp and item["communityId"] == community_id
            )
            nodes.extend(
                {
                    "id": node_id,
                    "x": community_index * 10 + index,
                    "y": community_index,
                    "metanodeId": community_id,
                    "communityId": community_id,
                    "dynamicCommunityId": dynamic_community_id,
                    "eventGroupIds": [],
                }
                for index, node_id in enumerate(node_ids)
            )
        return {
            "nodes": nodes,
            "links": [
                {"id": f"e{index}", "source": source, "target": target}
                for index, (source, target) in enumerate(edges)
            ],
        }

    projections = {
        0: projection(
            0,
            {
                "A": ["a1", "a2", "a3", "a4"],
                "X0": ["x0"],
                "Y0": ["y0"],
                "Z0": ["z0"],
            },
            [("a1", "x0"), ("a2", "y0"), ("a3", "z0"), ("x0", "y0")],
        ),
        1: projection(
            1,
            {
                "B": ["a1", "a2"],
                "C": ["a3", "a4"],
                "X1": ["x1"],
                "Y1": ["y1"],
                "Q1": ["q1"],
            },
            [("a1", "x1"), ("a3", "y1"), ("a4", "q1"), ("a2", "a3"), ("x1", "y1")],
        ),
    }
    return graph, projections
