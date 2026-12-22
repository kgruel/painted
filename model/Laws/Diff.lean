import Floor.Diff

/-!
# Laws for the diff and the terminal
-/

namespace Floor

variable {σ : Type}

/-! ## The terminal -/

theorem writeRow_new (row : Nat → Option (Cell σ)) (a : Nat) (p : Placed σ) :
    writeRow row a p a = p.cells[0]? := by
  have : 0 < p.cells.length := by cases h : p.wide <;> simp [Placed.cells, h]
  simp [writeRow, this]

/-- A character written to a terminal is shown where it was written. -/
theorem writeRow_shows (row : Nat → Option (Cell σ)) (a : Nat) (p : Placed σ) (k : Nat)
    (h : k < p.cells.length) : writeRow row a p (a + k) = p.cells[k]? := by
  simp [writeRow, h]

/-- A write to a terminal never leaves half of a wide character standing: the
other half of one it wrote over is no longer known. -/
theorem writeRow_whole (row : Nat → Option (Cell σ)) (a : Nat) (p : Placed σ)
    (h : Whole row) : Whole (writeRow row a p) := by
  obtain ⟨hl, hr⟩ := h
  constructor
  · intro x g s hx
    have := hl x g s
    cases hw : p.wide <;> grind [writeRow, Placed.cells]
  · intro x s hx
    by_cases hin : a ≤ x ∧ x < a + p.cells.length
    · refine ⟨a, p.glyph, ?_⟩
      cases hw : p.wide <;> grind [writeRow, Placed.cells]
    · obtain ⟨j, g, rfl, hj⟩ := hr x s (by grind [writeRow])
      refine ⟨j, g, rfl, ?_⟩
      cases hw : p.wide <;> grind [writeRow, Placed.cells]

/-- A write changes what is known of its own columns, and of the other halves of
the wide characters it wrote over, and nothing else. -/
theorem writeRow_beside (row : Nat → Option (Cell σ)) (a : Nat) (p : Placed σ) (x : Nat)
    (h : x < a ∨ a + p.cells.length ≤ x)
    (hl : ∀ g s, row x = some (.left g s) → x + 1 ≠ a)
    (hr : ∀ s, row x = some (.right s) → x ≠ a + p.cells.length) :
    writeRow row a p x = row x := by
  have : ¬ (a ≤ x ∧ x < a + p.cells.length) := by omega
  unfold writeRow
  rw [ite_eq_right this]
  split <;> simp_all

/-! ## The diff -/

section
variable [DecidableEq σ]

/-- Part way along a row: before `x` the terminal shows the new row, and from `x`
on it shows the old one or, where the two differ, may not know. -/
structure Partway (old new now : Nat → Option (Cell σ)) (x : Nat) : Prop where
  whole : Whole now
  done : ∀ j, j < x → now j = new j
  half : ∀ s, new x = some (.right s) → now x = new x
  todo : ∀ j, x ≤ j → (j = x → ∀ s, new x ≠ some (.right s)) →
    now j = old j ∨ (now j = none ∧ old j ≠ new j)

omit [DecidableEq σ] in
theorem partway_skip {old new now : Nat → Option (Cell σ)} {x : Nat}
    (hn : Whole new) (p : Partway old new now x)
    (h : old x = new x ∨ ∃ s, new x = some (.right s)) : Partway old new now (x + 1) := by
  have here : now x = new x := by
    by_cases hx : ∃ s, new x = some (.right s)
    · exact p.half _ hx.choose_spec
    · have := p.todo x (Nat.le_refl x) (fun _ s hs => hx ⟨s, hs⟩)
      grind
  refine ⟨p.whole, fun j hj => ?_, fun s hs => ?_, fun j hj _ => p.todo j (by omega) (by omega)⟩
  · by_cases e : j = x
    · exact e ▸ here
    · exact p.done j (by omega)
  · obtain ⟨j, g, e, hg⟩ := hn.2 _ _ hs
    cases (show j = x by omega)
    rw [hs, p.whole.1 _ _ _ (here.trans hg)]

