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

theorem lay_get (dst : Row σ) (src : Nat → Option (Cell σ)) (i : Nat) :
    (lay dst src)[i]? = dst[i]?.map fun d => (src i).getD d := by
  simp [lay, List.getElem?_mapIdx]

theorem paintRow_get (r : Rulings σ) (dst src : Row σ) (x lo hi : Int) (i : Nat) :
    (paintRow r dst src x lo hi)[i]? =
      let laid := lay dst (cutAt (seen src x lo (min hi dst.length)))
      laid[i]?.map (mendAt r.leftover laid i) := by
  simp [paintRow, List.getElem?_mapIdx]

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

end

theorem cut_left {row : Nat → Option (Cell σ)} {i : Nat} {g : Glyph} {s : σ} :
    cutAt row i = some (.left g s) ↔ row i = some (.left g s) ∧ (row (i + 1)).isSome := by
  unfold cutAt
  cases row i with
  | none => simp
  | some c => cases c <;> simp [blank] <;> split <;> simp_all

theorem cut_right {row : Nat → Option (Cell σ)} {i : Nat} {s : σ} :
    cutAt row i = some (.right s) ↔
      row i = some (.right s) ∧ 0 < i ∧ (row (i - 1)).isSome := by
  unfold cutAt
  cases row i with
  | none => simp
  | some c => cases c <;> simp [blank] <;> split <;> simp_all

theorem cut_style (row : Nat → Option (Cell σ)) (i : Nat) :
    (cutAt row i).map Cell.style = (row i).map Cell.style := by
  unfold cutAt
  cases row i with
  | none => rfl
  | some c => cases c <;> simp only [Option.map_some] <;> (try split) <;> rfl

/-- What is seen of a block through a window has no lone half once it is cut. -/
theorem cut_whole {src : Row σ} {x lo hi : Int} (h : Whole (src[·]?)) :
    Whole (cutAt (seen src x lo hi)) := by
  constructor
  · intro i g s e
    obtain ⟨e, more⟩ := cut_left.1 e
    have := seen_left h e
    exact cut_right.2 ⟨by grind, by omega, by simp [e]⟩
  · intro i s e
    obtain ⟨e, pos, more⟩ := cut_right.1 e
    have := seen_right h e
    obtain ⟨g, hg⟩ : ∃ g, seen src x lo hi (i - 1) = some (.left g s) := by grind
    refine ⟨i - 1, g, by omega, cut_left.2 ⟨hg, ?_⟩⟩
    rw [show i - 1 + 1 = i by omega, e]; rfl

/-- Painting changes neither the number of rows nor any row's width. -/
theorem paint_size (r : Rulings σ) (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int) :
    (paint r buf area block x y).map List.length = buf.map List.length := by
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
theorem lay_pair {dst : Row σ} {src : Nat → Option (Cell σ)} (hd : Whole (dst[·]?))
    (hs : Whole src) {i : Nat} {g : Glyph} {s t : σ} (hl : (lay dst src)[i]? = some (.left g s))
    (hr : (lay dst src)[i + 1]? = some (.right t)) : s = t := by
  rw [lay_get] at hl hr
  have h1 := hs.1 i g s
  have h2 := hs.2 (i + 1) t
  have h3 := hd.1 i g s
  cases a : src i <;> cases b : src (i + 1) <;>
    cases c : dst[i]? <;> cases d : dst[i + 1]? <;> simp_all

/-- Painting leaves no half of a wide character alone, wherever the block lands and
whatever the window cuts. -/
theorem paintRow_whole (r : Rulings σ) (dst src : Row σ) (x lo hi : Int)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) :
    Whole ((paintRow r dst src x lo hi)[·]?) := by
  have hc := cut_whole (x := x) (lo := lo) (hi := min hi dst.length) hs
  constructor
  · intro i g s h
    simp only [paintRow_get, Option.map_eq_some_iff, mendAt_left] at h ⊢
    obtain ⟨_, hl, rfl, t, ht⟩ := h
    cases lay_pair hd hc hl ht
    exact ⟨_, ht, mendAt_right.2 ⟨rfl, i, g, s, rfl, hl⟩⟩
  · intro i s h
    simp only [paintRow_get, Option.map_eq_some_iff, mendAt_right] at h ⊢
    obtain ⟨_, hr, rfl, j, g, t, rfl, ht⟩ := h
    cases lay_pair hd hc ht hr
    exact ⟨j, g, rfl, _, ht, mendAt_left.2 ⟨rfl, _, hr⟩⟩

