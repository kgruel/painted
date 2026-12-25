"""What your data is, said once, on your own classes.

    from dataclasses import dataclass
    from datetime import timedelta

    from painted import paint
    from painted.meaning import Bytes, Words, bad, good, warn

    class State(Words):
        ok = good
        degraded = warn
        down = bad

    @dataclass
    class Service:
        name: str
        state: State
        memory: Bytes
        latency: timedelta

    paint(Service("billing", State.degraded, Bytes(1_900_000_000), timedelta(milliseconds=340)))

prints ``degraded`` in the warning colour, ``1.8G`` and ``340ms``. Nothing here says how
anything looks: ``warn`` is how a word is meant, and the palette decides the rest.

A record you load can hold plain values: ``Service(**row)``. The dataclass says what they are,
so ``"degraded"`` is read as ``State.degraded``. One it has no reading for is shown as it is.

The types change how painted *shows* a value and nothing else. ``Bytes(1_900_000_000)`` is
that ``int`` to everything else: ``str()``, ``json`` and arithmetic see all of it.

This module knows nothing about terminals and imports nothing of painted but its errors, so
the rest of painted may read it, and your data classes can use it without loading a renderer.
"""

from __future__ import annotations

from datetime import timedelta
from enum import Enum, EnumType, StrEnum
from math import isfinite
from re import findall
from typing import Any

from .core.errors import DeclarationError

__all__ = [
    "Bytes",
    "Count",
    "Percent",
    "Words",
    "bad",
    "good",
    "loud",
    "plain",
    "quiet",
    "warn",
]


class Sense(Enum):
    """How a word is meant. The first three are verdicts; the others only weigh it."""

    good = "good"
    warn = "warn"
    bad = "bad"
    plain = "plain"
    loud = "loud"
    quiet = "quiet"

    def __repr__(self) -> str:
        return self.name


good, warn, bad = Sense.good, Sense.warn, Sense.bad
plain, loud, quiet = Sense.plain, Sense.loud, Sense.quiet


class _Said(EnumType):
    """Gives each word its own name for a value, where the class body says only its sense."""

    def __new__(metacls, cls, bases, classdict, **kwds: Any) -> _Said:
        for word in classdict._member_names:
            sense = classdict[word]
            if not isinstance(sense, Sense):
                raise DeclarationError(
                    f"{cls}.{word} = {sense!r} doesn't say how the word is meant: "
                    "use good, warn, bad, plain, loud or quiet"
                )
            if word == "sense" or not word.isprintable():
                raise DeclarationError(f"{cls}: a word can't be called {word!r}")
            dict.__setitem__(
                classdict, word, (word, sense)
            )  # past Enum's check for a word said twice
        return super().__new__(metacls, cls, bases, classdict, **kwds)


class Words(StrEnum, metaclass=_Said):
    """The words one field can hold, and how each is meant.

        class State(Words):
            ok = good
            degraded = warn
            down = bad

    ``good``, ``warn`` and ``bad`` are verdicts. ``plain`` says nothing, ``loud`` stands
    out, and ``quiet`` steps back.

    Like any ``StrEnum``, a word is the text that names it: ``state == "down"`` is what
    you'd think it is, JSON and pickle see ``"down"``, and a word of another class with the
    same name is equal to it. ``State("down")`` finds one, and so does ``State("not-ready")``
    for ``not_ready``.
    """

    _sense_: Sense

    def __new__(cls, name: str, sense: Sense) -> Words:
        word = str.__new__(cls, name)
        word._value_ = name
        word._sense_ = sense
        return word

    @property
    def sense(self) -> Sense:
        return self._sense_

    @classmethod
    def _missing_(cls, value: object) -> Words | None:
        if not isinstance(value, str):
            return None
        return cls.__members__.get(value.replace("-", "_").replace(" ", "_"))

    def __repr__(self) -> str:
        return f"{type(self).__name__}.{self.name}"


class Bytes(int):
    """A size: ``1.8G``. Units are powers of 1024, as in ``ls -h``."""


class Count(int):
    """So many of something: ``48,210``. A port or a year is not one, and stays an ``int``."""


class Percent(float):
    """A share of a whole, where 1.0 is all of it: ``Percent(0.83)`` is ``83%``."""


