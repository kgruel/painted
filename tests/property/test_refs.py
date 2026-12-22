"""Declaring ref schemes, and what a ref resolves to."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from painted.core import DeclarationError
from painted.refs import RefScheme, current_ref_schemes, reset_refs, resolve_ref, use_refs

names = st.sampled_from(["fact", "doc", "a1-b2"])


@pytest.mark.parametrize(
    "name", ["Fact", "bad_name", "a--b", "-a", "1a", "", "fact\n", None, 3, b"fact"]
)
def test_a_scheme_name_is_lowercase_kebab_case(name: object) -> None:
    with pytest.raises(DeclarationError, match="kebab-case"):
        RefScheme(name, str)  # ty: ignore[invalid-argument-type]


@pytest.mark.parametrize("resolve", ["https://", None])
def test_a_resolver_is_callable(resolve: object) -> None:
    with pytest.raises(DeclarationError, match="callable"):
        RefScheme("fact", resolve)  # ty: ignore[invalid-argument-type]


@given(
    ref=st.text(alphabet="acdfot:/", max_size=8)
    | st.builds("{}:{}".format, names, st.text(alphabet="ab:/"))
)
def test_a_ref_resolves_through_its_own_scheme_or_not_at_all(ref: str) -> None:
    schemes = [RefScheme("fact", lambda v: f"x/{v}"), RefScheme("doc", lambda v: None)]
    with use_refs(*schemes):
        found = resolve_ref(ref)
    assert found == (f"x/{ref[5:]}" if ref.startswith("fact:") else None)
    assert resolve_ref(ref) is None


def test_a_fault_in_the_resolver_is_the_callers() -> None:
    def broken(value: str) -> str:
        raise KeyError(value)

    with use_refs(RefScheme("fact", broken)), pytest.raises(KeyError):
        resolve_ref("fact:1")


@given(outer=st.sets(names), inner=st.sets(names))
def test_declaring_replaces_the_schemes_until_the_block_ends(
    outer: set[str], inner: set[str]
) -> None:
    reset_refs()
    use_refs(*(RefScheme(name, str) for name in outer))
    with use_refs(*(RefScheme(name, str) for name in inner)):
        assert set(current_ref_schemes()) == inner
        with pytest.raises(DeclarationError, match="declared twice"):
            use_refs(RefScheme("new", str), RefScheme("new", str))
        assert set(current_ref_schemes()) == inner
    assert set(current_ref_schemes()) == outer
    reset_refs()
    assert not current_ref_schemes()
