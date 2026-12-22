/-!
# Cells

A row is a list of columns. A wide character fills two of them, a left half
and a right half. A style is whatever a column carries besides its character;
the model only ever compares two of them.
-/

namespace Floor

/-- The columns a character takes. Measured outside the model and handed in. -/
inductive Width where
  | zero | one | two
  deriving DecidableEq

/-- A character and the marks that sit on it. -/
structure Glyph where
  char : Char
  marks : List Char := []
  deriving DecidableEq

inductive Cell (σ : Type) where
  | one (g : Glyph) (s : σ)
  | left (g : Glyph) (s : σ)
  | right (s : σ)
  deriving DecidableEq

variable {σ : Type}

def Cell.style : Cell σ → σ
  | .one _ s | .left _ s | .right s => s

def Cell.isRight : Cell σ → Bool
  | .right _ => true
  | _ => false

def blank (s : σ) : Cell σ := .one ⟨' ', []⟩ s

abbrev Row (σ : Type) := List (Cell σ)
abbrev Buffer (σ : Type) := List (Row σ)

/-- No half of a wide character stands alone, column by column. -/
def Whole (f : Nat → Option (Cell σ)) : Prop :=
  (∀ i g s, f i = some (.left g s) → f (i + 1) = some (.right s)) ∧
  (∀ i s, f i = some (.right s) → ∃ j g, i = j + 1 ∧ f j = some (.left g s))

/-- The characters a row shows, each with its style. -/
def reads (row : Row σ) : List (Char × σ) :=
  row.flatMap fun
    | .one g s | .left g s => [(g.char, s)]
    | .right _ => []

/-- The characters a row shows, each followed by its marks. -/
def readsMarks (row : Row σ) : List Char :=
  row.flatMap fun
    | .one g _ | .left g _ => g.char :: g.marks
    | .right _ => []

/-- A cell without its marks. -/
def Cell.unmarked : Cell σ → Cell σ
  | .one g s => .one ⟨g.char, []⟩ s
  | .left g s => .left ⟨g.char, []⟩ s
  | .right s => .right s

/-- What nobody has ruled on. Every law holds whichever way these are answered. -/
structure Rulings (σ : Type) where
  /-- Does a mark stay on its character, or is it dropped? -/
  keepMarks : Bool
  /-- The style of the blank left when half of a wide character is painted over,
  from that character's style and the style painted beside it. -/
  leftover : σ → σ → σ
  /-- Does the ellipsis sit at the edge, or against the text? They differ when a
  wide character leaves a spare column. -/
  markerAtEdge : Bool
  /-- In a row with no room for text beside the ellipsis, which is shown? -/
  markerWins : Bool

end Floor
