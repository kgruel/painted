"""budget_fields shows the first fields whole, may cut the last, and says how much is gone."""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from painted import BudgetFit, budget_fields
from painted.core import display_width

SEP = " · "
fields_ = st.lists(st.text("abc 0日本é", max_size=20), max_size=6)


@given(fields=fields_, width=st.integers(0, 90), least=st.integers(2, 14))
def test_what_is_shown_and_what_is_dropped_add_up(
    fields: list[str], width: int, least: int
) -> None:
    fit = budget_fields(fields, width, min_field=least)
    assert display_width(fit.text) <= width
    wanted = [field for field in fields if field]
    shown = fit.text.split(SEP) if fit.text else []
    whole = [a for a, b in zip(shown, wanted) if a == b]
    cut = shown[len(whole) :]
    assert len(cut) <= 1
    columns = sum(map(display_width, wanted))
    assert fit.dropped == columns - sum(map(display_width, shown))
    if cut:
        assert cut[0].endswith("…") and wanted[len(whole)].startswith(cut[0][:-1])
        assert display_width(cut[0]) >= least - 1  # less one where a wide character won't fit
    if len(shown) < len(wanted):
        room = width - display_width(fit.text) - len(SEP) * bool(shown)
        assert room < least and room < display_width(wanted[len(shown)])


@given(fields=fields_, widths=st.tuples(st.integers(0, 90), st.integers(0, 90)))
def test_more_room_never_shows_less(fields: list[str], widths: tuple[int, int]) -> None:
    narrow, wide = sorted(widths)
    assert budget_fields(fields, wide).dropped <= budget_fields(fields, narrow).dropped


def test_a_short_field_that_fits_is_kept_and_a_later_one_never_jumps_the_queue() -> None:
    assert budget_fields(["a" * 14, "ok"], 20) == BudgetFit("a" * 14 + " · ok", 0)
    assert budget_fields(["a" * 8, "a long second field", "ok"], 8) == BudgetFit("a" * 8, 21)
    assert budget_fields(["a", "b"], 80, sep=", ").text == "a, b"
