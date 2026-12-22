import Floor.Cell

/-!
# Paint

A block is laid over a buffer inside an area, and cut at the area's edges and the
buffer's. A half whose other half was cut away becomes a blank, and so does a half
whose other half was painted over.
-/

namespace Floor

variable {σ α : Type}

/-- Part of a buffer, or a region that hangs off it. -/
structure Area where
  y : Int
  x : Int
  height : Nat
  width : Nat

/-- The whole of a buffer. -/
def bounds (buf : Buffer σ) : Area := ⟨0, 0, buf.length, (buf.headD []).length⟩

/-- What a list laid from `start` shows at position `i` through a window that is
open from `lo` up to `hi`. -/
def seen (src : List α) (start lo hi : Int) (i : Nat) : Option α :=
  if lo ≤ i ∧ i < hi ∧ start ≤ i then src[(i - start).toNat]? else none

/-- A half whose other half is not seen is a blank in its own style. -/
def cutAt (row : Nat → Option (Cell σ)) (i : Nat) : Option (Cell σ) :=
  (row i).map fun
    | .one g s => .one g s
    | .left g s => if (row (i + 1)).isSome then .left g s else blank s
    | .right s => if 0 < i ∧ (row (i - 1)).isSome then .right s else blank s

def lay (dst : Row σ) (src : Nat → Option (Cell σ)) : Row σ :=
  dst.mapIdx fun i d => (src i).getD d

/-- A half beside something other than its other half becomes a blank. -/
def mendAt (leftover : σ → σ → σ) (row : Row σ) (i : Nat) (c : Cell σ) : Cell σ :=
  let blankBy (beside : Option (Cell σ)) (s : σ) :=
    blank (leftover s ((beside.map Cell.style).getD s))
  match c with
  | .one _ _ => c
  | .left _ s =>
    match row[i + 1]? with
    | some (.right _) => c
    | beside => blankBy beside s
  | .right s =>
    match i, row[i - 1]? with
    | _ + 1, some (.left _ _) => c
    | _, beside => blankBy beside s

/-- Paint `src` from column `x`, inside the columns from `lo` up to `hi`. -/
def paintRow (r : Rulings σ) (dst src : Row σ) (x lo hi : Int) : Row σ :=
  let laid := lay dst (cutAt (seen src x lo (min hi dst.length)))
  laid.mapIdx (mendAt r.leftover laid)

/-- Paint `block` inside `area`, with its top left corner at column `x`, row `y`. -/
def paint (r : Rulings σ) (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int) :
    Buffer σ :=
  buf.mapIdx fun j row =>
    match seen block y area.y (area.y + area.height) j with
    | some src => paintRow r row src x area.x (area.x + area.width)
    | none => row

end Floor
