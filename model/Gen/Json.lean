/-!
# JSON, written the same way every time
-/

namespace Gen

inductive J where
  | null
  | num (n : Int)
  | str (s : String)
  | arr (xs : List J)
  | obj (kvs : List (String × J))
  deriving Inhabited

/-- Characters that would not be seen in the file are written as escapes. -/
def hidden (c : Char) : Bool :=
  let n := c.toNat
  n < 0x20 || (0x7f ≤ n && n ≤ 0x9f) || (0x300 ≤ n && n ≤ 0x36f) || (0x200b ≤ n && n ≤ 0x200f) ||
    (0x202a ≤ n && n ≤ 0x202e) ||    (0xfe00 ≤ n && n ≤ 0xfe0f)

def quote (s : String) : String :=
  let hex (n : Nat) : String :=
    let d := String.ofList (Nat.toDigits 16 n)
    "\\u" ++ String.ofList (List.replicate (4 - d.length) '0') ++ d
  let one (c : Char) : String :=
    if c = '"' then "\\\"" else if c = '\\' then "\\\\"
    else if hidden c then hex c.toNat else c.toString
  "\"" ++ String.join (s.toList.map one) ++ "\""

partial def J.compact : J → String
  | .null => "null"
  | .num n => toString n
  | .str s => quote s
  | .arr xs => "[" ++ ", ".intercalate (xs.map J.compact) ++ "]"
  | .obj kvs => "{" ++ ", ".intercalate (kvs.map fun (k, v) => quote k ++ ": " ++ v.compact) ++ "}"

def J.scalar : J → Bool
  | .arr _ | .obj _ => false
  | _ => true

/-- A row of cells. -/
def J.isRow : J → Bool
  | .arr xs => xs.all fun | .arr ys => ys.all J.scalar | .null => true | _ => false
  | _ => false

/-- On one line when it fits or is a row, one item to a line when it does not. -/
partial def J.render (indent : Nat) (j : J) : String :=
  let short := j.compact
  if indent + short.length ≤ 100 || j.isRow then short
  else
    let pad := String.ofList (List.replicate (indent + 2) ' ')
    let close := "\n" ++ String.ofList (List.replicate indent ' ')
    match j with
    | .arr xs => "[\n" ++ ",\n".intercalate (xs.map fun x => pad ++ x.render (indent + 2)) ++
        close ++ "]"
    | .obj kvs => "{\n" ++ ",\n".intercalate (kvs.map fun (k, v) =>
        pad ++ quote k ++ ": " ++ v.render (indent + 2)) ++ close ++ "}"
    | _ => short

end Gen
