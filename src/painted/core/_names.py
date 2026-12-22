"""The one shape of a declared name: lowercase kebab-case.

A tag, a prompt, a vocabulary, a role and a ref scheme are all named this way, so the
rule lives below all of them.
"""

from __future__ import annotations

import re

_KEBAB = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*")


def is_kebab_case(name: object) -> bool:
    return isinstance(name, str) and _KEBAB.fullmatch(name) is not None
