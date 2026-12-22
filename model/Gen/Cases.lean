import Laws.Text
import Laws.Wrap
import Laws.Paint
import Laws.Diff
import Gen.Json

/-!
# The cases

Each expected answer is worked out by the model. A case with one answer is worked
out under every ruling, and must come out the same under all of them. A case that
does not is an open question, and has to be written as one, with both answers.
-/

namespace Gen

open Floor

abbrev Style := String
abbrev Run := String × Style

/-! ## Glyphs, with the widths a terminal gives them -/

/-- The glyphs of more than one code point that the cases use, and whether each is wide. -/
def joined : List (String × Bool) := [
  ("x\u0301", false), ("日\u0301", true), ("ที่", false), ("นี่", false), ("हि", true), ("न्दी", true),
  ("का", true), ("खा", true), ("🇺🇸", true), ("🇫🇷", true), (" \u0301", false)]

/-- Code points that are not shown. An accent is one of them only with nothing before it. -/
def unseen : List Char := ['\u0301', '\u200b', '\u200d', '\u202e', '\ufe0f', '🏽']

def wide : List Char := "日本語한Ａ🎉👩💻👍".toList

/-- A line's glyphs, each with the style of its first code point, and whether it is wide.
`none` for a code point that is not shown. -/
partial def divide : List (Char × Style) → List (Glyph × Style × Option Bool)
  | [] => []
  | (c, s) :: rest =>
    let text := (c, s) :: rest
    match joined.find? fun (g, _) => g.toList.isPrefixOf (text.map (·.1)) with
    | some (g, w) => (g.toList, s, some w) :: divide (text.drop g.toList.length)
    | none => ([c], s, if unseen.contains c then none else some (wide.contains c)) :: divide rest

def divided (runs : List Run) : List (Glyph × Style × Option Bool) :=
  divide (runs.flatMap fun (text, style) => text.toList.map (·, style))

def glyphs (runs : List Run) : List (Placed Style) :=
  (divided runs).filterMap fun (g, s, w) => w.map (⟨g, ·, s⟩)

/-- For each code point the columns of the glyph it starts, 0 if it joins the one before,
or null if it is not shown. -/
def widths (runs : List Run) : List J :=
  (divided runs).flatMap fun
    | (g, _, some w) => .num (if w then 2 else 1) :: List.replicate (g.length - 1) (.num 0)
    | (g, _, none) => List.replicate g.length .null

/-! ## Rulings -/

def rulings : List Rulings :=
  let bools := [false, true]
  bools.flatMap fun markerAtEdge => bools.map fun markerWins => { markerAtEdge, markerWins }

/-! ## To JSON -/

def glyphJ (g : Glyph) : J := .str (String.ofList g)

def cellJ : Cell Style → J
  | .one g s | .left g s => .arr [glyphJ g, .str s]
  | .right s => .arr [.str "", .str s]

def rowJ (row : Row Style) : J := .arr (row.map cellJ)
def bufferJ (buf : Buffer Style) : J := .arr (buf.map rowJ)

def runsJ' (runs : List Run) : List J :=
  let rec go : List Run → List J → List J
    | [], _ => []
    | (text, style) :: rest, ws =>
      let n := text.toList.length
      .obj [("text", .str text), ("widths", .arr (ws.take n)), ("style", .str style)] ::
        go rest (ws.drop n)
  go runs (widths runs)

