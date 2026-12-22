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

/-- Clipping keeps the longest start of the text that fits, then blanks. -/
theorem fit_keeps (n : Nat) (pad : σ) (gs : List (Placed σ)) :
    ∃ kept, Longest n kept gs ∧
      fit n pad gs = cells kept ++ List.replicate (n - (cells kept).length) (blank pad) :=
  ⟨_, take_longest n gs, rfl⟩

/-- Text clipped or padded to `n` columns fills exactly `n`. -/
theorem fit_width (n : Nat) (pad : σ) (gs : List (Placed σ)) : (fit n pad gs).length = n := by
  obtain ⟨_, ⟨h, _⟩, e⟩ := fit_keeps n pad gs
  rw [e]; simp; omega

/-- Clipping and padding leave no half of a wide character alone. -/
theorem fit_whole (n : Nat) (pad : σ) (gs : List (Placed σ)) : Whole ((fit n pad gs)[·]?) := by
  obtain ⟨_, _, e⟩ := fit_keeps n pad gs
  rw [e]; exact whole_append (cells_whole _) (whole_blanks _ _)

/-- Text that fits is never marked as cut. -/
theorem ellipsize_fits (r : Rulings) (n : Nat) (pad : σ) (marker gs : List (Placed σ))
    (h : (cells gs).length ≤ n) :
    ellipsize r n pad marker gs =
      cells gs ++ List.replicate (n - (cells gs).length) (blank pad) := by
  have : take n gs = gs := by
    obtain ⟨_, rest, e, hmore⟩ := take_longest n gs
    cases rest with
    | nil => simpa using e.symm
    | cons g more =>
      have := hmore g more rfl
      have : (cells gs).length = (cells (take n gs)).length + (g.cells.length + (cells more).length) := by
        conv => lhs; rw [e]
        simp [cells]
      omega
  simp [ellipsize, h, fit, padTo, this]

/-- Text that is cut keeps the longest start that leaves room for the whole
marker, and the spare columns are blank. -/
theorem ellipsize_cuts (r : Rulings) (n : Nat) (pad : σ) (marker gs : List (Placed σ))
    (cut : n < (cells gs).length) (room : (cells marker).length < n) :
    ∃ kept, Longest (n - (cells marker).length) kept gs ∧
      let spare := List.replicate (n - (cells kept).length - (cells marker).length) (blank pad)
      ellipsize r n pad marker gs =
        if r.markerAtEdge then cells kept ++ spare ++ cells marker
        else cells kept ++ cells marker ++ spare := by
  refine ⟨_, take_longest _ gs, ?_⟩
  have h1 : ¬ (cells gs).length ≤ n := by omega
  have h2 : ¬ n ≤ (cells marker).length := by omega
  simp only [ellipsize, h1, h2, padTo, List.length_append, ite_false]
  have e1 : ∀ k m : Nat, n - m - k = n - k - m := by omega
  have e2 : ∀ k m : Nat, n - (k + m) = n - k - m := by omega
  rw [e1, e2]

/-- A row with no room beside the marker shows the marker or the text, clipped. -/
theorem ellipsize_no_room (r : Rulings) (n : Nat) (pad : σ) (marker gs : List (Placed σ))
    (cut : n < (cells gs).length) (room : n ≤ (cells marker).length) :
    ellipsize r n pad marker gs = fit n pad (if r.markerWins then marker else gs) := by
  have h1 : ¬ (cells gs).length ≤ n := by omega
  simp [ellipsize, h1, room]

/-- Text cut with an ellipsis to `n` columns fills exactly `n`. -/
theorem ellipsize_width (r : Rulings) (n : Nat) (pad : σ) (marker gs : List (Placed σ)) :
    (ellipsize r n pad marker gs).length = n := by
  by_cases fits : (cells gs).length ≤ n
  · rw [ellipsize_fits _ _ _ _ _ fits]; simp; omega
  by_cases room : (cells marker).length < n
  · obtain ⟨_, ⟨h, _⟩, e⟩ := ellipsize_cuts r n pad marker gs (by omega) room
    rw [e]; split <;> simp <;> omega
  · rw [ellipsize_no_room _ _ _ _ _ (by omega) (by omega), fit_width]

/-- Cutting with an ellipsis leaves no half of a wide character alone. -/
theorem ellipsize_whole (r : Rulings) (n : Nat) (pad : σ) (marker gs : List (Placed σ)) :
    Whole ((ellipsize r n pad marker gs)[·]?) := by
  by_cases fits : (cells gs).length ≤ n
  · rw [ellipsize_fits _ _ _ _ _ fits]; exact whole_append (cells_whole _) (whole_blanks _ _)
  by_cases room : (cells marker).length < n
  · obtain ⟨_, _, e⟩ := ellipsize_cuts r n pad marker gs (by omega) room
    rw [e]; split
    · exact whole_append (whole_append (cells_whole _) (whole_blanks _ _)) (cells_whole _)
    · exact whole_append (whole_append (cells_whole _) (cells_whole _)) (whole_blanks _ _)
  · rw [ellipsize_no_room _ _ _ _ _ (by omega) (by omega)]; exact fit_whole _ _ _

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
