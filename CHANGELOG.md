# Changelog

All notable changes to painted are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) — `[Unreleased]` is the
release container, one line per change, linked to its merge commit; the prose
lives on the release page. This project adheres to
[Semantic Versioning](https://semver.org/); pre-1.0, minor versions may carry
breaking changes.

## [0.16.0] — 2026-12-25

### Added

- **`painted demos sandpile` — a new showcase.** The abelian sandpile, animated;
  its still and its animation are the same data by theorem, and a test holds them
  equal. ([b0da0d6](https://github.com/kgruel/painted/commit/b0da0d6))
- **`painted demos gallery` — walk a hall where every other showcase hangs,
  running.** Step up to one and the wall is that demo's own output, cell for cell;
  `painted demos gallery_walk` lets you explore it yourself, and new showcases are
  hung automatically. ([712ec18](https://github.com/kgruel/painted/commit/712ec18))
- **`Block.ref_row(y)` gives the ref of each cell in a row**, beside `row(y)`, or None if the
  block has none.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **Say what your data means, on your own classes.** `painted.meaning` has `Words` (each
  `good`, `warn`, `bad`, `plain`, `loud` or `quiet`), `Bytes`, `Count` and `Percent`. Such a
  field reads as `degraded` in the warning color, `1.8G`, `48,210` or `83%` wherever painted
  shows it; `--json` and `str()` keep the whole value. A dataclass field can also hold the
  plain value, such as `"degraded"` from JSON. `Vocabulary.of(State)` makes a vocabulary of
  one. ([bcd4a1b](https://github.com/kgruel/painted/commit/bcd4a1b))
- **`Table`, `Tree`, `Chart` and `Flame` are pictures of your data** that you make, paint, hand
  to `run_cli`, or put together with other blocks: `paint(Table(services, more=["latency"]))`.
  Make your own with `Picture`. `draw(value)` gives the `Block` of any value, so your own
  drawing has the same words, units and colors. ([428f79e](https://github.com/kgruel/painted/commit/428f79e))
- **`run_cli(picture=)`** says which picture to show of what `fetch` returns: `picture=Table`,
  or a function that makes one, a `Block` or a value. ([428f79e](https://github.com/kgruel/painted/commit/428f79e))
- **`-i` on a table or a tree has a row you're at.** Enter opens a table's row as all its
  fields, and opens or closes a tree's node; Escape goes back. The mouse works too. In an app
  of your own, `Table.window` and `Tree.window` draw it. ([8d47811](https://github.com/kgruel/painted/commit/8d47811))
- **`painted.core` has `truncate_ellipsis`**, beside `display_width`, so an app can cut text to
  columns without importing a private module.
  ([7096081](https://github.com/kgruel/painted/commit/7096081))

### Changed

- **Breaking: the CLI names live only in `painted.cli`.** `run_cli`, `run_app`, `Tag`,
  `CliContext`, `OutputMode`, `AppCommand` and eleven more no longer import from the
  `painted` root. Migrate: `from painted.cli import run_cli`. In return the root is the
  renderer alone, and using it no longer loads the CLI or `argparse`; `Fidelity`,
  `Renderer` and `HeightRenderer` stay at the root.
  ([75ed9f4](https://github.com/kgruel/painted/commit/75ed9f4))
- **Breaking: shell completion is [argcomplete](https://github.com/kislyuk/argcomplete)'s,
  and painted's own engine is gone.** `app_parser(COMMANDS)` gives argcomplete one parser
  holding every command, flag, choice and prompt; `build_parser` covers single-command
  tools. Migrate: add argcomplete to your app and call
  `argcomplete.autocomplete(app_parser(COMMANDS))` before `run_app`. Removed: the
  `completion` command, `run_app(aliases=)`, `complete_via`, `complete_args`,
  `complete_app`, `complete_line`, `Candidate`, `CompletionContext` and `Completer`.
  `Input(completer=)` now takes an argcomplete completer.
  ([4161e2d](https://github.com/kgruel/painted/commit/4161e2d))
- **Breaking: the right half of a wide character is `Cell("", style)`.** It was a space,
  which nothing could tell from a blank. Text and painting build it for you; code that makes
  rows of cells by hand has to write it, because `Block` now refuses half of a wide
  character with a `ContractError` that says so. `Block.row` and `Buffer.get` show it, so
  the characters of a row, joined, are its text. `Buffer.put` refuses `""`: to copy cells
  one by one, skip it, since `put` writes both halves. Older pickles still load.
  ([44e95eb](https://github.com/kgruel/painted/commit/44e95eb))
- **Breaking: `Cell.char` can be several code points**, such as `"🇺🇸"` or `"ที่"`, so
  `ord(cell.char)` can fail. It is always one character as the reader sees it.
  ([b1a56e4](https://github.com/kgruel/painted/commit/b1a56e4))
- **Breaking: `border` refuses a glyph that is not one column wide**, and a `Cell` a
  character that takes no column. Both drew boxes and rows that did not line up.
  ([44e95eb](https://github.com/kgruel/painted/commit/44e95eb))
- **Painting past an edge, filling and printing are faster.** A 100×40 block painted partly
  out of view took 4 ms and takes 0.02 ms, filling a screen went from 1.4 ms to 0.02 ms,
  and printing in color takes about a quarter of the time.
  ([44e95eb](https://github.com/kgruel/painted/commit/44e95eb))
- **Breaking: an `add_args` argument can't use one of painted's own names.** A positional
  called `live` or an option `--max-lines` was read as painted's flag and missing from
  `ctx.args`; it now raises `DeclarationError`, as adding `--json` again does (it raised
  `argparse.ArgumentError`). Migrate: rename it, or give an option its own `dest=`.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **Wrapping text is two to five times faster.** Word and character wrap turn a line into
  cells once, and each row is a slice of them.
  ([7dd90f4](https://github.com/kgruel/painted/commit/7dd90f4))
- **A `timedelta` reads as `340ms`, `1m 5s` or `2d 3h`**, not `0:00:00.340000`, and lines up on
  the right in a table. It rounds; format it yourself where every digit matters.
  ([bcd4a1b](https://github.com/kgruel/painted/commit/bcd4a1b))
- **Breaking: the lenses are gone, and `paint()` takes `depth=`.** A picture is painted by
  itself. Migrate: `paint(x, lens=table_lens)` is `paint(Table(x))`, `table_lens(x, zoom, w)`
  is `Table(x).block(w, fidelity)`, and so for `tree_lens`, `chart_lens` and `flame_lens`.
  `shape_lens(value, …)` is `draw(value)`, which doesn't guess a chart from numbers. `zoom=2`
  was the default and is `depth=1`; the depths are those of `-q`, nothing, `-v` and `-vv`, so
  `zoom=3` with its exact amounts is `depth=3`. A tree has no `root` over it: for one, and for a
  `node=` that counts depths from it, pass `Tree(x, name="root", node=f)`. What each depth
  shows has changed too, so look at your output again.
  `icons=` on these is `use_icons`. ([428f79e](https://github.com/kgruel/painted/commit/428f79e))
- **Breaking: `table()`, `TableState` and `Overflow` are gone.** Migrate:
  `Table(rows, columns=[...]).block(width)`, where a row is a record, a dict, or values in the
  order of the columns, and a cell can be a `Span` or a `Line`. With a cursor it's
  `.window(state, width, height)`, and the state is a `ListState`. `Column` takes the field
  first and then its title: `Column("cpu", "CPU", 9)`. Text is cut with a mark and gives way
  before a column is lost, so `Overflow.FIT` and `ellipsis=` are how it always is; a column of
  ids or of numbers you wrote as text says `min_width=AUTO` to be whole or left out. The height
  of a window has its two rows of heading in it, so `n` rows is `n + 2`. Nothing draws a table
  wider than it's told: for that, take `.block()` and move a `vslice` or a `Buffer` over it.
  ([428f79e](https://github.com/kgruel/painted/commit/428f79e),
  [1dd52b8](https://github.com/kgruel/painted/commit/1dd52b8))
- **Breaking: `data_explorer`, `DataExplorerState`, `DataNode` and `flatten` are gone.** Migrate:
  `Tree(data).window(TreeState(), width, height)`, and `tree.toggled(state)` opens a node. Lists,
  tuples, sets and dataclasses open too, and nothing stops at 50 items. A tree starts open; with
  `Fidelity(0)` it starts closed. ([81d0337](https://github.com/kgruel/painted/commit/81d0337))
- **Several of one of your classes are a table**, in `paint()` and in `run_cli` without a
  renderer, and one that holds more of its own kind is a tree. Plain dicts and lists are still
  written out as what they are. `paint()` no longer stops at 20 items or 200 characters, and
  in a file or a pipe it's as wide as it needs to be, as `run_cli` is.
  ([428f79e](https://github.com/kgruel/painted/commit/428f79e))
- **`run_cli` without a renderer shows your data.** It printed `dict[2], dict[2]` for two
  records and never more than 20 of them, also in a pipe. Now it shows what `paint()` does and
  all of it. `-v` opens one more level, `-vv` every level with each amount exactly, such as
  `1.8G (1,900,000,000 bytes)`, and `-q` is one row. `--max-lines` still limits it.
  ([3297508](https://github.com/kgruel/painted/commit/3297508))
- **`-h` says what the parser knows:** a usage line, what is required, the choices, the
  defaults and the name of a flag's value. Long help wraps beside its term where it was cut
  off. A mistake prints the app's own arguments, without every flag painted adds.
  ([82c8e06](https://github.com/kgruel/painted/commit/82c8e06))
- **`run_app` answers an unknown command with what to type instead:** `Did you mean ops ls?`,
  or the commands there are, and no longer the whole help page.
  ([82c8e06](https://github.com/kgruel/painted/commit/82c8e06))
- **The full screen of `-i` shows its keys.** `q quit  ? keys` is at the end of the last row where there's room,
  and `?` lists them. Escape quits a full-screen stream too.
  ([82c8e06](https://github.com/kgruel/painted/commit/82c8e06))

### Fixed

- **A prompt refused because of `--no-input` says so**, not that stdin isn't a terminal.
  ([0484393](https://github.com/kgruel/painted/commit/0484393))
- **`-h` expands `%(default)s` and `%%` in the help strings of `add_args`**, as argparse
  does, instead of printing them raw.
  ([4161e2d](https://github.com/kgruel/painted/commit/4161e2d))
- **Ctrl-C at a prompt aborts it in streaming commands too.** Under `fetch_stream` it did
  nothing, and pressing Enter next accepted the default, so a `[Y/n]` question the user
  tried to cancel counted as yes.
  ([5270134](https://github.com/kgruel/painted/commit/5270134))
- **`painted demos disk` works on Python 3.11 again.** The demo used 3.12-only
  syntax, so on the 3.11 floor it silently vanished from the demo list; every
  shipped `.py` is now checked to parse at the declared `requires-python`.
  ([a47b3d0](https://github.com/kgruel/painted/commit/a47b3d0))
- **The Fieldwork demo's `-i` no longer hangs off a terminal.** Piped or
  redirected, it prints the static reading and exits; making an already-implied
  facet explicit now says so instead of changing nothing visibly.
  ([5d28176](https://github.com/kgruel/painted/commit/5d28176))
- **Publishing one `ViewportAdapter` `Plan` twice no longer yields colliding
  frame tokens.** Each accepted `publish` now mints its own generation identity,
  so a stale click can't resolve through different content; `Plan` loses its
  `proposed` field. No shipped host published a plan twice. ([02d8f6b](https://github.com/kgruel/painted/commit/02d8f6b))
- **Bars start at zero, in the unit of what they show.** The smallest value drew an empty bar,
  and any data between 0 and 100 was printed as percentages; negative values now extend left
  of a shared zero, and `Percent` says when it is one. A lone spike survives when a long series
  is sampled down, and wide numbers are no longer cut.
  ([c2d7d4d](https://github.com/kgruel/painted/commit/c2d7d4d))
- **FULL record timestamps say Z only for UTC.** A time in another zone now shows its
  offset and a naive one shows neither; both used to be labelled Z unconverted.
  ([c2d7d4d](https://github.com/kgruel/painted/commit/c2d7d4d))
- **Low-attention records go through your `payload_lens`.** They printed the raw payload
  whatever the lens returned, and cut it without an ellipsis.
  ([c2d7d4d](https://github.com/kgruel/painted/commit/c2d7d4d))
- **`--json` writes dataclasses as objects wherever they sit.** A list of rows came out
  as a list of repr strings, exit 0. Data JSON cannot encode, such as a tuple used as a
  dict key, now gives the `{"error": …}` object on stderr and exit 1, not a traceback.
  ([c2d7d4d](https://github.com/kgruel/painted/commit/c2d7d4d))
- **Accents, vowel signs and flags are shown.** Thai, Hindi and Hebrew lost their vowels and
  marks (`ที่นี่` printed `ทน`), a flag took four columns, and `é` as macOS writes it in file
  names came out as `e`. A cell now holds one whole character, measured by wcwidth, which has
  to be 0.8.4 or later. Skin tones and the variation selectors that pick an emoji's look
  (U+FE00–U+FE0F) are never shown.
  ([b1a56e4](https://github.com/kgruel/painted/commit/b1a56e4))
- **One missing metric no longer takes down a live view.** NaN and infinity raised in
  charts, `sparkline` and `cost_meter`; they now show as a gap and leave the scale
  to the other values, as does a dict entry that is not a number, which used to be left
  out. `ProgressState` holds any value to 0.0–1.0 instead of overrunning the bar.
  ([c2d7d4d](https://github.com/kgruel/painted/commit/c2d7d4d))
- **`-h` lists every flag the command takes.** `-i`, `--static` and `--no-input` parsed
  but were never shown; help now reads the parser. `-vh` and `--hel` show painted's help
  instead of argparse's, `-h --verbose` deepens it, and `tool -- -h` passes `-h` through as
  an argument. `app_parser` holds `-i` and `--static` too, so they complete.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **`painted docs <page> -h` and `painted demos <name> -h` show that page's or demo's own
  help**, with its layers and arguments, not the parent command's. A demo that takes no
  flags prints its description instead of starting.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **An unknown command's message is plain when stderr is redirected**, and an unknown demo
  or doc name goes to stderr, not stdout. `app typo 2>log` wrote escape codes to the log.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **`--max-chars` and `--max-lines` limit the default renderer's output at every depth.**
  With `budgets=True` and no renderer they parsed and did nothing below `-vv` for most
  data. A nested value over its budget shows as its count, `dict[3]`.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **`default_mode=OutputMode.AUTO` raises `DeclarationError`.** At a terminal it ran
  nothing and exited 0. Leave it out for the usual behavior.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **Every Python sample in the README and the guides runs.** The modal layer, focus and
  search samples raised, and four components were shown without the size they require.
  ([212800d](https://github.com/kgruel/painted/commit/212800d))
- **A killed program gives the terminal back.** SIGTERM, SIGHUP and SIGQUIT used to leave
  the alternate screen, a hidden cursor, mouse reporting or raw input behind. The process
  still dies by the signal, and a handler your app installed runs instead.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **Ctrl-Z gives the shell a clean terminal, and `fg` brings the app back**, repainted and
  with its keys working. Full-screen apps, live regions and prompts all do this.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **A failing `on_stop` no longer leaves the terminal broken.** The error is shown on the
  normal screen, after the restore.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **An error while resizing ends a full-screen app.** One raised in `layout` or by an
  `on_host_event` sink was logged into the screen and dropped, and `run_cli` returned 0.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **A full-screen app ends when its terminal closes**, even if SIGHUP is ignored. It used
  to wait for ever for a key.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **Your app's own SIGWINCH handler keeps working while a `Surface` runs**, and is still
  there afterwards. It used to be removed.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **A live region as tall as the terminal no longer tears.** Every redraw lost a row and
  showed another twice. Such a frame is now clipped one row earlier, with its `… +N rows`.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **Ctrl-C in the middle of a frame leaves no colour or frozen screen behind.** The terminal
  drops the end of that frame, so painted ends it again.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **`-i` without a keyboard prints instead of trapping you.** `echo x | tool -i` took the
  screen and ignored every key.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **`tool | head -1` ends quietly with status 141**, not with a traceback.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **Ctrl-C on a piped or `--plain` live stream prints its last frame.** It used to print
  nothing. The exit code is still 0.
  ([358378f](https://github.com/kgruel/painted/commit/358378f))
- **Bright colors on a 16-color terminal.** They went out as the wrong escape code:
  white text got a magenta background, and red fell back to the default color. This
  covers hex colors and indexes above 7; named colors were right.
  ([e9e1e05](https://github.com/kgruel/painted/commit/e9e1e05))
- **Hex colors on a 256-color terminal get the nearest color.** `#5f0000`, which the
  terminal has, came out as `#870000`. `render_html` now shows an index as xterm does.
  ([e9e1e05](https://github.com/kgruel/painted/commit/e9e1e05))
- **A live view as wide as the terminal keeps its last column.** Each row erased to the
  end of the line after its last character. Some terminals, GNU screen among them, still
  have the cursor on that character, so a full-width border lost its right side.
  ([e9e1e05](https://github.com/kgruel/painted/commit/e9e1e05))
- **A prompt keeps the colours it began with.** Its question, record line and refusal read
  `NO_COLOR` again while the command ran, so an app that changed it recoloured them.
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **`²` typed at a one-line choice is asked again.** It ended the command with a
  `ValueError`.
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **`default_mode=OutputMode.INTERACTIVE` without a keyboard prints instead of trapping
  you**, as `-i` does. `tool < /dev/null` took the screen and never ended.
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **A renderer that fails under `-i` exits 2 with its message**, as everywhere else, not
  with a traceback. A prompt it asks and you abort no longer exits 0.
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **Aborting a prompt in a full-screen stream prints no asyncio traceback.**
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **A live region taller than the terminal is left whole when it ends.** Its last frame
  stayed cut, with `… +N rows`, though nothing would redraw it.
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **`ctx.mode` is `STATIC` under `--json` at a terminal, unless you ask for another**, as
  documented. It said `LIVE`.
  ([221e599](https://github.com/kgruel/painted/commit/221e599))
- **A declared name that ends in a newline is refused**, like any other that is not
  kebab-case: tags, prompts, vocabularies, roles and ref schemes.
  ([1a55529](https://github.com/kgruel/painted/commit/1a55529))
- **Live output and `PaintedHandler` follow `redirect_stdout` and `redirect_stderr`.** They
  wrote to the streams the program had when painted was imported.
  ([513155c](https://github.com/kgruel/painted/commit/513155c))
- **Word wrap keeps the spaces a line starts with.** `Wrap.WORD` stripped the indentation
  of every line, even one that fit.
  ([a46fb89](https://github.com/kgruel/painted/commit/a46fb89))
- **An animation that computes its colors no longer uses more memory with every frame.**
  Text kept each style it was ever drawn in.
  ([94c163c](https://github.com/kgruel/painted/commit/94c163c))
- **A tab ends a word.** It is shown as a space, but word wrap kept `ab⇥cd` together and
  broke it in the middle.
  ([184d989](https://github.com/kgruel/painted/commit/184d989))
- **Word wrap leaves no blank row for a zero-width character standing alone.** A
  zero-width space between two words as wide as the column took a row to itself.
  ([7c043d1](https://github.com/kgruel/painted/commit/7c043d1))
- **Where a cut is marked, it is marked in one way, down to one column.** `…` stands right
  after the text, in the style and with the link of what it hides; it used to depend on which
  function did the cutting. With one column a value, a tree or a border title shows `…`, where
  it showed a letter that looked like the whole value, or nothing. Long rows in help pages,
  callouts and tracebacks are still clipped with no mark.
  ([bfcaf98](https://github.com/kgruel/painted/commit/bfcaf98))
- **A count is never cut to a smaller number.** `... +12 more` in six columns read
  `... +1`, and a table of 32 rows in one column read `3`. A count that does not fit is now
  left out whole.
  ([b6b965e](https://github.com/kgruel/painted/commit/b6b965e))
- **A flag no longer breaks the screen on a terminal that draws it wider.** Vim's terminal
  gives one four columns, which wrapped at the edge, scrolled the whole screen from the
  bottom corner, and left what followed the flag missing.
  ([bfcaf98](https://github.com/kgruel/painted/commit/bfcaf98))
- **A file name that is not UTF-8 can be drawn.** It raised `UnicodeEncodeError`; in a block,
  the bytes that are not text are now `�`. `paint(name)` alone still prints it as `print` does.
  ([bfcaf98](https://github.com/kgruel/painted/commit/bfcaf98))
- **Marks typed out of order no longer raise.** An `e` with two accents and then a Hindi
  syllable, for one, was a `ContractError`.
  ([e4da8bf](https://github.com/kgruel/painted/commit/e4da8bf))
- **`truncate` takes a negative width as zero**, as `fit_to_width` and `Block.text` do,
  instead of raising.
  ([7c043d1](https://github.com/kgruel/painted/commit/7c043d1))
- **Half a wide character no longer lands in the last column when a region hangs off the
  buffer.** Terminals wrapped it onto the next row, or scrolled the whole screen when it
  was on the last one. It is a blank now, as at any other edge.
  ([369c147](https://github.com/kgruel/painted/commit/369c147))
- **Nothing leaves half a wide character on the screen.** A panel over Chinese or emoji,
  a progress bar of wide glyphs, or `Buffer.put` and `fill` with one could: each terminal
  then showed something else, and some scrolled. The half left over is a blank that keeps
  its style and its link.
  ([44e95eb](https://github.com/kgruel/painted/commit/44e95eb))
- **A tab or another control character written into a buffer covers what was there.**
  `put_text` and `Line.paint` skipped it, so the old character showed through.
  ([44e95eb](https://github.com/kgruel/painted/commit/44e95eb))
- **A click after a resize names the row under it.** When the frame grew while the host
  followed a selected row near the end, the window kept a position past the end.
  ([9e38217](https://github.com/kgruel/painted/commit/9e38217))
- **`text_input` always shows its cursor.** It vanished after a wide character at the end
  of a full field, and inside a letter typed as letter plus accent.
  ([6987aee](https://github.com/kgruel/painted/commit/6987aee))
- **A value whose `__str__` raises, or an integer too long to print, no longer stops a
  picture or a record.** It shows as `<unrepresentable>`; a chart shows an
  integer too large for a float as a gap.
  ([6987aee](https://github.com/kgruel/painted/commit/6987aee))
- **Records take payload values of any type.** A number as the topic of a `decision`, or a
  list as the name of a `task`, raised.
  ([6987aee](https://github.com/kgruel/painted/commit/6987aee))
- **`record_timeline` and `record_map` mark their counts when cut**, as every other row.
  ([6987aee](https://github.com/kgruel/painted/commit/6987aee))
- **Ctrl-C while a link is drawn no longer leaves it open** over everything printed after it.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **A live stream that fails to open is an error, with exit 1.** With `live_delivery="surface"`
  it left a blank screen until you pressed `q`, and exited 0.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **An in-place redraw with no rows no longer writes over the line above it.**
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **The `… +N rows` mark fits a narrow window.** It wrapped, and the next redraw was a row off.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **A bar chart shows whole numbers with a wide `bar_fill`.** `1234` was cut to `1`.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **A flame graph draws no bar for zero**, and a line break in a label adds no row.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **A record's summary says `ok=False` and `count=0`.** Both were left out as if they were empty.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **What a budget leaves out of a set stays out in a narrow window**, and a value nested too deep
  to check is shown as its count.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **A list cut to its width ends in the ambient `…`**, and a wider one never shows fewer items.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **A `HARD` confirm refuses a challenge that is not shown as it is written**, such as an emoji
  with a skin tone. Typing what was on the screen cancelled.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **Less than no space is none.** A negative `gap` or `pad` made rows longer than their block.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **Joining many blocks in a row takes time in proportion.** 2,000 took a quarter of a second.
  ([eec6f32](https://github.com/kgruel/painted/commit/eec6f32))
- **Tables and `list_view` keep refs.** A `Span`'s `ref` was lost, so a click on a row found
  nothing and a cell was never a link.
  ([83f4a57](https://github.com/kgruel/painted/commit/83f4a57))

## [0.15.0] — 2026-09-28

### Changed

- **CLI errors no longer ride stdout, and multi-line error messages keep their
  line structure.** Every format — rendered, `--plain`, `--json` (the
  `{"error": …}` object included) — now emits fetch/render errors on stderr,
  so piping or capturing stdout never mistakes an error for data; scripts that
  parsed errors from stdout must read stderr instead (exit codes are
  unchanged). ([782e269](https://github.com/kgruel/painted/commit/782e269))
- **`Block.text` honors newlines as declared line structure.** A `\n` (or CRLF
  pair) is a hard break — the wrap mode applies within each line — where it was
  previously scrubbed to a space; a block built from multi-line text is now as
  tall as its line count, so callers relying on the old silent flattening must
  pre-flatten themselves.
  ([ac6c72b](https://github.com/kgruel/painted/commit/ac6c72b))
- **The styled path honors newlines too: `Line.to_block`/`Line.wrap` and
  `Block.column`.** A `\n` inside a `Span` or a column entry is the same hard
  break (refs survive on every fragment; natural width is the widest line);
  `callout` keeps its one-row-per-slot contract by flattening explicitly.
  ([30cac32](https://github.com/kgruel/painted/commit/30cac32))
- **Styled text renders up to 20x faster.** Wrapping and materialization now
  share one run-batched engine, so multi-span `Line.to_block`/`Line.wrap` and
  wrapped `Block.text` no longer pay a per-character tax (single-line
  `Block.text` is unchanged within noise). Traceback headers now split message
  lines only on `\n`/CRLF — the declared break vocabulary — not `splitlines`'
  exotic breaks, and a trailing newline keeps its blank row. Width measurement
  is now cell-accurate everywhere: `Span.width`/`Line.width` (and
  `display_width`) count the cells that actually render — non-printables no
  longer fall back to `len()`, and ZWJ/emoji clusters measure per character
  (`Span("👩‍💻").width` is now 4, matching the two wide cells painted
  renders, where sequence-aware `wcswidth` said 2 and could crash the wrap
  engine) — so measuring before materializing always agrees.
  ([8954229](https://github.com/kgruel/painted/commit/8954229))

- **Watch real terminal recordings on the website homepage and focus-form demo.**
  Native playback controls, posters, and visible descriptions accompany
  drift-checked media metadata; guide demo links now open their detail pages.
  ([5ae9062](https://github.com/kgruel/painted/commit/5ae9062b3fac16fdf67388eaf0414b6f9da603af))

### Added

- **Explore two-source wave interference with `painted demos interference`.**
  Reproducible stills and live animation include opposed phases and signed colorless output.
  ([6a215c1](https://github.com/kgruel/painted/commit/6a215c190f1de2c6a63a156c1f71d197f0e40cff))
- **Explore historical operational evidence with the Fieldwork demo.** Search
  records, follow explicit references, and retrace readings in the CLI or TUI.
  ([809cfa1](https://github.com/kgruel/painted/commit/809cfa1f16b9b0abb12555e9745562c8c0c8744a))

- **`table_lens` renders ordered record sequences as static tables in one call.**
  `paint(rows, lens=table_lens)` derives columns from dict keys, dataclass fields
  or NamedTuples, honoring `repr=False`, Enum names and ordinary numeric
  alignment. Unsupported rows and LF/CR cells or headers are refused; other
  C0/C1 controls become spaces. Counts, exact widths and positional `Column`
  overrides work without selection or scroll state.
  ([b219f11](https://github.com/kgruel/painted/commit/b219f110df1de62b7f45c287db5f6ac15c399319))
  Column-count mismatch diagnostics quote field names without emitting active
  terminal controls or line breaks.
  ([2a164bb](https://github.com/kgruel/painted/commit/2a164bbebcf95367ab67f490addb073c28f4e41c))
- **`Block.text` no longer requires a `style` argument.** `Block.text("hi")`
  now matches `Span`, `Line.plain` and `Cell`, which have always defaulted to
  an unstyled `Style()`.
  ([b219f11](https://github.com/kgruel/painted/commit/b219f110df1de62b7f45c287db5f6ac15c399319))

### Fixed

- **A `Line` built from a list of spans no longer breaks `table()`.** `Line`
  now normalizes any sequence to a tuple at construction, as `Block` and
  `IconSet` already did — previously `Line([Span("x")])` measured, blocked and
  wrapped correctly, then raised `TypeError: can only concatenate list (not
  "tuple") to list` from inside `table()`'s cell padding. The same
  normalization now covers every sequence field on the stable surface
  (`Doc.body`, `Section.body`, `Defs.items`, `Items.entries`, `Palette.series`,
  `IconSet.sparkline`, `SpinnerFrames.frames`, `DataNode.path`), held together
  by an enumerating test rather than by whoever remembers the rule.
  ([b219f11](https://github.com/kgruel/painted/commit/b219f110df1de62b7f45c287db5f6ac15c399319))

- **Verbose development checks complete through prompt and live-offer tests.**
  Terminal-size test doubles no longer break pytest reporting.
  ([1ad60dd](https://github.com/kgruel/painted/commit/1ad60ddb3317f199d7bfa4805bf5678ad801132d))

## [0.14.0] — 2026-08-13

The **honesty remediation** (0.14) — RENDER_MODEL.md law 6 ("the layer that
*knowingly* discards requested semantic content owes evidence of the loss")
becomes **current fact** rather than target invariant. The 2026-07-10 render-
model audit found the open silent-cut sites; this milestone closes them,
component by component, and rules the residual silent set closed. No new design
doc — the design is law 6; the ruling of record is the store decision
`design/honesty-remediation-scope` (Kyle, 2026-07-18). Built as five slices
(S1–S5) plus this close-out. The renderer contract is untouched: evidence is a
reserved *row* on the vertical axis, never a width-perturbing rail, so a
height-only re-slice still needs no re-render.

Semver-minor. One deliberate contract tightening is called out under Changed
(the tree `node_renderer` one-row offer). The added evidence changes what
overflowing content renders — a marker now appears where content was silently
cut — but a render that *fits* is byte-identical to before (a mark without loss
would be false evidence), pinned by exact-fit byte comparisons.

Riding along, because the demo curriculum ships inside the wheel: the
**showcase** tier grew two demos and an interactive example while this release
sat uncut, plus a shared harness, a maker's plaque, and one library-visible
change to the `painted demos` runner. Those are listed below beside the
remediation.

### Added

- **Showcase: `harmonograph` and `mandelbrot`** (`painted demos harmonograph`,
  `painted demos mandelbrot`). The harmonograph draws four pendulums into
  eight-dot Braille subpixels, declaring its color/glyph carriers rather than
  probing the terminal; the Mandelbrot renders escape time with an *honest*
  black — the unknown (still-bounded) interior is declared as unknown, not
  colored as if resolved, and `--proof` is honored in the colorless carrier too.

- **Example: `harmonograph_lab`** (`painted demos harmonograph_lab`) — the
  harmonograph score as an instrument: an interactive Surface app for playing
  the four-pendulum parameters and watching the figure answer.

- **The showcase harness and the maker's plaque** (`demos/showcase/_harness.py`,
  `demos/showcase/_plaque.py`). The harness carries the animation loop and CLI
  shape so a showcase file can be just its demo; the plaque gives a maker's note
  one form (`Plaque` + `render_plaque` + the shared `NOTE_TAG`) — named-only
  (`--note`, implied at no depth), capped, and signed, with those conventions
  held by tests rather than by review.

### Changed

- **Windowed components mark viewport overflow** (`list_view`, `table`,
  `data_explorer`; `painted.views`, RENDER_MODEL law 6 / S1). When content
  overflows the visible window, the last body row is reserved for the shared
  `evidence_row` ("N more rows"); a fitting window renders full-height and
  markerless. The three hosts adopt one shared `frame_capacity` (the private
  `_content_capacity` dissolved), and that capacity governs cursor/offset/paging
  so the selected final item stays visible above the reserved mark. Over-wide
  list rows get a row-tail ellipsis (the component owns the cut) with a
  one-cell physical-space waiver; `data_explorer` deep prefixes ellipsize the
  same way.

- **`table` exposes wholly-hidden columns under `Overflow.CLIP`** (`painted.views`
  / S2). A CLIP cut that drops whole trailing columns now folds a `+Nc` badge
  into the right-edge ellipsis (RENDER_MODEL law 6's own table example) — the
  exact count of columns cut away, computed by a fixed-point marker feed into
  the existing truncation path (no new truncation path). A partial clip of the
  last visible column stays a plain uncounted ellipsis; the badge is waived only
  when the marker cannot fit. `Column(ellipsis=False)`'s per-cell right-cut stays
  the declared (silent) contract.

- **`tree_lens` marks subtree drops** (`painted.views` / S3). When indentation
  exhausts the width budget and a child row plus its whole subtree are dropped,
  the lens emits a `… N nodes hidden` evidence line — with `N` the exact count
  of nodes the renderer *would* have drawn for that subtree at the current zoom
  (cyclic nodes redrawn per level until the zoom budget runs out, mirroring the
  renderer). Evidence for a contiguous dropped run flushes at the run's position
  (no equal-prefix-width assumption across siblings). A tree that fits renders
  markerless.

- **`tree_lens` `node_renderer` is a one-row offer — the ruled contract
  tightening** (`painted.views` / S3). A custom `node_renderer` callback that
  returns a block taller than one row now raises `ContractError` (naming the
  offending height), where before a taller block would silently corrupt the
  tree's row layout. This is a deliberate semver-minor tightening of the
  callback contract: the callback's *actual* cells are fitted content-aware to
  the node's column (real-content cuts mark; trailing-padding cuts stay clean;
  refs travel with their cells), never label-substituted.

- **`flame_lens` marks merged remainders** (`painted.views` / S4). A positive-
  valued segment that would be allocated zero cells (below-raster) no longer
  silently vanishes: dropped positives fold into a muted `+N` remainder segment
  at the row's tail — the aggregate *is* the evidence, chart-shaped — with a
  fixed-point reserve-and-fold on the merged share. Zero-valued segments owe
  nothing (zero cells for zero value is the proportional truth). Labels wider
  than their segment ellipsize in both orientations. The rule recurses at every
  depth; the muted role is pinned through ANSI (dim) and HTML (opacity).

- **`record_line`, `record_timeline`, `record_map`, and `border` own their
  caller-side cuts** (`painted.views` / `painted.core` / S5). `record_line`
  MINIMAL marks its own summary cut (the caller owns the mark — `Block.text`'s
  `Wrap.NONE` exemption does not transfer to it). `record_timeline`/`record_map`
  degrade non-negatively at narrow width (an exact-width marker row; a row-drop
  waiver only when the marker itself cannot fit). `border()` ellipsizes an
  over-long title into the top-border's capacity via explicit content-before-
  chrome capacity tiers (robust to wide-leading and zero-width-combiner titles).

- **The law-6 invariant is now gated, not disciplined** (`tests/`). Every marked
  path is pinned in `tests/unit/test_render_model_laws.py::TestLaw6EvidencePins`
  (Unicode + ASCII degradation, exact-fit byte comparisons, degenerate widths),
  and the ruled silent-cut exempt set — `Block.text` `Wrap.NONE` default,
  `Buffer.put`/`Block.paint`/`Line.truncate`/`Line.to_block`,
  `Column(ellipsis=False)`, `record_line` DETAILED field selection, and the tree
  width-1 label clip — is encoded as a **shrink-only allowlist ratchet** in the
  architecture tier (`test_law6_silent_exemptions_are_real_and_shrink_only`).
  Each exemption is anchored to a verifiable code fact (a parameter/field
  default, the absence of a mark call, the width-1 waiver guard); a listed site
  that starts marking, or a new silent path added without an evidence mark,
  fails the gate.

- **`painted demos <name>` puts a demo's own directory on `sys.path`**
  (`_demo_cli.py`). The first-party runner now gives a demo the third thing a
  real `uv run` of the script gives it — its own directory as an import root —
  so a demo can import a private sibling (`from _plaque import Plaque`). The
  path is *appended*, never inserted, so a demo directory cannot shadow the
  stdlib, and it is restored beside `argv` and `sys.modules` in `finally`. Every
  loader (this runner, `uv run`, the capture tool, the test suite) now resolves
  sibling imports identically.

- **Demos drop their PEP 723 headers** (`demos/`). The header promised each file
  was a standalone script; once demos began importing private siblings that
  promise was false for a whole tier. Loader parity replaces it — the guarantee
  is now that every loader offers the same import path, pinned by a smoke test,
  rather than that every file stands alone.

### Fixed

- **Deep flame rows (depth 4+) now render** (`views/lens/flame.py` / S4). A
  pre-existing bug discarded all but `sub_rows[1]`, so flame graphs never drew
  below the fourth depth — the deep bands were silently absent. Surfaced by the
  law-6 audit; fixed independently of the evidence work.

- **Flame recursive-band footprint no longer bleeds** (`views/lens/flame.py` /
  S4). Two sites where a recursive band overran its footprint are pinned: a
  trailing zero-valued segment floored a band under its footprint, and a missing
  `fit_to_width` before a join let a child band exceed its parent's width.
  Red/green-verified boundary pins.

## [0.13.0] — 2026-07-18

The **host rung** (0.13, M6) — the interactive delivery rung, ratified as
`docs/HOST_RUNG_DESIGN.md` and built as five slices (S1–S5) plus a
forcing-consumer exercise (tasked's `ls_view`/`show_view` travel all four
rungs unchanged). One semantic renderer now reaches STATIC, LIVE, and both
arms of interactive delivery under the render model's dual allocation
contract: the **offered arm** (a height-aware renderer accepts the host's
exact allocation) and the **omitted arm** (a natural-height renderer is
mounted into a framework-owned scrollable viewport with law-6 overflow
evidence). The renderer signature stays `(data, fidelity, width) → Block` —
height appears only at the separately declared binding, never threaded
through the base contract.

### Added

- **`HeightRenderer` and the `height_renderer=` binding** (`painted.cli`,
  HOST_RUNG_DESIGN §3–4) — the offered arm. A height-aware callable
  `(data, fidelity, width, *, height: int | None) → Block`, declared beside
  (and mutually exclusive with) `renderer=`; the parameter name selects the
  callable contract. The three-row offer matrix governs what `height` is
  offered: an exact `H` only where the host owns a bounded region
  (interactive; alt-screen LIVE), `None` everywhere else — STATIC on a TTY is
  fenced to `height=None` unconditionally (no screenful synthesis). The offer
  is exact: a returned block whose height differs from an offered `H` raises
  `ContractError`; `H=0` is valid (exact zero-height block, evidence waived).

- **`painted.host`** — the omitted arm's viewport adapter. `ViewportAdapter`
  (frozen state, pure transitions) with `RenderKey`/`Plan`/`RenderAction`/
  `Frame`/`FrameToken`/`FrameRegion`/`Hit`: ticket-based publish, fork-safe
  generation identity (per-plan sentinel — provenance, not a counter),
  intent-before-geometry scroll math, the ratified width-reflow anchor
  precedence (follow → cursor → visible semantic ref → numeric clamp →
  top-reset on new content identity), the qualified resize matrix, and
  hit-testing where `Frame`+`FrameToken` are inseparable — frame identity IS
  the screen↔content mapping, so stale tokens can never mistranslate a click.

- **The inward host-event seam** (`painted.host`, HOST_RUNG_DESIGN §7) —
  `HostEvent` union (`HostViewportEvent` | `HostHitEvent` | `HostQuitEvent`),
  each event carrying two `FrameToken`s: `observed` (the displayed mapping
  the input occurred against — frozen across a drain batch) and `current`
  (the installed post-transition mapping). `HostViewportEvent` wraps a typed
  `ViewportChange` reason (`ScrollChange`/`FollowChange`/`CursorFollowChange`/
  `ResizeChange`). Declared as `on_host_event=` on the hosts — `run_cli`,
  `HostSurface`, `StreamSurface` — never on the renderer binding: accepting
  host input is session behavior; the semantic renderer stays unchanged
  across the four rungs. Delivery is synchronous, exactly once, after the
  pure transition installs; handler failure fails the active delivery (never
  swallowed, never rerouted to `emit`, which stays outward-only). Eventless
  routes (STATIC, pipes, the offered arm) fire zero events — honesty, not
  omission.

- **`HostSurface` / `HostRender`** (`painted.tui`) — the interactive host
  that `run_cli` INTERACTIVE mounts either arm into: offered-arm `H` from
  real Surface geometry with exactness verification; omitted-arm
  `ViewportAdapter` with scroll/wheel routing, follow, and evidence.

- **`evidence_row` / `assemble_frame`** (`painted.views`) — the law-6 scroll
  evidence as a public artifact: a reserved evidence ROW (never a rail — a
  rail would perturb the width offer and break height-only re-slice) counting
  hidden rows above/below, plus the frame assembler that composes content
  window + evidence into an exact-height block.

- **`IconSet.scroll_up` / `scroll_down`** glyph slots (`▲`/`▼`, ASCII `^`/`v`)
  — appended after every pre-existing field, so positional constructions keep
  their original bindings.

- **Universal `-i`** — every command now accepts `-i` (the host rung makes it
  honest everywhere): ANSI capability is context-derived (mode degrades off a
  TTY; ANSI is never granted by mode), and non-TTY `-i` falls back to LIVE.

### Changed

- **`StreamSurface` rebuilt on the omitted-arm machinery** — the alt-screen
  streaming tier now composes the same `HostViewport` controller as
  `HostSurface` (shared at root across the cli→tui seam): scrollable
  tail with follow intent preserved across publishes, coalesce-to-latest
  accepted-and-documented, publish-once across a mid-pending resize, and
  evidence below-counts that grow while scrolled up. A long-running stream is
  no longer a fire-hose you can only watch.

- **`docs/VIEWPORT_DESIGN.md` absorbed** into HOST_RUNG_DESIGN.md and
  deleted (preserved in git); `docs/LIVE_DELIVERY_DESIGN.md` §10 amended
  (finalize semantics, doc-only).

## [0.12.1] — 2026-07-15

### Fixed

- **Completion glue registers alias program names** — `run_app` (and
  `completion_handler` / `install_completion` beneath it) accepts
  `aliases: Sequence[str] = ()`, alternate entry points of the same CLI
  declared by the consuming app (never auto-detected). The zsh glue emits a
  multi-name `#compdef`; bash registers `complete -F` per name over the one
  shared function (its body was already invocation-agnostic via
  `${words[1]}`). Previously only the primary `prog` was registered, so an
  alias entry point (e.g. loops' `sl`) silently fell back to the shell's
  default file completion. Default `aliases=()` output is byte-identical to
  0.12.0.

## [0.12.0] — 2026-07-14

The **capability vocabulary** (0.12, M5) — the sixth content-affecting ambient
channel, ratified as `docs/RENDERER_CONTRACT_DESIGN.md` §9 and built as five
slices (M5-a–e). A frozen `Capabilities` value (three boolean facets: `color`,
`glyph`, `link`) tells a renderer which visual carriers the destination
supports at the moment content is *chosen* — never re-deciding how it is
serialized (`ColorDepth` downsampling and `IconSet` fallback stay fenced off).
Hosts set it with a bracket; the renderer signature stays
`(data, fidelity, width)` — the 0.11 contract unbroken one milestone later.

### Added

- **`Capabilities`, `current_capabilities()`, `use_capabilities()`,
  `reset_capabilities()`** (`painted.capabilities`,
  `docs/RENDERER_CONTRACT_DESIGN.md` §9) — the capability vocabulary and its
  ambient channel. `current_capabilities()` reads a frozen `Capabilities`
  value from a ContextVar at the point of consumption (the `current_palette()`
  shape); `use_capabilities()` is both setter and scoped context manager.
  Facets are deliberately boolean — *may* the renderer choose a color-bearing
  form, non-ASCII carrier families, link carriers — leaving *how much* and
  *which* to the existing mechanisms.
- **Host capability brackets** — `run_cli` sets the bracket at dispatch per
  delivery, `Surface` hosts at frame time, `paint()` from the resolved file.
  Any host sets the bracket instead of fabricating a `CliContext`; the
  fabricated-context pattern (the `ResponsiveSurface` lesson) is dissolved.
- **`print_block(..., no_color=)` and `InPlaceRenderer(no_color=)`** — additive
  keyword passthroughs to the serializing `Writer`
  (`docs/RENDERER_CONTRACT_DESIGN.md` §9.1). A host that has already resolved a
  delivery's `NO_COLOR` snapshot passes that exact value so the capability
  bracket and the serializer share one resolution — a mid-run environment change
  cannot split content choice from serialization. `None` (the default) keeps the
  prior ambient env resolution, so existing call sites are unchanged.

### Changed

- **Forced `ColorDepth.NONE` now suppresses color** (`core/writer.py`
  `apply_style`, `docs/RENDERER_CONTRACT_DESIGN.md` §9.4). A behavior-tightening
  correction: `NONE` denotes a colorless destination, so the writer now drops
  fg/bg for it — the `NO_COLOR` shape, with bold/underline/etc. kept — where it
  previously emitted basic (16-color) codes. That old behavior disagreed with
  `diagnostics.py`, which already read `NONE` as colorless; the writer now sides
  with the honest interpretation. Positive depths downsample as before.

### Deprecated

- **`render=` now warns `DeprecationWarning`** (M5-d, `docs/RENDERER_CONTRACT_DESIGN.md`
  §§3, 12). The 0.11 sequencing promise executes: the gate held silent while
  `raymarch`/`starmap` were blocked on the capability vocabulary, and opens now
  that both migrated to `renderer=` (M5-c). The warning fires once, at
  `CliRunner` construction — never per frame — naming the replacement
  (`renderer=(data, fidelity, width)`) and the design doc; `renderer=` and the
  transcription default (neither declared) stay warning-silent. `render=` is
  removed at 1.0.

### Fixed

- **Intercepted subcommand `-h` now renders the framework grammar groups**
  (`cli/help.py`). A subcommand's help previously showed only its declared
  domain flags, while shell completion (the parser's third reflection) offered
  the universal framework flags too — the two reflections disagreed. Help now
  documents the framework tier at the subordinated depth, restoring
  reflection parity.

## [0.11.0] — 2026-07-13

The **renderer contract** (0.11, M4) — the framework-seam renderer boundary
`(data, fidelity, width) → Block`, ratified in `docs/RENDERER_CONTRACT_DESIGN.md`
and built as five slices (S1–S5), reviewed whole-branch before the cut.

### Added

- **`renderer=` — the renderer contract arrives at `run_cli`/`CliRunner`** (S1,
  `docs/RENDERER_CONTRACT_DESIGN.md` §§1, 3). A keyword-only parameter taking the
  `(data, fidelity, width) → Block` callable: the semantic renderer given only
  its three inputs — the domain state, the compiled `Fidelity` **intact** (never
  decomposed into loose kwargs), and the offered width. It sits beside legacy
  `render=` (the `(ctx, data)` callback), which keeps working unchanged through a
  deprecation window — no runtime warning in 0.11 (that gate opens at 0.12).
- **`Renderer` — the contract as a published type, in `painted.core`.** The
  render model's central unit joins the semver-stable core surface (guarded by
  `tests/unit/test_public_api.py`), beside the `Fidelity` spec it references — so
  the 0.13 host rung can run the same renderer through `Surface` without a
  `tui`→`cli` import. `painted.cli` re-exports it for convenience.
- **The width offer seam — `_offered_width`** (S2, `docs/RENDERER_CONTRACT_DESIGN.md`
  §§5–6). A `renderer=` is offered `ctx.width` under STATIC+TTY and `None`
  (natural sizing) under any non-TTY — never a fabricated column count for a
  pipe. Both live hosts (`InPlaceRenderer`, `StreamSurface`) re-offer the
  buffer's *current* geometry on every frame, so a mid-run resize re-enters the
  renderer as changed input rather than a once-captured detection-time width.
- **`ref_schemes=` — the framework-tier denotation declaration** (S4,
  `docs/RENDERER_CONTRACT_DESIGN.md` §7). Static (a tuple of `RefScheme`) or
  callable (`state -> tuple[RefScheme, ...]`, re-evaluated once per fetch
  event) forms resolve after each fetch and install as a bracket around
  render through serialization/flush: the
  prior ambient `use_refs` state is preserved and restored, and
  `ref_schemes=[]` disables ambient resolution for the run without leaking
  into the next one. A raising callable's exception enters the render-error
  path unchanged (never wrapped in `ContractError`); an invalid static
  sequence faults at `CliRunner` construction, before any cycle starts.
- **The transcription default — `run_cli` with neither `render=` nor
  `renderer=`** (S3, `docs/RENDERER_CONTRACT_DESIGN.md` §4). The framework renders
  by **transcription**: the fetched data is transcribed (declared-not-invented,
  recursive + wide) through the same `(data, fidelity, width)` contract as any
  authored renderer — "optional renderer" dissolves, there is always a renderer.
  It is a default *renderer*, not a `paint()` call: the compiled `Fidelity` and
  the offered width flow through intact, so `-q`/`-v` and declared budgets visibly
  change the default output. `depth_aliases` and `budgets=True` stay valid on this
  form. The *neither* `@overload` is published (with `fetch` required), so the
  call form is spelled the moment it behaves.

### Changed

- **Render-path declaration validation moves to runner construction**
  (`CliRunner.__post_init__`), not parser construction. The empty-argv fast path
  never builds a parser, and neither `render`/`renderer`/`fetch` mints a flag, so
  a parser-time check would never fire on the bare `tool` invocation. Declaring
  **both** `render=` and `renderer=`, or a missing `fetch=`, each raises
  `DeclarationError` at construction. Declaring **neither** installs the
  transcription default (§4).
- **`tags=` without a renderer faults at construction** (S3, §4). Transcription
  cannot consume `fidelity.visible` — it has no way to map app-domain facet names
  onto arbitrary data — so a declared `Tag` under the default renderer would mint
  a dead `--{name}` flag, the honesty violation `FIDELITY_DESIGN` §1 calls
  structurally impossible. `tags=` with neither `render=` nor `renderer=`
  therefore raises `DeclarationError`, taking the old *neither* fault's place.
- **`transcribe` and `shape_lens` widen to `width: int | None`** (S3, §4) — the
  0.10.1 width law ("absent is natural") reaching the transcription core and the
  exploration entry. `None` propagates through the shared recursive core as
  unconstrained natural sizing; every existing `int` call is byte-identical.
  Inference needs a column budget (chart bars, tree indents are width-consuming),
  so `shape_lens` under a `None` width transcribes the declared shape rather than
  guessing a chart/tree — the guess resumes the moment a width is offered.

**Compatibility** (`docs/RENDERER_CONTRACT_DESIGN.md` §12). `renderer=` and
`ref_schemes=` are additive — no existing `run_cli`/`CliRunner` call needs to
change. `render=` is **documented legacy** as of this release: it keeps
working unchanged, with no runtime warning; a `DeprecationWarning` is deferred
to 0.12, and removal rides the 1.0 freeze window alongside `show()`. Internal
demos and tests were flipped to `renderer=` in the same change that lands
this section (S5) — `raymarch.py` and `starmap.py` deliberately stay on
`render=` until 0.12, as the documented reason the warning gate waits.

## [0.10.1] — 2026-07-11

A patch cut from the first loops-adoption-spike evidence (roadmap M3): two consumer-recorded workarounds dissolve. Both changes derive from declarations that already existed — the width contract applied uniformly, and section identity read off the declared tree.

### Added

- **Headed sections are addressable** (`docs/DOC_IR_DESIGN.md`, the 0.10.1 anchors amendment). `to_html` stamps `<section id="…">` on every headed section: heading-slug ids (lowercased, non-alphanumeric runs collapsed to hyphens), deduplicated in document order. Ids derive from the **declared tree only** — neither the hint (a tier-1 reveal) nor disclosure state participates, and a hidden duplicate still reserves its number, so a deep link survives the reader turning fidelity up or down. Unnamed sections declare no identity and get no id. `section_anchors(doc)` joins `painted.publish` (semver-guarded) so a consumer's outline walk reads the SAME map `to_html` stamps from — the loops inquiry article regexed painted's emitted HTML to inject exactly these ids, coupling itself to the serialization's whitespace; that post-pass now deletes.

### Fixed

- **`width=None` is natural in `Block.empty` and `Line.to_block`** — the width contract ("absent is natural") applied to the two constructors that refused it while their sibling `Block.text` accepted it. `Block.empty(None, h)` sizes naturally (zero-width rows — the vertical-spacer idiom for width-None lens paths, closing the `Block.text('', Style())` workaround); `Line.to_block(None)` takes the Line's own display width instead of raising `TypeError`. Consumer-recorded: hit twice in loops' store lens.

## [0.10.0] — 2026-07-11

This release ships **the semantic tree** — the ratified 0.10 amendment to `docs/DOC_IR_DESIGN.md`, earned by trifecta evidence: two worlds (painted's docs site and loops' inquiry article) realize one `Doc` tree as sibling outputs, and the second could reach the publisher only through an `importlib` path hack against a repo checkout. The publisher now ships in the wheel (`painted.publish`), the Inline union settles with `Link` riding the existing ref channel through both projectors, and the node vocabulary graduates through the one-way semver door. Riding along: the render-model laws became executable gates (Milestone 1), `InPlaceRenderer` declares its oversized-frame behavior (RENDER_MODEL §7 Q2b — silent tearing was the one answer the model forbade), and the last `-h` interception asymmetry closes.

### Added

- **`painted.publish` — the doc-IR publisher joins the semver-stable surface.** `to_html(doc, *, fidelity=None)` and `published_fidelity(doc)` move from `tools/doc_publish.py` (which dissolves) into a root module beside `display.py` — the terminal-side entry and the foreign-semantics side, siblings. The category boundary is unchanged (a publisher emits foreign semantics, `<section>`/`<h2>`/`<dl>`, never a `Block`); what moved is the packaging: a second *world* consuming the publisher makes it library surface. Guarded by its own bidirectional snapshot (`STABLE_PUBLISH_SURFACE`).
- **The Inline union settles: `Inline = str | tuple[str | Link, ...]`.** Inside the tuple, plain `str` *is* the text span; `Link(text, target)` is the first rich member, its `target` a ref (`"scheme:value"`) resolved through the declared `RefScheme` — the existing denotation channel, not a new one. One shared walk (`inline_spans`) feeds both projectors, so the two sinks cannot render a span differently: `doc_lens` stamps `ref=target` on the text's cells (the writer's OSC 8 emission and `render_html`'s `<a href>` wrapping already honor it), and `to_html` resolves the same target through the same `resolve_ref` for its chrome anchors. Identical inertness: an undeclared scheme renders `text` as plain content in *both* worlds — painted never invents URIs. Inline positions: `Prose.content`, `Def.summary`/`detail`, `Items.entries`.
- **`Span.ref` — the denotation channel reaches the text primitives.** A `Span` optionally carries a ref, and every `Line` sink honors it the way it honors the span's style: `to_block` stamps it per cell (a wide glyph's placeholder included), `wrap` carries it across line breaks on every fragment (the styled wrap engine's char stream grew a ref lane — one engine, no parallel logic), `truncate` keeps it on the cut span, and `paint` writes it through `put_text`'s new `ref=` parameter (a ref-less write un-links; a write always wins). Ref grids allocate only when a ref is actually present.
- **The doc vocabulary exports.** `Doc`, `Section`, `Prose`, `Def`, `Defs`, `Items`, `Code`, `Figure`, `Link`, and `doc_lens` graduate into `painted.core.__all__` under the semver guard. The disclosure walk (`visible_body`/`capped`) stays unexported — it is the mechanism that guarantees the sinks disclose identically, and painted's two projectors are its only sanctioned readers. `Code(ref=)`'s deprecated alias keeps its 1.0 removal clock.
- **`InPlaceRenderer` declares its oversized-frame behavior: clip with evidence** (`docs/LIVE_DELIVERY_DESIGN.md` §10). A live frame taller than the viewport cannot be repainted — its top rows are already released to scrollback — so on a TTY, `render()` keeps the top rows and a dim `… +N rows` marker (ambient icon set, ASCII degradation) takes the last line. `finalize()`'s deposit writes full height (it belongs to terminal history; nothing repaints after it), and a non-TTY stream has no viewport, so it is never clipped. Previously an oversized frame tore silently — the one behavior the render model forbids outright.
- **The render-model laws are executable gates** (`tests/unit/test_render_model_laws.py`, roadmap Milestone 1). Law 4 (destination independence): identical declarations + argv compile to identical `Fidelity` whatever the terminal, behaviorally and statically. Law 8 (no downstream policy): delivery modules cannot import disclosure policy, with `core/doc.py` the named — and asserted-real — exception. Law 6 (omission evidence): the marked truncation paths are pinned, now including the oversized-frame marker. Law 1 rides in `tests/integration/test_cross_host_content.py`: static and live paths produce equal content Blocks before serialization.

### Changed

- **A tags-only `AppCommand` now intercepts `-h`** — the last asymmetric declaration mirror, one seam over from the 0.9 prompts fix. Any declaration mirror (`help_args`, `add_args`, `prompts`, now `tags`) opts the command into interception; the intercepted help renders the declared Layers group. Behavior change: such a command's handler no longer sees `-h` — the intercepted render (same declarations, same groups) supersedes its `run_cli` help.
- `RENDER_MODEL.md` §7 Q2(b) is stamped resolved (clip with evidence); `DOC_IR_DESIGN.md` build-sequence item 6 flips to done with the pinning evidence named.

### Fixed

- `doc_lens` dropped the ref grid when stamping list markers (`Items` rows), so a link inside a list entry lost its denotation — hit-tests and hyperlinks alike. The marker now lands on the ref-less pad cells and every content cell keeps its ref.

## [0.9.0] — 2026-07-09

This release ships **inline prompts** — the parser's fourth reflection (`docs/PROMPTS_DESIGN.md`). `--force` and `Are you sure? [y/N]` are the same declaration at different fidelities: one resolves from argv, one resolves interactively at a TTY. Declare a prompt beside your tags and `run_cli` generates its flag, its `-h` entry, and completion of its answer values; the answer comes through one door (`ctx.ask`), down one ladder — argv flag → interactive at a TTY → declared default → `ContractError` naming the exact flag that would have answered. Resolution never hangs and never invents an answer: a headless run with no flag and no default gets an honest refusal, not a silent default or a stalled pipe.

### Added

- **`Prompt[T]` and its three domain shapes `Confirm`/`Select`/`Input`**, plus `Danger` and the `MISSING` sentinel (home: `painted.cli.prompts`, re-exported from `painted.cli` — the evolving framework surface). Declarations are promises, validated at construction: a prompt name colliding with a framework flag, a tag, or another prompt raises at parser construction; `danger >= SOFT` forbids `default=` (a ceremony with a pre-filled answer is no ceremony); `HARD` is `Confirm`-only and requires a free-string `challenge=`. `default` is sentinel-guarded, not `None`-guarded: absent means "no declared answer", while `default=None` declares `None` *as* the answer. `Select` takes `values=` or a declared `Vocabulary` (mark styles carry into the rendered choices); `Input` takes `parse=` (`str → T`; its return **is** the answer) and `completer=` (rides shell completion).
- **`ctx.ask(name | declaration)` — the single door.** Memoized by name (a prompt fires at most once; a second ask returns the recorded answer, silently); prompt names are stripped from `ctx.args` (a Tag's answer is in `ctx.args`, a Prompt's answer is behind `ctx.ask`); an undeclared name raises `DeclarationError`. Accepted and named: the fail-late `ContractError` (a mid-run ask can refuse after work has begun) — the guidance is *ask before you act*.
- **The prompt fidelity ladder** — three rungs, resolved per run, never per prompt: **DECLARED** (headless: flag, then default, then refusal — what a script or CI sees), **LINE** (cooked-mode question/answer on stderr — the accessibility floor, and the `--plain` rung), **CELL** (raw-mode in-place components: arrow-key `Select`, single-key y/n `Confirm`, editable `Input`). CELL requires a stderr TTY and cbreak support, probed before any terminal mutation; piped stderr or `--plain` steps down to LINE. Prompt-UI plainness follows the `--plain` *request*, not the resolved stdout format — `--json --plain` still prompts plain.
- **The `(default)` record line.** A default-resolved answer leaves one line of proof on stderr (`✓ scope: local (default)`); flag-supplied answers don't echo — the record line marks an answer the invocation doesn't show. Interactive answers collapse to the same record-line form, so a transcript reads identically however the answer arrived.
- **Danger tiers as ceremony.** `NONE` (y/N, Enter accepts the default) < `SOFT` (an explicit key, no Enter-default) < `HARD` (type the declared challenge to proceed). HARD is fail-closed at every rung: only the exact challenge approves; anything else resolves `False` with no re-prompt. Its flags are a pair — `--name <challenge>` (yes, the exact challenge or a resolution-time `ContractError`; the challenge is never tab-completed) and bare `--no-name` (no) — so a *runtime* HARD confirm is unscriptable by construction (§11).
- **`--no-input`** — one framework flag disabling all interactivity: every prompt resolves as if stdin were not a terminal (flag → default → refusal), verbatim across every mode.
- **Stream discipline (§8): stdout is data, prompts draw on stderr.** Prompt UI, record lines, and refusals all route to stderr; `tool --json | jq` stays parseable even when the tool refused mid-run, and a refusal exits nonzero. `PromptAbort` — a private `KeyboardInterrupt` subclass — marks Ctrl-C inside a prompt so live-stream graceful-stop can never swallow it.
- **The reflections, mirrored.** `run_cli(prompts=)` and `AppCommand(prompts=)` take the same list; declared prompts render a Prompts group in `-h` (intercepted subcommand help included — a prompt-only command intercepts), and completion offers `Select` values and `Input` completions for free.

### Changed

- **`keyboard.py` and `mouse.py` hoisted from `painted.tui` to the package root** — key reading is a delivery-layer primitive with two consumers now (prompts and Surface), not a TUI internal. `painted.tui` re-exports both, so existing imports keep working. `KeyboardInput` hardened in the move: capability probe before any terminal mutation, injectable stream, blocking read.
- **`scrub_control` extracted to `core.cell`** as the single control-character sanitizer (prompt echoes and cell writes neutralize the same way).
- **A one-choice runtime `Select` collapses** — a single-value domain resolves immediately with a `(only choice)` record line instead of rendering a one-item menu.

### Deferred

(All with named triggers in `docs/PROMPTS_DESIGN.md` §11.) Secret/password prompts + the askpass ladder — the one legitimate `/dev/tty` case, deferred by name; multi-select (a domain-shape addition, not a primitive change); timeout-with-default (reintroduces "an answer nobody gave" — wants its own argument); `Select` type-to-filter; the wider `PaintedHandler`/`live_meter` stderr reconciliation stays its own thread.

## [0.8.0] — 2026-07-06

This release ships **`paint()`** — the single display entry point, and the 1.0 keystone: the library's name becomes the verb you call (`docs/PAINT_DESIGN.md`). `paint(subject)` transcribes what a value *declares* — a dict as its key/value pairs, a list as its items, a `dataclass`/`NamedTuple`/`Enum` as its declared fields — recursively, and it never *invents* a shape the subject did not declare. That is the line that made `show()`'s chart-from-a-list guess the sin: rendering a dict *as a dict* is transcription; guessing a chart is interpretation, and interpretation now requires an explicit `lens=`. `show()` becomes a deprecated alias (removed at 1.0), sharing its deprecation horizon with the `id→ref` aliases from 0.7.

### Added

- **`paint(subject, *, zoom=None, lens=None, file=None)`** — the single entry point (home: `painted.display`, re-exported from `painted`). A closed kwarg surface: the meaning channels reachable today (disclosure via `zoom`, arrangement via `lens`) plus the destination (`file`); there is deliberately **no `format`** — JSON is a harness concern (`run_cli --json`). With no lens, `paint()` transcribes the declared shape; a lens is taken only to *interpret* — arrangement that reinterprets the subject as something other than itself (`paint([1,2,3], lens=chart_lens)` claims "these are a series worth plotting"; `paint()` never makes that claim on its own). ANSI vs plain is detected from the resolved `file` (`file.isatty()`), not `sys.stdout`.
- **Transcription is recursive and wide.** A numeric list nested inside a transcribed dict stays items, never a chart — `paint()` never infers at *any* depth. "Declared shape" means stdlib-declared: `dataclass`, `NamedTuple`, `Enum` transcribe as their fields (an `Enum` as `Type.MEMBER`); third-party schema types (pydantic, attrs) are a deferred lane, not reached without a lens.
- **`Writer(no_color=…)` and the `NO_COLOR` contract.** An explicit `no_color=` wins (True or False); otherwise the environment (`NO_COLOR`, honoured when present and non-empty) suppresses foreground/background color while keeping bold/underline/etc. It is orthogonal to `color_depth` — a *forced* depth (as `PaintedHandler` passes on every emit) does not bypass `NO_COLOR`, so piped and CI logs honour it.

### Changed

- **`paint()` is the taught entry, everywhere.** The README hero, the consumer guide's Level 0, the disclosure ladder's rung 0, the demo curriculum (`demos/primitives/paint.py`), and the "no cliffs" walkthrough now lead with `paint()` and the altitude story — the same verb every layer up the stack renders through. The walkthrough's stage 01 leads with genuine transcription output and reveals severity bars as the opt-in *lens* claim, not something `paint()` invents.
- **`shape_lens` (semver-stable, `painted.views`) now renders a non-numeric tuple as an item list**, matching `list` — container dispatch now matches `(list, tuple)` rather than `list` alone. Previously a non-numeric tuple fell through to the `str()` fallback (`"(1, 'x')"`); nested non-numeric tuples drift the same way. Numeric tuples are unaffected — they still dispatch to `chart_lens` on the inferring path.

### Fixed

- **A zero/composite `Flag` value no longer renders as `'TypeName.None'`.** A `Flag`/`IntFlag` with no single named member (`.name is None` — a zero value or an OR'd composite) now falls back to the enum's own `str()` (`'Perm(0)'`, `'Perm.R|W'`) instead of the misleading `f'{type}.{None}'` string. Reachable via both `paint()`'s Enum scalar-exclusion and `lens=shape_lens`.
- **The `set` branch now includes `frozenset`.** Previously a `frozenset` fell through to the `str()` fallback; it now renders as tags, matching `set`.

### Deprecated

- **`show()` — deprecated retained alias, removed at 1.0.** It keeps its pre-0.8 render body (the `shape_lens`-*inferring* default) and warns on every call, but **narrows**: `format=` is accepted and ignored (JSON/plain are a harness concern, `run_cli`). Two behavioural drifts are accepted rather than fenced off behind a `paint()`-only branch, both because `show()` shares `paint()`'s render core: (1) a top-level `IntEnum`/`StrEnum` — which previously hit the scalar short-circuit and rendered `str(value)` (`'ok'`, `'1'`) — now reaches the renderer and prints `Type.MEMBER` (`'Status.OK'`); a bare `Enum` already rendered `Type.MEMBER` on 0.7 and is unaffected, as are nested `Enum`s. (2) container dispatch now matches `(list, tuple)` rather than `list` alone (see Changed), so `show((1, 'x'))` drifts from the `str()` fallback to a dash-item list, and nested tuples drift the same way. `show()` is removed at 1.0, so propping up a dying alias's exact bytes for either drift is not worth the seam.

### Deferred

- **`paint(exc)` renders `str(exc)`, not `render_traceback`** (the framework-worn path — `install()` / `PaintedHandler` — already renders tracebacks, so direct `paint(exc)` waits on demand). **Container dispatch keys on the concrete `dict`/`list`/`tuple`**; an abstract `Mapping` (e.g. `MappingProxyType`) or `Sequence` (e.g. `range`) renders via `str` (`str`/`bytes` *are* `Sequence`s — the ABC net is leaky). Both are design-intent in `docs/PAINT_DESIGN.md` §3, deferred pending demand.

## [0.7.0] — 2026-07-05

This release ships **ref deliveries** — the denotation channel reaches every delivery that can express it (`docs/REFS_DESIGN.md`). The per-cell annotation has existed since 0.1.2 (`Block.text(id=)`, threaded through every compose op, read by TUI hit-testing); it now takes its ratified name — **ref** — and gains its two missing readers: OSC 8 hyperlinks in ANSI output and `<a href>` anchors in HTML. Resolution is a declaration: a `RefScheme` turns `scheme:value` refs into URIs, and without one, refs stay inert in every delivery — painted never invents URIs. Scheme-less refs (`ref="sidebar"`, the hit-testing idiom) stay inert in link deliveries by design.

### Added

- **`RefScheme`, `use_refs`, `current_ref_schemes`, `reset_refs`, `resolve_ref`** — the denotation channel's declaration, sibling to `Vocabulary` on the semver-stable views surface (home: `painted.refs`, re-exported from `painted.views` and `painted`). `RefScheme(name, resolve)` validates at construction (kebab-case name, callable resolver → `DeclarationError`); `use_refs(*schemes)` is the usual dual setter/context-manager with REPLACE semantics; `resolve_ref(ref)` is the single choke point every link delivery reads — inert (`None`) on scheme-less refs and undeclared schemes, and a resolver's own exceptions propagate unwrapped (a resolver fault is the app's, not painted's). Ref schemes generate no CLI flags, enforced structurally.
- **OSC 8 hyperlinks in ANSI deliveries.** Both emission loops — `Writer.write_ops` (Surface/TUI diff path) and `render_row_ansi` (`print_block`/`InPlaceRenderer` path) — hold a `last_ref` state machine parallel to `last_style`: adjacent same-ref cells share one link, a ref-only change re-anchors even when style is unchanged, and an open link always closes at row end, on scroll, on a cursor jump, and before the final reset. Emission requires all three gates: a declared scheme that resolves the ref, ANSI format, and `Writer(hyperlinks=True)` (the explicit opt-out — OSC 8 is progressive enhancement, so there is no detection). Resolver output is tolerated as data: URIs are percent-encoded so a control byte can't inject a second escape sequence, and an empty-string URI is inert (an empty OSC 8 target *is* the close sequence).
- **`<a href>` anchors in `render_html`.** Same ambient resolution, no signature change — the docs-site pipeline picks refs up without threading a parameter. Anchors wrap style spans and never interleave with them; transitions key on the ref (two refs resolving to one URI still re-anchor); hrefs are attribute-escaped, and an empty-string URI is inert here exactly as in ANSI (`<a href="">` is a self-link, not a denotation). The `refs_anchors` panel pins the delivery in the docs site, and `demos/primitives/refs.py` is the runnable specimen.
- **`CellWrite.ref`** — the change stream carries denotation. `Buffer.diff` compares ref slots whenever either buffer has a ref grid, closing the stale-hyperlink blind spot (same glyph, same style, different ref now redraws); the scroll-optimized Surface flush and `InPlaceRenderer`'s row comparison honor refs the same way. The no-refs fast path is unchanged.
- **Refs across the demo curriculum** — one demo per tier, matching the feature's altitude. `demos/primitives/refs.py` (the type: a ref becomes a link through a declaration, inert without one); `demos/patterns/denotation.py` (the workflow: a `record_line` feed whose payload lens stamps refs on summaries — the first `record_line` demo — read two ways, `resolve_ref` at `-v` and `Buffer.hit` probes at `-vv`); `demos/showcase/starmap.py` (the spectacle: a real 64-star catalog with constellation figures, spectral truecolor, deterministic twinkle, and a drifting-RA `--live` pan — every star an OSC 8 link to its Wikipedia article).

### Changed

- **The per-cell channel's word is `ref`, everywhere.** `Block.text/column/empty(ref=)`, `Block(ref=, refs=)`, `Block.ref`, `Block.cell_ref`, `border(ref=)`, `Buffer.put_ref`/`BufferView.put_ref`; `Surface.hit` keeps its name and returns the ref. `Focus.id` is untouched — a different concept in a different subsystem; the law is one word for the per-cell channel, not a ban on `id`.
- **`Code.ref` → `Code.src`** (doc-IR). The field is an authoring-time content locator, not a render-time denotation; with `ref` becoming the channel's word, the collision is cleared in the same change.

### Deprecated

- **Every old spelling keeps working behind a `DeprecationWarning` until 1.0**: `id=`/`ids=` kwargs, `Block.id`, `Block.cell_id`, `border(id=)`, `put_id`, `Code(ref=)`. Passing both the new and the deprecated spelling in one call raises `ContractError` rather than silently preferring either. Pickles written by ≤0.6 carry the pre-rename slot names and still load (`__setstate__` remaps them through the same deprecation window). Alias removal lands at 1.0 alongside the `show()` alias removal — one deprecation horizon.

## [0.6.0] — 2026-07-05

This release adds **declared vocabularies** — the mark channel's mechanism, and the rule that every color a renderer applies for *meaning* traces to a declaration (`docs/VOCABULARIES_DESIGN.md`). A vocabulary is a closed set of named values bound to roles, validated at construction; `mark_style(vocab, value)` is the single point meaning becomes color. Severity is reframed as the *built-in* ordered vocabulary (the depth-vs-Tag pattern repeating: painted ships the anonymous axis, apps extend it), and painted takes its own medicine — the three hardcoded `record.py` gutter if-chains are now ordered vocabulary declarations over one `record_gutter` factory.

### Added (vocabularies)

- **`Vocabulary`, `Role`, `Thresholds`, `use_vocabularies`, `mark_style`, `current_vocabularies`, `reset_vocabularies`** — the declaration mechanism, on the semver-stable views surface. Construction validates everything (the `check_declarations` discipline): unique bound values, resolvable role references, no conflicting role redeclarations. Ordered vocabularies unlock `index`/`at_least`/`cmp` and `Thresholds` (numeric floors → values, greatest-floor-cleared). The honesty rules are pinned by tests: an undeclared lookup raises; an out-of-vocabulary value raises unless `overflow="series"`; vocabularies generate no CLI flags (enforced structurally).
- **`Palette.series_for(key)`** — deterministic categorical color for open sets: md5 of the key into the `series` ramp, never builtin `hash()` (PYTHONHASHSEED). The digest is golden-pinned; `flame_lens` rebased onto it, shedding its per-process color instability. An empty `series` ramp degrades to a bare `Style()` (unstyled, never an `IndexError`) in both `series_for` and `flame_lens`.
- **`Theme(roles={...})`** — the public path to re-tinting any declared role by name (core or app); a fourth composed ambient channel that `use_theme`/`reset_theme` set and restore atomically. The roles mapping makes `Theme` un-hashable by reviewed decision (value-equality holds; nothing hashed a Theme).
- **`record_gutter(vocabulary, field, *, aliases=, thresholds=, glyphs=, unknown=, default=)`** — gutters consume vocabularies instead of owning them. On the `thresholds` path, a payload missing the field resolves `default=` (0 unless declared) through the same floors — absent data is classified, not special-cased. Glyph weight derives from a value's distance to the vocabulary's `attention` end against a ramp; color resolves through the same seam as `mark_style`, so a palette swap re-tints rails live. The three shipped gutters are now declarations over it, byte-identical for every known status; a rail never raises on data — out-of-vocabulary or wrong-type payload values route to the declared `unknown` fallback.

### Changed (vocabularies)

- **Severity's two internal role maps collapsed into one built-in declaration.** `Severity` (the enum) is unchanged as its typed spelling; `callout` and `PaintedHandler` both resolve through the built-in `severity` vocabulary (so both now honor `Theme(roles=)` overrides — the handler snapshots resolved styles at construction, its documented discipline). `DEFAULT_THRESHOLDS` is re-expressed through `Thresholds`: a record below every declared floor now resolves to the smallest floor's value rather than a hardcoded INFO — identical under `DEFAULT_THRESHOLDS`; an empty `thresholds=` now raises at construction.

---

It also adds **diagnostics** — painted renders the two surfaces every program already emits, log records and uncaught tracebacks, as structured Blocks disclosed by zoom rather than format strings. A log level is a *declared severity* (levelno thresholds collapse onto the closed `Severity` vocabulary); a traceback is a *record tree* (frames are records on a gutter rail, cause/context chains and groups are the tree), and capturing the exception is the declaration. The delivery glue lives at the package root, not `painted.cli` — a log handler and an excepthook aren't argv-driven, and the CLI layer holds a frozen tripwire (nothing in `cli/` imports the renderer). The one new semver-stable name is `render_traceback` (`painted.views`); `PaintedHandler`/`install`/`DEFAULT_THRESHOLDS` are on the evolving root surface.

### Added

- **`render_traceback` — an exception as a record tree.** `render_traceback(exc, zoom, width, *, suppress=(), redact=default_redact)` renders a live `BaseException` (captured internally, `capture_locals` only at FULL) or a pre-captured `TracebackException` (the serializable / Fact-friendly boundary) as a Block. Frames are records on a continuous gutter rail encoding one dimension — frame origin (app vs suppressed/library); cause/context chains and `ExceptionGroup`s are the tree. The zoom ladder is additive: MINIMAL (type + message + innermost frame, one line) → SUMMARY (frame stack, chains summarized, suppressed frames folded) → DETAILED (source ±1 with a display-column-correct caret, chains fully rendered) → FULL (source ±3, redacted + budgeted locals, groups expanded). `suppress` folds frames whose module path matches a substring to one muted line (declared and output-changing); `default_redact` masks local names matching `password|secret|token|key|api` at FULL. Exported from `painted.views`.
- **`PaintedHandler`, `install`, `DEFAULT_THRESHOLDS` — diagnostics delivery.** `PaintedHandler` is a `logging.Handler` that *renders* each record (timestamp + severity-styled level + logger + message + `extra` payload + any `exc_info` traceback) to a Block and writes it atomically under the handler lock — a renderer, not a formatter (`setFormatter` shapes the message string only; the structure stays painted's). The palette and color depth are snapshotted at construction, so worker-thread logs render with the aesthetic the main thread declared. `DEFAULT_THRESHOLDS` maps `levelno` floors onto `Severity` (DEBUG→INFO muted, CRITICAL→ERROR); a custom mapping changes output. `install()` routes `sys.excepthook` through `render_traceback` (byte-identical to the explicit `print_block(render_traceback(...))` path); `threads=True` opts into `threading.excepthook`, and `KeyboardInterrupt` passes through untouched. Exported from the root `painted` facade.
- **`PaintedError`, `DeclarationError`, `ContractError`, `LifecycleError` — a named fault taxonomy.** painted has raised bare `ValueError`/`RuntimeError` since its first commit; these four classes name *when* a fault fires and *what the fix is*, replacing message-regex discrimination with a type a consumer can `except`. `PaintedError` is the root (never raised directly — catch it to mean "any painted fault"); `DeclarationError(PaintedError, ValueError)` is a malformed declaration caught at construction/registration time (fix your code); `ContractError(PaintedError, ValueError)` is a bad value at a render-path call site (usually fix your code, but an app feeding semi-trusted data may catch and fall back); `LifecycleError(PaintedError, RuntimeError)` is the right call in the wrong state (fix the call sequence). Each subclass dual-inherits the stdlib type it replaces — the same pattern as `json.JSONDecodeError(ValueError)` — so every existing `except ValueError`/`except RuntimeError`, ours and consumers', keeps working unchanged; this is additive and semver-MINOR, not a break. Home is `painted.core.errors`, re-exported from `painted.core` and `painted`. See `docs/ERRORS_DESIGN.md` for the full hierarchy, the classification rule, and the site-by-site taxonomy of every raise in the library — including the vocabulary, gutter, and logging-handler declaration sites, which validate through the same taxonomy. An architecture invariant rejects any new bare `ValueError`/`RuntimeError` raise in the library.

### Fixed

- **`shape_lens` no longer crashes on cyclic or deeply-nested containers.** A self-referential container raised `RecursionError` in `show()`/`shape_lens`; the lens now threads a `seen`-id set through the recursion and emits a muted `↻ <cycle>` marker on revisit, and caps absolute depth (default 6) with a muted `…`. It also grows a declared-schema branch checked before the generic `str()` fallback: a `@dataclass` renders its `fields()` (honoring `repr=False` as declared suppression), a `NamedTuple` its `_asdict()`, an `Enum` its `TypeName.MEMBER` — every field value routed back through the budgeted, cycle-safe path. attrs/pydantic detection is deferred (see `docs/DIAGNOSTICS_DESIGN.md`).

## [0.5.1] — 2026-07-01

A patch release fixing four defects in 0.5.0's shell completion, found in a post-release review and its field verification. All fixes are in the completion machinery (`painted.cli`); no API surface changes. **If you installed completion from 0.5.0, regenerate the glue** (`<prog> completion zsh --install`, or re-run your `> _<prog>` redirect) — two of the fixes live in the generated script.

### Fixed

- **zsh candidates no longer duplicate.** The generated zsh function ended with `(( files )) && _files`, which returns exit status 1 whenever no file directive was sent; compsys reads a nonzero return as "found nothing" and retries the function once per `matcher-list` entry, re-adding every candidate each round — with the common three-entry matcher-list (case-insensitive + partial-word), every candidate appeared three times. The function now returns an explicit status.
- **zsh completion works on compound command lines.** The generated zsh function passed `$BUFFER`/`$CURSOR` — the *entire* edit buffer — so on a compound line (`git pull && <prog> dem<TAB>`) the transport stripped the wrong program word and completed nothing. The function now reconstructs the buffer from `${words[1,$CURRENT]}`, zsh's completion array already scoped to the current command. bash was unaffected (readline provides per-command `COMP_LINE`/`COMP_POINT`).
- **One shared token walk in the producer.** `_count_consumed_positionals` and `_present_option_strings` walked the preceding tokens with independent, subtly different models (inline short values like `-n5` were classified differently), so positional tracking and mutex suppression could disagree about the same line. Both are now reductions over a single shared walk (`_walk_preceding`) and cannot diverge. Multi-token positionals (`nargs=2+`) remain unmodelled — a pre-existing, documented completeness gap, not a regression.
- **One tolerant line splitter.** `complete_line` used a weaker duplicate of the transport's quote-tolerant splitter (naive whitespace fallback without closing a dangling quote); the tolerant version is now the single implementation, shared by both paths.

## [0.5.0] — 2026-07-01

A minor release adding **native shell completion** — the parser's third reflection. A painted CLI already reads its argparse parser two ways (parse → run the command, and `-h` → render help); 0.5.0 adds the third (TAB → candidates) from the *same* single walk, so the flag you see under `-h` is exactly the flag that completes. Completion is native and zero-dependency (no `argcomplete`/`shtab` at runtime) and *dynamic* (a `.completer` callback answers TAB from live data, not a frozen generated script), and its **machinery is render-free by construction** — pressing TAB imports none of the rendering core, so completion is instant no matter how expensive the program is to run, and typing TAB never triggers the work the command would do. `run_app` auto-injects a `completion` command into every roster; zsh and bash ship. All additions are additive and confined to the evolving `painted.cli` surface — the semver-stable `painted.core`/`painted.views` are untouched (no name added or removed).

### Added

- **Native, dynamic shell completion + the `completion` command.** Every `run_app` now carries an auto-injected `completion [shell] [--install] [--dry-run]` command (skipped when the app already owns one): `completion zsh` / `completion bash` print the shell glue, `--install` writes it to the shell's standard user-completions directory — a file painted *owns*, never a dotfile it edits — and prints the one remaining manual step, and a bare `completion` auto-detects the shell from `$SHELL`. TAB then completes subcommand names, declared flags, choice values, and open-slot file paths (classified by painted, walked by the shell so `~`-expansion and the user's own `zstyle` keep working). Completion is *honest* — it under-lists rather than offer a flag the parser would reject (a mutually-exclusive sibling already on the line is suppressed; a candidate is never invented).
- **The `.completer` dynamic seam + `complete_via`.** Attach a completer callable to any argparse action to answer TAB from live data: `complete_via(parser.add_argument("target", ...), my_completer)` returns the action, so attachment is one inline line (the typed front door, symmetric with the `action.completer` attribute argcomplete reads — the raw attribute still works). The completer receives a `CompletionContext(args, prefix)` — `args` is the parsed args resolved so far (an `ArgsView` over the tolerantly-parsed namespace), `prefix` the partial token under the cursor — so it can scope its candidates to what the user has already typed and prefix-parse a structured token. It returns `Candidate`s (a value plus an optional description → zsh's described rows) or bare strings. This is the seam behind painted's own render-free `demos` name completion — and its `docs` completer, which deliberately loads the renderer as the honest contrast — and the vehicle for domain-value completion (completing a data source's live keys at TAB). The render-free guarantee covers the machinery; a completer you attach may load whatever it reflects.
- **`AppCommand.add_args` — one declaration serves parse, `-h`, and completion.** Pass a parser-builder callback to both `AppCommand(add_args=…)` and the handler's `run_cli(add_args=…)`, and a single declaration feeds all three reflections of the parser. It supersedes `help_args`, which only *re-describes* args for `-h` and cannot feed completion (its description strings never become real parser actions); `help_args` remains for description-only use.
- **Completion producer surface.** New public contract types and engine on `painted.cli` for consumers driving completion directly: `Candidate`, `CompletionContext`, `Completer`, `complete_via`, plus the producers `complete_args` (one command), `complete_app` (an app roster, forwarding to the matched subcommand), and `complete_line` (a raw edit buffer).
- **`build_parser` / `ArgsView` — render-free parser introspection.** `build_parser` constructs a command's argparse parser without the renderer or a `fetch` callback, and `ArgsView` is the render-free view of parsed args exposed as `ctx.args`; both are exported so completion — and any consumer — can walk a parser's arguments without dragging `core.block` / `core.doc` onto the no-renderer-on-TAB path.

## [0.4.1] — 2026-06-26

A packaging and demos patch: the demo curriculum now ships inside the wheel, so `painted demos` works on an installed copy (`uv tool install painted`) instead of listing nothing. No change to the semver-stable `painted.core`/`painted.views` surface.

### Fixed

- **Demos ship in the wheel.** The demo curriculum lives at the repo root (`demos/`), outside `src/painted/`, so it was never packaged — an installed `painted demos` discovered nothing and printed an empty list. The wheel now force-includes `demos/` under the package (`painted/demos/`), and demo discovery resolves the installed location as well as the dev checkout. Tests and tooling still reach the tree by its repo-root path, unchanged.
- **Primitive demos run from an installed copy.** Guard-only demos (the primitives, which run via `if __name__ == "__main__"` with no `main()`) printed a dead-end "run directly: `uv run <site-packages path>`" message. `painted demos <name>` now executes them under `__main__` so their guard fires; `main()`-based demos are unaffected.

### Changed

- **`painted demos` renders a progressive, painted catalog.** The listing is now built with painted itself — a bordered title, per-tier colored gutter rails, and a progression footer — orienting a fresh user from atoms to apps and pointing at `painted tour` as the entry point. It degrades honestly: piped output is plain, `-q` stays bare names for scripting, and it clips to terminal width.
- **New `showcase` demo tier.** The eight surface-delivered animated demos (`boids`, `donut`, `fire`, `life`, `lorenz`, `plasma`, `raymarch`, `wireworld`) moved from `patterns/` into their own `showcase/` tier — spectacle, not teaching — rendered as a distinct fifth column. They keep the pattern test shape exactly; the split is presentational.

## [0.4.0] — 2026-06-22

A minor release adding a batch of consumer-driven primitives and widening one contract, each landed where a downstream consumer (the loops rebuild, and the siftd terminal-UI refresh) reached a real call-site. `record_line`/`record_line_composed` now accept `width=None` for natural sizing; `table()` gains a controlled-shrink overflow mode and per-column ellipsis markers; a new `callout` primitive renders severity-tagged messages; the `Palette` can now own body text (and an optional canvas); the truncation marker degrades to ASCII via a new `IconSet` slot; a `rule()` divider plus rank-tier glyphs round out the gutter vocabulary; multi-style `Line`s gain a `wrap()` reflow rung to match single-style `Block.text`; and the wcwidth-aware `display_width` measurement graduates from a private module to the stable `painted.core` surface. Backward-compatible for well-formed input — `width=int` and existing callers render unchanged; the one behavior change is that C0/C1 control characters in text are now neutralized to spaces instead of emitted verbatim (see Changed).

### Added

- **`display_width` graduated to the stable surface.** The wcwidth-aware display-column measurement (`display_width(text) -> int`) is now exported from `painted.core` (semver-stable), promoted from the private `painted.core._text_width`. It is painted's foundational width primitive — "a block's display width is not `len()`" — and a consumer laying out its own content had no public way to measure columns; the siftd terminal-UI refresh reached into the private module from four call-sites. The function is unchanged (falls back to `len()` for non-printable strings); only its home becomes public. `core`-only on purpose — measurement is a primitive and `core` is its honest home, not a second `views` re-export to owe forever.
- **`Line.wrap()` — multi-style reflow.** New `Line.wrap(width, *, wrap=Wrap.WORD) -> Block` reflows a multi-style `Line` across rows, the multi-line generalization of `Line.to_block` (which is single-line `Wrap.NONE`). It restores the rung the disclosure ladder was missing for styled text: `str` already had `Block.text(..., wrap=…)`, but `Line` — the mixed-style primitive — only had single-line `truncate`/`to_block`, so the moment text carried a second style, reflow vanished and the caller fell to hand-laying cells. `wrap` mirrors `Block.text`'s four `Wrap` modes exactly; each span's style merges onto the `Line` style and rides with its characters across line breaks; pad cells and the ELLIPSIS marker inherit the `Line`'s base style. Under the hood the wrap engine is now unified — `_char_wrap`/`_word_wrap` operate on a styled-char stream and the `str` path is the uniform-style adapter over it, so single-style output is byte-identical to before (source spaces preserved, break space right-trimmed).
- **`Palette.text`/`surface` — substrate ownership.** A `Palette` can now own "body text" (and optionally a base canvas), not just the five semantic roles. The new optional `Palette.text`/`surface` Styles supply a default `fg`/`bg` wherever a cell's `Style` leaves `fg`/`bg` unset; an explicit `fg`/`bg` on the cell always wins. Both default to `None` — byte-identical to today's terminal-default behavior. Resolution is a single pure pass (`Palette.resolve_style`, layering `text` under the cell style and `surface` as the base `bg`) applied at the writer's two SGR-emission sites; the `Style → SGR` conversion stays pure. Previously a theme could color only the five roles, so it could not make plain text theme-wide.
- **`rule()` divider primitive.** New public `rule(width, *, char=None, style=None) -> Block` on `painted.core.compose` renders a horizontal divider: one row of `char` exactly `width` columns wide, honoring the width contract. `char=None` reads the ambient `IconSet.rule` (new slot, `─` / ASCII `-`) so it degrades like every other glyph; `style=None` reads `current_palette().muted`. Exported from `painted` and `painted.core` (semver-stable). Replaces the hand-drawn `char * n` + ASCII-fallback idiom consumers were repeating.
- **`IconSet.ellipsis` slot — ASCII-degradable truncation marker.** The truncation marker is now a glyph slot (`…` / `ASCII_ICONS` `...`) rather than a hardcoded literal. Every marker site routes through the ambient icon: `compose.truncate` and `_text_width.truncate_ellipsis` default `ellipsis=None` → `current_icons().ellipsis`; `block.py`'s `Wrap.ELLIPSIS` reads the ambient marker and reserves its full display width (no longer assuming a one-column ellipsis, so a multi-column `...` correctly cuts content to make room); the table per-column ellipsis path inherits it. Under `use_icons(ASCII_ICONS)` truncation degrades to `...` everywhere, and a strict-ASCII stream no longer raises `UnicodeEncodeError` mid-render on the `…` codepoint. Defaults preserve Unicode behavior exactly.
- **`IconSet` rank-tier glyphs.** A rank ladder for attention/relevance rails — `rank_top` `◆` / `rank_mid` `│` / `rank_tail` `·` (ASCII `*` / `|` / `.`). `views`' `apply_attention` now reads its high-rank marker and collapsed-line dot from the ambient `IconSet` instead of hardcoding `◆`/`·`, so they degrade with every other glyph.
- **`table()` `Overflow.FIT` mode + per-column ellipsis.** `Overflow.FIT` is a controlled-shrink policy (the `resolve_column_widths` follow-up): `Fill` columns size to content and never stretch into slack; when over budget they shrink toward their `min_width` floors to absorb the overflow; and if the non-`Fill` columns alone exceed the budget the table overflows at natural width rather than clipping — so no column or value is ever silently dropped. `Overflow.CLIP` (default) keeps the historical right-clip. `Column.ellipsis=True` adds a `…` marker on truncation, with `ellipsis_side` choosing which end survives: `EllipsisSide.END` keeps the head (`"long descrip…"`), `EllipsisSide.START` keeps the tail (`"…Code/siftd"`, so a path leaf survives), backed by a right-anchored `_truncate_keep_end`. `ellipsis=False` keeps the historical marker-less cut. `Overflow` and `EllipsisSide` (a dedicated two-valued type, not a reuse of `Align`) are exported from `painted.views`.
- **`callout` message primitive.** `painted.views.callout(subject, *, severity, detail, hint, box, width) -> Block` renders a severity-tagged message line: `severity` (a new `Severity` enum — `SUCCESS`/`INFO`/`WARNING`/`ERROR`, not a free string) drives both the glyph (ambient `IconSet`) and the color (ambient `Palette` role), with an optional muted `detail` line, an optional muted `↳ hint` next-step line, and an optional bordered panel. `width` is exact (the painted width contract): content is clipped or padded to it, and with `box=True` the border counts toward the budget (the inner content fits to `width - 4`) so a boxed callout never exceeds its width; `subject`/`detail`/`hint` render as clean single rows — control characters are neutralized library-wide (see Changed), so no input can split or corrupt the block. Fills the message/callout gap alongside `table`/`record_line`/`progress`. `callout` and `Severity` are exported from `painted.views`.
- **`IconSet` severity ladder.** A coherent 4-level severity ladder (`ok ✓` / `info ℹ` / `warn ⚠` / `error ✗`) plus a `↳` hint arrow, each with aligned single-char ASCII (`+` / `i` / `!` / `x` / `->`) so callouts degrade canonically under `use_icons(ASCII_ICONS)`. Distinct from the generic `check`/`cross` pass-fail markers.

### Changed

- **Control characters neutralized at the cell level.** `Cell` — and therefore every text primitive built on it (`Block.text`, `record_line`, `table`, `callout`, …) — now replaces C0/C1 control characters (`U+0000`–`U+001F`, `U+007F`–`U+009F`: tab, newline, carriage return, raw ANSI/`ESC`, etc.) with a space at construction. Previously they were emitted verbatim, so a tab silently broke the width contract at the terminal and a raw `ESC` could issue cursor/erase sequences out from under the renderer (notably corrupting a `Surface` diff). Replacement keeps display width stable — each control char was already measured as one column (`char_width`) — and matches `render_big`'s existing `\t\n\r`→space handling. The C0/C1 ranges are exactly Unicode category `Cc`, tested by ordinal: zero-width joiners (emoji sequences, `Cf`), private-use glyphs (icon fonts, `Co`), box-drawing, and combining marks are category-distinct and pass through untouched. Output for control-char-free text is unchanged.
- **`record_line`/`record_line_composed` accept `width=None` (natural sizing).** Previously `width` was a mandatory `int` and `record_line(width=None)` raised `TypeError` (it computed `width - meta_width`). `None` now selects natural sizing — no padding, no truncation, the record keeps its intrinsic width — exactly the omit-width escape that `Block.text(text, style)` already documents. `record_line` was the outlier that didn't honor it. At every zoom, content (default summary, `PayloadLens` strings/Blocks, secondary fields, FULL field lines) renders untruncated; `record_line_composed` propagates `None` to the inner line and still applies gutter (height-based) and attention markers. `apply_attention`'s `width` is correspondingly `int | None`. No public-API names added or removed; `width=int` callers render identically.

## [0.3.0] — 2026-06-15

A focused minor: three additive primitives for fitting content into width budgets and routing a CLI's primary noun, each landed where a downstream consumer (the loops rebuild onto painted) reached a real call-site for it. `table()` columns gain CSS-grid-style track sizing; `budget_fields` allocates labelled fields into a trailing slot with shrink-then-drop; and `run_app` learns a primary-noun fallthrough. All backward-compatible — `width=int` table callers and existing `run_app` apps are unaffected.

### Added

- **Responsive table column widths.** `Column.width` is now a track-sizing function rather than a bare `int`: `AUTO` sizes a column to its natural (wcwidth-aware) content width, `Fill(weight)` shares whatever budget remains after the other columns and splits it among flex columns by weight, and a plain `int` stays a fixed width — with `Column.min_width`/`max_width` clamping any result. `table()` runs the resolution whenever it is given a `width` budget; without one, columns size to their content as before. `width=int` (and untyped) callers are unaffected; `width` now defaults to `AUTO`. `AUTO` and `Fill` are exported from `painted.views` (semver-stable); the `resolve_column_widths` pre-pass stays submodule-private until linked-width sharing lands.
- **`run_app` primary-noun fallthrough via `default=`.** `run_app(..., default=AppCommand)` (and the `AppRunner.default` field) routes an unmatched non-flag `argv[0]` to a default command — the `app <token>` shorthand (e.g. `loops <vertex>` ⇒ `read <vertex>`) lifted into the framework instead of a hand-rolled pre-router in front of the runner. Opt-in: omitted, an unmatched token is an "Unknown command" error exactly as before, and a leading flag (`-h`/`--help`) still routes to top-level help, never the default. Matched commands receive `argv[1:]` (the name is consumed); the default receives the full `argv` (the token is positional data). Evolving `painted.cli` surface.
- **`budget_fields` field-budget allocator.** New public `budget_fields(fields, width, *, min_field=12, sep=" · ") -> BudgetFit(text, dropped)` on `painted.core.compose` fits ordered labelled fields into a width budget for a trailing slot: it renders the longest contiguous prefix where each field either fits whole or truncates to at least `min_field` columns, accounts separator cost between kept fields, and reports the shed content as a column count for the caller's overflow hint (e.g. `[+Nc]`). Width is measured in display columns (wcwidth), so it budgets CJK and emoji correctly where a `len()`-based fit would not. It is the *shrink-then-drop* counterpart to the table's keep-all `resolve_column_widths` — a distinct allocation contract, sharing only separator accounting, not a reframing of one. Presentation stays with the caller: the overflow badge and any empty-field fallback are not painted's, so this is a pure character-budget contract with no `Style`. `budget_fields` and `BudgetFit` are exported from `painted` and `painted.core` (semver-stable).

## [0.2.0] — 2026-06-14

The framework release. v0.1.x shipped a terminal *renderer*; 0.2.0 grows the *CLI/disclosure framework* on top of it. The fidelity disclosure grammar lets an app declare its view layers (`Tag`), zoom spellings (`depth_aliases`), and density budgets and have the flags, help, and `Fidelity` compilation fall out of the declaration. Live delivery gains a tear-free alt-screen tier, the long-standing `run_app` multi-command dispatcher is dogfooded as painted's own front door and gains alias routing, and the doc-IR closes the publish trinity — terminal help, the new `painted docs` command, and the web docs site all project from one document tree.

### Added

- **Tag disclosure declarations.** Declare a named, toggleable view layer with `Tag(name, help, implied_at)` and pass it to `run_cli(tags=[...])`. One declaration generates the `--{name}` flag, its help entry under a "Layers" group, and its compilation into `Fidelity.visible`; `implied_at` turns the facet on implicitly at that depth and above (`-vv` ⇒ depth 3). Gate rendering with `ctx.fidelity.shows(name)`. Semantic-layer flags now stand on the same declarative footing as the `modes=` capability pattern, so apps no longer hand-roll a `fidelity_from_args` per tool.
- **Depth aliases for app-local zoom spellings.** `run_cli(depth_aliases={"brief": 0, "full": 3})` adds app-named spellings of the depth axis. Each alias generates a `--{name}` flag in the same mutually-exclusive group as `-q`/`-v` and sets depth directly. It is pure spelling: an alias to depth 0 implies `--static` exactly like `-q` because the runner checks the compiled `fidelity.depth`, not the flag, and the alias inherits any facet implications at its resolved depth.
- **`build_fidelity` escape hatch.** `run_cli(build_fidelity=fn)` runs a `(namespace, Fidelity) -> Fidelity` hook *after* tag, alias, and budget compilation, so the hook sees the fully compiled spec. It is the residue seam for disclosure logic the declarative grammar cannot express — for example, reading an env var as a baseline depth.
- **Declaration collision and validity checks at parser construction.** Declared tag and alias names are validated when the parser is built, not at runtime: a name must be lowercase kebab-case, must not collide with a framework flag (`--quiet`, `--json`, `--max-chars`, …), and must not collide with another declaration (tag↔tag, tag↔alias); a negative alias depth also raises. Framework names are reserved regardless of `modes=`/`budgets=` filtering, and a custom `add_args` arg can no longer silently land on a declared dest — it raises a construction-time `ValueError`.
- **`Fidelity.implied_visible` and `help_doc` are public on `painted.cli`.** Two new names join the evolving `painted.cli` surface: `implied_visible(tags, depth)` (the shared depth→facet implication law, so non-CLI harnesses resolve a depth into the same visible set the flag compiler produces) and `help_doc(runner)` (the doc-IR `Doc` the help screen is now built from).
- **`painted docs` command.** A terminal front door that renders authored documentation pages as live output: `painted docs` lists pages, `painted docs <name>` renders one. Pages dispatch through `run_cli`, so `-v`/`-vv` thread to `Fidelity.depth` and tagged layers surface as declared flags — `--rationale` appears exactly on pages that have rationale-tagged nodes. Ships one page (primitives), authored as a node tree with a live `Figure` specimen (doc == demo).
- **Two-tier live delivery via `run_cli(live_delivery=)`.** `run_cli` now selects between two live tiers with `live_delivery="inplace"|"surface"` (default `"inplace"`, back-compatible). The `"surface"` tier hosts `fetch_stream` on an alt-screen `StreamSurface` that diffs absolute per-cell — structurally immune to the scroll-tearing relative cursor addressing suffers — then deposits the final frame to the normal screen on exit; the in-place tier stays ephemeral liveness in scrollback. An invalid value raises at construction. With `"surface"`, `-i` and `--live` converge onto the same surface.
- **Opt-in delivery-cost gauge via `run_cli(live_meter=)`.** `run_cli(live_meter=True)` lets the framework gauge its own live delivery: both live tiers measure render+write cost per frame and dress each delivered frame with a `cost_meter` row. The budget is measured, not declared — the median inter-frame period — so the gauge self-calibrates to any cadence. Opt-in (default `False`) so existing `fetch_stream` apps' output never changes unbidden; opted-out runs pay nothing, and pipes/static output are never dressed.
- **`cost_meter` views component.** `cost_meter(samples_ms, width, *, budget_ms, label, palette)` joins the public `painted.views` surface: a single-row gauge that renders observed per-frame costs against a time budget, returning `None` when nothing was observed so static output stays undressed. The role encodes headroom — success under 50% of budget, warning under 90%, error at or beyond — and the fixed-format cost plus padded sparkline hold row width stable so bordered windows never breathe.
- **`AppCommand.aliases` for multi-command apps.** `AppCommand` now takes an `aliases` tuple; dispatch routes on the command name or any of its aliases, and aliases surface in top-level help as a parenthesized suffix on the command row (e.g. "demos (alias: demo)", pluralized for multiple). Names and aliases share one dispatch namespace.
- **Construction-time validation of command names and aliases.** `AppRunner` now rejects ambiguous routing at construction: a command name declared by more than one command, an alias equal to its own command's name, the same alias listed twice on one command, an alias colliding with a command name, or an alias colliding with another command's alias all raise `ValueError`. Misconfiguration is caught at wiring time rather than silently shadowing at dispatch.
- **`fit_to_width` block primitive.** New public `fit_to_width(block, width)` realizes the width contract at the block level: truncate (with ellipsis) if wider, pad with spaces if narrower, identity if exact. Horizontal-only — it clips rather than reflows, so wrap content first to grow height instead.
- **`PAINTED_PALETTE` and `PAINTED_THEME` presets.** A vivid, truecolor-first palette and its matching theme ship as named presets alongside `DEFAULT`, `NORD`, and `MONO`. The name is the semver contract; the hex values are tunable. Both are exported from `painted` and `painted.views`.
- **`Palette.series` categorical ramp.** `Palette` gains a `series` field: a categorical (qualitative) ramp of Styles indexed by position, distinct from the five semantic roles, for visually separating N peers. `flame_lens` now consumes `current_palette().series`. Each preset defines its own ramp (`MONO` uses modifier-only styles, no hue); a custom `Palette` with no series gets the default red/yellow/green/cyan ramp.
- **Architecture guard `test_public_names_do_not_shadow_submodules`.** A static guard that prevents a public name equal to a submodule filename from being permanently shadowed by the module object once anything imports the submodule.
- **Internal: doc-IR document compositor (provisional, not yet public).** Adds the doc-IR — a fixed document node vocabulary (`Doc` root over a `Node` union of `Section`/`Prose`/`Defs`/`Items`/`Code`/`Figure`, with `Def` as a `Defs` entry) and `doc_lens`, the projector that lays a document out into a `Block`. Disclosure is governed by `Fidelity` via a per-node effective tier (`eff = depth - min_depth`, plus a tag check) that cascades through Sections, so list density expands without re-authoring content. Lives in `core/doc.py` as a peer of `compose.py` (moved there from `views/lens`) so it imports only `core`, but is deliberately held out of `painted.core.__all__` until the Inline-union and `Code(ref)` authoring seams settle.
- **Internal: dev/docs infrastructure.** The Astro docs site is folded into the monorepo at `web/` so one generator regenerates the in-repo docs and the external site's panels together and they cannot silently drift; `tools/outputgen.py` renders real painted Blocks to HTML/plain/JSON panels with a `./dev check` "Outputgen" tier gating committed output against a fresh render; `tools/doc_publish.py` adds `to_html`, a *tools-only* publisher that emits semantic HTML (`<section>`/`<h2>`/`<dl>`) from the same doc node tree the terminal lens renders, sharing the one `visible_body`/`capped` disclosure walk so terminal and web cannot disclose differently. Backed by a docgen fragment/region engine (`./dev docs`), reference/landing specimen catalogs of real Block renders, the animated demo curriculum (rungs 1–6: plasma, fire, boids, lorenz, wireworld, raymarch), the full-ladder disclosure exemplar in `demos/patterns/fidelity.py`, and the stdlib-only `tools/term_probe.py` DEC 2026 diagnostic. `web/`, `tools/`, `demos/`, and `docs/` are dev infrastructure only — the wheel ships `src/painted` and stays zero-dependency.

### Changed

- **Width is an exact contract.** A passed `width` is now exact everywhere blocks are produced — blocks, lenses, records, and composers all satisfy `block.width == width`: short content is padded, too-wide content is clipped, never overflowing horizontally. Pass `wrap=Wrap.CHAR`/`Wrap.WORD` to reflow into more rows instead of clipping; omit `width` for natural content sizing. Exactness lets callers carve a width budget into pieces that tile with no gap or overflow at any terminal size.
- **`Fidelity` is the canonical compiled disclosure spec.** `Fidelity` is the single compiled disclosure spec — `depth` (anonymous detail), `visible` (named facets resolved at compile time), `chars`/`lines` (density budgets) — travelling whole through `CliContext.fidelity`. Renderers beyond rung 1 receive the spec intact rather than exploded into kwargs; `ctx.zoom` is the rung-1 porthole. Docstrings reframe the prior "three-axis" story as the honest disclosure ladder.
- **Help rendering dissolved onto the doc lens.** The CLI help screen is now authored as a doc-IR `Doc` and projected through `doc_lens` rather than a bespoke renderer. The help tiers (compact names through expanded group/flag detail) fall out of the doc-IR's effective-tier cascade. Help keeps the full term spelling intact (no lossy flag downcast) and respects Format — the writer strips styles for plain output and emits JSON for `--json` — instead of a one-off ansi toggle. User-visible help layout is materially the same; the authoring DTO (`HelpArg`) and the arg pre-scan (`scan_help_args`) are unchanged.
- **Layers help group leads and stays at minimal verbosity.** Declared Tags render first among the framework help groups and at MINIMAL depth, instead of collapsing with Zoom/Mode/Format when command args lead. Tags are app-declared vocabulary, not universal grammar, so their descriptions show exactly where they are least guessable. Applies in both `run_cli` help and subcommand help.
- **`run_cli` validates `live_delivery` at construction.** Passing a `live_delivery` value outside `{"inplace", "surface"}` now raises `ValueError` at `CliRunner` construction instead of silently degrading to in-place delivery, matching the framework's other declaration-collision checks.
- **Single-write block delivery for `print_block`.** `print_block` and `InPlaceRenderer` now build each frame as one ANSI string (via the shared `render_block_ansi`/`render_row_ansi` builders) and emit it with a single write followed by one flush, instead of flushing per line — removing the mid-frame buffer boundaries that let terminals catch partially drawn frames.
- **Halved `painted.tui` import cost.** `asyncio` (the bulk of the `painted.tui` eager import chain) is now imported lazily inside `Surface.run`, so importing `Surface` — for `TestSurface`, type access, or subclassing — no longer pays for it; only a running event loop does.
- **Scroll-optimization env var renamed to `PAINTED_SCROLL_OPTIM`.** The Surface scroll-optimization toggle now reads the `PAINTED_SCROLL_OPTIM` environment variable, replacing the stale pre-rename `FIDELIS_SCROLL_OPTIM` name.
- **Palette is the single source of theme colors.** Theme presets now compose palette presets instead of redefining colors inline, removing the drift vector that let theme colors desync from the palette (notably the series ramp). A custom `Palette()` with no explicit series now receives the default red/yellow/green/cyan ramp rather than colors derived from its semantic roles.
- **Internal: framework dogfooding and dev infrastructure.** painted's own front door (`src/painted/__main__.py`) was migrated from a hand-rolled multi-command dispatcher to a `run_app` + `AppCommand` table (with `demo` an alias of `demos`), so the CLI drives the same framework painted ships; the README/consumer guide were rewritten to document the disclosure-grammar declaration, the live-delivery ladder, the `run_app` row, and the `painted.cli`/`painted.tui` stability tiers; the test architecture was overhauled by axis into a 10-tier fast-fail gate (arch, lint, smoke, unit, property, appearance, integration, cohesion, outputgen, docs); the pattern demos converged on the `>=` zoom-threshold idiom; the cli→library import allowlist was formalized as `_CLI_SEAMS` with a two-entry "re-layer, never relax" tripwire; and the depth→facet implication law was extracted so non-CLI harnesses and the flag compiler can't diverge. Dev/dogfood/docs only; not shipped in the wheel.

### Removed (breaking)

- **Deep submodule import paths under `painted.views`.** Importing implementation modules directly no longer resolves: `painted.views.profile` and `painted.views.components.{spinner, table, list_view, text_input, data_explorer, sparkline}` were renamed to private underscore-prefixed modules. Public names are unchanged — import them from the `painted.views` facade (the documented path). This closes a latent import-order trap where a public name equal to a submodule filename was permanently shadowed by the module object once anything imported the submodule.
- **`Depth` alias for `Zoom`.** The `Depth` name (an alias of `Zoom`) is removed from `core/fidelity.py` and every export surface. `Zoom` is the one public name for the rung-1 axis, and `ctx.zoom` is the porthole onto `ctx.fidelity` — blessed permanently, two-sidedly clamped to the enum.
- **Density budget flags are opt-in.** `--max-chars`/`--max-lines` now exist only when an app declares `budgets=True` on `run_cli`/`add_cli_args`; the default flipped from `True` to `False`. Previously the flags were added unconditionally yet no `run_cli` app honored them — a dead flag surface. Read `ctx.fidelity.chars`/`ctx.fidelity.lines` after declaring the capability.
- **Generic `--show TAG` escape in the docs CLI.** The docs CLI's `--show TAG` flag is retired in favor of the declaration grammar: `run_doc` enumerates the built doc's node tags into Tag declarations, so a flag like `--rationale` exists exactly on pages that have rationale nodes and appears in each page's Layers help. One spelling per facet. This also deletes the `add_args`/`build_fidelity` pair the docs CLI previously carried.
- **Public help-renderer DTOs and helpers.** `HelpData`, `HelpGroup`, `HelpFlag`, `render_help`, `build_help_data`, and the lossy `help_args_to_flags` bridge are deleted — subsumed by the doc-IR. `HelpData`/`HelpGroup`/`HelpFlag`/`render_help`/`help_args_to_flags` were exported from both `painted.__all__` and `painted.cli.__all__` at v0.1.8, so `from painted import HelpData` no longer resolves; this is allowed because `painted.cli` is the evolving (non-semver-stable) framework surface, but it is a public-name removal. `app_runner` now shares `run_cli`'s `framework_sections`/`command_defs` builders instead of its own parallel help construction. User-visible help behavior is preserved.
- **Bundled static docs site.** The previously bundled `site/` output is no longer tracked; the docs site lives in-repo at `web/` and is regenerated by `./dev panels` rather than shipped.

### Changed (breaking)

- **`big_text` FILLED renders from one 8×8 bitmap font at a selectable density.** The hand-encoded FILLED glyph tables are replaced by a single public-domain IBM PC 8×8 bitmap font plus a density packer, so `size` is a vertical density dial over one font rather than a second font: `size=1` is HALF (8×4 cells, the compact default), `size=2` is FULL (8×8 cells). Glyph width is now a constant 8 cells. Breaking: the `BIG_GLYPHS` value type changed to 8-int tuples and `size=1` output dimensions changed (width `5n-1` → `9n-1`), so downstream fixed layouts may shift. `BIG_GLYPHS` and `render_big` are in the semver-stable `painted.views.__all__`. OUTLINE is unchanged.

### Fixed

- **InPlaceRenderer flicker and blank-phase tearing.** `InPlaceRenderer` now emits each frame as one atomic write wrapped in DEC 2026 synchronized-output markers, overwrites rows in place with erase-to-EOL (CSI 0K) instead of blanking the whole region first, and row-diffs same-height frames so only changed rows are rewritten (unchanged rows become cursor hops). This eliminates the flicker and torn partial frames seen when a window is backgrounded; terminals that ignore the sync markers degrade cleanly.
- **Frame-time-compensated Surface pacing.** The Surface run loop slept a full frame period after each blocking render, so animating apps ran at roughly render_time + period (~23fps under a 30fps cap). Pacing is now the pure function `frame_sleep(elapsed, fps_cap, active=)`, which sleeps only the remainder of the frame period, floored at `MIN_YIELD` — restoring the capped frame rate.
- **Surface restores the terminal when `run()` setup fails.** `Surface.run` entered the alt screen and hid the cursor before its try/finally, so an exception during sizing, user `layout()`, or signal-handler setup left the terminal wedged. Setup now runs inside the try, and the finally guards SIGWINCH removal for the not-yet-installed case, so the terminal is always restored.
- **Surface-path delivery errors honor the exit-code contract.** A delivery-level exception escaping the alt-screen `StreamSurface` path (terminal setup or sizing failure) is now translated to a stderr message and exit code 1 instead of leaking a traceback past `run_cli`'s documented `int` return contract. User fetch and render errors continue to map to exit 1 and 2 respectively.
- **Pause key in surface live delivery.** The old hand-rolled streaming handlers bound pause to `"space"` while the keyboard reports the spacebar as `" "`, so pause never fired. Converging the live tiers onto `StreamSurface` fixed it — the spacebar now toggles pause, which stops consuming the stream (nearly free).
- **`render_html` resolves named colors through painted's own color table.** `render_html` now maps a named color (e.g. `"red"`) to its painted ANSI-index RGB rather than passing the CSS keyword through, so HTML output matches what painted renders in the terminal (CSS keyword `"red"` is `#FF0000` but painted red is not).
- **Normal ANSI colors brightened for dark-background legibility.** The six normal ANSI colors (1–6) move from classic VGA half-intensity `0x80` to `0xC0` (192), matching modern terminals; normal red was below the WCAG 3:1 contrast floor on dark backgrounds. The RGB table is dual-use, so this brightens `render_html` and int-color display output and also shifts the truecolor-to-16 downsampling anchors. It stops at 192 (not xterm's 205) to avoid crushing dark midtones to black.
- **NORD and MONO flame colors.** `flame_lens` under NORD now renders in color: the old path stringified a numeric role fg (e.g. `"174"`), which is neither a named nor hex color, so the writer emitted nothing. MONO flame is now an honest modifier-only cycle instead of a warm-colored fallback. Both follow from routing flame through `Palette.series`.
- **Figure caption width.** A doc/help `Figure`'s caption now renders at the available width rather than the embedded block's (often narrower) width, so captions word-wrap to the full column instead of clipping to the figure.
- **Width overflow in record composers and lenses.** Record composers no longer overflow: `record_line_composed` previously prepended an unbudgeted 2-column attention marker (so a composed record exceeded its width despite an exact leaf) — the marker is now reserved into the inner width, evaluated exactly once via a threaded score, and the prior double evaluation could reserve marker width for one score and render another. SUMMARY/DETAILED record lines pad to full width instead of under-filling, FULL word-wraps long values instead of overflowing, empty `record_timeline`/`record_map` honor width instead of returning a natural-width "(no records)", `flame_lens` segment widths fit to width (a `val<=0` last segment previously lost the remainder), and the `shape_lens` list prefix is clamped into the budget.
- **Internal: invariant guards and dev-suite fixes.** An invariant audit fed generalized static guards (runtime imports restricted to stdlib/painted/`wcwidth`, every state dataclass asserted frozen — `CellWrite` now frozen, `AppCommand.help_args`/`IconSet.spinner` tuple-coerced) plus diff-render/stable-surface regression tests with ambient-state de-flaking; the appearance fixture now fails on a bootstrapped first-write snapshot; and the disk example liveness smoke renders synthetic volumes instead of walking the real filesystem (fixing a hang). Internal test/dev infrastructure only.