omit [DecidableEq σ] in
theorem partway_write {old new now : Nat → Option (Cell σ)} {x : Nat} {c : Cell σ} {w : Placed σ}
    (hn : Whole new) (p : Partway old new now x)
    (hc : new x = some c) (hw : c.placed = some w) :
    Partway old new (writeRow now x w) (x + 1) := by
  have cells : w.cells[0]? = some c ∧ ∀ g s, c = .left g s → w.cells[1]? = some (.right s) := by
    cases c <;> simp [Cell.placed] at hw <;> subst hw <;> simp [Placed.cells]
  have wide : w.cells.length = 1 ∧ (∀ g s, c ≠ .left g s) ∨
      w.cells.length = 2 ∧ ∃ g s, c = .left g s := by
    cases c <;> simp [Cell.placed] at hw <;> subst hw <;> simp [Placed.cells]
  have notRight : ∀ s, c ≠ .right s := by rintro s rfl; simp [Cell.placed] at hw
  have todo := p.todo
  refine ⟨writeRow_whole _ _ _ p.whole, fun j hj => ?_, fun s hs => ?_, fun j hj hr => ?_⟩
  · by_cases e : j = x
    · subst e; rw [writeRow_new, cells.1, hc]
    · -- A left half just before `x` would make `new x` its right half.
      rw [writeRow_beside _ _ _ _ (by omega)]
      · exact p.done j (by omega)
      · rintro g s hl rfl
        have := hn.1 j g s (by rw [← p.done j (by omega)]; exact hl)
        grind
      · intro s _; omega
  · obtain ⟨j, g, e, hg⟩ := hn.2 _ _ hs
    cases (show j = x by omega)
    have := writeRow_shows now x w 1
    grind
  · have := todo j (by omega) (by omega)
    have := hn.1 x
    have := hn.2 j
    grind [writeRow]

omit [DecidableEq σ] in
theorem screen_zero (r : Row σ) (b : Buffer σ) : screen (r :: b) 0 = (r[·]?) := by
  funext x; simp [screen]

omit [DecidableEq σ] in
theorem screen_succ (r : Row σ) (b : Buffer σ) (k : Nat) :
    screen (r :: b) (k + 1) = screen b k := by
  funext x; simp [screen]

omit [DecidableEq σ] in
theorem run_append (S : Screen σ) (a b : List (Write σ)) : run S (a ++ b) = run (run S a) b := by
  simp [run]

