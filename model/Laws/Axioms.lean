import Laws.Text
import Laws.Wrap
import Laws.Paint
import Laws.Diff
import Lean.Elab.Command

/-!
The build fails if anything proved here rests on an axiom that is not one of
Lean's own three. A `sorry` and a `native_decide` are each such an axiom.
-/

open Lean Elab Command

run_cmd do
  let env ← getEnv
  let mut used : Array Name := #[]
  let mut count : Nat := 0
  for (module, data) in env.header.moduleNames.zip env.header.moduleData do
    unless [`Laws, `Floor].contains module.getRoot do continue
    for name in data.constNames do
      let some (.thmInfo _) := env.find? name | continue
      unless name.isInternalDetail do count := count + 1
      for a in ← liftCoreM (collectAxioms name) do
        unless used.contains a do used := used.push a
        unless [``propext, ``Classical.choice, ``Quot.sound].contains a do
          throwError "{name} rests on {a}"
  logInfo m!"{count} theorems, resting on {used.toList}"