/-- Inside the window the buffer shows the block, except that half of a wide
character cut by the window's edge or the buffer's is a blank in its own style. -/
theorem paintRow_under (r : Rulings σ) (dst src : Row σ) (x lo hi : Int) (i : Nat) (c : Cell σ)
    (hs : Whole (src[·]?)) (hu : seen src x lo (min hi dst.length) i = some c) :
    (paintRow r dst src x lo hi)[i]? = some (match (generalizing := false) c with
      | .one _ _ => c
      | .left _ s => if (i : Int) + 1 < hi ∧ i + 1 < dst.length then c else blank s
      | .right s => if lo < i ∧ 0 < i then c else blank s) := by
  have here : i < dst.length := by have := (seen_iff ..).1 hu; omega
  have laid := lay_get dst (cutAt (seen src x lo (min hi dst.length)))
  have hL := laid i
  rw [paintRow_get]
  cases c with
  | one g s => simp [hL, cutAt, hu, here, mendAt]
  | left g s =>
    have next := seen_left hs hu
    by_cases h : (i : Int) + 1 < hi ∧ i + 1 < dst.length
    · rw [ite_eq_left (by omega)] at next
      have hc : cutAt (seen src x lo (min hi dst.length)) i = some (.left g s) :=
        cut_left.2 ⟨hu, by simp [next]⟩
      have hR := laid (i + 1)
      rw [cut_whole hs |>.1 _ _ _ hc] at hR
      simp [hL, hc, here, mendAt, hR, h]
    · rw [ite_eq_right (by omega)] at next
      simp [hL, cutAt, hu, next, here, mendAt, blank, h]
  | right s =>
    have prev := seen_right hs hu
    split at prev
    · next h =>
      obtain ⟨g, prev⟩ := prev
      have hc : cutAt (seen src x lo (min hi dst.length)) i = some (.right s) :=
        cut_right.2 ⟨hu, h.2, by simp [prev]⟩
      obtain ⟨j, g', rfl, hj⟩ := (cut_whole hs).2 _ _ hc
      have hR := laid j
      rw [hj] at hR
      have : j < dst.length := by omega
      have after : lo < (j : Int) + 1 := by omega
      simp [hL, hc, here, mendAt, hR, this, after]
    · next h =>
      rcases prev with rfl | prev
      · simp [hL, cutAt, hu, here, mendAt, blank]
      · simp only [h, ite_false]
        simp [hL, cutAt, hu, prev, here, mendAt, blank]

