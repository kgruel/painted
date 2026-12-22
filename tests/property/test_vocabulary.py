"""A declared vocabulary gives each of its values a style, and refuses what it can't honour."""

from __future__ import annotations

from math import inf, nan

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted import Palette, Style, Theme, current_palette, use_palette, use_theme
from painted.core.errors import ContractError, DeclarationError
from painted.palette import CORE_ROLE_NAMES, DEFAULT_PALETTE, MONO_PALETTE, series_index
from painted.vocabulary import (
    Role,
    Thresholds,
    Vocabulary,
    current_vocabularies,
    mark_style,
    use_vocabularies,
)
from tests.property.strategies import text_st

CORE = sorted(CORE_ROLE_NAMES)
OWN = {"loud": Role("loud", Style(fg="magenta")), "calm": Role("calm", Style(dim=True))}
roles = st.sampled_from([*CORE, *OWN.values()])
bindings = st.dictionaries(st.text(min_size=1, max_size=4), roles, min_size=1, max_size=6)
palettes = st.sampled_from([DEFAULT_PALETTE, MONO_PALETTE, Palette(text=Style(fg="white"))])


def vocabulary(name: str, binding: dict[str, str | Role], **options) -> Vocabulary:
    return Vocabulary(name, tuple(binding), roles=binding, **options)


@given(binding=bindings, palette=palettes, themed=st.sampled_from([*CORE, *OWN]), other=st.text())
def test_a_value_has_the_style_of_its_role_and_a_theme_can_change_it(
    binding, palette: Palette, themed: str, other: str
) -> None:
    override = Style(fg="cyan", underline=True)
    declared = vocabulary("kind", binding, overflow="series")
    with use_palette(palette), use_vocabularies(declared):
        for value, role in binding.items():
            name = role.name if isinstance(role, Role) else role
            usual = role.style if isinstance(role, Role) else getattr(palette, name) or Style()
            assert mark_style("kind", value) == usual
            with use_theme(Theme(palette=palette, roles={themed: override})):
                assert mark_style("kind", value) == (override if name == themed else usual)
        if other not in binding:
            assert mark_style("kind", other) == palette.series_for(other)
    with use_vocabularies(vocabulary("kind", binding)):
        if other not in binding:
            with pytest.raises(ContractError, match="not a member of vocabulary 'kind'"):
                mark_style("kind", other)


@given(binding=bindings, data=st.data())
def test_an_ordered_vocabulary_compares_in_the_order_declared(binding, data) -> None:
    ordered = vocabulary("level", binding, ordered=True)
    a, b = data.draw(st.sampled_from([*binding])), data.draw(st.sampled_from([*binding]))
    order = list(binding)
    assert order[ordered.index(a)] == a
    assert (ordered.cmp(a, b) < 0) == (order.index(a) < order.index(b))
    assert (ordered.cmp(a, b) == 0) == (a == b)
    assert (b in ordered.at_least(a)) == (ordered.cmp(b, a) >= 0)

    numbers = st.integers(-9, 9) | st.floats(allow_nan=False)
    floors = data.draw(st.dictionaries(numbers, st.sampled_from(order), min_size=1))
    value = data.draw(numbers | st.sampled_from([inf, -inf, *floors]))
    cleared = [floor for floor in sorted(floors) if floor <= value]
    expected = floors[cleared[-1]] if cleared else floors[min(floors)]
    assert Thresholds(ordered, floors).resolve(value) == expected


LEVEL = vocabulary("level", {"low": "muted", "high": "error"}, ordered=True)
LOOSE = vocabulary("loose", {"a": "accent"})
RED, BLUE = Role("r", Style(fg="red")), Role("r", Style(fg="blue"))


