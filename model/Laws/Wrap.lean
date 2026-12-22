import Floor.Wrap
import Laws.Text

/-!
# Laws for wrapping

A row that fits is shown whole by `fit`, so its exact width and its lack of lone halves
are `fit_width` and `fit_whole`.
-/

namespace Floor

variable {σ : Type}

theorem cells_append (a b : List (Placed σ)) : cells (a ++ b) = cells a ++ cells b := by
  simp [cells]

/-- A row that fits is shown whole, then blanks. -/
theorem fit_row (n : Nat) (pad : σ) (row : List (Placed σ)) (h : (cells row).length ≤ n) :
    fit n pad row = cells row ++ List.replicate (n - (cells row).length) (blank pad) := by
  have := ellipsize_fits ⟨false, fun s _ => s, false, false⟩ n pad [] row h
  simpa [ellipsize, h] using this

/-! ## At any character -/

theorem fill_ne_nil (n room : Nat) (gs : List (Placed σ)) : fill n room gs ≠ [] := by
  cases gs with
  | nil => simp [fill]
  | cons g rest => unfold fill; split <;> split <;> simp

theorem fill_flatten (n room : Nat) (gs : List (Placed σ)) : (fill n room gs).flatten = gs := by
  induction gs generalizing room with
  | nil => simp [fill]
  | cons g rest ih =>
    unfold fill
    split
    · have := ih (room - g.cells.length)
      have := fill_ne_nil n (room - g.cells.length) rest
      split <;> simp_all
    · have := ih (n - g.cells.length)
      have := fill_ne_nil n (n - g.cells.length) rest
      split <;> simp_all

theorem fill_spec (n room : Nat) (gs : List (Placed σ)) (hg : ∀ g ∈ gs, g.cells.length ≤ n) :
    ∃ row rows, fill n room gs = row :: rows ∧ (cells row).length ≤ room ∧
      (∀ r ∈ rows, (cells r).length ≤ n) ∧ Greedy n room (row :: rows) := by
  induction gs generalizing room with
  | nil => exact ⟨[], [], rfl, by simp [cells], by simp, trivial⟩
  | cons g rest ih =>
    have hrest : ∀ g ∈ rest, g.cells.length ≤ n := fun g h => hg g (by simp [h])
    have hhead := hg g (by simp)
    unfold fill
    split
    · next fits =>
      obtain ⟨row, rows, e, h1, h2, h3⟩ := ih (room - g.cells.length) hrest
      rw [e]
      refine ⟨g :: row, rows, rfl, by simp [cells_cons]; omega, h2, ?_⟩
      cases rows with
      | nil => trivial
      | cons b rows =>
        obtain ⟨⟨g', more, eb, h⟩, tail⟩ := h3
        exact ⟨⟨g', more, eb, by simp [cells_cons]; omega⟩, tail⟩
    · next over =>
      obtain ⟨row, rows, e, h1, h2, h3⟩ := ih (n - g.cells.length) hrest
      rw [e]
      refine ⟨[], (g :: row) :: rows, rfl, by simp [cells], ?_, ⟨g, row, rfl, ?_⟩, ?_⟩
      · intro r hr
        rcases List.mem_cons.1 hr with rfl | hr
        · simp [cells_cons]; omega
        · exact h2 r hr
      · simp [cells]; omega
      · cases rows with
        | nil => trivial
        | cons b rows =>
          obtain ⟨⟨g', more, eb, h⟩, tail⟩ := h3
          exact ⟨⟨g', more, eb, by simp [cells_cons]; omega⟩, tail⟩

theorem fitting_le {n : Nat} {gs : List (Placed σ)} :
    ∀ g ∈ fitting n gs, g.cells.length ≤ n := by simp [fitting]