def reads(value: object) -> str | None:
    """How a value that says what it is gets read, or None if painted has no reading for it.

    Short, so it rounds. It never rounds to a different claim: a share that isn't nothing
    doesn't read ``0%``, and one that isn't exactly all of it doesn't read ``100%``.
    """
    if type(value) is str or type(value) is int or type(value) is float:
        return None  # nearly every value of nearly every table
    if isinstance(value, Enum):
        return value.name if isinstance(value, Words) else None  # `Limit.small` is no amount
    if isinstance(value, Bytes):
        return _sign(value) + _size(abs(int(value)))
    if isinstance(value, Count):
        return f"{int(value):,}"
    if isinstance(value, Percent):
        text = _share(abs(float(value)))
        if value >= 0 or text == "nan%":
            return text
        return (
            f">-{text[1:]}" if text[0] == "<" else f"<-{text[1:]}" if text[0] == ">" else f"-{text}"
        )
    if isinstance(value, timedelta):
        return _sign(value // _MICROSECOND) + _length(abs(value) // _MICROSECOND)
    return None


def exactly(value: object) -> str | None:
    """All of an amount that ``reads`` rounded, or None if there is no more to say."""
    said = reads(value)
    if said is None:
        return None
    if isinstance(value, Bytes):
        size, number = abs(int(value)), said.strip("-")[:-1].replace(",", "")
        unit = 1 << 10 * _SIZES.index(said[-1])
        tenths = int(number.replace(".", "")) * (1 if "." in number else 10)
        whole = tenths * unit == size * 10
        return None if whole else f"{int(value):,} bytes"
    if isinstance(value, timedelta):
        us = abs(value) // _MICROSECOND
        parts = findall(r"([\d.]+)([a-z]+)", said)
        whole = us < 1_000 or us == sum(round(float(n) * _LENGTHS[unit]) for n, unit in parts)
        return None if whole else timedelta.__str__(value)
    if isinstance(value, Percent) and isfinite(100 * float(value)):
        share = float(value)
        text = f"{100 * share:.15g}"  # 0.07 is 7%, and a hundred times the float is not
        text = text if float(text) / 100 == share else repr(100 * share)
        return None if f"{text}%" == said else f"{text}%"
    return None


KINDS = (Words, Bytes, Count, Percent)


def understood(value: Any, declared: type | None) -> Any:
    """A plain value as the type its field was declared with, or the value itself.

    It is the value itself whenever that type would lose any of it, or has no reading for
    it: a word the class doesn't have, a fraction of a byte.
    """
    if declared is None or isinstance(value, (declared, bool, Enum)):
        return value
    if not isinstance(value, str if issubclass(declared, Words) else (int, float)):
        return value
    try:
        read = declared(value)
    except Exception:  # an app's own type can refuse a value in its own way
        return value
    if not isinstance(read, declared):
        return value
    if isinstance(read, Words):
        return read if str.__eq__(read, value) else _spelled(read, value)
    # As numbers, whatever an app's own type says about being equal.
    if isinstance(value, float):
        return read if float.__eq__(value, read) is True else value
    same = float.__eq__ if isinstance(read, Percent) else int.__eq__
    return read if same(read, value) is True else value


def _spelled(word: Words, text: str) -> Words:
    """The word, written the way the data writes it: ``not-ready`` for ``not_ready``. Someone
    who reads it will look for that. Only for drawing, so it's no member of its class."""
    said = str.__new__(type(word), text)
    said._name_ = said._value_ = text
    said._sense_ = word._sense_
    return said


# --- Reading ----------------------------------------------------------------------------

_MICROSECOND = timedelta(microseconds=1)
_LENGTHS = {"ms": 1_000, "s": 10**6, "m": 60 * 10**6, "h": 3_600 * 10**6, "d": 86_400 * 10**6}
_SIZES = "BKMGTPE"


def _sign(amount: float) -> str:
    return "-" if amount < 0 else ""


def _short(amount: float) -> str:
    """Two digits or more: ``1.8``, ``3``, ``340``."""
    return f"{amount:.1f}".removesuffix(".0") if amount < 9.95 else f"{amount:.0f}"


def _size(size: int) -> str:
    for power, unit in enumerate(_SIZES):
        # Whole numbers first: a float can't hold every int, and the last unit has no end.
        whole = size >> (10 * power)
        text = _short(size / (1 << 10 * power)) if whole < 1024 else ""
        if text and text != "1024":
            return text + unit
    return f"{whole:,}{unit}"


def _share(share: float) -> str:
    if not isfinite(share):
        return f"{share:.0%}"
    amount, of = share.as_integer_ratio()  # a hundred times a float can be another number
    whole = _nearest(100 * amount, of)
    if whole == 0 and share != 0:
        return "<1%"
    if whole == 100 and share != 1:
        return ">99%" if share < 1 else ">100%"
    return f"{whole}%"


def _length(us: int) -> str:
    """``340ms``, ``1.2s``, ``1m 5s``, ``2d 3h``: a unit, and the next one down if it adds something."""
    if us < 1_000:
        return f"{us / 1_000:g}ms" if us else "0s"
    if us < 1_000_000 and (text := _short(us / 1_000)) != "1000":
        return f"{text}ms"
    if us < 60_000_000 and (text := _short(us / 1_000_000)) != "60":
        return f"{text}s"
    if (seconds := _nearest(us, 1_000_000)) < 3_600:
        return _two(seconds, 60, "m", "s")
    if (minutes := _nearest(us, 60_000_000)) < 1_440:
        return _two(minutes, 60, "h", "m")
    return _two(_nearest(us, 3_600_000_000), 24, "d", "h")


def _nearest(amount: int, unit: int) -> int:
    return (amount + unit // 2) // unit


def _two(amount: int, size: int, unit: str, less: str) -> str:
    whole, rest = divmod(amount, size)
    return f"{whole}{unit} {rest}{less}" if rest else f"{whole}{unit}"
