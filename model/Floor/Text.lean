import Floor.Cell

/-!
# Text to cells

One line of text, already split at its line breaks and into glyphs, becomes a row.
-/

namespace Floor

variable {σ : Type}

/-- A glyph that has its columns: one, or two when wide. -/
structure Placed (σ : Type) where
  glyph : Glyph
  wide : Bool
  style : σ
  deriving DecidableEq

/-- U+0000 to U+001F and U+007F to U+009F. -/
def control (c : Char) : Bool :=
  c.toNat < 0x20 || (0x7f ≤ c.toNat && c.toNat ≤ 0x9f)

/-- A control character is read as one space, whatever width it came with. Nothing joins
one, so it is always a glyph of its own. -/
def Placed.shown (p : Placed σ) : Placed σ :=
  match p.glyph with
  | [c] => if control c then ⟨[' '], false, p.style⟩ else p
  | _ => p

/-- Text as it is shown. -/
def place (text : List (Placed σ)) : List (Placed σ) := text.map Placed.shown

def Placed.cells (p : Placed σ) : Row σ :=
  if p.wide then [.left p.glyph p.style, .right p.style] else [.one p.glyph p.style]

def cells (gs : List (Placed σ)) : Row σ := gs.flatMap Placed.cells

/-- Characters while they fit. The first that does not ends the row. -/
def take : Nat → List (Placed σ) → List (Placed σ)
  | _, [] => []
  | n, g :: rest =>
    if g.cells.length ≤ n then g :: take (n - g.cells.length) rest else []

def padTo (n : Nat) (pad : σ) (row : Row σ) : Row σ :=
  row ++ List.replicate (n - row.length) (blank pad)

/-- The style of the first glyph that is not shown when a text is cut to `n` columns. -/
def cutStyle : Nat → List (Placed σ) → Option σ
  | _, [] => none
  | n, g :: rest =>
    if g.cells.length ≤ n then cutStyle (n - g.cells.length) rest else some g.style

/-- Clip or pad to exactly `n` columns. A column that is left because a wide glyph was cut
there is a blank in that glyph's style. -/
def fit (n : Nat) (pad : σ) (gs : List (Placed σ)) : Row σ :=
  padTo n ((cutStyle n gs).getD pad) (cells (take n gs))

def restyle (s : σ) (gs : List (Placed σ)) : List (Placed σ) := gs.map ({ · with style := s })

/-- Clip to `n` columns, with a marker right after the text where it was cut. The marker
stands for what it hides, so it has the style of the first glyph that is not shown, and so
has a column left after it. A marker that does not fit is cut too, but never left out. -/
def ellipsize (n : Nat) (pad : σ) (marker gs : List (Placed σ)) : Row σ :=
  if (cells gs).length ≤ n then fit n pad gs
  else
    let room := n - (cells marker).length
    let s := (cutStyle room gs).getD pad
    fit n s (take room gs ++ restyle s marker)

end Floor