/-- No row of a line broken at characters is wider than asked. -/
theorem wrapChars_fits (n : Nat) (gs : List (Placed σ)) :
    ∀ row ∈ wrapChars n gs, (cells row).length ≤ n := by
  obtain ⟨row, rows, e, h1, h2, _⟩ := fill_spec n n (fitting n gs) fitting_le
  intro r hr
  rw [wrapChars, e] at hr
  rcases List.mem_cons.1 hr with rfl | hr
  · exact h1
  · exact h2 r hr

/-- The rows, joined, are the line without the characters wider than a whole row. -/
theorem wrapChars_keeps (n : Nat) (gs : List (Placed σ)) :
    (wrapChars n gs).flatten = gs.filter (·.cells.length ≤ n) := fill_flatten ..

/-- A row ends only where the next character does not fit. -/
theorem wrapChars_greedy (n : Nat) (gs : List (Placed σ)) : Greedy n n (wrapChars n gs) := by
  obtain ⟨row, rows, e, _, _, h⟩ := fill_spec n n (fitting n gs) fitting_le
  rw [wrapChars, e]; exact h

/-! ## Between words -/

abbrev joined (ws : List (List (Placed σ) × List (Placed σ))) : List (Placed σ) :=
  ws.flatMap fun (gap, word) => gap ++ word

/-- A line is its words with the spaces before each, and then only spaces. Words have no
spaces in them, and only the first can have none before it. -/
theorem words_spec (gs : List (Placed σ)) :
    (∃ tail, Spaces tail ∧ gs = joined (words gs) ++ tail) ∧
    (∀ p ∈ words gs, Spaces p.1 ∧ Word p.2) ∧ ∀ p ∈ (words gs).tail, p.1 ≠ [] := by
  induction gs with
  | nil => exact ⟨⟨[], by simp [Spaces], by simp [words]⟩, by simp [words], by simp [words]⟩
  | cons g rest ih =>
    obtain ⟨⟨tail, ht, e⟩, shape, gaps⟩ := ih
    unfold words
    split
    · next hg h =>
      rw [h] at e shape gaps
      refine ⟨⟨tail, ht, by rw [e]; simp⟩, ?_, by simpa using gaps⟩
      simp only [Spaces, List.mem_cons, forall_eq_or_imp] at shape ⊢
      exact ⟨⟨⟨hg, shape.1.1⟩, shape.1.2⟩, shape.2⟩
    · next hg h =>
      rw [h] at e
      refine ⟨⟨g :: tail, ?_, by rw [e]; simp⟩, by simp, by simp⟩
      simpa [Spaces, hg] using ht
    · next hg h =>
      rw [h] at e shape gaps
      refine ⟨⟨tail, ht, by rw [e]; simp⟩, ?_, by simpa using gaps⟩
      simp only [Word, List.mem_cons, forall_eq_or_imp] at shape ⊢
      exact ⟨⟨shape.1.1, by simp, hg, shape.1.2.2⟩, shape.2⟩
    · next hg h =>
      refine ⟨⟨tail, ht, by conv => lhs; rw [e]
                            simp⟩, ?_, ?_⟩
      · simp only [List.mem_cons, forall_eq_or_imp]
        exact ⟨⟨by simp [Spaces], by simp, by simpa using hg⟩, shape⟩
      · intro p hp
        simp only [List.tail_cons] at hp
        cases hw : words rest with
        | nil => simp [hw] at hp
        | cons first more =>
          rw [hw] at hp gaps
          rcases List.mem_cons.1 hp with rfl | hp
          · rintro e'
            obtain ⟨gap, word⟩ := p
            cases e'
            exact h word more hw
          · exact gaps p hp

/-- A word broken into `rows`, with what follows it on the last of them. -/
theorem broken_onto {n : Nat} {rows after : List (List (Placed σ))} {rest : List (Placed σ)}
    (h : Greedy n n rows) (ne : rows ≠ []) (last : Broken n after (rows.getLastD [] ++ rest)) :
    Broken n (rows.dropLast ++ after) (rows.flatten ++ rest) := by
  induction rows with
  | nil => exact absurd rfl ne
  | cons a rows ih =>
    cases rows with
    | nil => simpa using last
    | cons b rows =>
      obtain ⟨⟨g, more, rfl, hg⟩, tail⟩ := h
      simpa using Broken.inside hg (by simpa using ih tail (by simp) (by simpa using last))

