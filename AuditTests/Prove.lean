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
#guard (Prove.files "ZZ" AuditTests.Export.day found).all fun (_, text) =>
  (text.splitOn "\n").all (·.length ≤ Prove.lineMax)

-- The files are named after the norms the findings start from: an amending norm among them.
#guard (Prove.files "ZZ" AuditTests.Export.day found).map (·.1) ==
  ["ZZ_T_1", "ZZ_T_3", "ZZ_T_4", "ZZ_T_5"]

-- Each theorem is followed by what `#print axioms` says of it: a norm that ends before it starts
-- rests on no axiom, and every other finding on `propext`.
#guard found.all fun f =>
  let text := Prove.theoremText "ZZ" AuditTests.Export.day f
  let none := (text.splitOn "\ndoes not depend on any axioms\n").length == 2
  let one := (text.splitOn "\ndepends on axioms: [propext]\n").length == 2
  match f.candidate.claim with
  | .normEndsBeforeItStarts .. => none && !one
  | _ => one && !none
#guard found.any fun f => f.candidate.claim matches .normEndsBeforeItStarts ..

-- The theorem of a reference to something repealed ends with the day of the run and the value of
-- `on_run_date`, and no other theorem names either.
#guard found.all fun f =>
  let text := Prove.theoremText "ZZ" AuditTests.Export.day f
  ((text.splitOn "\n      ⟨20261209⟩\n      .current :=\n").length == 2) ==
    (f.candidate.check == .referenceToRepealed)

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

/-- A norm as a parser writes it, in plain data, that ends before it comes into force. -/
def plain : Norm where
  jurisdiction := "ZZ"
  id := "ZZ-T-9"
  slug := "zz-t-9"
  status := .repealed
  published := some ⟨20170101⟩
  inForceFrom := some ⟨20170201⟩
  ended := some ⟨20170115⟩
  relations := []
  articles := []
  source :=
    { rawSha256 := "", url := "https://laws.zz.example/9", language := "en", authentic := false }

/-- `plain` ends before it starts, proved as a run proves it. -/
theorem plain_ends_before_it_starts :
    Facts.NormEndsBeforeItStarts plain ⟨20170201⟩ ⟨20170115⟩ :=
  by decide +kernel

/--
info: 'AuditTests.Prove.plain_ends_before_it_starts'
does not depend on any axioms
-/
#guard_msgs (whitespace := lax) in
#print axioms plain_ends_before_it_starts

end AuditTests.Prove