/-- Where nothing is painted nothing changes, except that a wide character that lost
a half to the block leaves a blank. -/
theorem paintRow_beside (r : Rulings σ) (dst src : Row σ) (x lo hi : Int) (i : Nat) (d : Cell σ)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) (hi' : dst[i]? = some d) :
    let block := seen src x lo (min hi dst.length)
    block i = none →
    (paintRow r dst src x lo hi)[i]? = some (match (generalizing := false) d with
      | .one _ _ => d
      | .left _ s => (block (i + 1)).elim d fun over => blank (r.leftover s over.style)
      | .right s => (block (i - 1)).elim d fun over => blank (r.leftover s over.style)) := by
  intro block hn
  have none_cut : ∀ j, block j = none → cutAt block j = none := fun j h => by simp [cutAt, h]
  have laid := lay_get dst (cutAt block)
  have hc := cut_whole (x := x) (lo := lo) (hi := min hi dst.length) hs
  have hL : (lay dst (cutAt block))[i]? = some d := by simp [laid, none_cut i hn, hi']
  rw [paintRow_get]
  change (lay dst (cutAt block))[i]?.map (mendAt r.leftover (lay dst (cutAt block)) i) = _
  rw [hL, Option.map_some]
  congr 1
  cases d with
  | one g s => rfl
  | left g s =>
    have hR := laid (i + 1)
    have hn' : dst[i + 1]? = _ := hd.1 _ _ _ hi'
    rw [hn', Option.map_some] at hR
    have style := cut_style block (i + 1)
    cases hb : block (i + 1) with
    | none => simp [mendAt, hR, none_cut _ hb]
    | some over =>
      cases hc' : cutAt block (i + 1) with
      | none => simp [hb, hc'] at style
      | some c =>
        rw [hb, hc'] at style
        have notRight : ∀ t, c ≠ .right t := by
          rintro t rfl
          obtain ⟨j, g', e, hj⟩ := hc.2 _ _ hc'
          cases (show i = j by omega)
          rw [none_cut i hn] at hj; cases hj
        simp only [Option.map_some, Option.some.injEq] at style
        cases c <;> simp_all [mendAt, Cell.style]
  | right s =>
    obtain ⟨j, g, rfl, hj⟩ := hd.2 _ _ hi'
    have hR := laid j
    change dst[j]? = _ at hj
    rw [hj, Option.map_some] at hR
    have style := cut_style block j
    simp only [Nat.add_sub_cancel]
    cases hb : block j with
    | none => simp [mendAt, hR, none_cut _ hb]
    | some over =>
      cases hc' : cutAt block j with
      | none => simp [hb, hc'] at style
      | some c =>
        rw [hb, hc'] at style
        have notLeft : ∀ g t, c ≠ .left g t := by
          rintro g t rfl
          have := hc.1 _ _ _ hc'
          rw [none_cut _ hn] at this; cases this
        simp only [Option.map_some, Option.some.injEq] at style
        cases c <;> simp_all [mendAt, Cell.style]

/-- A cell outside the window changes only if it was half of a wide character whose
other half was painted. -/
theorem paintRow_outside (r : Rulings σ) (dst src : Row σ) (x lo hi : Int) (i : Nat) (d : Cell σ)
    (hd : Whole (dst[·]?)) (hs : Whole (src[·]?)) (hi' : dst[i]? = some d)
    (out : (i : Int) < lo ∨ hi ≤ i) (changed : (paintRow r dst src x lo hi)[i]? ≠ some d) :
    let block := seen src x lo (min hi dst.length)
    (∃ g s, d = .left g s ∧ (block (i + 1)).isSome) ∨ ∃ s, d = .right s ∧ (block (i - 1)).isSome := by
  intro block
  have := paintRow_beside r dst src x lo hi i d hd hs hi'
    (by unfold seen; rw [ite_eq_right (by omega)])
  rw [this] at changed
  cases d with
  | one g s => simp at changed
  | left g s => cases h : block (i + 1) <;> simp_all [block]
  | right s => cases h : block (i - 1) <;> simp_all [block]

/-- Rows outside the area, or that the block does not reach, are untouched; the
others are painted. -/
theorem paint_rows (r : Rulings σ) (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int)
    (j : Nat) :
    (paint r buf area block x y)[j]? = buf[j]?.map fun row =>
      (seen block y area.y (area.y + area.height) j).elim row
        (paintRow r row · x area.x (area.x + area.width)) := by
  simp only [paint, List.getElem?_mapIdx]
  congr 1
  funext row
  split <;> simp_all

/-- A whole block painted on a whole buffer, anywhere and through any area, leaves a
whole buffer. -/
theorem paint_whole (r : Rulings σ) (buf : Buffer σ) (area : Area) (block : Buffer σ) (x y : Int)
    (hd : ∀ row ∈ buf, Whole (row[·]?)) (hs : ∀ row ∈ block, Whole (row[·]?)) :
    ∀ row ∈ paint r buf area block x y, Whole (row[·]?) := by
  intro row h
  obtain ⟨j, hj⟩ := List.getElem?_of_mem h
  rw [paint_rows, Option.map_eq_some_iff] at hj
  obtain ⟨dst, hdst, rfl⟩ := hj
  have hd := hd dst (List.mem_of_getElem? hdst)
  cases hu : seen block y area.y (area.y + area.height) j with
  | none => simpa [hu] using hd
  | some src =>
    obtain ⟨_, _, _, _, e⟩ := (seen_iff ..).1 hu
    simpa [hu] using paintRow_whole r dst src x _ _ hd (hs src (List.mem_of_getElem? e))

end Floor
