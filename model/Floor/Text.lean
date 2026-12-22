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

/-- Clip or pad to exactly `n` columns. -/
def fit (n : Nat) (pad : σ) (gs : List (Placed σ)) : Row σ :=
  padTo n pad (cells (take n gs))

/-- Clip to `n` columns, with a marker where text was cut. -/
def ellipsize (r : Rulings) (n : Nat) (pad : σ) (marker gs : List (Placed σ)) : Row σ :=
  let m := (cells marker).length
  if (cells gs).length ≤ n then fit n pad gs
  else if n ≤ m then fit n pad (if r.markerWins then marker else gs)
  else
    let kept := cells (take (n - m) gs)
    if r.markerAtEdge then padTo (n - m) pad kept ++ cells marker
    else padTo n pad (kept ++ cells marker)

end Floor
