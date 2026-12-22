import Floor.Text

/-!
# Laws for text to cells
-/

namespace Floor

variable {σ : Type}

/-! ## Rows with no lone half -/

theorem whole_append {a b : Row σ} (ha : Whole (a[·]?)) (hb : Whole (b[·]?)) :
    Whole ((a ++ b)[·]?) := by
  obtain ⟨al, ar⟩ := ha
  obtain ⟨bl, br⟩ := hb
  constructor
  · intro i g s h
    have := al i g s
    have := bl (i - a.length) g s
    grind
  · intro i s h
    by_cases hi : i < a.length
    · obtain ⟨j, g, rfl, hj⟩ := ar i s (by grind)
      exact ⟨j, g, rfl, by grind⟩
    · obtain ⟨j, g, hij, hj⟩ := br (i - a.length) s (by grind)
      exact ⟨a.length + j, g, by omega, by grind⟩

theorem whole_nil : Whole (([] : Row σ)[·]?) := by constructor <;> simp

theorem whole_blanks (n : Nat) (s : σ) : Whole ((List.replicate n (blank s))[·]?) := by
  constructor <;> grind [blank]

theorem whole_placed (p : Placed σ) : Whole ((p.cells)[·]?) := by
  constructor
  · intro i g s h
    grind [Placed.cells]
  · intro i s h
    refine ⟨0, p.glyph, ?_⟩
    grind [Placed.cells]

/-- Characters placed in a row leave no half of a wide character alone. -/
theorem cells_whole (gs : List (Placed σ)) : Whole ((cells gs)[·]?) := by
  induction gs with
  | nil => exact whole_nil
  | cons g rest ih => exact whole_append (whole_placed g) ih

theorem cells_cons (g : Placed σ) (rest : List (Placed σ)) :
    cells (g :: rest) = g.cells ++ cells rest := by simp [cells]

theorem take_width (n : Nat) (gs : List (Placed σ)) : (cells (take n gs)).length ≤ n := by
  induction gs generalizing n with
  | nil => simp [take, cells]
  | cons g rest ih =>
    unfold take
    split
    · have := ih (n - g.cells.length)
      simp only [cells_cons, List.length_append]
      omega
    · simp [cells]

/-! ## What is kept -/

/-- `kept` is the longest start of `gs` that fits in `n` columns. -/
def Longest (n : Nat) (kept gs : List (Placed σ)) : Prop :=
  (cells kept).length ≤ n ∧
  ∃ rest, gs = kept ++ rest ∧
    ∀ g more, rest = g :: more → n < (cells kept).length + g.cells.length

theorem take_longest (n : Nat) (gs : List (Placed σ)) : Longest n (take n gs) gs := by
  refine ⟨take_width n gs, ?_⟩
  induction gs generalizing n with
  | nil => exact ⟨[], by simp [take]⟩
  | cons g rest ih =>
    unfold take
    split
    · obtain ⟨tail, h, hmore⟩ := ih (n - g.cells.length)
      refine ⟨tail, by rw [List.cons_append, ← h], fun g' more e => ?_⟩
      have := hmore g' more e
      simp only [cells_cons, List.length_append]
      omega
    · refine ⟨g :: rest, rfl, fun g' more e => ?_⟩
      cases e
      simp [cells]
      omega

/-- What is cut, and whose style the first of it has. -/
theorem take_cut (n : Nat) (gs : List (Placed σ)) :
    (take n gs = gs ∧ cutStyle n gs = none) ∨
    ∃ g more, gs = take n gs ++ g :: more ∧ cutStyle n gs = some g.style := by
  induction gs generalizing n with
  | nil => simp [take, cutStyle]
  | cons g rest ih =>
    unfold take cutStyle
    split
    · rcases ih (n - g.cells.length) with ⟨h, h'⟩ | ⟨g', more, h, h'⟩
      · exact .inl ⟨by rw [h], h'⟩
      · exact .inr ⟨g', more, by rw [List.cons_append, ← h], h'⟩
    · exact .inr ⟨g, rest, rfl, rfl⟩

