from collections.abc import Iterable, Iterator


DARK24 = (
    "#2E91E5", "#E15F99", "#1CA71C", "#FB0D0D", "#DA16FF", "#222A2A",
    "#B68100", "#750D86", "#EB663B", "#511CFB", "#00A08B", "#FB00D1",
    "#FC0080", "#B2828D", "#6C7C32", "#778AAE", "#862A16", "#A777F1",
    "#620042", "#1616A7", "#DA60CA", "#6C4516", "#0D2A63", "#AF0038",
)

ORDERED_GRADIENT_ANCHORS = (
    "#2563EB",  # blue
    "#06B6D4",  # cyan
    "#22C55E",  # green
    "#F59E0B",  # amber
    "#E11D48",  # rose
    "#7C3AED",  # purple
)

MAX_IDENTITY_COLORS = 4096
_CANDIDATE_GRID_SIDE = 32
_CANDIDATE_GRID_SIZE = _CANDIDATE_GRID_SIDE ** 3
_CANDIDATE_PERMUTATION_MULTIPLIER = 4051
_MIN_WHITE_CONTRAST_RATIO = 3.0


def build_identity_color_map(dynamic_community_ids: Iterable[str]) -> dict[str, str]:
    """Return a deterministic palette with unique serialized colors for the same set of identities.

    The palette supports up to MAX_IDENTITY_COLORS identities.
    Larger inputs raise ValueError. Uniqueness applies to the hexadecimal values.
    Pairs of colors can still be hard to distinguish by eye. Colors are assigned by
    sorted rank, so adding or removing identities can change existing assignments.
    """
    identities_set: set[str] = set()
    for identity in dynamic_community_ids:
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("dynamicCommunityIdは空白でない文字列である必要があります")
        identities_set.add(identity)
        if len(identities_set) > MAX_IDENTITY_COLORS:
            raise ValueError(
                f"dynamicCommunityIdは最大{MAX_IDENTITY_COLORS}件まで対応します: "
                f"{len(identities_set)}件"
            )

    identities = sorted(identities_set)

    colors: list[str] = list(DARK24[:len(identities)])
    used_color_strings: set[str] = set(colors)
    for candidate in _iter_extension_candidates():
        if len(colors) == len(identities):
            break
        if candidate in used_color_strings:
            continue
        colors.append(candidate)
        used_color_strings.add(candidate)

    if len(colors) != len(identities):
        raise RuntimeError("identity色候補を有限探索範囲内で確保できませんでした")
    return dict(zip(identities, colors))


def build_ordered_identity_gradient_color_map(
    ordered_dynamic_community_ids: Iterable[str],
) -> dict[str, str]:
    """Return a continuous identity palette in the vertical order chosen by the caller.

    The caller can use a visually meaningful order, such as the top-to-bottom order
    at the first timestamp of the Alluvial View. Retain the first position of each identity.
    Apply the same palette size limit and validation for blank IDs.
    """
    identities: list[str] = []
    seen_identities: set[str] = set()
    for identity in ordered_dynamic_community_ids:
        if not isinstance(identity, str) or not identity.strip():
            raise ValueError("dynamicCommunityIdは空白でない文字列である必要があります")
        if identity in seen_identities:
            continue
        seen_identities.add(identity)
        identities.append(identity)
        if len(identities) > MAX_IDENTITY_COLORS:
            raise ValueError(
                f"dynamicCommunityIdは最大{MAX_IDENTITY_COLORS}件まで対応します: "
                f"{len(identities)}件"
            )

    colors = _ordered_gradient_colors(len(identities))
    return dict(zip(identities, colors))


def _ordered_gradient_colors(color_count: int) -> list[str]:
    if color_count <= 0:
        return []
    if color_count == 1:
        return [ORDERED_GRADIENT_ANCHORS[0]]
    return [
        _interpolate_gradient_color(index / (color_count - 1))
        for index in range(color_count)
    ]


def _interpolate_gradient_color(position: float) -> str:
    scaled_position = position * (len(ORDERED_GRADIENT_ANCHORS) - 1)
    lower_anchor_index = int(scaled_position)
    upper_anchor_index = min(lower_anchor_index + 1, len(ORDERED_GRADIENT_ANCHORS) - 1)
    local_ratio = scaled_position - lower_anchor_index
    lower_rgb = _hex_to_rgb(ORDERED_GRADIENT_ANCHORS[lower_anchor_index])
    upper_rgb = _hex_to_rgb(ORDERED_GRADIENT_ANCHORS[upper_anchor_index])
    red = round(lower_rgb[0] + (upper_rgb[0] - lower_rgb[0]) * local_ratio)
    green = round(lower_rgb[1] + (upper_rgb[1] - lower_rgb[1]) * local_ratio)
    blue = round(lower_rgb[2] + (upper_rgb[2] - lower_rgb[2]) * local_ratio)
    return _rgb_to_hex((red, green, blue))


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    return (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    red, green, blue = rgb
    return f"#{red:02X}{green:02X}{blue:02X}"


def _iter_extension_candidates() -> Iterator[str]:
    """Scan a finite RGB grid in pseudorandom order, skipping colors that are too pale on white."""
    for candidate_index in range(_CANDIDATE_GRID_SIZE):
        permuted_index = (
            candidate_index * _CANDIDATE_PERMUTATION_MULTIPLIER
        ) % _CANDIDATE_GRID_SIZE
        red = ((permuted_index >> 10) & 31) * 8
        green = ((permuted_index >> 5) & 31) * 8
        blue = (permuted_index & 31) * 8
        if _contrast_ratio_against_white(red, green, blue) < _MIN_WHITE_CONTRAST_RATIO:
            continue
        yield f"#{red:02X}{green:02X}{blue:02X}"


def _contrast_ratio_against_white(red: int, green: int, blue: int) -> float:
    luminance = (
        0.2126 * _linearized_srgb(red)
        + 0.7152 * _linearized_srgb(green)
        + 0.0722 * _linearized_srgb(blue)
    )
    return 1.05 / (luminance + 0.05)


def _linearized_srgb(component: int) -> float:
    normalized = component / 255
    if normalized <= 0.04045:
        return normalized / 12.92
    return ((normalized + 0.055) / 1.055) ** 2.4
