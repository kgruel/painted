"""Entry point for python -m painted.

painted's own front door dogfoods its multi-command CLI framework: the command
table below is dispatched by ``run_app`` (``cli/app_runner.py``) — the same
``run_app`` + ``AppCommand`` painted ships for its consumers. Help, unknown-command handling, and the ``demo`` alias of ``demos`` all
fall out of the framework, not hand-rolled dispatch here."""

from __future__ import annotations

import sys

from painted.cli import AppCommand, run_app

# The top-level `from painted import Block, …` is deferred into the functions that
# print, so dispatching a command does not load the renderer first.


def main(argv: list[str] | None = None) -> int:
    args = argv if argv is not None else sys.argv[1:]

    # demos and docs route further, so they declare no arguments here: declaring any
    # makes run_app answer -h itself, and a demo's or page's own help is out of reach.
    commands = [
        AppCommand(
            "demos",
            "List available demos, or run one by name",
            _demo_dispatch,
            detail="painted demos [name] — list demos, or run <name>; 'list'/'run' subcommands too.",
            aliases=("demo",),
        ),
        AppCommand("docs", "List available docs, or render one by name", _docs_dispatch),
        AppCommand("tour", "Interactive tour", _tour_dispatch),
    ]
    return run_app(
        args,
        commands,
        prog="painted",
        description="painted — a semantic renderer for the terminal",
    )


def _demo_dispatch(args: list[str]) -> int:
    from painted import Block, Style, print_block
    from painted._demo_cli import list_demos, run_demo

    if args[:1] == ["list"]:
        return list_demos(args[1:])
    if args[:1] == ["run"]:
        args = args[1:]
        if not args:
            print_block(
                Block.text("Usage: painted demos <name> [flags]", Style(dim=True)), sys.stderr
            )
            return 1
    if not args or args[0].startswith("-"):
        return list_demos(args)
    return run_demo(args[0], args[1:])


def _docs_dispatch(args: list[str]) -> int:
    from painted._docs_cli import list_docs, run_doc

    if not args or args[0].startswith("-"):
        return list_docs(args)
    return run_doc(args[0], args[1:])


def _tour_dispatch(args: list[str]) -> int:
    import asyncio
    import importlib.util

    from painted import Block, Style, print_block
    from painted._demo_discovery import _find_demos_root

    root = _find_demos_root()
    if root is None:
        print_block(Block.text("Cannot find demos/ directory", Style(fg="red")), sys.stderr)
        return 1

    tour_path = root / "tour.py"
    if not tour_path.exists():
        print_block(Block.text(f"Tour not found: {tour_path}", Style(fg="red")), sys.stderr)
        return 1

    spec = importlib.util.spec_from_file_location("demo_tour", tour_path)
    if spec is None or spec.loader is None:
        print_block(Block.text(f"Cannot load: {tour_path}", Style(fg="red")), sys.stderr)
        return 1

    module = importlib.util.module_from_spec(spec)
    saved_argv = sys.argv[:]
    saved_mod = sys.modules.get("demo_tour")
    try:
        sys.argv = [str(tour_path)] + args
        sys.modules["demo_tour"] = module
        spec.loader.exec_module(module)
        asyncio.run(module.main())
        return 0
    finally:
        sys.argv = saved_argv
        if saved_mod is None:
            sys.modules.pop("demo_tour", None)
        else:
            sys.modules["demo_tour"] = saved_mod


if __name__ == "__main__":
    sys.exit(main())