def runsJ (runs : List Run) : J := .arr (runsJ' runs)
def runJ (run : Run) : J := (runsJ' [run]).headD .null
def placeJ (y x : Nat) : J := .arr [.num y, .num x]

/-! ## Making a case -/

abbrev Made := Except String J

/-- A case whose answer no open question changes. -/
def settled (kind name : String) (law : Lean.Name) (input : List (String × J)) (answer : Rulings → J) :
    Made :=
  match (rulings.map answer).map J.compact |>.eraseDups with
  | [_] => .ok (.obj ([("name", .str name), ("kind", .str kind), ("law", .str (law.replacePrefix `Floor .anonymous).toString)] ++ input ++
      [("expect", answer (rulings.headD ⟨false, false⟩))]))
  | _ => .error s!"{name}: the answer turns on an open question"

structure Question where
  name : String
  /-- The two answers, each with what it sets. -/
  answers : List (String × (Rulings → Rulings))

/-- A case whose answer turns on one open question, and on no other. -/
def unsettled (q : Question) (kind name : String) (input : List (String × J))
    (answer : Rulings → J) : Made := do
  let answers ← q.answers.mapM fun (label, set) =>
    match rulings.map (fun r => answer (set r)) with
    | first :: rest =>
      if rest.all (·.compact == first.compact) then .ok (label, first)
      else .error s!"{name}: the answer turns on a second question"
    | [] => .error "no rulings"
  if (answers.map (·.2.compact)).eraseDups.length < 2 then
    .error s!"{name}: both answers are the same"
  else
    .ok (.obj ([("name", .str name), ("kind", .str kind), ("question", .str q.name)] ++ input ++
      [("answers", .obj answers)]))

/-! ## Text -/

abbrev Maker := String → List (String × J) → (Rulings → J) → Made

/-- A line's runs as they are shown: one that is plain takes the line's own style. -/
def worn (line : Style) (runs : List Run) : List Run :=
  runs.map fun (text, style) => (text, if style = "plain" then line else style)

def textCase (make : Maker) (name : String) (runs : List Run) (width : Option Nat)
    (line : Style := "plain") : Made :=
  let placed := place (glyphs (worn line runs))
  make name
    [("text", runsJ runs), ("width", width.elim .null (.num ·)), ("line", .str line)]
    fun _ => rowJ (width.elim (cells placed) (fit · line placed))

def text (name : String) (law : Lean.Name) (runs : List Run) (width : Option Nat)
    (line : Style := "plain") : Made :=
  textCase (settled "text" · law) name runs width line

def plain (s : String) : List Run := [(s, "plain")]

def textCases : List Made := [
  text "empty text, no width given" ``place_width (plain "") none,
  text "empty text fills its width with blanks" ``fit_width (plain "") (some 3),
  text "no columns at all" ``fit_width (plain "abc") (some 0),
  text "short text is padded" ``fit_width (plain "ab") (some 4),
  text "text that fits exactly" ``fit_keeps (plain "abcd") (some 4),
  text "long text is clipped" ``fit_keeps (plain "abcdef") (some 3),
  text "a composed accent is one character" ``place_width (plain "café") none,
  text "each wide character takes two columns" ``place_width (plain "日本") none,
  text "wide characters of other kinds" ``place_width (plain "한Ａ🎉") none,
  text "wide text that fits exactly" ``fit_keeps (plain "日本") (some 4),
  text "a wide character does not fit in the last column" ``fit_whole (plain "日本") (some 3),
  text "a wide character in a single column" ``fit_whole (plain "日") (some 1),
  text "nothing spills past a wide character that did not fit" ``fit_keeps (plain "a日b") (some 2),
  text "a tab is one space" ``control_is_space (plain "a\tb") none,
  text "an escape sequence is a space and plain text" ``control_is_blank (plain "\x1b[31mred") none,
  text "a carriage return is one space" ``control_is_space (plain "a\rb") (some 4),
  text "NUL, DEL and U+0085 are each one space" ``control_is_blank (plain "\x00\x7f\u0085") none,
  text "a tab beside wide characters" ``control_is_space (plain "日\t本") (some 6),
  text "a tab in the last column" ``fit_keeps (plain "ab\tc") (some 3),
  text "padding is in the line's style, not the text's" ``fit_keeps [("ab", "bold")] (some 4),
  text "two styles, clipped inside the second" ``place_reads [("ab", "bold"), ("cd", "reverse")] (some 3),
  text "both halves of a wide character share its style" ``cells_whole [("日", "bold"), ("a", "plain")] none,
  text "no later run spills past a wide character that did not fit" ``fit_keeps
    [("a", "bold"), ("日", "reverse"), ("b", "bold")] (some 2),
  text "colors that differ only in the color" ``place_reads [("a", "red"), ("b", "blue")] none,
  text "a linked word" ``place_reads [("see ", "plain"), ("日本", "link"), (".", "plain")] none,
  text "a mark with no composed form stays on its letter" ``place_reads (plain "fax\u0301!") none,
  text "a mark on the last character that fits" ``fit_keeps (plain "x\u0301a") (some 1),
  text "a mark on a wide character" ``cells_whole (plain "日\u0301a") (some 4),
  text "a mark on a space" ``place_reads (plain "a \u0301b") none,
  text "a mark that starts a run is on the character before it, in its style" ``place_reads
    [("x", "bold"), ("\u0301a", "red")] none,
  text "a mark with nothing before it is not shown" ``place_reads (plain "\u0301a") none,
  text "Thai: two marks on each letter" ``place_width (plain "ที่นี่") none,
  text "Hindi: a vowel sign makes its letter wide" ``place_width (plain "हिन्दी") (some 5),
  text "a wide letter with its vowel sign does not fit in the last column" ``fit_keeps
    (plain "aका") (some 2),
  text "two flags" ``place_width (plain "🇺🇸🇫🇷") none,
  text "a zero width space is not shown" ``place_reads (plain "a\u200bb") none,
  text "an order of right to left is not shown" ``place_reads (plain "a\u202eb") none,
  text "joined emoji are shown apart" ``place_width (plain "👩\u200d💻") none,
  text "an emoji is shown without a variation or a skin tone" ``place_width (plain "a\ufe0f👍🏽") none,
  text "a line's own style fills its padding" ``fit_keeps (plain "ab") (some 4) "red",
  text "a run keeps its own color in a line that has one" ``place_reads
    [("a", "plain"), ("b", "blue"), ("c", "plain")] (some 4) "red",
  text "a wide character cut in a line with a style" ``fit_keeps [("a", "blue"), ("日", "blue")]
    (some 2) "red"]

/-! ## Ellipsis -/

def ellipsisCase (make : Maker) (name : String) (s marker : String) (width : Nat)
    (style line : Style := "plain") : Made :=
  let shown (runs : List Run) := place (glyphs (worn line runs))
  make name
    [("text", runsJ [(s, style)]), ("width", .num width), ("marker", runJ (marker, "plain")),
      ("line", .str line)]
    fun r => rowJ (ellipsize r width line (shown (plain marker)) (shown [(s, style)]))

def ellipsis (name : String) (law : Lean.Name) (s marker : String) (width : Nat)
    (style line : Style := "plain") : Made :=
  ellipsisCase (settled "ellipsis" · law) name s marker width style line

def ellipsisCases : List Made := [
  ellipsis "empty text has nothing to mark" ``ellipsize_fits "" "…" 2,
  ellipsis "no columns, no marker" ``ellipsize_width "abc" "…" 0,
  ellipsis "short text is padded, not marked" ``ellipsize_fits "ab" "…" 4,
  ellipsis "text that fits exactly is not marked" ``ellipsize_fits "abcd" "…" 4,
  ellipsis "wide text that fits exactly is not marked" ``ellipsize_fits "日本" "…" 4,
  ellipsis "cut text ends in the marker" ``ellipsize_cuts "abcdef" "…" 4,
  ellipsis "one column too long" ``ellipsize_cuts "abcde" "…" 4,
  ellipsis "room for one character and the marker" ``ellipsize_cuts "abc" "…" 2,
  ellipsis "a marker three columns wide" ``ellipsize_cuts "abcdef" "..." 5,
  ellipsis "wide text cut between characters" ``ellipsize_cuts "日本語" "…" 5,
  ellipsis "a tab counts as one column" ``ellipsize_cuts "a\tbcd" "…" 4,
  ellipsis "the marker is in the line's style, not the text's" ``ellipsize_cuts "abcdef" "…" 4
    "blue" "red",
  ellipsis "a marker in the style that everything has" ``ellipsize_cuts "日本語" "…" 5 "plain" "red"]

/-! ## Wrapping -/

def wrapped (by' name : String) (law : Lean.Name) (runs : List Run) (width : Nat)
    (line : Style := "plain") : Made :=
  settled "wrap" name law
    [("text", runsJ runs), ("break", .str by'), ("width", .num width), ("line", .str line)]
    fun _ =>
      let gs := place (glyphs (worn line runs))
      let rows := if by' = "word" then wrapWords width gs else wrapChars width gs
      bufferJ (rows.map (fit width line))

def wrapCases : List Made := [
  wrapped "character" "characters: empty text is one blank row" ``fit_row (plain "") 3,
  wrapped "character" "characters: text that fits is one row" ``wrapChars_greedy (plain "abc") 3,
  wrapped "character" "characters: rows are filled to the edge" ``wrapChars_greedy (plain "abcdefg") 3,
  wrapped "character" "characters: spaces are kept at a break" ``wrapChars_keeps (plain "ab  cd") 3,
  wrapped "character" "characters: a wide character goes to the next row whole" ``fit_whole
    (plain "a日本b") 4,
  wrapped "character" "characters: a wide character too wide for any row is left out" ``wrapChars_keeps
    (plain "a日b") 1,
  wrapped "character" "characters: styles and padding" ``wrapChars_keeps
    [("ab", "blue"), ("cd", "plain"), ("e", "blue")] 3 "red",
  wrapped "character" "characters: a link goes on across a break" ``wrapChars_keeps
    [("a", "plain"), ("b日cd", "link")] 4,
  wrapped "character" "characters: a tab is a space" ``control_is_space (plain "ab\tcd") 4,
  wrapped "character" "characters: a letter is not parted from its marks" ``wrapChars_keeps
    (plain "ax\u0301का") 2,
  wrapped "word" "words: empty text is one blank row" ``fit_row (plain "") 3,
  wrapped "word" "words: text that fits is one row, spaces and all" ``wrapWords_broken (plain "ab  cd") 6,
  wrapped "word" "words: a row ends between words, without its spaces" ``wrapWords_broken
    (plain "ab  cd ef") 5,
  wrapped "word" "words: a word that would fit is not broken" ``wrapWords_unbroken (plain "ab cde") 5,
  wrapped "word" "words: a word that fills the row" ``wrapWords_fits (plain "abc de") 3,
  wrapped "word" "words: a word too long starts a row and is broken" ``wrapWords_broken
    (plain "ab cdefgh ij") 4,
  wrapped "word" "words: wide words" ``wrapWords_fits (plain "日本 語a 日") 5,
  wrapped "word" "words: a wide character too wide for any row is left out" ``wrapWords_broken
    (plain "a 日 b") 1,
  wrapped "word" "words: spaces that start the text are kept" ``wrapWords_broken (plain "  ab cd") 4,
  wrapped "word" "words: an indent with no room after it for the first word is left out"
    ``wrapWords_no_blank (plain "    a") 3,
  wrapped "word" "words: an indent before a word too long for any row is left out" ``wrapWords_broken
    (plain "  abcde f") 4,
  wrapped "word" "words: a line of spaces is one blank row" ``wrapWords_no_blank (plain "     ") 3
    "red",
  wrapped "word" "words: a tab ends a word" ``control_is_space (plain "ab\tcd") 4,
  wrapped "word" "words: a tab at a break is left out with the spaces" ``control_is_space
    (plain "ab \tcd\t\tef") 5,
  wrapped "word" "words: a mark on a space makes it part of a word" ``wrapWords_unbroken
    (plain "a b \u0301c") 3,
  wrapped "word" "words: Hindi" ``wrapWords_fits (plain "का हिन्दी") 4,
  wrapped "word" "words: a word of two styles is one word" ``wrapWords_unbroken
    [("ab c", "blue"), ("de", "plain"), (" f", "blue")] 4 "red",
  wrapped "word" "words: a link goes on across a break" ``wrapWords_broken
    [("a ", "plain"), ("b日 cd", "link")] 4]

/-! ## Paint -/

def rowOf (runs : List Run) : Row Style := cells (place (glyphs runs))

/-- A buffer from text. Its rows must already be the same width. -/
def bufferOf (rows : List (List Run)) : Except String (Buffer Style) :=
  let buf := rows.map rowOf
  if (buf.map List.length).eraseDups.length ≤ 1 then .ok buf
  else .error s!"rows of different widths: {rows}"

def paintCase (make : Maker) (name : String) (before : List (List Run)) (block : List (List Run))
    (y x : Int) (region : Option Area := none) (line : Style := "plain") : Made := do
  let old ← bufferOf before
  let _ ← bufferOf block
  let area := region.getD (bounds old)
  make name
    ([("before", bufferJ old), ("block", .arr (block.map runsJ)), ("line", .str line),
      ("at", .arr [.num y, .num x])] ++ (region.map fun a =>
        ("region", J.arr [.num a.y, .num a.x, .num a.height, .num a.width])).toList)
    fun _ => bufferJ (paint old area (block.map fun runs => cells (place (glyphs (worn line runs))))
      (area.x + x) (area.y + y))

def painted (name : String) (law : Lean.Name) (before block : List (List Run)) (y x : Int)
    (line : Style := "plain") : Made :=
  paintCase (settled "paint" · law) name before block y x none line

/-- A paint through a region, given as its row, column, height and width. -/
def through (name : String) (law : Lean.Name) (before : List (List Run)) (region : Area)
    (block : List (List Run)) (y x : Int) : Made :=
  paintCase (settled "paint" · law) name before block y x (some region)

def paintCases : List Made := [
  painted "text in the middle of a row" ``paintRow_under [plain "......"] [plain "ab"] 0 2,
  painted "a style is painted with its text" ``paintRow_under [plain "...."] [[("ab", "bold")]] 0 1,
  painted "empty text changes nothing" ``paintRow_beside [plain "...."] [plain ""] 0 1,
  painted "text past the right edge is cut" ``paint_size [plain "...."] [plain "abcd"] 0 2,
  painted "text before the left edge is cut" ``paint_size [plain "...."] [plain "abcd"] 0 (-2),
  painted "a block that misses the buffer changes nothing" ``paint_rows [plain "....", plain "...."]
    [plain "ab"] 5 9,
  painted "a block covers its own rows only" ``paint_rows
    [plain "....", plain "....", plain "....", plain "...."] [plain "ab", plain "cd"] 1 1,
  painted "a block that starts above the buffer" ``paint_rows [plain "....", plain "...."]
    [plain "ab", plain "cd"] (-1) 1,
  painted "a wide character on blanks" ``paintRow_under [plain "    "] [plain "日"] 0 1,
  painted "a wide character exactly over another" ``paintRow_beside [plain "日本"] [plain "語"] 0 2,
  painted "over the left half of a wide character" ``paintRow_whole [plain "日本"] [plain "x"] 0 0,
  painted "over the right half of a wide character" ``paintRow_whole [plain "日本"] [plain "x"] 0 1,
  painted "a wide character over halves of two others" ``paintRow_whole [plain "日本"] [plain "語"] 0 1,
  painted "a blank over the right half of a wide character" ``paintRow_whole [plain "日本"] [plain " "] 0 1,
  painted "a panel over wide text loses neither border" ``paintRow_whole [plain "日本語"]
    [plain "│ok│"] 0 1,
  painted "a panel of several rows over wide text" ``paint_whole
    [plain "日本語", plain "a日本b", plain "日本語"] [plain "┌──┐", plain "│ok│", plain "└──┘"] 0 1,
  painted "a wide character cut by the right edge" ``paintRow_under [plain "...."] [plain "日"] 0 3,
  painted "a wide character cut by the left edge" ``paintRow_under [plain "...."] [plain "日"] 0 (-1),
  painted "a cut half keeps the style it was painted in" ``paintRow_under [plain "...."]
    [[("日", "reverse")]] 0 3,
  painted "the left half of a wide character is left, a blank in its own style" ``paintRow_beside
    [[("日", "reverse"), ("..", "plain")]] [plain "x"] 0 1,
  painted "the right half of a wide character is left, a blank in its own style" ``paintRow_beside
    [[("日", "reverse"), ("..", "plain")]] [plain "x"] 0 0,
  painted "a linked wide character cut by the right edge" ``paintRow_under [plain "...."]
    [[("日", "link")]] 0 3,
  painted "a linked wide character cut by the left edge" ``paintRow_under [plain "...."]
    [[("日", "link")]] 0 (-1),
  painted "half of a linked wide character is left" ``paintRow_beside
    [[("日", "link"), ("..", "plain")]] [plain "x"] 0 1,
  painted "over the vowel sign of a letter" ``paintRow_beside [plain "काa"] [plain "x"] 0 1,
  painted "over a letter with marks" ``paintRow_under [plain "x\u0301a"] [plain "b"] 0 0,
  painted "a wide row cut at both edges" ``paintRow_under [plain "...."] [plain "日本語"] 0 (-1),
  painted "a tab covers what was under it" ``control_is_space [plain "....."] [plain "a\tb"] 0 0,
  painted "a tab between two styles" ``control_is_space [plain "......"]
    [[("a\tb", "plain"), ("Z", "bold")]] 0 0,
  painted "a carriage return covers what was under it" ``control_is_space [plain "....."]
    [plain "a\rb"] 0 0,
  painted "a linked block" ``paintRow_under [plain "....", plain "...."]
    [[("ab", "link")], [("日", "link")]] 0 1,
  painted "a link in the middle of a line" ``paintRow_under [plain "......"]
    [[("a", "plain"), ("日", "link"), ("b", "blue")]] 0 1,
  painted "plain text over a link" ``paintRow_under [[("abcd", "link")]] [plain "x"] 0 1,
  painted "a line's own style, and a run that keeps its color" ``paintRow_under [plain "...."]
    [[("a", "plain"), ("b", "blue")]] 0 1 "red"]

/-! ## Paint through a region -/

def three : List (List Run) := [plain "......", plain "......", plain "......"]

def regionCases : List Made := [
  through "a region: paint lands at its corner" ``seen_iff three ⟨1, 2, 1, 3⟩ [plain "ab"] 0 0,
  through "a region: a place in it counts from its corner" ``seen_iff three ⟨1, 1, 2, 4⟩ [plain "ab"] 1 2,
  through "a region: one character" ``seen_iff three ⟨1, 2, 2, 3⟩ [plain "x"] 1 1,
  through "a region: smaller than the block" ``paintRow_outside three ⟨1, 1, 1, 3⟩
    [plain "abcde", plain "fghij"] 0 0,
  through "a region: what starts before it is cut" ``paintRow_outside three ⟨1, 2, 2, 3⟩
    [plain "abcde", plain "fghij"] (-1) (-1),
  through "a region: off the right edge of the buffer" ``paintRow_under three ⟨2, 4, 1, 5⟩ [plain "a日本"] 0 0,
  through "a region: off the left edge of the buffer" ``paintRow_under three ⟨1, -1, 1, 5⟩ [plain "日本"] 0 0,
  through "a region: off the top of the buffer" ``paint_rows three ⟨-1, 1, 2, 2⟩ [plain "ab", plain "cd"] 0 0,
  through "a region: off the bottom of the buffer" ``paint_rows three ⟨2, 1, 2, 2⟩ [plain "ab", plain "cd"] 0 0,
  through "a region: nowhere on the buffer" ``paint_rows three ⟨5, 9, 2, 2⟩ [plain "ab", plain "cd"] 0 0,
  through "a region: a wide character cut by its right edge" ``paintRow_under three ⟨1, 1, 1, 3⟩
    [[("日本", "reverse")]] 0 0,
  through "a region: a wide character cut by its left edge" ``paintRow_under three ⟨1, 1, 1, 3⟩
    [[("日本", "reverse")]] 0 (-1),
  through "a region: a linked wide character cut by both its edges" ``paintRow_under three ⟨1, 1, 1, 2⟩
    [[("日本", "link")]] 0 (-1),
  through "a region: it starts inside a wide character" ``paintRow_outside [plain "日本"] ⟨0, 1, 1, 1⟩
    [plain "x"] 0 0,
  through "a region: it ends inside a wide character, and cuts another there" ``paint_whole
    [plain ".日."] ⟨0, 0, 1, 2⟩ [plain "日"] 0 1]

/-! ## Diff -/

def unknownJ : Option (Cell Style) → J
  | some c => cellJ c
  | none => .null

/-- The places the writes put something, in order. -/
def touched (ws : List (Write Style)) : List J :=
  (ws.flatMap Write.places).map fun (y, x) => placeJ y x

def diffCase (name : String) (law : Lean.Name) (before after : List (List Run)) : Made := do
  let old ← bufferOf before
  let new ← bufferOf after
  settled "diff" name law [("before", bufferJ old), ("after", bufferJ new)] fun _ =>
    .obj [("touches", .arr (touched (diff old new)))]

def diffCases : List Made := [
  diffCase "equal buffers" ``diff_self [plain "abcd", plain "日本"] [plain "abcd", plain "日本"],
  diffCase "empty buffers" ``diff_self [] [],
  diffCase "one cell" ``diff_touches [plain "abc"] [plain "axc"],
  diffCase "a style and nothing else" ``diff_shows [plain "abc"] [[("a", "plain"), ("b", "bold"), ("c", "plain")]],
  diffCase "one row of three" ``diff_touches [plain "ab", plain "cd", plain "ef"]
    [plain "ab", plain "cx", plain "ef"],
  diffCase "the first and last cells" ``diff_touches [plain "abcd"] [plain "xbcy"],
  diffCase "narrow to wide" ``diff_shows [plain "ab"] [plain "日"],
  diffCase "wide to narrow" ``diff_shows [plain "日"] [plain "ab"],
  diffCase "wide to another wide" ``diff_shows [plain "日"] [plain "本"],
  diffCase "a wide character changes style" ``diff_shows [plain "日"] [[("日", "bold")]],
  diffCase "a wide character moves right by one" ``diff_shows [plain "日 "] [plain " 日"],
  diffCase "a wide character moves left by one" ``diff_shows [plain " 日"] [plain "日 "],
  diffCase "a wide character over halves of two others" ``diff_shows [plain "日本"] [plain " 語 "],
  diffCase "a wide character is cleared" ``diff_shows [plain "日"] [plain "  "],
  diffCase "a mark appears" ``diff_shows [plain "xa"] [plain "x\u0301a"],
  diffCase "a letter changes under its vowel sign" ``diff_shows [plain "काa"] [plain "खाa"],
  diffCase "a flag changes" ``diff_shows [plain "🇺🇸a"] [plain "🇫🇷a"],
  diffCase "a letter after one with marks" ``diff_shows [plain "...."] [plain "x\u0301abc"],
  diffCase "a letter and a blank where a wide character was" ``diff_shows [plain "日"] [plain "x "],
  diffCase "a blank and a letter where a wide character was" ``diff_shows [plain "日"] [plain " x"],
  diffCase "a letter and a blank in the wide character's style" ``diff_shows [[("日", "reverse")]]
    [[("x ", "reverse")]],
  diffCase "a letter and an unstyled blank where a styled wide character was" ``diff_shows
    [[("日", "reverse")]] [plain "x "],
  diffCase "a panel opens over wide text" ``diff_shows [plain "日本語"] [plain " │ok│ "],
  diffCase "a panel closes over wide text" ``diff_shows [plain " │ok│ "] [plain "日本語"],
  diffCase "two rows, each changed one column after the row above" ``diff_shows
    [plain "..", plain ".."] [plain "x.", plain ".y"],
  diffCase "a change below the right half of a wide character" ``diff_shows
    [plain "..", plain ".."] [plain "日", plain ".y"],
  diffCase "two styles side by side" ``diff_shows [plain ".."] [[("x", "bold"), ("y", "reverse")]],
  diffCase "a color beside a mark" ``diff_shows [plain ".."] [[("x", "red"), ("y", "bold")]],
  diffCase "a color and nothing else" ``diff_shows [[("ab", "red")]] [[("a", "red"), ("b", "blue")]],
  diffCase "a link appears" ``diff_shows [plain "ab日"] [[("a", "plain"), ("b日", "link")]],
  diffCase "a link goes" ``diff_shows [[("ab", "link")]] [[("a", "link"), ("b", "plain")]],
  diffCase "a link ends beside a change" ``diff_shows [plain "...."]
    [[("x", "link"), ("y", "plain"), ("z", "blue"), (".", "plain")]],
  diffCase "the last column of every row" ``diff_fits [plain "...", plain "..."]
    [plain ".日", plain "..x"]]

/-! ## The terminal a runner replays writes on -/

def writeCase (name : String) (law : Lean.Name) (before : List (List Run))
    (writes : List (Nat × Nat × Run)) : Made := do
  let old ← bufferOf before
  let columns := (bounds old).width
  let ws : List (Write Style) := writes.flatMap fun (y, x, run) =>
    (place (glyphs [run])).map fun p => ⟨y, x, p⟩
  let after := run columns (screen old) ws
  settled "terminal" name law
    [("before", bufferJ old), ("writes", .arr (ws.map fun w =>
      .obj [("at", placeJ w.y w.x), ("cells", rowJ w.what.cells)]))]
    fun _ => .arr ((List.range old.length).map fun y =>
      .arr ((List.range columns).map fun x => unknownJ (after y x)))

def terminalCases : List Made := [
  writeCase "a letter over a letter" ``writeRow_beside [plain "abc"] [(0, 1, "x", "bold")],
  writeCase "a wide character over letters" ``writeRow_shows [plain "abcd"] [(0, 1, "日", "plain")],
  writeCase "over the left half" ``writeRow_whole [plain "日a"] [(0, 0, "x", "plain")],
  writeCase "over the right half" ``writeRow_whole [plain "a日"] [(0, 2, "x", "plain")],
  writeCase "a wide character over two halves" ``writeRow_whole [plain "日本"] [(0, 1, "語", "plain")],
  writeCase "a later write makes a column known again" ``writeRow_shows [plain "日"]
    [(0, 0, "x", "plain"), (0, 1, "y", "plain")],
  writeCase "other rows stay as they were" ``write_other_rows [plain "ab", plain "cd"]
    [(1, 0, "x", "plain")],
  writeCase "a wide character that ends in the last column" ``writeRow_shows [plain "abc", plain "def"]
    [(0, 1, "日", "plain")],
  writeCase "a wide character that starts in the last column" ``write_off_edge
    [plain "abc", plain "def"] [(0, 2, "日", "plain")]]

/-! ## What is not settled -/

def spare : Question := ⟨"spare column", [
  ("after the marker", fun r => { r with markerAtEdge := false }),
  ("before the marker", fun r => { r with markerAtEdge := true })]⟩

def noRoom : Question := ⟨"no room", [
  ("text", fun r => { r with markerWins := false }),
  ("marker", fun r => { r with markerWins := true })]⟩

def questionCases : List Made := [
  ellipsisCase (unsettled spare "ellipsis") "a wide character leaves a spare column" "日本語" "…" 4,
  ellipsisCase (unsettled noRoom "ellipsis") "one column, and a marker one column wide" "abc" "…" 1,
  ellipsisCase (unsettled noRoom "ellipsis") "two columns, and a marker three columns wide" "abcd" "..." 2]

def files : List (String × List Made) := [
  ("text", textCases), ("ellipsis", ellipsisCases), ("wrap", wrapCases),
  ("paint", paintCases), ("regions", regionCases), ("diff", diffCases),
  ("terminal", terminalCases), ("questions", questionCases)]

end Gen
