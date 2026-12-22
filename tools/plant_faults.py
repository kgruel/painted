"""Plant each fault in specs/faults.toml and require the test named for it to fail.

    ./dev faults                      every fault against its own test
    ./dev faults W1 D5                only these
    ./dev faults --against PATH ...   which faults do these tests catch? (a report)

A fault is one plausible mistake in ``src/painted``: text to find, once, and its
replacement. ``caught_by`` names the tests that must notice. A fault with ``open``
instead has no such test yet; that list only shrinks.

Each fault goes into its own copy of ``src``, which the tests import in place of the
installed package. The working tree is never edited.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import tomllib
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKERS = min(4, os.cpu_count() or 1)
TIMEOUT = 120


def load(root: Path = ROOT) -> list[dict]:
    return tomllib.loads((root / "specs" / "faults.toml").read_text())["fault"]


def plant(fault: dict, package: Path) -> None:
    for edit in fault["edits"]:
        path = package / edit["file"]
        text = path.read_text()
        if (found := text.count(edit["old"])) != 1:
            raise LookupError(f"{edit['file']} has the text to change {found} times, not once")
        path.write_text(text.replace(edit["old"], edit["new"]))


def run(src: Path, tests: Sequence[str]) -> str:
    """ "passed", "failed", or why the run says nothing about the fault."""
    command = [sys.executable, "-B", "-m", "pytest", "-x", "-q", "-p", "no:cacheprovider", *tests]
    env = {**os.environ, "PYTHONPATH": str(src)}
    try:
        done = subprocess.run(
            command,
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            errors="replace",
            timeout=TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        return f"ran out of time after {TIMEOUT} s, which says nothing about the test"
    if done.returncode in (0, 1):
        return "failed" if done.returncode else "passed"
    return done.stdout[-600:] + done.stderr[-600:]


def try_fault(fault: dict, tests: Sequence[str]) -> str:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src"
        shutil.copytree(ROOT / "src", src, ignore=shutil.ignore_patterns("__pycache__"))
        try:
            plant(fault, src / "painted")
        except LookupError as exc:
            return f"drifted: {exc}"
        return run(src, tests)


def main(argv: list[str]) -> int:
    against = argv[argv.index("--against") + 1 :] if "--against" in argv else []
    wanted = set(argv[: argv.index("--against")] if against else argv)
    faults = [f for f in load() if not wanted or f["id"] in wanted]
    if missing := wanted - {f["id"] for f in faults}:
        sys.exit(f"no such fault: {', '.join(sorted(missing))}")
    if not against:
        for fault in (f for f in faults if "open" in f):
            print(f"open    {fault['id']:<4} {fault['what']}")
        faults = [f for f in faults if "open" not in f]

    clean = against or sorted({test for f in faults for test in f["caught_by"]})
    if faults and (result := run(ROOT / "src", clean)) != "passed":
        print(f"the tests do not pass without a fault: {result}")
        return 1

    with ThreadPoolExecutor(WORKERS) as pool:
        results = list(pool.map(lambda f: try_fault(f, against or f["caught_by"]), faults))
    missed = 0
    for fault, result in zip(faults, results, strict=True):
        if result != "failed":
            missed += 1
            verdict = "MISSED" if result == "passed" else "BROKEN"
            why = "" if result == "passed" else f"\n        {result}"
            print(f"{verdict}  {fault['id']:<4} {fault['what']}{why}")
    print(f"{len(faults) - missed} of {len(faults)} caught")
    return 1 if missed and not against else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
