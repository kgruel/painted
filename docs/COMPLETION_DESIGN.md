# Shell completion

**Status: IMPLEMENTED 2026-12-21 (ratified Kyle).** Replaces painted's own completion
engine (shipped 0.5, removed here), whose design is in this file's history.

## 1. The contract

Completion belongs to [argcomplete](https://github.com/kislyuk/argcomplete). painted
owes it one thing: an argparse parser that holds every declaration.

```python
import sys
import argcomplete
from painted.cli import app_parser, run_app

argcomplete.autocomplete(app_parser(COMMANDS, prog="hlab"))
sys.exit(run_app(sys.argv[1:], COMMANDS, prog="hlab"))
```

- `app_parser(commands)` covers a `run_app` tool: each command is a subparser.
- `build_parser(...)` already covers a single-command `run_cli` tool.
- The app depends on argcomplete. painted doesn't, and never imports it.

## 2. What the parser holds

What `-h` shows is what completes, because both read the declarations: command names,
aliases and descriptions, `add_args`, `tags`, `prompts`, and the framework's flags. A
completer is argcomplete's own: set `.completer` on an argument, or pass
`Input(completer=)` for the flag a prompt generates.

Left out rather than guessed:

- **`--live`, depth aliases and the budget flags.** An `AppCommand` has no field that
  says its handler declares a stream, `depth_aliases=` or `budgets=`. `-i` and `--static`
  are in: every `run_cli` command takes them.
- **A `default` command's bare arguments.** argparse can't spell "a command name, or
  else that command's first argument".

A `danger=HARD` challenge never completes: the parser names the flag and holds no
trace of the challenge.

## 3. A TAB press loads no renderer

Every TAB starts the program again and pays for whatever it imports. `painted.cli`
resolves names lazily, and `app_runner` and `types` import no renderer, so building the
parser doesn't either. An app keeps that by importing its rendering code inside its
handlers. Gated by `test_pressing_tab_never_loads_the_renderer`.

## 4. Text and `%`

argparse reads help as a %-format string, and argcomplete expands it. Command
descriptions, tag descriptions and prompt questions are plain text, so painted escapes
them on the way in. Help strings an app writes in `add_args` are argparse's, and `-h`
expands them as argparse would.

## 5. Why painted's own engine went

It walked one flat parser, printed its own shell glue and installed it: 1,142 lines for
zsh and bash. argcomplete also descends into nested subparsers, supports more shells,
and has no required dependencies. The engine's one distinct promise, no renderer on
TAB, is a property of what the parser imports, and it holds under argcomplete too.