theorem run_diffRow (y : Nat) {old new : Nat → Option (Cell σ)} (hn : Whole new)
    (os ns : Row σ) (len : os.length = ns.length) (x : Nat) (S : Screen σ)
    (hos : ∀ k, os[k]? = old (x + k)) (hns : ∀ k, ns[k]? = new (x + k))
    (p : Partway old new (S y) x) :
    run S (diffRow y x os ns) y = new ∧ ∀ z, z ≠ y → run S (diffRow y x os ns) z = S z := by
  induction os generalizing ns x S with
  | nil =>
    cases ns with
    | cons _ _ => simp at len
    | nil =>
      refine ⟨funext fun j => ?_, fun _ _ => rfl⟩
      by_cases hj : j < x
      · exact p.done j hj
      · have o := hos (j - x)
        have n := hns (j - x)
        rw [show x + (j - x) = j by omega] at o n
        simp only [List.getElem?_nil] at o n
        have := p.todo j (by omega) (by rintro rfl s; rw [← n]; simp)
        change S y j = new j
        rcases this with h | ⟨h, _⟩ <;> rw [h, ← n]
        exact o.symm
  | cons o os ih =>
    cases ns with
    | nil => simp at len
    | cons n ns =>
      have hox : old x = some o := by simpa using (hos 0).symm
      have hnx : new x = some n := by simpa using (hns 0).symm
      have hos' : ∀ k, os[k]? = old (x + 1 + k) := fun k => by
        have := hos (k + 1); rw [List.getElem?_cons_succ] at this; rw [this]; congr 1; omega
      have hns' : ∀ k, ns[k]? = new (x + 1 + k) := fun k => by
        have := hns (k + 1); rw [List.getElem?_cons_succ] at this; rw [this]; congr 1; omega
      simp only [diffRow, run_append]
      have key : Partway old new (run S (diffCell y x o n) y) (x + 1) ∧
          ∀ z, z ≠ y → run S (diffCell y x o n) z = S z := by
        unfold diffCell
        split
        · next e => exact ⟨partway_skip hn p (.inl (by rw [hox, hnx, e])), fun _ _ => rfl⟩
        · cases hw : n.placed with
          | none =>
            refine ⟨partway_skip hn p (.inr ?_), fun _ _ => rfl⟩
            cases n <;> simp_all [Cell.placed]
          | some w =>
            simp only [Option.map_some, Option.toList_some, run, List.foldl_cons, List.foldl_nil]
            refine ⟨?_, fun z hz => by simp [write, hz]⟩
            simpa [write] using partway_write hn p hnx hw
      obtain ⟨h1, h2⟩ := ih ns (by simpa using len) (x + 1) _ hos' hns' key.1
      exact ⟨h1, fun z hz => (h2 z hz).trans (key.2 z hz)⟩

theorem run_diffFrom (old new : Buffer σ) (y : Nat) (S : Screen σ)
    (size : old.map List.length = new.map List.length)
    (ho : ∀ row ∈ old, Whole (row[·]?)) (hn : ∀ row ∈ new, Whole (row[·]?))
    (shows : ∀ k, S (y + k) = screen old k) (z : Nat) :
    run S (diffFrom y old new) z = if y ≤ z then screen new (z - y) else S z := by
  induction old generalizing new y S with
  | nil =>
    cases new with
    | cons _ _ => simp at size
    | nil =>
      split
      · have := shows (z - y)
        rwa [show y + (z - y) = z by omega] at this
      · rfl
  | cons o os ih =>
    cases new with
    | nil => simp at size
    | cons n ns =>
      simp only [List.map_cons, List.cons.injEq] at size
      have top : S y = (o[·]?) := by simpa [screen_zero] using shows 0
      obtain ⟨h1, h2⟩ := run_diffRow y (old := (o[·]?)) (hn n (by simp)) o n size.1 0 S
        (by simp) (by simp)
        { whole := by rw [top]; exact ho o (by simp)
          done := by simp
          half := fun s hs => by obtain ⟨_, _, h, _⟩ := (hn n (by simp)).2 _ _ hs; omega
          todo := fun j _ _ => .inl (by rw [top]) }
      simp only [diffFrom, run_append]
      rw [ih ns (y + 1) _ size.2 (fun r hr => ho r (by simp [hr])) (fun r hr => hn r (by simp [hr]))]
      · by_cases e : z = y
        · subst e
          rw [ite_eq_right (by omega), h1, ite_eq_left (Nat.le_refl z), Nat.sub_self, screen_zero]
        · by_cases le : y ≤ z
          · obtain ⟨k, rfl⟩ : ∃ k, z = y + 1 + k := ⟨z - (y + 1), by omega⟩
            rw [ite_eq_left (by omega), ite_eq_left (by omega)]
            rw [show y + 1 + k - (y + 1) = k by omega, show y + 1 + k - y = k + 1 by omega]
            rw [screen_succ]
          · rw [ite_eq_right (by omega), ite_eq_right le, h2 z e]
      · intro k
        rw [h2 _ (by omega), show y + 1 + k = y + (k + 1) by omega, shows,
          screen_succ]

