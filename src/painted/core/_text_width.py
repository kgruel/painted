"""Text measured in columns, and divided into what each cell shows.

A cell shows a *cluster*: a character with everything that joins it, such as an accent, a
vowel sign or the second letter of a flag. ``clusters`` is the one place text is divided,
so what is measured is what is drawn.
"""

from __future__ import annotations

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

    Variation selectors, emoji skin tones, and zero-width format characters, which are the
    joiners and the marks that reverse text.
    """
    code = ord(ch)
    if 0xFE00 <= code <= 0xFE0F or 0x1F3FB <= code <= 0x1F3FF:
        return True
    return category(ch) in ("Cf", "Zl", "Zp", "Cs") and wcwidth(ch) <= 0


def stands_alone(ch: str) -> bool:
    """Whether a character is a cluster by itself whatever other kind is next to it."""
    if ch in _alone:
        return True
    if category(ch) == "Cc" or wcwidth(ch) <= 0 or _unseen(ch):
        return False
    if len(list(iter_graphemes(f"a{ch}{ch}a"))) < 4:
        return False
    _alone.add(ch)
    return True


def is_plain(text: str) -> bool:
    """Whether each code point is a character of its own, as far as is known without looking."""
    return text.isascii() or _alone.issuperset(text)


def _columns(cluster: str) -> int:
    return max(wcswidth(cluster), 0)


def _apart(cluster: str) -> Iterator[str]:
    """One character at a time, each with the zero-width ones after it."""
    part = ""
    for ch in cluster:
        if part and wcwidth(ch) > 0:
            yield part
            part = ""
        part += ch
    yield part


def _is_control(ch: str) -> bool:
    return ch < " " or "\x7f" <= ch <= "\x9f"


def clusters(text: str) -> list[tuple[str, int, int]]:
    """Text as it is shown: each cluster, the one or two columns it takes, and where in
    ``text`` it starts.

    A control character is a space. A mark is composed into its letter where Unicode has one
    character for both. Three rules cover what has no cell of its own:

    - What is never shown (``_unseen``) is left out before the text is divided.
    - A cluster with no column joins the one before it. With none before it, it is left out.
    - A cluster wider than two columns is laid out one character at a time.
    """
    if text.isascii():
        return [(" " if _is_control(ch) else ch, 1, i) for i, ch in enumerate(text)]
    if _alone.issuperset(text):
        return [(ch, wcwidth(ch), i) for i, ch in enumerate(text)]
    shown: list[str] = []
    starts: list[int] = []
    for i, ch in enumerate(text):
        if _is_control(ch):
            ch = " "
        elif not stands_alone(ch) and _unseen(ch):
            continue
        shown.append(ch)
        starts.append(i)

    out: list[tuple[str, int, int]] = []
    at = 0
    for cluster in iter_graphemes("".join(shown)):
        start = starts[at]
        at += len(cluster)
        columns = _columns(cluster)
        if not columns and out:
            before, _, start = out.pop()
            cluster = before + cluster
            columns = _columns(cluster)
        for part in (cluster,) if columns <= 2 else _apart(cluster):
            whole = len(part)
            if whole > 1 and len(composed := normalize("NFC", part)) < whole:
                part = composed
            if columns := _columns(part):
                out.append((part, columns, start))
            start += whole
    return out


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
        if len(_widths) < _CACHED:
            _widths[text] = width
    return width


def fits_to(text: str, max_width: int) -> int:
    """How far into ``text`` its first ``max_width`` columns reach. Nothing is cut in two."""
    for _, columns, start in clusters(text):
        max_width -= columns
        if max_width < 0:
            return start
    return len(text)


def truncate(text: str, max_width: int) -> str:
    """The start of ``text`` that fits in ``max_width`` columns."""
    return text[: fits_to(text, max_width)]


def truncate_ellipsis(text: str, max_width: int, *, ellipsis: str | None = None) -> str:
    """Text cut to ``max_width`` columns, ending in an ellipsis if anything was cut.

    The ellipsis goes before the text: with room for only one of them it is what shows, and
    with less it is cut itself. A letter alone would look like the whole value.

    ``ellipsis=None`` (the default) reads the ambient ``IconSet.ellipsis``, so the marker
    degrades to ASCII under ``use_icons(ASCII_ICONS)``.
    """
    if display_width(text) <= max_width:
        return text
    marker = truncate(current_icons().ellipsis if ellipsis is None else ellipsis, max_width)
    return truncate(text, max_width - display_width(marker)) + marker


def fit_marker(text: str, max_width: int) -> str:
    """A marker such as ``… +12 more``, cut after a whole word, so that a number in it is
    never cut to a smaller one."""
    while display_width(text) > max_width and " " in text:
        text = text.rpartition(" ")[0]
    return truncate(text, max_width)
