import Floor.Text

/-!
# Diff, and the terminal it is written to

A write puts one character at a place, both halves of it if it is wide. Two things
differ from one terminal to the next, and what they leave is unknown here, `none`: the
other half of a wide character that was written over, and the whole screen once a
character does not fit on its row. A terminal wraps it, and may scroll everything.
-/

namespace Floor

variable {σ : Type}

structure Write (σ : Type) where
  y : Nat
  x : Nat
  what : Placed σ
  deriving DecidableEq

/-- The columns a write puts something in. -/
def Write.places (w : Write σ) : List (Nat × Nat) :=
  (List.range w.what.cells.length).map fun k => (w.y, w.x + k)

/-- The write that puts a cell on screen. A right half comes with its left. -/
def Cell.placed : Cell σ → Option (Placed σ)
  | .one g s => some ⟨g, false, s⟩
  | .left g s => some ⟨g, true, s⟩
  | .right _ => none

section
variable [DecidableEq σ]

def diffCell (y x : Nat) (old new : Cell σ) : List (Write σ) :=
  if old = new then [] else (new.placed.map (⟨y, x, ·⟩)).toList

def diffRow (y x : Nat) : Row σ → Row σ → List (Write σ)
  | o :: os, n :: ns => diffCell y x o n ++ diffRow y (x + 1) os ns
  | _, _ => []

def diffFrom (y : Nat) : Buffer σ → Buffer σ → List (Write σ)
  | o :: os, n :: ns => diffRow y 0 o n ++ diffFrom (y + 1) os ns
  | _, _ => []

/-- What to write to a terminal showing `old` so that it shows `new`. -/
def diff (old new : Buffer σ) : List (Write σ) := diffFrom 0 old new

end

/-- What is known of each place on screen: row, then column. -/
abbrev Screen (σ : Type) := Nat → Nat → Option (Cell σ)

def screen (buf : Buffer σ) : Screen σ := fun y x => buf[y]?.bind (·[x]?)

/-- One row of a terminal after a character is written at column `start`. -/
def writeRow (row : Nat → Option (Cell σ)) (start : Nat) (p : Placed σ) : Nat → Option (Cell σ) :=
  fun x =>
    if start ≤ x ∧ x < start + p.cells.length then p.cells[x - start]?
    else match row x with
      | some (.left g s) => if x + 1 = start then none else some (.left g s)
      | some (.right s) => if x = start + p.cells.length then none else some (.right s)
      | c => c

def put (S : Screen σ) (w : Write σ) : Screen σ := fun y =>
  if y = w.y then writeRow (S y) w.x w.what else S y

/-- A terminal `columns` wide after one write. -/
def write (columns : Nat) (S : Screen σ) (w : Write σ) : Screen σ :=
  if w.x + w.what.cells.length ≤ columns then put S w else fun _ _ => none

def run (columns : Nat) (S : Screen σ) (ws : List (Write σ)) : Screen σ :=
  ws.foldl (write columns) S

end Floor
