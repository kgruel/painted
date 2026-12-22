"""Shared color conversion utilities.

Internal module for cross-output-format color math (ANSI writer, HTML renderer, etc.).
"""

from __future__ import annotations

_CUBE_START = 16
_CUBE_LEVELS = (0, 95, 135, 175, 215, 255)  # xterm's; the first step is the widest
_GRAY_START = 232

# RGB for the 16 ANSI colors. DUAL-USE: this table is both the *display* RGB of an
# ANSI index (via _idx_to_rgb → render_html / int colors) AND the *anchor set* for
# downsampling truecolor → 16 (_rgb_to_basic); sharing it is what lets the 16
# colors round-trip to themselves. The normal colors (1–6) sit at 0xC0 (192), not
# the classic VGA 0x80 (128): 128 reads dim and low-contrast on dark backgrounds,
# while 192 reads like a modern terminal. We stop at 192 rather than xterm's 205
# on purpose — pushing the normal *anchors* higher crushes dark midtones toward
# black in the downsampling path (e.g. rgb(0,100,0) → black instead of green), and
# the anchor/display duality means both move together.
_BASIC_RGB: tuple[tuple[int, int, int], ...] = (
    (0, 0, 0),  # 0: black
    (192, 0, 0),  # 1: red
    (0, 192, 0),  # 2: green
    (192, 192, 0),  # 3: yellow
    (0, 0, 192),  # 4: blue
    (192, 0, 192),  # 5: magenta
    (0, 192, 192),  # 6: cyan
    (192, 192, 192),  # 7: white
    (128, 128, 128),  # 8: bright black (gray)
    (255, 0, 0),  # 9: bright red
    (0, 255, 0),  # 10: bright green
    (255, 255, 0),  # 11: bright yellow
    (0, 0, 255),  # 12: bright blue
    (255, 0, 255),  # 13: bright magenta
    (0, 255, 255),  # 14: bright cyan
    (255, 255, 255),  # 15: bright white
)


def _color_distance_sq(r1: int, g1: int, b1: int, r2: int, g2: int, b2: int) -> int:
    """Squared Euclidean distance in RGB space."""
    return (r1 - r2) ** 2 + (g1 - g2) ** 2 + (b1 - b2) ** 2


def _idx_to_rgb(idx: int) -> tuple[int, int, int]:
    """RGB of a 256-color index: painted's own for the first 16, xterm's for the rest."""
    if idx < 16:
        return _BASIC_RGB[idx]
    if idx < _GRAY_START:
        rest, b = divmod(idx - _CUBE_START, 6)
        r, g = divmod(rest, 6)
        return (_CUBE_LEVELS[r], _CUBE_LEVELS[g], _CUBE_LEVELS[b])
    gray = 8 + (idx - _GRAY_START) * 10
    return (gray, gray, gray)


def _rgb_to_256(r: int, g: int, b: int) -> int:
    """Find nearest 256-color index for an RGB value."""
    best_idx = 16
    best_dist = _color_distance_sq(r, g, b, *_idx_to_rgb(16))
    for i in range(17, 256):
        ir, ig, ib = _idx_to_rgb(i)
        d = _color_distance_sq(r, g, b, ir, ig, ib)
        if d < best_dist:
            best_dist = d
            best_idx = i
    return best_idx


def _rgb_to_basic(r: int, g: int, b: int) -> int:
    """Find nearest basic 16-color index for an RGB value."""
    best_idx = 0
    best_dist = _color_distance_sq(r, g, b, *_BASIC_RGB[0])
    for i in range(1, 16):
        d = _color_distance_sq(r, g, b, *_BASIC_RGB[i])
        if d < best_dist:
            best_dist = d
            best_idx = i
    return best_idx


def _nearest_basic(idx_256: int) -> int:
    """Convert a 256-color index to the nearest basic 16-color index."""
    r, g, b = _idx_to_rgb(idx_256)
    return _rgb_to_basic(r, g, b)
