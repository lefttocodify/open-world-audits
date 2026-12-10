import AuditCore.Prove
import AuditTests.Export

/-!
# Tests of the generated proofs

Every generated file of theorems keeps to the line limit and is named after the norm its findings
start from, and a long string is cut so that Lean reads it back whole. The theorems themselves are
built, and checked by the kernel, with the invented collection in `Countries/ZZ`.
-/

namespace AuditTests.Prove

open AuditCore

/-- Every finding about the invented world. -/
def found : Array Export.Finding := AuditTests.Export.found

-- Every generated file of theorems keeps every line within the limit.
#guard (Prove.files "ZZ" found).all fun (_, text) =>
  (text.splitOn "\n").all (·.length ≤ Prove.lineMax)

-- The files are named after the norms the findings start from: an amending norm among them.
#guard (Prove.files "ZZ" found).map (·.1) == ["ZZ_T_1", "ZZ_T_3", "ZZ_T_4", "ZZ_T_5"]

-- A string literal too long for its line is cut with string gaps, each piece after the indent.
#guard Prove.literal 90 "abcdefghijklmnopqrstuvwxyz" == "\"abcdefgh\\\n" ++
  String.ofList (List.replicate 90 ' ') ++ "ijklmnop\\\n" ++
  String.ofList (List.replicate 90 ' ') ++ "qrstuvwx\\\n" ++
  String.ofList (List.replicate 90 ' ') ++ "yz\""
-- A piece that would start with a space, which the gap would skip, starts with `\x20`; room is
-- kept for what follows the literal on its line.
#guard Prove.literal 88 "abcdefgh ijk" (tail := 2) == "\"abcdefgh\\\n" ++
  String.ofList (List.replicate 88 ' ') ++ "\\x20ijk\""
-- A string gap and `\x20` read back as the string cut.
#guard "abcdefgh\
  \x20ijk" == "abcdefgh ijk"
-- A word longer than a line of a doc comment is cut.
#guard Prove.wrap "" 4 "ab abcdefghij c" == ["ab", "abcd", "efgh", "ij c"]

end AuditTests.Prove
