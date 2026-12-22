import Gen.Cases

/-! `lake exe gen <dir>` writes every vector file into `<dir>`. -/

open Gen

def main (args : List String) : IO UInt32 := do
  let [dir] := args | do IO.eprintln "usage: gen <dir>"; return 2
  IO.FS.createDirAll dir
  for (name, made) in files do
    let cases ← IO.ofExcept (made.mapM id)
    let body := ",\n  ".intercalate (cases.map (J.render 2))
    IO.FS.writeFile (System.FilePath.mk dir / s!"{name}.json") s!"[\n  {body}\n]\n"
    IO.println s!"{name}: {cases.length}"
  return 0
