import Floor.Cell

/-!
# Paint

A block is laid over a buffer, clipped at the buffer's edges. Then each half
that lost its other half becomes a blank.
-/

namespace Floor

variable {σ α : Type}

/-- What a list laid from `start` has at position `i`. -/
def under (src : List α) (start : Int) (i : Nat) : Option α :=
  if start ≤ i then src[(i - start).toNat]? else none

def lay (dst src : Row σ) (x : Int) : Row σ :=
  dst.mapIdx fun i d => (under src x i).getD d

/-- A half beside something other than its other half becomes a blank. At the
buffer's edge there is nothing beside it, and the blank keeps the half's style. -/
def mendAt (leftover : σ → σ → σ) (row : Row σ) (i : Nat) (c : Cell σ) : Cell σ :=
  match c with
  | .one _ _ => c
  | .left _ s =>
    match row[i + 1]? with
    | some (.right _) => c
    | some beside => blank (leftover s beside.style)
    | none => blank s
  | .right s =>
    match i with
    | 0 => blank s
    | j + 1 =>
      match row[j]? with
      | some (.left _ _) => c
      | some beside => blank (leftover s beside.style)
      | none => blank s

def paintRow (r : Rulings σ) (dst src : Row σ) (x : Int) : Row σ :=
  let laid := lay dst src x
  laid.mapIdx (mendAt r.leftover laid)

/-- Paint `block` with its top left corner at column `x`, row `y`. -/
def paint (r : Rulings σ) (buf block : Buffer σ) (x y : Int) : Buffer σ :=
  buf.mapIdx fun j row =>
    match under block y j with
    | some src => paintRow r row src x
    | none => row

end Floor
