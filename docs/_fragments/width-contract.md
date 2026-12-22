<!-- region:summary -->
width is a two-part contract: *width-aware* — wcwidth counts display columns, so a block's display width is not `len()`; and *honors-width* — a passed `width` is *exact*, clipping or padding by default (pass `wrap=Wrap.CHAR`/`Wrap.WORD` to reflow), omitted for natural sizing.
<!-- /region -->

<!-- region:full -->
width is a two-part contract, and the two guarantees are distinct and easy to conflate.

**Width-aware**: wcwidth measures display columns, so a block's display width is not
`len()`. What is measured, and what a cell holds, is a *character*: everything shown
together, such as a letter with its accents (`é`), a syllable with its vowel signs (`हि`) or
a flag. Each takes one column, or two if it is wide, as CJK and many emoji are. Some code
points are never shown, because terminals disagree about them: skin tones, the variation
selectors U+FE00–U+FE0F, the joiner inside emoji such as 👩‍💻 (its parts are shown side by side), and
the marks that reverse text.

**Honors width**: a passed `width` is *exact* — `block.width == width`. Shorter content is padded, too-wide content is clipped by default (it never overflows horizontally); pass `wrap=Wrap.CHAR`/`Wrap.WORD` to reflow into more rows instead. Omit `width` and the block sizes to its content (natural). Exactness is what lets composition carve up a width budget and trust the pieces tile with no gap or overflow, at any terminal size. `fit_to_width(block, width)` is the block-level realization: truncate if wide, pad if narrow, identity if exact — horizontal-only, so it clips rather than reflows.

Why *exact* is the only workable contract: width is an **input the block conforms to**, never an output read off after rendering. Under exactness, layout is arithmetic — a 124-column budget split 60+4+60 tiles cleanly at any terminal size, because each piece is trusted to be precisely its share; a "max-width" contract can't compose this way, since every join would have to re-measure and re-pad its inputs. And a cap never earned a place in the signature anyway — it dissolves: cap-at-*n* is `truncate(render(width=None), n)`, natural sizing composed with an explicit cut.
<!-- /region -->
