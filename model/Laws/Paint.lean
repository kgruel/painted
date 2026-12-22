import Floor.Paint

/-!
# Laws for painting
-/

namespace Floor

variable {σ : Type}

/-- The block's own position `k` lands at `start + k`, and nothing else lands. -/
theorem under_iff {α : Type} (src : List α) (start : Int) (i : Nat) (a : α) :
    under src start i = some a ↔ ∃ k : Nat, (i : Int) = start + k ∧ src[k]? = some a := by
  unfold under
  split
  · constructor
    · exact fun h => ⟨(i - start).toNat, by omega, h⟩
    · rintro ⟨k, hk, h⟩
      rwa [show ((i : Int) - start).toNat = k by omega]
  · constructor
    · simp
    · rintro ⟨k, hk, _⟩; omega

theorem lay_get (dst src : Row σ) (x : Int) (i : Nat) :
    (lay dst src x)[i]? = dst[i]?.map fun d => (under src x i).getD d := by
  simp [lay, List.getElem?_mapIdx]

theorem paintRow_get (r : Rulings σ) (dst src : Row σ) (x : Int) (i : Nat) :
    (paintRow r dst src x)[i]? =
      (lay dst src x)[i]?.map (mendAt r.leftover (lay dst src x) i) := by
  simp [paintRow, List.getElem?_mapIdx]

theorem under_right {src : Row σ} (h : Whole (src[·]?)) {x : Int} {i : Nat} {s : σ}
    (hu : under src x i = some (.right s)) :
    ∃ j g, i = j + 1 ∧ under src x j = some (.left g s) ∨ i = 0 ∧ x < 0 := by
  unfold under at hu
  split at hu
  · obtain ⟨j, g, hj, hl⟩ := h.2 _ _ hu
    cases i with
    | zero => exact ⟨0, g, .inr ⟨rfl, by omega⟩⟩
    | succ n =>
      refine ⟨n, g, .inl ⟨rfl, ?_⟩⟩
      unfold under
      rw [ite_eq_left (by omega)]
      rw [show ((n : Int) - x).toNat = j by omega]
      exact hl
  · cases hu

theorem under_left {src : Row σ} (h : Whole (src[·]?)) {x : Int} {i : Nat} {g : Glyph} {s : σ}
    (hu : under src x i = some (.left g s)) : under src x (i + 1) = some (.right s) := by
  unfold under at *
  split at hu
  · rw [ite_eq_left (by omega)]
    rw [show (((i + 1 : Nat) : Int) - x).toNat = ((i : Int) - x).toNat + 1 by omega]
    exact h.1 _ _ _ hu
  · cases hu

/-- Painting changes neither the number of rows nor any row's width. -/
theorem paint_size (r : Rulings σ) (buf block : Buffer σ) (x y : Int) :
    (paint r buf block x y).map List.length = buf.map List.length := by
  apply List.ext_getElem?
  intro j
  simp only [paint, List.getElem?_map, List.getElem?_mapIdx, Option.map_map]
  congr 1
  funext row
  simp only [Function.comp]
  split <;> simp [paintRow, lay]

theorem mendAt_left {lo : σ → σ → σ} {row : Row σ} {i : Nat} {c : Cell σ} {g : Glyph} {s : σ} :
    mendAt lo row i c = .left g s ↔ c = .left g s ∧ ∃ t, row[i + 1]? = some (.right t) := by
  unfold mendAt
  repeat' split
  all_goals simp_all [blank]

theorem mendAt_right {lo : σ → σ → σ} {row : Row σ} {i : Nat} {c : Cell σ} {s : σ} :
    mendAt lo row i c = .right s ↔
      c = .right s ∧ ∃ j g t, i = j + 1 ∧ row[j]? = some (.left g t) := by
  unfold mendAt
  repeat' split
  all_goals simp_all [blank]

/-- Two halves side by side came from the same wide character. -/
theorem lay_pair {dst src : Row σ} {x : Int} (hd : Whole (dst[·]?)) (hs : Whole (src[·]?))
    {i : Nat} {g : Glyph} {s t : σ} (hl : (lay dst src x)[i]? = some (.left g s))
    (hr : (lay dst src x)[i + 1]? = some (.right t)) : s = t := by
  rw [lay_get] at hl hr
  have h1 := @under_left _ src hs x i g s
  have h2 := @under_right _ src hs x (i + 1) t
  have h3 := hd.1 i g s
  cases a : under src x i <;> cases b : under src x (i + 1) <;>
    cases c : dst[i]? <;> cases d : dst[i + 1]? <;> simp_all

