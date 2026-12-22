"""Utilities for display-width-aware text measurement and truncation.

Terminal UIs need to measure strings in display columns, not code points
(len()). painted measures in its cell model: per-char wcwidth, summed —
never sequence-aware wcswidth, which under-counts a ZWJ cluster relative to
the one-Cell-per-character grid the renderer actually paints.
"""

from __future__ import annotations

from unicodedata import is_normalized, normalize

from wcwidth import wcwidth

from ..icon_set import current_icons


_display_width_cache: dict[str, int] = {}


def display_width(text: str) -> int:
    """Return the display width (columns) of a string — the cell count its
    materialization produces (zero-width chars contribute nothing, wide chars
    two columns, non-printables one: they scrub to a space cell).

    Summed per character, matching the cell model exactly — deliberately NOT
    ``wcswidth``, which is sequence-aware: it measures a ZWJ emoji cluster as
    one glyph (2 columns) while painted materializes one Cell per character
    (4 columns for a two-emoji cluster). A sequence-aware measure over
    per-char cells under-counts, corrupting layout math; the ``len()``
    fallback it needed for non-printables miscounted too. One model: what
    ``Cell`` renders is what every measure counts.
    """
    if text.isascii():
        return len(text)
    cached = _display_width_cache.get(text)
    if cached is not None:
        return cached
    w = sum(cw for cw in map(char_width, text) if cw > 0)
    if len(_display_width_cache) < 4096:
        _display_width_cache[text] = w
    return w


_char_width_cache: dict[str, int] = {}


def char_width(ch: str) -> int:
    """Return the display width (columns) of a single character."""
    if ch.isascii():
        return 1
    cached = _char_width_cache.get(ch)
    if cached is not None:
        return cached
    w = wcwidth(ch)
    if w < 0:
        w = 1
    _char_width_cache[ch] = w
    return w


def clusters(text: str) -> list[str]:
    """Split text into characters, each with the zero-width ones that follow it."""
    out: list[str] = []
    for ch in text:
        if out and char_width(ch) == 0:
            out[-1] += ch
        else:
            out.append(ch)
    return out


def compose_marks(text: str) -> str:
    """Join each combining mark to its base where one composed character exists.

    A cell holds one character, so this is what lets ``e`` + U+0301 show as ``é``;
    a mark left over has no cell to go to. The width is unchanged. Not plain NFC,
    which would also replace characters that carry no separate mark.
    """
    if text.isascii() or is_normalized("NFC", text):
        return text
    out: list[str] = []
    for cluster in clusters(text):
        composed = normalize("NFC", cluster)
        out.append(composed if len(composed) < len(cluster) else cluster)
    return "".join(out)


def take_prefix(text: str, max_width: int) -> tuple[str, int]:
    """Take a prefix that fits within max_width display columns.

    Returns (prefix, consumed_codepoints).
    """
    if max_width <= 0 or not text:
        return ("", 0)

    used = 0
    chars: list[str] = []
    consumed = 0

    for i, ch in enumerate(text):
        w = char_width(ch)
        if w == 0:
            # Combining marks / zero-width characters: keep them in the prefix.
            chars.append(ch)
            consumed = i + 1
            continue

        if used + w > max_width:
            break

        chars.append(ch)
        used += w
        consumed = i + 1

    return ("".join(chars), consumed)


def truncate(text: str, max_width: int) -> str:
    """Truncate text to max_width display columns."""
    prefix, _ = take_prefix(text, max_width)
    return prefix


def truncate_ellipsis(text: str, max_width: int, *, ellipsis: str | None = None) -> str:
    """Truncate text with an ellipsis if it exceeds max_width columns.

    ``ellipsis=None`` (the default) reads the ambient ``IconSet.ellipsis`` so the
    marker degrades to ASCII under ``use_icons(ASCII_ICONS)``; pass an explicit
    string to override.
    """
    if ellipsis is None:
        ellipsis = current_icons().ellipsis
    if max_width <= 0:
        return ""

    if display_width(text) <= max_width:
        return text

    ell_w = display_width(ellipsis)
    if ell_w <= 0 or ell_w >= max_width:
        return truncate(text, max_width)

    return truncate(text, max_width - ell_w) + ellipsis


def index_for_col(text: str, col: int) -> int:
    """Return the largest string index whose prefix width is <= col."""
    if col <= 0 or not text:
        return 0

    used = 0
    for i, ch in enumerate(text):
        w = char_width(ch)
        if w == 0:
            continue
        if used + w > col:
            return i
        used += w

    return len(text)
