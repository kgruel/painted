import Floor.Paint

/-!
# Laws for painting
-/

namespace Floor

variable {σ : Type}

/-- The block's own position `k` lands at `start + k`, if that is inside the window,
and nothing else lands. -/
theorem seen_iff {α : Type} (src : List α) (start lo hi : Int) (i : Nat) (a : α) :
    seen src start lo hi i = some a ↔
      lo ≤ i ∧ i < hi ∧ ∃ k : Nat, (i : Int) = start + k ∧ src[k]? = some a := by
  unfold seen
  split
  · next h =>
    constructor
    · exact fun e => ⟨h.1, h.2.1, (i - start).toNat, by omega, e⟩
    · rintro ⟨_, _, k, hk, e⟩
      rwa [show ((i : Int) - start).toNat = k by omega]
  · next h =>
    constructor
    · simp
    · rintro ⟨_, _, k, hk, _⟩; omega

/-! ## Mending -/

theorem mend_left {row : Nat → Option (Cell σ)} {i : Nat} {g : Glyph} {s : σ} :
    mend row i = some (.left g s) ↔
      row i = some (.left g s) ∧ ∃ t, row (i + 1) = some (.right t) := by
  unfold mend
  cases row i with
  | none => simp
  | some c => cases c <;> cases i <;> simp [blank] <;> split <;> simp_all

theorem mend_right {row : Nat → Option (Cell σ)} {i : Nat} {s : σ} :
    mend row i = some (.right s) ↔
      row i = some (.right s) ∧ ∃ j g t, i = j + 1 ∧ row j = some (.left g t) := by
  unfold mend
  cases row i with
  | none => simp
  | some c => cases c <;> cases i <;> simp [blank] <;> split <;> simp_all

/-- Mending changes a half that stands alone, and that to a blank which keeps everything
but the character. -/
theorem mend_keeps (row : Nat → Option (Cell σ)) (i : Nat) (c : Cell σ) (h : row i = some c) :
    mend row i = some c ∨ mend row i = some (blank c.style) := by
  unfold mend
  rw [h, Option.map_some]
  cases c <;> cases i <;> simp [Cell.style] <;> split <;> simp_all

/-- Where two halves side by side always share a style, mending leaves none alone. -/
theorem mend_whole {row : Nat → Option (Cell σ)}
    (pair : ∀ i g s t, row i = some (.left g s) → row (i + 1) = some (.right t) → s = t) :
    Whole (mend row) := by
  constructor
  · intro i g s h
    obtain ⟨hl, t, hr⟩ := mend_left.1 h
    cases pair _ _ _ _ hl hr
    exact mend_right.2 ⟨hr, i, g, s, rfl, hl⟩
  · intro i s h
    obtain ⟨hr, j, g, t, rfl, hl⟩ := mend_right.1 h
    cases pair _ _ _ _ hl hr
    exact ⟨j, g, rfl, mend_left.2 ⟨hl, _, hr⟩⟩

/-! ## What is seen of a block -/

section
variable {src : Row σ} {x lo hi : Int} {i : Nat} {g : Glyph} {s : σ}

theorem seen_left (h : Whole (src[·]?)) (e : seen src x lo hi i = some (.left g s)) :
    seen src x lo hi (i + 1) = if (i : Int) + 1 < hi then some (.right s) else none := by
  obtain ⟨h1, h2, k, hk, e⟩ := (seen_iff ..).1 e
  split
  · exact (seen_iff ..).2 ⟨by omega, by omega, k + 1, by omega, h.1 _ _ _ e⟩
  · unfold seen; rw [ite_eq_right (by omega)]

theorem seen_right (h : Whole (src[·]?)) (e : seen src x lo hi i = some (.right s)) :
    if lo < i ∧ 0 < i then ∃ g, seen src x lo hi (i - 1) = some (.left g s)
    else i = 0 ∨ seen src x lo hi (i - 1) = none := by
  obtain ⟨h1, h2, k, hk, e⟩ := (seen_iff ..).1 e
  obtain ⟨j, g, rfl, hl⟩ := h.2 _ _ e
  split
  · exact ⟨g, (seen_iff ..).2 ⟨by omega, by omega, j, by omega, hl⟩⟩
  · by_cases hi : i = 0
    · exact .inl hi
    · right; unfold seen; rw [ite_eq_right (by omega)]

/-- What is seen of a block through a window has no lone half once it is mended. -/
theorem cut_whole (h : Whole (src[·]?)) : Whole (mend (seen src x lo hi)) := by
  refine mend_whole fun i g s t hl hr => ?_
  have := seen_left h hl
  grind

end

/-! ## Laying it on a row -/