/-- Writing the diff to a terminal that shows the old buffer leaves it showing
the new one, whatever that terminal does to half of a character it wrote over. -/
theorem diff_shows (old new : Buffer σ)
    (size : old.map List.length = new.map List.length)
    (ho : ∀ row ∈ old, Whole (row[·]?)) (hn : ∀ row ∈ new, Whole (row[·]?)) :
    run (screen old) (diff old new) = screen new := by
  funext z
  rw [diff, run_diffFrom old new 0 _ size ho hn (by simp)]
  simp

/-- Equal buffers are written nothing. -/
theorem diff_self (buf : Buffer σ) : diff buf buf = [] := by
  have row : ∀ (r : Row σ) (y x : Nat), diffRow y x r r = [] := by
    intro r y
    induction r with
    | nil => intro x; rfl
    | cons c r ih => intro x; simp [diffRow, diffCell, ih]
  have : ∀ (b : Buffer σ) (y : Nat), diffFrom y b b = [] := by
    intro b
    induction b with
    | nil => intro y; rfl
    | cons r b ih => intro y; simp [diffFrom, row, ih]
  exact this buf 0

theorem mem_diffRow {y x : Nat} {os ns : Row σ} {w : Write σ} (h : w ∈ diffRow y x os ns) :
    ∃ k c, w.y = y ∧ w.x = x + k ∧ ns[k]? = some c ∧ c.placed = some w.what ∧ os[k]? ≠ some c := by
  induction os generalizing ns x with
  | nil => simp [diffRow] at h
  | cons o os ih =>
    cases ns with
    | nil => simp [diffRow] at h
    | cons n ns =>
      simp only [diffRow, List.mem_append] at h
      rcases h with h | h
      · refine ⟨0, n, ?_⟩
        unfold diffCell at h
        split at h
        · simp at h
        · simp only [Option.mem_toList, Option.map_eq_some_iff] at h
          obtain ⟨p, hp, rfl⟩ := h
          simp_all
      · obtain ⟨k, c, h1, h2, h3, h4, h5⟩ := ih h
        exact ⟨k + 1, c, h1, by omega, by simpa using h3, h4, by simpa using h5⟩

theorem mem_diffFrom {y : Nat} {old new : Buffer σ} {w : Write σ} (h : w ∈ diffFrom y old new) :
    ∃ j c, w.y = y + j ∧ screen new j w.x = some c ∧ c.placed = some w.what ∧
      screen old j w.x ≠ some c := by
  induction old generalizing new y with
  | nil => simp [diffFrom] at h
  | cons o os ih =>
    cases new with
    | nil => simp [diffFrom] at h
    | cons n ns =>
      simp only [diffFrom, List.mem_append] at h
      rcases h with h | h
      · obtain ⟨k, c, h1, h2, h3, h4, h5⟩ := mem_diffRow h
        rw [Nat.zero_add] at h2
        exact ⟨0, c, h1, by simpa [screen, h2] using h3, h4, by simpa [screen, h2] using h5⟩
      · obtain ⟨j, c, h1, h2, h3, h4⟩ := ih h
        exact ⟨j + 1, c, by omega, by simpa [screen] using h2, h3, by simpa [screen] using h4⟩

/-- Every write starts at a cell that changed, and puts there the character the
new buffer has. The only other column it touches is that character's right half. -/
theorem diff_touches (old new : Buffer σ) (w : Write σ) (h : w ∈ diff old new) :
    screen old w.y w.x ≠ screen new w.y w.x ∧
      screen new w.y w.x = w.what.cells[0]? := by
  obtain ⟨j, c, h1, h2, h3, h4⟩ := mem_diffFrom h
  rw [Nat.zero_add] at h1
  subst h1
  refine ⟨by rw [h2]; exact h4, ?_⟩
  rw [h2]
  cases c <;> simp [Cell.placed] at h3 <;> rw [← h3] <;> simp [Placed.cells]

end

end Floor
