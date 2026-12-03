import unittest

from dashboard_pipeline.graph.transition_view_model import (
    CommunityKey,
    build_initial_timestamp_identity_order,
    build_transition_view_model,
)
from dashboard_pipeline.tests.helpers.graph_fixtures import split_graph


class TransitionViewModelTest(unittest.TestCase):
    def test_canonical_json_is_converted_to_typed_model_once(self) -> None:
        model = build_transition_view_model(split_graph())
        self.assertEqual(model.timestamps, (0, 1))
        self.assertEqual(model.communities[CommunityKey(0, "c0")].dynamic_community_id, "dyn-0")
        self.assertEqual(model.transitions[0].event_group_ids, ("event:0:c0:split",))
        self.assertEqual(model.events[0].event_type, "split")
        self.assertEqual(len(model.identity_colors), 2)

    def test_identity_colors_follow_event_aware_order_then_first_appearance(self) -> None:
        graph = split_graph()
        graph["timestamps"] = [0, 1]
        graph["communities"] = [
            {"timestamp": 0, "communityId": "c0-top", "dynamicCommunityId": "dyn-top", "nodeIds": ["a"], "size": 1},
            {"timestamp": 0, "communityId": "c0-bottom", "dynamicCommunityId": "dyn-bottom", "nodeIds": ["b"], "size": 1},
            {"timestamp": 1, "communityId": "c1-bottom", "dynamicCommunityId": "dyn-bottom", "nodeIds": ["b"], "size": 1},
            {"timestamp": 1, "communityId": "c1-new", "dynamicCommunityId": "dyn-new", "nodeIds": ["c"], "size": 1},
            {"timestamp": 1, "communityId": "c1-top", "dynamicCommunityId": "dyn-top", "nodeIds": ["a"], "size": 1},
        ]
        graph["transitions"] = [
            {
                "transitionId": "transition:0:c0-top->1:c1-top",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityId": "c0-top",
                "targetCommunityId": "c1-top",
                "overlapCount": 1,
                "sourceInclusion": 1.0,
                "targetInclusion": 1.0,
                "jaccard": 1.0,
                "nodeIds": ["a"],
                "eventGroupIds": [],
            },
            {
                "transitionId": "transition:0:c0-bottom->1:c1-bottom",
                "sourceTimestamp": 0,
                "targetTimestamp": 1,
                "sourceCommunityId": "c0-bottom",
                "targetCommunityId": "c1-bottom",
                "overlapCount": 1,
                "sourceInclusion": 1.0,
                "targetInclusion": 1.0,
                "jaccard": 1.0,
                "nodeIds": ["b"],
                "eventGroupIds": [],
            },
        ]
        graph["events"] = []

        model = build_transition_view_model(graph)

        self.assertEqual(
            build_initial_timestamp_identity_order(model),
            ("dyn-bottom", "dyn-top", "dyn-new"),
        )
        self.assertEqual(list(model.identity_colors), ["dyn-bottom", "dyn-top", "dyn-new"])
        self.assertEqual(model.identity_colors["dyn-bottom"], "#2563EB")
        self.assertEqual(model.identity_colors["dyn-top"], "#8CB234")
        self.assertEqual(model.identity_colors["dyn-new"], "#7C3AED")


if __name__ == "__main__":
    unittest.main()
