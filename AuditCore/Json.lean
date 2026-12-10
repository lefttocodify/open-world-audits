/-!
# Writing JSON

A small JSON writer for the three files a run publishes. Contract 4 fixes the order of keys
(`schema` first) and the layout: documents indented by two spaces, and one finding on each line of
`faults.jsonl`. So objects keep their keys in the order they are given, and the output is the
same as Python's `json.dumps` with `ensure_ascii=False`, with `indent=2` for a document and the
default separators for a line.
-/

namespace AuditCore

/-- A JSON value. Numbers are natural numbers, which are all the three files hold. -/
inductive Json where
  /-- `null`. -/
  | null
  /-- `true` or `false`. -/
  | bool (b : Bool)
  /-- A number. -/
  | num (n : Nat)
  /-- A string. -/
  | str (s : String)
  /-- An array. -/
  | arr (items : List Json)
  /-- An object, with its keys in this order. -/
  | obj (fields : List (String × Json))
  deriving Inhabited

namespace Json

/-- `none` as `null`, `some x` as `f x`. -/
def opt {α : Type} (f : α → Json) : Option α → Json
  | none => .null
  | some x => f x

/-- Four lowercase hexadecimal digits. -/
def hex4 (n : Nat) : String :=
  let digit (d : Nat) : Char := "0123456789abcdef".toList[d % 16]!
  String.ofList [digit (n / 4096), digit (n / 256), digit (n / 16), digit n]

/-- A string as a JSON string literal: quotation marks, backslashes and control characters are
escaped as Python escapes them, and every other character is written as itself. -/
def quote (s : String) : String := Id.run do
  let mut out := "\""
  for c in s.toList do
    out := match c with
      | '"' => out ++ "\\\""
      | '\\' => out ++ "\\\\"
      | '\n' => out ++ "\\n"
      | '\r' => out ++ "\\r"
      | '\t' => out ++ "\\t"
      | '\x08' => out ++ "\\b"
      | '\x0c' => out ++ "\\f"
      | c => if c.toNat < 0x20 then out ++ "\\u" ++ hex4 c.toNat else out.push c
  return out ++ "\""

/-- The value on one line, with `", "` between items and `": "` after keys. -/
partial def compact : Json → String
  | .null => "null"
  | .bool b => if b then "true" else "false"
  | .num n => toString n
  | .str s => quote s
  | .arr items => "[" ++ ", ".intercalate (items.map compact) ++ "]"
  | .obj fields =>
    "{" ++ ", ".intercalate (fields.map fun (k, v) => quote k ++ ": " ++ compact v) ++ "}"

/-- The value indented by two spaces for each level, starting at `level`. -/
partial def pretty (level : Nat := 0) : Json → String
  | .arr [] => "[]"
  | .obj [] => "{}"
  | .arr items =>
    let inner := String.ofList (List.replicate (2 * (level + 1)) ' ')
    let outer := String.ofList (List.replicate (2 * level) ' ')
    "[\n" ++ ",\n".intercalate (items.map fun v => inner ++ pretty (level + 1) v) ++ "\n" ++
      outer ++ "]"
  | .obj fields =>
    let inner := String.ofList (List.replicate (2 * (level + 1)) ' ')
    let outer := String.ofList (List.replicate (2 * level) ' ')
    "{\n" ++ ",\n".intercalate (fields.map fun (k, v) =>
      inner ++ quote k ++ ": " ++ pretty (level + 1) v) ++ "\n" ++ outer ++ "}"
  | v => compact v

end Json

end AuditCore