/-- Painting leaves no half of a wide character alone, wherever the block lands. -/
theorem paintRow_whole (r : Rulings σ) (dst src : Row σ) (x : Int)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) : Whole ((paintRow r dst src x)[·]?) := by
  constructor
  · intro i g s h
    simp only [paintRow_get, Option.map_eq_some_iff, mendAt_left] at h ⊢
    obtain ⟨_, hc, rfl, t, ht⟩ := h
    cases lay_pair hd hs hc ht
    exact ⟨_, ht, mendAt_right.2 ⟨rfl, i, g, s, rfl, hc⟩⟩
  · intro i s h
    simp only [paintRow_get, Option.map_eq_some_iff, mendAt_right] at h ⊢
    obtain ⟨_, hc, rfl, j, g, t, rfl, ht⟩ := h
    cases lay_pair hd hs ht hc
    exact ⟨j, g, rfl, _, ht, mendAt_left.2 ⟨rfl, _, hc⟩⟩

/-- Under the block, the buffer shows the block, except that half of a wide
character cut by the buffer's edge is a blank in its own style. -/
theorem paintRow_under (r : Rulings σ) (dst src : Row σ) (x : Int) (i : Nat) (c : Cell σ)
    (hs : Whole (src[·]?)) (hi : i < dst.length) (hu : under src x i = some c) :
    (paintRow r dst src x)[i]? = some (match (generalizing := false) c with
      | .one _ _ => c
      | .left _ s => if i + 1 < dst.length then c else blank s
      | .right s => if i = 0 then blank s else c) := by
  rw [paintRow_get]
  have := lay_get dst src x i
  cases c with
  | one g s => grind [mendAt]
  | left g s =>
    have := lay_get dst src x (i + 1)
    have := under_left hs hu
    grind [mendAt]
  | right s =>
    cases i with
    | zero => grind [mendAt]
    | succ j =>
      have := lay_get dst src x j
      have := under_right hs hu
      grind [mendAt]

/-- Beside the block nothing changes, except that a wide character that lost a
half to the block leaves a blank. -/
theorem paintRow_beside (r : Rulings σ) (dst src : Row σ) (x : Int) (i : Nat) (d : Cell σ)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?))
    (hi : dst[i]? = some d) (hu : under src x i = none) :
    (paintRow r dst src x)[i]? = some (match (generalizing := false) d with
      | .one _ _ => d
      | .left _ s =>
        match under src x (i + 1) with
        | some over => blank (r.leftover s over.style)
        | none => d
      | .right s =>
        match under src x (i - 1) with
        | some over => blank (r.leftover s over.style)
        | none => d) := by
  rw [paintRow_get]
  have := lay_get dst src x i
  cases d with
  | one g s => grind [mendAt]
  | left g s =>
    have := lay_get dst src x (i + 1)
    have := hd.1 i g s hi
    have := @under_right _ src hs x (i + 1)
    grind [mendAt, blank]
  | right s =>
    obtain ⟨j, g, rfl, hj⟩ := hd.2 i s hi
    have := lay_get dst src x j
    have := @under_left _ src hs x j
    grind [mendAt, blank]

/-- Rows the block does not reach are untouched; the others are painted. -/
theorem paint_rows (r : Rulings σ) (buf block : Buffer σ) (x y : Int) (j : Nat) :
    (paint r buf block x y)[j]? = buf[j]?.map fun row =>
      (under block y j).elim row (paintRow r row · x) := by
  simp only [paint, List.getElem?_mapIdx]
  congr 1
  funext row
  split <;> simp_all

/-- A whole block painted on a whole buffer, anywhere, leaves a whole buffer. -/
theorem paint_whole (r : Rulings σ) (buf block : Buffer σ) (x y : Int)
    (hd : ∀ row ∈ buf, Whole (row[·]?)) (hs : ∀ row ∈ block, Whole (row[·]?)) :
    ∀ row ∈ paint r buf block x y, Whole (row[·]?) := by
  intro row h
  obtain ⟨j, hj⟩ := List.getElem?_of_mem h
  rw [paint_rows, Option.map_eq_some_iff] at hj
  obtain ⟨dst, hdst, rfl⟩ := hj
  have hd := hd dst (List.mem_of_getElem? hdst)
  cases hu : under block y j with
  | none => simpa [hu] using hd
  | some src =>
    have : src ∈ block := by
      unfold under at hu
      split at hu
      · exact List.mem_of_getElem? hu
      · cases hu
    simpa [hu] using paintRow_whole r dst src x hd (hs src this)

end Floor
