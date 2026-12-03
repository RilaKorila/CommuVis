import json
import unittest

from dashboard_pipeline.dashboard.dashboard_window_catalog import (
    BoneModeSerializedName,
    WindowCatalogEntry,
    WindowLayoutCatalog,
)
from dashboard_pipeline.dashboard.visualize_dashboard import _build_event_window_payload, _serialize_event_window_payload


class DashboardEventWindowPayloadTest(unittest.TestCase):
    def test_preserves_all_event_types_without_contained_event_mapping(self) -> None:
        payload = _build_event_window_payload(
            {
                "timestamps": [10, 20],
                "events": [
                    _event("split", ["source"], ["target-a", "target-b"]),
                    _event("merge", ["source-a", "source-b"], ["target"]),
                    _event("birth", [], ["born"]),
                    _event("death", ["lost"], []),
                    _event("complex", ["source"], ["target"]),
                ],
            },
            _catalog(),
        )

        self.assertEqual(payload["canonicalTimestamps"], [10, 20])
        self.assertEqual(
            [event["eventType"] for event in payload["events"]],
            ["split", "merge", "birth", "death", "complex"],
        )
        self.assertEqual(payload["events"][2]["sourceCommunityIds"], [])
        self.assertEqual(payload["events"][3]["targetCommunityIds"], [])
        self.assertEqual(payload["windows"], [{"windowId": "window-0", "startIndex": 0}])
        self.assertNotIn("containedEventGroupIds", json.dumps(payload))

    def test_serializes_json_without_closing_script_injection(self) -> None:
        serialized = _serialize_event_window_payload(
            {"events": [{"eventGroupId": "event-</script>&日本語"}]}
        )

        self.assertNotIn("</script>", serialized)
        self.assertNotIn("&", serialized)
        self.assertEqual(
            json.loads(serialized)["events"][0]["eventGroupId"],
            "event-</script>&日本語",
        )


def _event(
    event_type: str,
    source_community_ids: list[str],
    target_community_ids: list[str],
) -> dict:
    return {
        "eventGroupId": f"event-{event_type}",
        "eventType": event_type,
        "sourceTimestamp": 10,
        "targetTimestamp": 20,
        "sourceCommunityIds": source_community_ids,
        "targetCommunityIds": target_community_ids,
        "transitionIds": [f"transition-{event_type}"],
    }


def _catalog() -> WindowLayoutCatalog:
    overview = BoneModeSerializedName("overview")
    return WindowLayoutCatalog(
        bone_mode_serialized_names=(overview,),
        windows=(
            WindowCatalogEntry(
                window_id="window-0",
                start_index=0,
                timestamps=(10, 20),
                contained_event_group_ids=("event-split",),
                layout_paths={overview: "windows/window-0/overview"},
            ),
        ),
    )


if __name__ == "__main__":
    unittest.main()