theorem take_all (n : Nat) (gs : List (Placed σ)) (h : (cells gs).length ≤ n) :
    take n gs = gs ∧ cutStyle n gs = none := by
  rcases take_cut n gs with h' | ⟨g, more, e, _⟩
  · exact h'
  · obtain ⟨_, rest, e', hmore⟩ := take_longest n gs
    have : rest = g :: more := List.append_cancel_left (e'.symm.trans e)
    have := hmore g more this
    have : (cells gs).length = (cells (take n gs)).length + (g.cells.length + (cells more).length) := by
      conv => lhs; rw [e]
      simp [cells]
    omega

theorem take_some (n : Nat) (gs : List (Placed σ)) (h : n < (cells gs).length) :
    ∃ g more, gs = take n gs ++ g :: more ∧ cutStyle n gs = some g.style := by
  rcases take_cut n gs with ⟨h', _⟩ | h'
  · have := take_width n gs
    rw [h'] at this
    omega
  · exact h'

/-- The style of what is cut is the style of the column where it is cut, even if a wide
glyph starts one column before. -/
theorem cut_column (n : Nat) (gs : List (Placed σ)) (h : n < (cells gs).length) :
    (cells gs)[n]?.map Cell.style = cutStyle n gs := by
  induction gs generalizing n with
  | nil => simp [cells] at h
  | cons g rest ih =>
    unfold cutStyle
    simp only [cells_cons, List.length_append] at h ⊢
    split
    · next fits =>
      rw [List.getElem?_append_right fits]
      exact ih _ (by omega)
    · next over =>
      rw [List.getElem?_append_left (by omega)]
      cases hw : g.wide
      · have : n = 0 := by simp [Placed.cells, hw] at over; omega
        subst this
        simp [Placed.cells, hw, Cell.style]
      · have : n = 0 ∨ n = 1 := by simp [Placed.cells, hw] at over; omega
        rcases this with rfl | rfl <;> simp [Placed.cells, hw, Cell.style]

/-- Clipping keeps the longest start of the text that fits. Then come blanks: in the style
of the wide glyph that was cut there, or as padding if nothing was. -/
theorem fit_keeps (n : Nat) (pad : σ) (gs : List (Placed σ)) :
    ∃ kept rest, gs = kept ++ rest ∧ Longest n kept gs ∧
      fit n pad gs = cells kept ++ List.replicate (n - (cells kept).length)
        (blank ((rest.head?.map (·.style)).getD pad)) := by
  rcases take_cut n gs with ⟨h, h'⟩ | ⟨g, more, h, h'⟩
  · refine ⟨take n gs, [], by simp [h], take_longest n gs, by simp [fit, padTo, h']⟩
  · exact ⟨take n gs, g :: more, h, take_longest n gs, by simp [fit, padTo, h']⟩

/-- Text clipped or padded to `n` columns fills exactly `n`. -/
theorem fit_width (n : Nat) (pad : σ) (gs : List (Placed σ)) : (fit n pad gs).length = n := by
  obtain ⟨_, _, _, ⟨h, _⟩, e⟩ := fit_keeps n pad gs
  rw [e]; simp; omega

/-- Clipping and padding leave no half of a wide character alone. -/
theorem fit_whole (n : Nat) (pad : σ) (gs : List (Placed σ)) : Whole ((fit n pad gs)[·]?) := by
  obtain ⟨_, _, _, _, e⟩ := fit_keeps n pad gs
  rw [e]; exact whole_append (cells_whole _) (whole_blanks _ _)

theorem fit_all (n : Nat) (pad : σ) (gs : List (Placed σ)) (h : (cells gs).length ≤ n) :
    fit n pad gs = cells gs ++ List.replicate (n - (cells gs).length) (blank pad) := by
  obtain ⟨h1, h2⟩ := take_all n gs h
  simp [fit, padTo, h1, h2]

/-- Text that fits is never marked as cut. -/
theorem ellipsize_fits (n : Nat) (pad : σ) (marker gs : List (Placed σ))
    (h : (cells gs).length ≤ n) :
    ellipsize n pad marker gs =
      cells gs ++ List.replicate (n - (cells gs).length) (blank pad) := by
  simp only [ellipsize, h, ite_true]
  exact fit_all n pad gs h

/-- A marker keeps its characters. Only their style changes. -/
theorem restyle_keeps (s : σ) (gs : List (Placed σ)) :
    (restyle s gs).map (fun g => (g.glyph, g.wide)) = gs.map (fun g => (g.glyph, g.wide)) ∧
      ∀ g ∈ restyle s gs, g.style = s := by
  constructor
  · simp [restyle]
  · intro g hg
    simp only [restyle, List.mem_map] at hg
    obtain ⟨_, _, rfl⟩ := hg
    rfl

theorem restyle_width (s : σ) (gs : List (Placed σ)) :
    (cells (restyle s gs)).length = (cells gs).length := by
  induction gs with
  | nil => rfl
  | cons g rest ih =>
    simp only [restyle, List.map_cons, cells_cons, List.length_append] at *
    rw [ih]
    cases h : g.wide <;> simp [Placed.cells, h]

theorem cells_append (a b : List (Placed σ)) : cells (a ++ b) = cells a ++ cells b := by
  simp [cells]

/-- Text that is cut keeps the longest start that leaves room for the marker. The marker is
right after it, and a spare column after that, both in the style of the first glyph that is
not shown. -/
theorem ellipsize_cuts (n : Nat) (pad : σ) (marker gs : List (Placed σ))
    (cut : n < (cells gs).length) (room : (cells marker).length ≤ n) :
    ∃ kept g more, gs = kept ++ g :: more ∧ Longest (n - (cells marker).length) kept gs ∧
      ellipsize n pad marker gs = cells kept ++ cells (restyle g.style marker) ++
        List.replicate (n - (cells kept).length - (cells marker).length) (blank g.style) := by
  obtain ⟨g, more, e, s⟩ := take_some (n - (cells marker).length) gs (by omega)
  refine ⟨_, g, more, e, take_longest _ gs, ?_⟩
  have := take_width (n - (cells marker).length) gs
  rw [ellipsize, ite_eq_right (by omega)]
  simp only [s, Option.getD_some]
  rw [fit_all _ _ _ (by simp only [cells_append, List.length_append, restyle_width]; omega)]
  simp only [cells_append, List.length_append, restyle_width, Nat.sub_sub]

/-- With no room for the whole marker, as much of it is shown as fits, and no text: a cut is
never hidden. -/
theorem ellipsize_no_room (n : Nat) (pad : σ) (marker : List (Placed σ)) (g : Placed σ)
    (more : List (Placed σ)) (cut : n < (cells (g :: more)).length)
    (none : n ≤ (cells marker).length) :
    ellipsize n pad marker (g :: more) = fit n g.style (restyle g.style marker) := by
  have h0 : n - (cells marker).length = 0 := by omega
  have pos : ¬ g.cells.length ≤ 0 := by cases h : g.wide <;> simp [Placed.cells, h]
  rw [ellipsize, ite_eq_right (by omega), h0]
  simp [take, cutStyle, pos]

/-- A marked row fills exactly `n` columns. -/
theorem ellipsize_width (n : Nat) (pad : σ) (marker gs : List (Placed σ)) :
    (ellipsize n pad marker gs).length = n := by
  unfold ellipsize; split <;> exact fit_width _ _ _

/-- A marked row leaves no half of a wide character alone. -/
theorem ellipsize_whole (n : Nat) (pad : σ) (marker gs : List (Placed σ)) :
    Whole ((ellipsize n pad marker gs)[·]?) := by
  unfold ellipsize; split <;> exact fit_whole _ _ _

/-! ## Every character, in order -/

theorem shown_style (p : Placed σ) : p.shown.style = p.style := by
  unfold Placed.shown
  repeat' split
  all_goals rfl

theorem reads_cells (gs : List (Placed σ)) :
    reads (cells gs) = gs.map fun g => (g.glyph, g.style) := by
  induction gs with
  | nil => rfl
  | cons g rest ih =>
    simp only [cells_cons, reads, List.flatMap_append, List.map_cons] at *
    rw [ih]
    cases h : g.wide <;> simp [Placed.cells, h]

/-- Every glyph of the text is shown once, in order, in its own style, with control
characters shown as spaces. -/
theorem place_reads (text : List (Placed σ)) :
    reads (cells (place text)) = text.map fun p => (p.shown.glyph, p.style) := by
  simp [reads_cells, place, shown_style]

/-- Text is as wide as the widths of its glyphs added up. -/
theorem place_width (text : List (Placed σ)) :
    (cells (place text)).length = (text.map fun p => if p.shown.wide then 2 else 1).sum := by
  unfold place
  induction text with
  | nil => rfl
  | cons p rest ih =>
    simp only [List.map_cons, cells_cons, List.length_append, List.sum_cons, ih]
    cases h : p.shown.wide <;> simp [Placed.cells, h]

/-- U+0000 to U+001F and U+007F to U+009F, said apart from the model. -/
def InControlRange (c : Char) : Prop :=
  c.toNat < 32 ∨ (127 ≤ c.toNat ∧ c.toNat < 160)

theorem control_iff (c : Char) : control c ↔ InControlRange c := by
  simp only [control, InControlRange, Bool.or_eq_true, Bool.and_eq_true, decide_eq_true_eq]
  omega

/-- Any other glyph is shown as it came. -/
theorem others_shown (p : Placed σ) (h : ∀ c, p.glyph = [c] → ¬ InControlRange c) :
    p.shown = p := by
  unfold Placed.shown
  split
  · next c e => simp [mt (control_iff _).1 (h c e)]
  · rfl

/-- Anywhere in a text, a control character and a space give the same cells. -/
theorem control_is_space (a b : List (Placed σ)) (c : Char) (wide : Bool) (s : σ)
    (h : InControlRange c) :
    place (a ++ ⟨[c], wide, s⟩ :: b) = place (a ++ ⟨[' '], false, s⟩ :: b) := by
  have : control ' ' = false := by decide
  simp [place, Placed.shown, (control_iff _).2 h, this]

/-- A control character alone is one blank in its own style. -/
theorem control_is_blank (c : Char) (wide : Bool) (s : σ) (h : InControlRange c) :
    cells (place [⟨[c], wide, s⟩]) = [blank s] := by
  simp [place, Placed.shown, (control_iff _).2 h, cells, Placed.cells, blank]

end Floor
