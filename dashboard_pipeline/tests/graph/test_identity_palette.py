import random
import unittest

from dashboard_pipeline.graph.identity_palette import (
    DARK24,
    MAX_IDENTITY_COLORS,
    build_identity_color_map,
    build_ordered_identity_gradient_color_map,
)


class IdentityPaletteTest(unittest.TestCase):
    def assert_unique_mapping(self, identity_count: int) -> None:
        identities = [f"dyn-{index:04d}" for index in range(identity_count)]
        mapping = build_identity_color_map(identities)
        self.assertEqual(set(mapping), set(identities))
        self.assertEqual(len(set(mapping.values())), identity_count)

    def test_first_twenty_four_colors_preserve_dark24(self) -> None:
        identities = [f"dyn-{index:04d}" for index in range(24)]
        mapping = build_identity_color_map(reversed(identities))
        self.assertEqual(list(mapping.values()), list(DARK24))

    def test_102_identities_have_no_exact_color_collision(self) -> None:
        self.assert_unique_mapping(102)

    def test_120_identities_have_no_exact_color_collision(self) -> None:
        self.assert_unique_mapping(120)

    def test_500_identities_have_no_exact_color_collision(self) -> None:
        self.assert_unique_mapping(500)

    def test_supported_maximum_has_no_exact_color_collision(self) -> None:
        self.assert_unique_mapping(MAX_IDENTITY_COLORS)

    def test_shuffle_and_duplicates_do_not_change_mapping(self) -> None:
        identities = [f"opaque/{index:04d}" for index in range(500)]
        shuffled_with_duplicates = identities + identities[::3] + identities[::11]
        random.Random(20260802).shuffle(shuffled_with_duplicates)
        self.assertEqual(
            build_identity_color_map(identities),
            build_identity_color_map(shuffled_with_duplicates),
        )

    def test_blank_identity_is_rejected(self) -> None:
        for blank_identity in ("", " ", "\t", "\n"):
            with self.subTest(blank_identity=repr(blank_identity)):
                with self.assertRaisesRegex(ValueError, "空白"):
                    build_identity_color_map(["dyn-valid", blank_identity])

    def test_more_than_supported_maximum_fails_fast(self) -> None:
        identities = [f"dyn-{index:04d}" for index in range(MAX_IDENTITY_COLORS + 1)]
        with self.assertRaisesRegex(ValueError, "4096"):
            build_identity_color_map(identities)

    def test_streaming_limit_stops_at_4097th_distinct_identity(self) -> None:
        def identities():
            for index in range(MAX_IDENTITY_COLORS + 1):
                yield f"dyn-{index:04d}"
            raise RuntimeError("4097件目の後まで読み進めてはいけません")

        with self.assertRaisesRegex(ValueError, "4096"):
            build_identity_color_map(identities())

    def test_duplicates_do_not_count_toward_distinct_limit(self) -> None:
        identities = (
            identity
            for index in range(MAX_IDENTITY_COLORS)
            for identity in (f"dyn-{index:04d}", f"dyn-{index:04d}")
        )
        mapping = build_identity_color_map(identities)
        self.assertEqual(len(mapping), MAX_IDENTITY_COLORS)

    def test_ordered_gradient_palette_preserves_caller_identity_order(self) -> None:
        identities = ["top", "middle", "bottom"]

        mapping = build_ordered_identity_gradient_color_map(identities)

        self.assertEqual(list(mapping), identities)
        self.assertEqual(mapping["top"], "#2563EB")
        self.assertEqual(mapping["middle"], "#8CB234")
        self.assertEqual(mapping["bottom"], "#7C3AED")
        self.assertEqual(len(set(mapping.values())), len(identities))


if __name__ == "__main__":
    unittest.main()