/-- Two halves side by side came from the same wide character. -/
theorem lay_pair {dst : Row σ} {src : Nat → Option (Cell σ)} (hd : Whole (dst[·]?))
    (hs : Whole src) (i : Nat) (g : Glyph) (s t : σ) (hl : lay dst src i = some (.left g s))
    (hr : lay dst src (i + 1) = some (.right t)) : s = t := by
  unfold lay at hl hr
  have h1 := hs.1 i g s
  have h2 := hs.2 (i + 1) t
  have h3 := hd.1 i g s
  cases a : src i <;> cases b : src (i + 1) <;>
    cases c : dst[i]? <;> cases d : dst[i + 1]? <;> simp_all

theorem paintRow_get (dst src : Row σ) (x lo hi : Int) (i : Nat) :
    (paintRow dst src x lo hi)[i]? =
      mend (lay dst (mend (seen src x lo (min hi dst.length)))) i := by
  simp only [paintRow, List.getElem?_mapIdx]
  unfold mend
  cases h : dst[i]? <;> simp [lay, h]

/-- Painting changes neither the number of rows nor any row's width. -/
theorem paint_size (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int) :
    (paint buf area block x y).map List.length = buf.map List.length := by
  apply List.ext_getElem?
  intro j
  simp only [paint, List.getElem?_map, List.getElem?_mapIdx, Option.map_map]
  congr 1
  funext row
  simp only [Function.comp]
  split <;> simp [paintRow]

/-- Painting leaves no half of a wide character alone, wherever the block lands and
whatever the window cuts. -/
theorem paintRow_whole (dst src : Row σ) (x lo hi : Int)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) :
    Whole ((paintRow dst src x lo hi)[·]?) := by
  simp only [paintRow_get]
  exact mend_whole (lay_pair hd (cut_whole hs))

