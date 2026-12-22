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
theorem ellipsize_fits (r : Rulings σ) (n : Nat) (pad : σ) (marker gs : List (Placed σ))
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
theorem ellipsize_cuts (r : Rulings σ) (n : Nat) (pad : σ) (marker gs : List (Placed σ))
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
theorem ellipsize_no_room (r : Rulings σ) (n : Nat) (pad : σ) (marker gs : List (Placed σ))
    (cut : n < (cells gs).length) (room : n ≤ (cells marker).length) :
    ellipsize r n pad marker gs = fit n pad (if r.markerWins then marker else gs) := by
  have h1 : ¬ (cells gs).length ≤ n := by omega
  simp [ellipsize, h1, room]

/-- Text cut with an ellipsis to `n` columns fills exactly `n`. -/
theorem ellipsize_width (r : Rulings σ) (n : Nat) (pad : σ) (marker gs : List (Placed σ)) :
    (ellipsize r n pad marker gs).length = n := by
  by_cases fits : (cells gs).length ≤ n
  · rw [ellipsize_fits _ _ _ _ _ fits]; simp; omega
  by_cases room : (cells marker).length < n
  · obtain ⟨_, ⟨h, _⟩, e⟩ := ellipsize_cuts r n pad marker gs (by omega) room
    rw [e]; split <;> simp <;> omega
  · rw [ellipsize_no_room _ _ _ _ _ (by omega) (by omega), fit_width]

/-- Cutting with an ellipsis leaves no half of a wide character alone. -/
theorem ellipsize_whole (r : Rulings σ) (n : Nat) (pad : σ) (marker gs : List (Placed σ)) :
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

def Ch.isMark (c : Ch σ) : Bool := c.shown.width = .zero

theorem reads_cells (gs : List (Placed σ)) :
    reads (cells gs) = gs.map fun g => (g.glyph.char, g.style) := by
  induction gs with
  | nil => rfl
  | cons g rest ih =>
    simp only [cells_cons, reads, List.flatMap_append, List.map_cons] at *
    rw [ih]
    cases h : g.wide <;> simp [Placed.cells, h]

/-- Every character of the text that is not a mark is shown once, in order, in
its own style, with control characters shown as spaces. -/
theorem place_reads (k : Bool) (text : List (Ch σ)) :
    reads (cells (place k text)) =
      (text.filter (!·.isMark)).map fun c => (c.shown.char, c.style) := by
  rw [reads_cells]
  unfold place
  induction text with
  | nil => rfl
  | cons c rest ih =>
    cases h : c.shown.width <;> simp [gather, h, Ch.isMark] <;>
      simpa [Ch.isMark] using ih

def Width.columns : Width → Nat
  | .zero => 0
  | .one => 1
  | .two => 2

/-- Text is as wide as the widths of its characters added up. -/
theorem place_width (k : Bool) (text : List (Ch σ)) :
    (cells (place k text)).length = (text.map (·.shown.width.columns)).sum := by
  unfold place
  induction text with
  | nil => rfl
  | cons c rest ih =>
    cases h : c.shown.width <;>
      simp [gather, h, ih, cells_cons, Placed.cells, Width.columns] <;> omega

/-- Kept marks stay on the character they follow; only marks with no character
before them are lost. -/
theorem place_keeps_marks (text : List (Ch σ)) :
    readsMarks (cells (place true text)) = (text.dropWhile (·.isMark)).map (·.shown.char) := by
  have e : ∀ gs : List (Placed σ),
      readsMarks (cells gs) = gs.flatMap fun g => g.glyph.char :: g.glyph.marks := by
    intro gs
    induction gs with
    | nil => rfl
    | cons g rest ih =>
      simp only [cells_cons, readsMarks, List.flatMap_append, List.flatMap_cons] at *
      rw [ih]
      cases h : g.wide <;> simp [Placed.cells, h]
  rw [e]
  have all : ∀ t : List (Ch σ), (gather true t).1 ++
      (gather true t).2.flatMap (fun g => g.glyph.char :: g.glyph.marks) =
        t.map (·.shown.char) := by
    intro t
    induction t with
    | nil => rfl
    | cons c rest ih => cases h : c.shown.width <;> simp [gather, h, ← ih]
  unfold place
  induction text with
  | nil => rfl
  | cons c rest ih =>
    have := all rest
    cases h : c.shown.width <;> simp [gather, h, Ch.isMark] <;> first
      | simpa [Ch.isMark] using ih
      | simpa using this

