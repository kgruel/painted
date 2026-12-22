/-!
# Cells

A row is a list of columns. A wide character fills two of them, a left half
and a right half. A style is whatever a column carries besides its character, its link
included; the model only ever compares two of them.
-/

namespace Floor

/-- What one or two columns show: a character and all that joins it, such as an accent, a
vowel sign or the second letter of a flag. It can't be split. Text is divided into these,
and each is measured, outside the model. -/
abbrev Glyph := List Char

inductive Cell (σ : Type) where
  | one (g : Glyph) (s : σ)
  | left (g : Glyph) (s : σ)
  | right (s : σ)
  deriving DecidableEq

variable {σ : Type}

def Cell.style : Cell σ → σ
  | .one _ s | .left _ s | .right s => s

def blank (s : σ) : Cell σ := .one [' '] s

abbrev Row (σ : Type) := List (Cell σ)
abbrev Buffer (σ : Type) := List (Row σ)

/-- No half of a wide character stands alone, column by column. -/
def Whole (f : Nat → Option (Cell σ)) : Prop :=
  (∀ i g s, f i = some (.left g s) → f (i + 1) = some (.right s)) ∧
  (∀ i s, f i = some (.right s) → ∃ j g, i = j + 1 ∧ f j = some (.left g s))

/-- The characters a row shows, each with its style. -/
def reads (row : Row σ) : List (Glyph × σ) :=
  row.flatMap fun
    | .one g s | .left g s => [(g, s)]
    | .right _ => []

/-- What nobody has ruled on. Every law holds whichever way these are answered. -/
structure Rulings where
  /-- Does the ellipsis sit at the edge, or against the text? They differ when a
  wide character leaves a spare column. -/
  markerAtEdge : Bool
  /-- In a row with no room for text beside the ellipsis, which is shown? -/
  markerWins : Bool

end Floor
