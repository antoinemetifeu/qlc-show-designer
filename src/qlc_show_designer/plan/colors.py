"""Base colour names and colour parsing shared by the validator and the renderer."""

import re

BASE_COLORS: dict[str, tuple[int, int, int]] = {
    "red": (255, 0, 0),
    "orange": (255, 100, 0),
    "amber": (255, 160, 0),
    "yellow": (255, 230, 0),
    "green": (0, 255, 0),
    "cyan": (0, 255, 255),
    "blue": (0, 0, 255),
    "indigo": (40, 0, 255),
    "violet": (150, 0, 255),
    "magenta": (255, 0, 255),
    "pink": (255, 80, 160),
    "white": (255, 255, 255),
    "warm_white": (255, 190, 120),
    "cool_white": (190, 215, 255),
    "uv": (75, 0, 130),
}

_HEX = re.compile(r"#([0-9a-fA-F]{6})$")


def _resolve(value: str) -> tuple[int, int, int] | None:
    value = value.strip()
    m = _HEX.match(value)
    if m:
        h = m.group(1)
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return BASE_COLORS.get(value.lower())


def parse_color(name_or_hex: str, palette: dict[str, str]) -> tuple[int, int, int]:
    """Resolve a palette name, a base colour name or `#rrggbb` to an RGB triple."""
    if not isinstance(name_or_hex, str) or not name_or_hex.strip():
        raise ValueError("colour is empty: use a palette name, a base colour or `#rrggbb`")
    text = name_or_hex.strip()
    lowered = {k.lower(): v for k, v in palette.items()}
    if text.lower() in lowered:
        target = lowered[text.lower()]
        rgb = _resolve(str(target))
        if rgb is None:
            raise ValueError(
                f"palette colour `{text}` points to `{target}`, which is neither a base colour "
                f"nor `#rrggbb` (base colours: {', '.join(BASE_COLORS)})"
            )
        return rgb
    rgb = _resolve(text)
    if rgb is None:
        known = ", ".join(sorted(palette)) or "none defined"
        raise ValueError(
            f"unknown colour `{text}`: use a palette name ({known}), a base colour "
            f"({', '.join(BASE_COLORS)}) or `#rrggbb`"
        )
    return rgb
