"""Text measured in columns, and divided into what each cell shows.

A cell shows a *cluster*: a character with everything that joins it, such as an accent, a
vowel sign or the second letter of a flag. ``clusters`` is the one place text is divided,
so what is measured is what is drawn.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from itertools import accumulate
from unicodedata import category, normalize

from wcwidth import iter_graphemes, wcswidth, wcwidth

from ..icon_set import current_icons

_CACHED = 4096

# Characters known to stand alone: they take a column, and join no character of any other
# kind. Text made only of these is divided without looking for clusters.
_alone: set[str] = set(map(chr, range(0x20, 0x7F)))


def _unseen(ch: str) -> bool:
    """Not shown: terminals disagree on what these do, and none of them has a column.

    The variation selectors U+FE00–U+FE0F, emoji skin tones, and zero-width format characters, which are the
    joiners and the marks that reverse text.
    """
    code = ord(ch)
    if 0xFE00 <= code <= 0xFE0F or 0x1F3FB <= code <= 0x1F3FF:
        return True
    return category(ch) in ("Cf", "Zl", "Zp") and wcwidth(ch) <= 0


def stands_alone(ch: str) -> bool:
    """Whether a character is a cluster by itself whatever other kind is next to it."""
    if ch in _alone:
        return True
    if category(ch) in ("Cc", "Cs") or wcwidth(ch) <= 0 or _unseen(ch):
        return False
    if len(list(iter_graphemes(f"a{ch}{ch}a"))) < 4:
        return False
    _alone.add(ch)
    return True


def _columns(cluster: str) -> int:
    return max(wcswidth(cluster), 0)


def _joined(text: str) -> list[str]:
    """Graphemes, each with those after it that have no column."""
    out: list[list[str]] = []
    for grapheme in iter_graphemes(text):
        if out and not _columns(grapheme):
            out[-1].append(grapheme)
        else:
            out.append([grapheme])
    return ["".join(graphemes) for graphemes in out]


def _apart(cluster: str) -> Iterator[str]:
    """Pieces of a cluster that is too wide, each as long as it can be and still be one
    character of one or two columns when it stands alone."""
    letters: list[str] = []
    for ch in cluster:
        if letters and wcwidth(ch) <= 0:
            letters[-1] += ch
        else:
            letters.append(ch)
    piece = ""
    for letter in letters:
        if piece and (_columns(piece + letter) > 2 or len(_joined(piece + letter)) > 1):
            yield piece
            piece = ""
        piece += letter
    yield piece


def reach(cluster: str) -> int:
    """The most columns a terminal gives a cluster, if it measures each code point alone."""
    columns = 0
    for ch in cluster:
        if "\U0001f1e6" <= ch <= "\U0001f1ff":  # half of a flag
            columns += 2
        elif category(ch) not in ("Mn", "Me"):
            columns += max(wcwidth(ch), 1)
    return columns


_CONTROLS = re.compile(r"([\x00-\x1f\x7f-\x9f])")


def _as_seen(text: str) -> tuple[str, list[int]]:
    """Text without what is never shown, and where in ``text`` each code point of it was."""
    seen: list[str] = []
    starts: list[int] = []
    for i, ch in enumerate(text):
        if not stands_alone(ch):
            if "\ud800" <= ch <= "\udfff":
                ch = "\ufffd"
            elif _unseen(ch):
                continue
        seen.append(ch)
        starts.append(i)
    return "".join(seen), starts


def _composed(cluster: str) -> str:
    """A cluster with its marks in the letter, where Unicode has one character for both.

    Composing also sorts the marks, which can change the width, or what the last of them
    joins. Then the cluster stays as it was typed.
    """
    composed = normalize("NFC", cluster)
    if len(composed) >= len(cluster) or _columns(composed) != _columns(cluster):
        return cluster
    return composed if len(composed) == 1 or composed[-1] == cluster[-1] else cluster


def clusters(text: str, max_width: int | None = None) -> list[tuple[str, int, int]]:
    """Text as it is shown: each cluster, the one or two columns it takes, and where in
    ``text`` it starts. With ``max_width`` the list can stop anywhere past that column.

    A control character is a space, and half of a surrogate pair, which can't be printed, is
    U+FFFD. A mark is composed into its letter where Unicode has one character for both.
    Nothing joins a control character. Three rules cover what has no cell of its own:

    - What is never shown (``_unseen``) is left out before the text is divided.
    - A cluster with no column joins the one before it. With none before it, it is left out.
    - A cluster wider than two columns is laid out in pieces of one or two (``_apart``).
    """
    size = len(text) if max_width is None else 4 * max(max_width, 0) + 16
    while size < len(text):
        found, whole = _divide(text[:size])
        # The last cluster could go on in the rest of the text.
        if sum([columns for _, columns, _ in found[:whole]]) > (max_width or 0):
            return found[:whole]
        size *= 4
    return _divide(text)[0]


def _divide(text: str) -> tuple[list[tuple[str, int, int]], int]:
    """The clusters of a text, and how many of them no text after it could change."""
    if text.isascii():
        if not text.isprintable():
            text = _CONTROLS.sub(" ", text)
        found = [(ch, 1, i) for i, ch in enumerate(text)]
        return found, len(found) - 1
    if _alone.issuperset(text):
        found = [(ch, wcwidth(ch), i) for i, ch in enumerate(text)]
        return found, len(found) - 1

    seen, starts = _as_seen(text)
    found = []
    at = whole = 0
    for i, piece in enumerate(_CONTROLS.split(seen)):
        if i % 2:  # the control characters, between the pieces of text
            found.append((" ", 1, starts[at]))
            at += 1
            whole = len(found)
            continue
        for cluster in _joined(piece):
            whole = len(found)
            for part in (cluster,) if _columns(cluster) <= 2 else _apart(cluster):
                start = starts[at]
                at += len(part)
                if len(part) > 1:
                    part = _composed(part)
                if columns := _columns(part):
                    found.append((part, columns, start))
    return found, whole


def shown(texts: Sequence[str]) -> list[str]:
    """Texts that follow one another, as they are shown, each cluster whole in the text it
    starts in: an accent that starts the second belongs to the last letter of the first."""
    if all(text.isascii() and text.isprintable() for text in texts):
        return list(texts)
    out: list[list[str]] = [[] for _ in texts]
    ends = list(accumulate(map(len, texts)))
    at = 0
    for cluster, _, start in clusters("".join(texts)):
        while start >= ends[at]:
            at += 1
        out[at].append(cluster)
    return ["".join(part) for part in out]


_widths: dict[str, int] = {}


def display_width(text: str) -> int:
    """The columns a line of text takes, which is the number of cells it becomes."""
    if text.isascii():
        return len(text)
    width = _widths.get(text)
    if width is None:
        plain = _alone.issuperset(text)
        width = sum(map(wcwidth, text) if plain else [columns for _, columns, _ in clusters(text)])
        if len(_widths) < _CACHED and len(text) < _CACHED:
            _widths[text] = width
    return width


def fits_to(text: str, max_width: int) -> int:
    """How far into ``text`` its first ``max_width`` columns reach. Nothing is cut in two."""
    for _, columns, start in clusters(text, max_width):
        max_width -= columns
        if max_width < 0:
            return start
    return len(text)


def fits(text: str, max_width: int) -> bool:
    return fits_to(text, max_width) == len(text)


def truncate(text: str, max_width: int) -> str:
    """The start of ``text`` that fits in ``max_width`` columns."""
    return text[: fits_to(text, max_width)]


def truncate_ellipsis(text: str, max_width: int, *, ellipsis: str | None = None) -> str:
    """Text cut to ``max_width`` columns, ending in an ellipsis if anything was cut.

    The ellipsis goes before the text: with room for only one of them it is what shows, and
    with less it is cut itself. A letter alone would look like the whole value, also where a
    wide ellipsis leaves a column free.

    ``ellipsis=None`` (the default) reads the ambient ``IconSet.ellipsis``, so the marker
    degrades to ASCII under ``use_icons(ASCII_ICONS)``.
    """
    if fits(text, max_width):
        return text
    marker = current_icons().ellipsis if ellipsis is None else ellipsis
    return truncate(text, max_width - display_width(marker)) + truncate(marker, max_width)


def truncate_count(text: str, max_width: int | None) -> str:
    """``truncate_ellipsis`` for a text with a count of what it stands for, such as
    ``set[32]``. A count is left out whole: part of it would be a smaller one."""
    if max_width is None or fits(text, max_width):
        return text
    short = truncate_ellipsis(text, max_width)
    marker = truncate(current_icons().ellipsis, max_width)
    kept = short.removesuffix(marker)
    if text[len(kept) : len(kept) + 1].isdigit():
        kept = kept.rstrip("0123456789")
    return kept + marker


def fit_marker(text: str, max_width: int) -> str:
    """A marker such as ``… +12 more``, cut after a whole word, so that a number in it is
    never cut to a smaller one."""
    while display_width(text) > max_width and " " in text:
        text = text.rpartition(" ")[0]
    return truncate(text, max_width)
