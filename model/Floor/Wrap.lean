import Floor.Text

/-!
# Wrapping

Characters wider than the whole row have nowhere to go and are left out first. A row
is then filled one character, or one word, at a time.
-/

namespace Floor

variable {σ : Type}

def fitting (n : Nat) (gs : List (Placed σ)) : List (Placed σ) :=
  gs.filter (·.cells.length ≤ n)

/-- Fill the row that has `room` left, then rows of `n` columns. -/
def fill (n : Nat) : Nat → List (Placed σ) → List (List (Placed σ))
  | _, [] => [[]]
  | room, g :: rest =>
    if g.cells.length ≤ room then
      match fill n (room - g.cells.length) rest with
      | row :: rows => (g :: row) :: rows
      | [] => [[g]]
    else
      match fill n (n - g.cells.length) rest with
      | row :: rows => [] :: (g :: row) :: rows
      | [] => [[], [g]]

/-- Break a line at any character. -/
def wrapChars (n : Nat) (gs : List (Placed σ)) : List (List (Placed σ)) :=
  fill n n (fitting n gs)

def Placed.isSpace (g : Placed σ) : Bool := g.glyph = [' ']

/-- A line as its words, each with the spaces before it. Spaces at the end are left out. -/
def words : List (Placed σ) → List (List (Placed σ) × List (Placed σ))
  | [] => []
  | g :: rest =>
    match g.isSpace, words rest with
    | true, (gap, word) :: more => (g :: gap, word) :: more
    | true, [] => []
    | false, ([], word) :: more => ([], g :: word) :: more
    | false, more => ([], [g]) :: more

/-- Add words to a row while they fit. A word wider than a whole row is broken at any
character. The spaces at a break are left out, and so are the spaces that start the line
when the first word does not fit after them. -/
def layWords (n : Nat) (row : List (Placed σ)) :
    List (List (Placed σ) × List (Placed σ)) → List (List (Placed σ))
  | [] => [row]
  | (gap, word) :: more =>
    if (cells (row ++ gap ++ word)).length ≤ n then layWords n (row ++ gap ++ word) more
    else
      let broken := fill n n word
      (if row.isEmpty then [] else [row]) ++ broken.dropLast ++
        layWords n (broken.getLastD []) more

/-- Break a line between words. -/
def wrapWords (n : Nat) (gs : List (Placed σ)) : List (List (Placed σ)) :=
  layWords n [] (words (fitting n gs))

/-! ## What the laws speak of -/

/-- Each row starts with a character that did not fit on the row before it, which had
`room` if it was the first and `n` if not. -/
def Greedy (n : Nat) : Nat → List (List (Placed σ)) → Prop
  | room, a :: b :: rows =>
    (∃ g more, b = g :: more ∧ room < (cells a).length + g.cells.length) ∧ Greedy n n (b :: rows)
  | _, _ => True

def Spaces (gs : List (Placed σ)) : Prop := ∀ g ∈ gs, g.isSpace
def Word (gs : List (Placed σ)) : Prop := gs ≠ [] ∧ ∀ g ∈ gs, g.isSpace = false

/-- The spaces that start a line are left out only when the first word of what follows does
not fit after them. -/
def Overflows (n : Nat) (indent rest : List (Placed σ)) : Prop :=
  Spaces indent ∧ ∃ word more, rest = word ++ more ∧ Word word ∧
    (∀ g ∈ more.head?, g.isSpace) ∧ n < (cells (indent ++ word)).length

/-- Rows that hold all of a text but the spaces where a row ends. A row ends at the end
of the text, or where the next word does not fit after the spaces, or inside a word that
has the row to itself, where its next character does not fit. -/
inductive Broken (n : Nat) : List (List (Placed σ)) → List (Placed σ) → Prop
  | ends {row gap} : Spaces gap → Broken n [row] (row ++ gap)
  | between {row gap word rest rows} : Spaces gap → Word word →
      (∀ g ∈ rest.head?, g.isSpace) → n < (cells (row ++ gap ++ word)).length →
      Broken n rows (word ++ rest) → Broken n (row :: rows) (row ++ gap ++ (word ++ rest))
  | inside {row g rest rows} : Word (row ++ [g]) → n < (cells row).length + g.cells.length →
      Broken n rows (g :: rest) → Broken n (row :: rows) (row ++ g :: rest)

end Floor