theorem layWords_broken (n : Nat) (row : List (Placed σ)) (ws) (tail : List (Placed σ))
    (ht : Spaces tail) (shape : ∀ p ∈ ws, Spaces p.1 ∧ Word p.2) (gaps : ∀ p ∈ ws.tail, p.1 ≠ [])
    (hw : ∀ p ∈ ws, ∀ g ∈ p.2, g.cells.length ≤ n) :
    Broken n (layWords n row ws) (row ++ (joined ws ++ tail)) := by
  induction ws generalizing row with
  | nil => simpa [layWords] using Broken.ends ht
  | cons w more ih =>
    obtain ⟨gap, word⟩ := w
    simp only [List.mem_cons, forall_eq_or_imp] at shape hw
    have gaps' : ∀ p ∈ more.tail, p.1 ≠ [] := fun p hp => gaps p (List.mem_of_mem_tail hp)
    unfold layWords
    split
    · have := ih (row ++ gap ++ word) shape.2 gaps' hw.2
      simpa using this
    · next over =>
      obtain ⟨first, rest', e, _, _, greedy⟩ := fill_spec n n word hw.1
      have here := broken_onto (e ▸ greedy) (fill_ne_nil n n word)
        (ih ((fill n n word).getLastD []) shape.2 gaps' hw.2)
      rw [fill_flatten] at here
      split
      · next h =>
        simp only [List.isEmpty_iff, List.append_eq_nil_iff] at h
        obtain ⟨rfl, rfl⟩ := h
        simpa using here
      · have := Broken.between (row := row) shape.1.1 shape.1.2 ?_ (by omega) here
        · simpa using this
        · intro g hg
          cases more with
          | nil => exact ht g (by simpa using List.mem_of_mem_head? hg)
          | cons w more =>
            have ne := gaps w (by simp)
            have sp := (shape.2 w (by simp)).1
            cases hgap : w.1 with
            | nil => exact absurd hgap ne
            | cons s _ =>
              rw [hgap] at sp
              simp [hgap] at hg
              subst hg
              exact sp s (by simp)

/-- Breaking a line between words loses only the spaces where a row ends, and ends a row
only where the next word, or the next character of a broken word, does not fit. -/
theorem wrapWords_broken (n : Nat) (gs : List (Placed σ)) :
    Broken n (wrapWords n gs) (gs.filter (·.cells.length ≤ n)) := by
  obtain ⟨⟨tail, ht, e⟩, shape, gaps⟩ := words_spec (fitting n gs)
  have := layWords_broken n [] _ tail ht shape gaps ?_
  · rw [← e] at this; simpa [wrapWords, fitting] using this
  · intro p hp g hg
    refine fitting_le (gs := gs) g ?_
    rw [e]
    simp only [List.mem_append, List.mem_flatMap]
    exact .inl ⟨p, hp, .inr hg⟩

theorem layWords_fits (n : Nat) (row : List (Placed σ)) (ws) (hrow : (cells row).length ≤ n)
    (hw : ∀ p ∈ ws, ∀ g ∈ p.2, g.cells.length ≤ n) :
    ∀ r ∈ layWords n row ws, (cells r).length ≤ n := by
  induction ws generalizing row with
  | nil => simpa [layWords] using hrow
  | cons w more ih =>
    obtain ⟨gap, word⟩ := w
    simp only [List.mem_cons, forall_eq_or_imp] at hw
    obtain ⟨first, rest', e, h1, h2, _⟩ := fill_spec n n word hw.1
    have all : ∀ r ∈ fill n n word, (cells r).length ≤ n := by rw [e]; simpa using ⟨h1, h2⟩
    unfold layWords
    split
    · next fits => exact ih _ fits hw.2
    · intro r hr
      simp only [List.mem_append] at hr
      rcases hr with (hr | hr) | hr
      · split at hr
        · simp at hr
        · simp only [List.mem_singleton] at hr; exact hr ▸ hrow
      · exact all r (List.dropLast_subset _ hr)
      · refine ih _ ?_ hw.2 r hr
        rw [e]
        have : (first :: rest').getLastD [] ∈ first :: rest' := by
          rw [List.getLastD_eq_getLast?]
          cases h : (first :: rest').getLast? with
          | none => simp at h
          | some last => exact List.mem_of_getLast? h
        exact all _ (e ▸ this)

/-- No row of a line broken between words is wider than asked. -/
theorem wrapWords_fits (n : Nat) (gs : List (Placed σ)) :
    ∀ row ∈ wrapWords n gs, (cells row).length ≤ n := by
  obtain ⟨⟨tail, _, e⟩, _⟩ := words_spec (fitting n gs)
  refine layWords_fits n [] _ (by simp [cells]) fun p hp g hg => fitting_le (gs := gs) g ?_
  rw [e]
  simp only [List.mem_append, List.mem_flatMap]
  exact .inl ⟨p, hp, .inr hg⟩

theorem fill_fits (n room : Nat) (gs : List (Placed σ)) (h : (cells gs).length ≤ room) :
    fill n room gs = [gs] := by
  induction gs generalizing room with
  | nil => rfl
  | cons g rest ih =>
    simp only [cells_cons, List.length_append] at h
    unfold fill
    rw [ite_eq_left (by omega), ih _ (by omega)]

theorem layWords_starts (n : Nat) (row : List (Placed σ)) (ws) :
    ∃ r ∈ layWords n row ws, row <+: r := by
  induction ws generalizing row with
  | nil => exact ⟨row, by simp [layWords], List.prefix_refl _⟩
  | cons w more ih =>
    unfold layWords
    split
    · obtain ⟨r, hr, h⟩ := ih (row ++ w.1 ++ w.2)
      exact ⟨r, hr, (by simp : row <+: row ++ w.1 ++ w.2).trans h⟩
    · by_cases h : (row ++ w.1).isEmpty
      · obtain ⟨r, hr, _⟩ := ih ((fill n n w.2).getLastD [])
        simp only [List.isEmpty_iff, List.append_eq_nil_iff] at h
        exact ⟨r, List.mem_append.2 (.inr hr), by simp [h.1]⟩
      · exact ⟨row, by simp only [h]; simp, List.prefix_refl _⟩

/-- A word that fits on a row is never broken. -/
theorem wrapWords_unbroken (n : Nat) (gs : List (Placed σ)) :
    ∀ p ∈ words (fitting n gs), (cells p.2).length ≤ n → ∃ row ∈ wrapWords n gs, p.2 <:+: row := by
  suffices ∀ ws (row : List (Placed σ)), ∀ p ∈ ws, (cells p.2).length ≤ n →
      ∃ r ∈ layWords n row ws, p.2 <:+: r from this _ _
  intro ws
  induction ws with
  | nil => simp
  | cons w more ih =>
    intro row p hp fits
    unfold layWords
    split
    · rcases List.mem_cons.1 hp with rfl | hp
      · obtain ⟨r, hr, h⟩ := layWords_starts n (row ++ p.1 ++ p.2) more
        exact ⟨r, hr, (List.suffix_append _ _).isInfix.trans h.isInfix⟩
      · exact ih _ p hp fits
    · rcases List.mem_cons.1 hp with rfl | hp
      · rw [fill_fits _ _ _ fits]
        obtain ⟨r, hr, h⟩ := layWords_starts n p.2 more
        exact ⟨r, by simp [hr], h.isInfix⟩
      · obtain ⟨r, hr, h⟩ := ih ((fill n n w.2).getLastD []) p hp fits
        exact ⟨r, List.mem_append.2 (.inr hr), h⟩

end Floor
