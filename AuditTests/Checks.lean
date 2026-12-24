import AuditCore.Checks
import AuditTests.World

/-!
# Tests of the checks

Each check, run over the invented world, finds exactly what the world was made to hold, and the
claim of every candidate holds at the places it gives.
-/

namespace AuditTests.Checks

open AuditCore

/-- The invented world, indexed. -/
def lookup : Lookup := Lookup.of World.collection

/-- Every claim each fault check makes holds where it says, on the day `d`, with the timing it
gives for that day. -/
def everyClaimHolds (d : Day) : Bool :=
  (Checks.faults lookup).all fun (_, cs) =>
    cs.all fun c => c.claim.holds lookup d (c.claim.timing lookup d)

#guard everyClaimHolds ⟨20261209⟩
#guard everyClaimHolds ⟨20200101⟩

#guard (Checks.referenceToRepealed lookup).map (·.claim) == #[
  .citesRepealedNorm "ZZ-T-1" "ZZ-T-2" ⟨20220101⟩ 0,
  .provisionCitesRepealedNorm "ZZ-T-1" "ZZ-T-2" "alpha/1" ⟨20200101⟩ ⟨20220101⟩ 0 0 0,
  .citesRepealedProvision "ZZ-T-1" "ZZ-T-2" "alpha/2" ⟨20200101⟩ "5" "beta/5" ⟨20210101⟩
    .repealed 1 0 0 0 1]

#guard (Checks.referenceToRepealed lookup).map (·.restsOn) ==
  #[.publisherData, .parsedText, .parsedText]

#guard (Checks.referenceToNothing lookup).map (·.claim) == #[
  .citesMissingProvision "ZZ-T-1" "ZZ-T-2" "alpha/3" ⟨20200101⟩ "9" 2 0 0,
  .citesMissingProvision "ZZ-T-1" "ZZ-T-1" "alpha/4" ⟨20200101⟩ "5" 3 0 0]

#guard (Checks.impossibleDates lookup).map (·.claim) == #[
  .normEndsBeforeItStarts "ZZ-T-3" ⟨20170201⟩ ⟨20170115⟩,
  .versionEndsBeforeItStarts "ZZ-T-4" "delta/1" ⟨20210101⟩ ⟨20200601⟩ 0 0,
  .expiresBeforeVersion "ZZ-T-4" "delta/2" ⟨20210301⟩ ⟨20201231⟩ 1 1,
  .amendsBeforeItExistsByRelation "ZZ-T-3" "ZZ-T-2" ⟨20170101⟩ ⟨20180601⟩ 0,
  .amendsBeforeItExistsByVersion "ZZ-T-5" "ZZ-T-4" ⟨20190101⟩ ⟨20200101⟩ 2 0]

#guard (Checks.duplicateNumbering lookup).map (·.claim) == #[
  .sharedNumber "ZZ-T-1" "6" ⟨20200101⟩ ["alpha/6", "alpha/6-2"] [(5, 0), (6, 0)]]

/-- The keys of the candidates of `reference-to-repealed`. -/
def repealedKeys : Array String := (Checks.referenceToRepealed lookup).map (·.key)

#guard repealedKeys[2]! ==
  "reference-to-repealed\n" ++
  "cited\tZZ\tZZ-T-2\tbeta/5\t2021-01-01\ten\n" ++
  "citing\tZZ\tZZ-T-1\talpha/2\t2020-01-01\ten"

#guard repealedKeys[0]! ==
  "reference-to-repealed\ncited\tZZ\tZZ-T-2\t\t\ten\nciting\tZZ\tZZ-T-1\t\t\ten"

/-- The texts of the candidate for a number that no provision carries. -/
def missingTexts : List Text := (Checks.referenceToNothing lookup)[0]!.texts

#guard missingTexts.map (·.provision) == [some "alpha/3", some "beta/9"]
#guard missingTexts.map (·.version) == [some ⟨20200101⟩, none]
#guard missingTexts.map (·.officialUrl) ==
  ["https://laws.zz.example/alpha#s3", "https://laws.zz.example/beta"]

/-- The texts of the candidate for duplicate numbering. -/
def numberedTexts : List Text := (Checks.duplicateNumbering lookup)[0]!.texts

#guard numberedTexts.all fun t => t.role == .numbered && t.version == some ⟨20200101⟩

end AuditTests.Checks