/-- Inside the window the buffer shows the block, except that half of a wide
character cut by the window's edge or the buffer's is a blank in its own style. -/
theorem paintRow_under (dst src : Row σ) (x lo hi : Int) (i : Nat) (c : Cell σ)
    (hs : Whole (src[·]?)) (hu : seen src x lo (min hi dst.length) i = some c) :
    (paintRow dst src x lo hi)[i]? = some (match (generalizing := false) c with
      | .one _ _ => c
      | .left _ s => if (i : Int) + 1 < hi ∧ i + 1 < dst.length then c else blank s
      | .right s => if lo < i ∧ 0 < i then c else blank s) := by
  have here : i < dst.length := by have := (seen_iff ..).1 hu; omega
  have laid (c') (h : mend (seen src x lo (min hi dst.length)) i = some c') :
      lay dst (mend (seen src x lo (min hi dst.length))) i = some c' := by simp [lay, h, here]
  rw [paintRow_get]
  cases c with
  | one g s =>
    have := laid (.one g s) (by simp [mend, hu])
    unfold mend at this ⊢; simp [this]
  | left g s =>
    have next := seen_left hs hu
    by_cases h : (i : Int) + 1 < hi ∧ i + 1 < dst.length
    · rw [ite_eq_left (by omega)] at next
      have hl := mend_left.2 ⟨hu, _, next⟩
      dsimp only; rw [ite_eq_left h]
      exact mend_left.2 ⟨laid _ hl, s, by simp [lay, (cut_whole hs).1 _ _ _ hl, h]⟩
    · rw [ite_eq_right (by omega)] at next
      dsimp only; rw [ite_eq_right h]
      have := laid (blank s) (by simp [mend, hu, next])
      rcases mend_keeps _ _ _ this with e | e <;> exact e
  | right s =>
    have prev := seen_right hs hu
    split at prev
    · next h =>
      obtain ⟨g, prev⟩ := prev
      obtain ⟨j, rfl⟩ : ∃ j, i = j + 1 := ⟨i - 1, by omega⟩
      have hr := mend_right.2 ⟨hu, j, g, s, rfl, prev⟩
      obtain ⟨j', g', e, hl⟩ := (cut_whole hs).2 _ _ hr
      cases (show j = j' by omega)
      dsimp only; rw [ite_eq_left h]
      exact mend_right.2 ⟨laid _ hr, j, g', s, rfl, by simp [lay, hl, show j < dst.length by omega]⟩
    · next h =>
      dsimp only; rw [ite_eq_right h]
      have := laid (blank s) (by
        rcases prev with rfl | prev
        · simp [mend, hu]
        · cases i with
          | zero => simp [mend, hu]
          | succ j => simp at prev; simp [mend, hu, prev])
      rcases mend_keeps _ _ _ this with e | e <;> exact e

/-- Where nothing is painted nothing changes, except that a wide character that lost
a half to the block leaves a blank in its own style. -/
theorem paintRow_beside (dst src : Row σ) (x lo hi : Int) (i : Nat) (d : Cell σ)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) (hi' : dst[i]? = some d) :
    let block := seen src x lo (min hi dst.length)
    block i = none →
    (paintRow dst src x lo hi)[i]? = some (match (generalizing := false) d with
      | .one _ _ => d
      | .left _ s => if (block (i + 1)).isSome then blank s else d
      | .right s => if (block (i - 1)).isSome then blank s else d) := by
  intro block hn
  have none_cut (j) (h : block j = none) : mend block j = none := by simp [mend, h]
  have some_cut (j) (h : (block j).isSome) : ∃ c, mend block j = some c := by
    obtain ⟨c, h⟩ := Option.isSome_iff_exists.1 h
    rcases mend_keeps _ _ _ h with e | e <;> exact ⟨_, e⟩
  have hc : Whole (mend block) := cut_whole hs
  have hL : lay dst (mend block) i = some d := by simp [lay, none_cut i hn, hi']
  rw [paintRow_get]
  change mend (lay dst (mend block)) i = _
  cases d with
  | one g s => unfold mend at hL ⊢; simp [hL]
  | left g s =>
    have hn' : dst[i + 1]? = some (.right s) := hd.1 _ _ _ hi'
    dsimp only
    split
    · next h =>
      obtain ⟨c, h⟩ := some_cut _ h
      rcases mend_keeps _ _ _ hL with e | e
      · obtain ⟨_, t, hr⟩ := mend_left.1 e
        rw [lay, hn', h] at hr
        cases hr
        obtain ⟨j, g', e, hj⟩ := hc.2 _ _ h
        cases (show i = j by omega)
        rw [none_cut i hn] at hj; cases hj
      · exact e
    · next h =>
      exact mend_left.2 ⟨hL, s, by simp [lay, hn', none_cut _ (by simpa using h)]⟩
  | right s =>
    obtain ⟨j, g, rfl, hj⟩ := hd.2 _ _ hi'
    change dst[j]? = _ at hj
    dsimp only
    rw [Nat.add_sub_cancel]
    split
    · next h =>
      obtain ⟨c, h⟩ := some_cut _ h
      rcases mend_keeps _ _ _ hL with e | e
      · obtain ⟨_, j', g', t, e, hl⟩ := mend_right.1 e
        cases (show j = j' by omega)
        rw [lay, hj, h] at hl
        cases hl
        have := hc.1 _ _ _ h
        rw [none_cut _ hn] at this; cases this
      · exact e
    · next h =>
      exact mend_right.2 ⟨hL, j, g, s, rfl, by simp [lay, hj, none_cut _ (by simpa using h)]⟩

/-- A cell outside the window changes only if it was half of a wide character whose
other half was painted. -/
theorem paintRow_outside (dst src : Row σ) (x lo hi : Int) (i : Nat) (d : Cell σ)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) (hi' : dst[i]? = some d)
    (out : (i : Int) < lo ∨ hi ≤ i) (changed : (paintRow dst src x lo hi)[i]? ≠ some d) :
    let block := seen src x lo (min hi dst.length)
    (∃ g s, d = .left g s ∧ (block (i + 1)).isSome) ∨ ∃ s, d = .right s ∧ (block (i - 1)).isSome := by
  intro block
  have := paintRow_beside dst src x lo hi i d hd hs hi'
    (by unfold seen; rw [ite_eq_right (by omega)])
  rw [this] at changed
  cases d <;> grind

/-- Rows outside the area, or that the block does not reach, are untouched; the
others are painted. -/
theorem paint_rows (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int)
    (j : Nat) :
    (paint buf area block x y)[j]? = buf[j]?.map fun row =>
      (seen block y area.y (area.y + area.height) j).elim row
        (paintRow row · x area.x (area.x + area.width)) := by
  simp only [paint, List.getElem?_mapIdx]
  congr 1
  funext row
  split <;> simp_all

/-- A whole block painted on a whole buffer, anywhere and through any area, leaves a
whole buffer. -/
theorem paint_whole (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int)
    (hd : ∀ row ∈ buf, Whole (row[·]?)) (hs : ∀ row ∈ block, Whole (row[·]?)) :
    ∀ row ∈ paint buf area block x y, Whole (row[·]?) := by
  intro row h
  obtain ⟨j, hj⟩ := List.getElem?_of_mem h
  rw [paint_rows, Option.map_eq_some_iff] at hj
  obtain ⟨dst, hdst, rfl⟩ := hj
  have hd := hd dst (List.mem_of_getElem? hdst)
  cases hu : seen block y area.y (area.y + area.height) j with
  | none => simpa [hu] using hd
  | some src =>
    obtain ⟨_, _, _, _, e⟩ := (seen_iff ..).1 hu
    simpa [hu] using paintRow_whole dst src x _ _ hd (hs src (List.mem_of_getElem? e))

end Floor
