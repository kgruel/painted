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

/-- A half whose other half is not beside it becomes a blank in its own style. -/
def mend (row : Nat → Option (Cell σ)) (i : Nat) : Option (Cell σ) :=
  (row i).map fun c =>
    match c, i with
    | .left _ s, i => match row (i + 1) with
      | some (.right _) => c
      | _ => blank s
    | .right s, i + 1 => match row i with
      | some (.left _ _) => c
      | _ => blank s
    | .right s, 0 => blank s
    | .one _ _, _ => c

def lay (dst : Row σ) (src : Nat → Option (Cell σ)) (i : Nat) : Option (Cell σ) :=
  dst[i]?.map fun d => (src i).getD d

/-- Paint `src` from column `x`, inside the columns from `lo` up to `hi`. What the window
cuts is mended first, so that a half can't pair up with one outside. -/
def paintRow (dst src : Row σ) (x lo hi : Int) : Row σ :=
  let laid := lay dst (mend (seen src x lo (min hi dst.length)))
  dst.mapIdx fun i d => (mend laid i).getD d

/-- Paint `block` inside `area`, with its top left corner at column `x`, row `y`. -/
def paint (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int) :
    Buffer σ :=
  buf.mapIdx fun j row =>
    match seen block y area.y (area.y + area.height) j with
    | some src => paintRow row src x area.x (area.x + area.width)
    | none => row

end Floor