/-- U+0000 to U+001F and U+007F to U+009F, said apart from the model. -/
def InControlRange (c : Char) : Prop :=
  c.toNat < 32 ∨ (127 ≤ c.toNat ∧ c.toNat < 160)

theorem control_iff (c : Char) : control c ↔ InControlRange c := by
  simp only [control, InControlRange, Bool.or_eq_true, Bool.and_eq_true, decide_eq_true_eq]
  omega

/-- Any other character is shown as it came. -/
theorem others_shown (c : Ch σ) (h : ¬ InControlRange c.char) : c.shown = c := by
  simp [Ch.shown, mt (control_iff _).1 h]

theorem gather_congr (k : Bool) (a b b' : List (Ch σ)) (h : gather k b = gather k b') :
    gather k (a ++ b) = gather k (a ++ b') := by
  induction a with
  | nil => exact h
  | cons c rest ih => simp [gather, ih]

/-- Anywhere in a text, a control character and a space give the same cells. -/
theorem control_is_space (k : Bool) (a b : List (Ch σ)) (c : Ch σ)
    (h : InControlRange c.char) :
    place k (a ++ c :: b) = place k (a ++ ⟨' ', .one, c.style⟩ :: b) := by
  unfold place
  rw [gather_congr k a _ (⟨' ', .one, c.style⟩ :: b)]
  have : control ' ' = false := by decide
  simp [gather, Ch.shown, (control_iff _).2 h, this]

/-- A control character alone is one blank in its own style. -/
theorem control_is_blank (k : Bool) (c : Ch σ) (h : InControlRange c.char) :
    cells (place k [c]) = [blank c.style] := by
  have := control_is_space k [] [] c h
  rw [List.nil_append, List.nil_append] at this
  rw [this]; rfl

/-- A zero-width character takes no column and moves nothing: apart from marks,
the cells are those of the text without it. -/
theorem mark_takes_no_column (k : Bool) (a b : List (Ch σ)) (c : Ch σ) (h : c.isMark) :
    (cells (place k (a ++ c :: b))).map Cell.unmarked =
      (cells (place k (a ++ b))).map Cell.unmarked := by
  have e : ∀ gs : List (Placed σ), (cells gs).map Cell.unmarked =
      cells (gs.map fun g => ⟨⟨g.glyph.char, []⟩, g.wide, g.style⟩) := by
    intro gs
    induction gs with
    | nil => rfl
    | cons g rest ih =>
      simp only [cells_cons, List.map_append, List.map_cons, ih]
      cases h : g.wide <;> simp [Placed.cells, h, Cell.unmarked]
  rw [e, e]
  congr 1
  unfold place
  induction a with
  | nil =>
    have : c.shown.width = .zero := by simpa [Ch.isMark] using h
    simp [gather, this]
  | cons d rest ih => cases h : d.shown.width <;> simp [gather, h, ih]

/-- Dropped marks leave no trace. -/
theorem mark_dropped (a b : List (Ch σ)) (c : Ch σ) (h : c.isMark) :
    place false (a ++ c :: b) = place false (a ++ b) := by
  unfold place
  rw [gather_congr false a (c :: b) b]
  have : c.shown.width = .zero := by simpa [Ch.isMark] using h
  simp [gather, this]

end Floor