@pytest.mark.parametrize(
    ("declare", "reason"),
    [
        (lambda: vocabulary("Bad_Name", {"a": "accent"}), "must be lowercase kebab-case"),
        (lambda: vocabulary("v", {}), "declares no values"),
        (lambda: vocabulary("v", {"": "accent"}), "must be non-empty strings"),
        (lambda: Vocabulary("v", ("a", "a"), roles={"a": "accent"}), "duplicate values"),
        (lambda: Vocabulary("v", ("a", "b"), roles={"a": "accent"}), "unbound"),
        (lambda: Vocabulary("v", ("a",), roles={"a": "accent", "z": "muted"}), "for non-values"),
        (lambda: vocabulary("v", {"a": "nonrole"}), "not a core role"),
        (lambda: vocabulary("v", {"a": 3}), "expected a core-role name"),
        (lambda: vocabulary("v", {"a": "accent"}, overflow="bad"), "overflow must be"),
        (lambda: vocabulary("v", {"a": "accent"}, attention="middle"), "attention must be"),
        (lambda: vocabulary("v", {"a": RED, "b": BLUE}), "redeclared with a different style"),
        (lambda: Role("Not Kebab", Style()), "must be lowercase kebab-case"),
        (lambda: Role("accent", Style()), "reuses a core role"),
        (lambda: Thresholds(LOOSE, {1: "a"}), "requires an ordered vocabulary"),
        (lambda: Thresholds(LEVEL, {}), "no floors"),
        (lambda: Thresholds(LEVEL, {1: "nope"}), "not a member of vocabulary 'level'"),
        (lambda: Thresholds(LEVEL, {"zero": "low"}), "not a number"),
        (lambda: Thresholds(LEVEL, {True: "low"}), "not a number"),
        (lambda: Thresholds(LEVEL, {nan: "low"}), "NaN"),
        (lambda: use_vocabularies(LOOSE, LOOSE), "declared twice"),
        (
            lambda: use_vocabularies(vocabulary("severity", {"a": "accent"})),
            "a built-in vocabulary",
        ),
        (
            lambda: use_vocabularies(vocabulary("v", {"a": RED}), vocabulary("w", {"a": BLUE})),
            "redeclared with a different style",
        ),
    ],
)
def test_a_declaration_that_cannot_hold_is_refused(declare, reason: str) -> None:
    with pytest.raises(DeclarationError, match=reason):
        declare()


@pytest.mark.parametrize(
    ("ask", "reason"),
    [
        (lambda: mark_style("undeclared", "a"), "No vocabulary named 'undeclared'"),
        (lambda: mark_style("severity", "nope"), "not a member of vocabulary 'severity'"),
        (lambda: LOOSE.index("a"), "index requires an ordered vocabulary"),
        (lambda: LOOSE.at_least("a"), "at_least requires an ordered vocabulary"),
        (lambda: LOOSE.cmp("a", "a"), "cmp requires an ordered vocabulary"),
        (lambda: LEVEL.index("none"), "not a member"),
        (lambda: Thresholds(LEVEL, {0: "low"}).resolve(nan), "NaN"),
    ],
)
def test_a_question_without_an_answer_is_refused(ask, reason: str) -> None:
    with pytest.raises(ContractError, match=reason):
        ask()


def test_vocabularies_replace_each_other_and_a_block_puts_back_the_last() -> None:
    use_vocabularies(LOOSE)
    with use_vocabularies(LEVEL):
        assert set(current_vocabularies()) == {"severity", "level"}
    assert set(current_vocabularies()) == {"severity", "loose"}


def test_severity_is_built_in_and_information_is_quiet() -> None:
    severity = current_vocabularies()["severity"]
    assert severity.at_least("warning") == ("warning", "error")
    assert mark_style("severity", "error") == current_palette().error
    assert mark_style("severity", "info") == current_palette().muted


@given(key=text_st(max_size=40), count=st.integers(-4, 64))
def test_a_series_position_is_always_on_the_ramp(key: str, count: int) -> None:
    assert series_index(key, count) in (range(count) if count > 0 else [0])
    ramp = DEFAULT_PALETTE.series
    assert DEFAULT_PALETTE.series_for(key) == ramp[series_index(key, len(ramp))]
    assert Palette(series=()).series_for(key) == Style()


def test_series_positions_are_the_same_in_every_process() -> None:
    """A change here recolours every open set in every program that uses painted."""
    pins = {"green": 0, "two": 1, "red": 2, "one": 3}
    assert {key: series_index(key, 4) for key in pins} == pins
    assert len(DEFAULT_PALETTE.series) == 4
