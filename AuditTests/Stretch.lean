import AuditCore.Export
import AuditTests.World

/-!
# Tests of a provision repealed more than once

An invented provision that is repealed, restored and repealed again, and one whose repeal two
notices record one after the other: a citation makes one finding for each stretch of days that it
shares with the citing wording, about the notice that opens the stretch.
-/

namespace AuditTests.Stretch

open AuditCore AuditTests.World

/-- A norm in force from 2020, with the given provisions. -/
def norm (id slug : String) (articles : List Article) : Norm :=
  { jurisdiction := "ZZ", id, slug, status := .inForce, published := some ⟨20191201⟩
    inForceFrom := some ⟨20200101⟩, ended := none, relations := [], articles
    source := source slug }

/-- The cited norm: `eta/1` is repealed in 2021, restored in 2022 and repealed again in 2023;
`eta/2` is repealed in 2021, and a notice of 2022 follows the first. -/
def eta : Norm := norm "ZZ-T-7" "eta" [
  provision "eta/1" "s1" [
    wording 20200101 "ZZ-T-7" ["1"],
    wording 20210101 "ZZ-T-8" ["1"] [] (some .repealed),
    wording 20220101 "ZZ-T-8" ["1"],
    wording 20230101 "ZZ-T-8" ["1"] [] (some .emptied)],
  provision "eta/2" "s2" [
    wording 20200101 "ZZ-T-7" ["2"],
    wording 20210101 "ZZ-T-8" ["2"] [] (some .repealed),
    wording 20220101 "ZZ-T-8" ["2"] [] (some .repealed)]]

/-- The citing norm. `zeta/1` cites both provisions in a wording that stays in force; `zeta/2`
cites them in one that starts once `eta/1` is restored and while the second notice of `eta/2`
holds; `zeta/3` cites `eta/1` in one that ends the day it is restored. -/
def zeta : Norm := norm "ZZ-T-6" "zeta" [
  provision "zeta/1" "s1"
    [wording 20200101 "ZZ-T-6" ["1"] [.provision "ZZ-T-7" "1", .provision "ZZ-T-7" "2"]],
  provision "zeta/2" "s2"
    [wording 20220601 "ZZ-T-6" ["2"] [.provision "ZZ-T-7" "1", .provision "ZZ-T-7" "2"]],
  provision "zeta/3" "s3" [
    wording 20200101 "ZZ-T-6" ["3"] [.provision "ZZ-T-7" "1"],
    wording 20220101 "ZZ-T-6" ["3"]]]

/-- The two norms, indexed. -/
def lookup : Lookup := Lookup.of [zeta, eta]

/-- The findings about the two norms. -/
def found : Array Candidate := Checks.referenceToRepealed lookup

#guard found.map (·.claim) == #[
  -- Two stretches of `eta/1`, and one of `eta/2`, though two notices make it.
  .citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/1" ⟨20200101⟩ "1" "eta/1" ⟨20210101⟩
    .repealed 0 0 0 0 1,
  .citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/1" ⟨20200101⟩ "1" "eta/1" ⟨20230101⟩
    .emptied 0 0 0 0 3,
  .citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/1" ⟨20200101⟩ "2" "eta/2" ⟨20210101⟩
    .repealed 0 0 1 1 1,
  -- A wording that starts after the first repeal ended gets no finding about it, and one that
  -- starts during a second notice is told of the repeal that the first one opened.
  .citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/2" ⟨20220601⟩ "1" "eta/1" ⟨20230101⟩
    .emptied 1 0 0 0 3,
  .citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/2" ⟨20220601⟩ "2" "eta/2" ⟨20210101⟩
    .repealed 1 0 1 1 1,
  -- A wording that ends the day the provision is restored shares only the first stretch.
  .citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/3" ⟨20200101⟩ "1" "eta/1" ⟨20210101⟩
    .repealed 2 0 0 0 1]

#guard found.all (·.claim.holds lookup)

-- The two findings of one citation have two ids.
#guard (found.map (Export.findingId "ZZ")).toList.eraseDups.length == found.size

-- A notice that follows another opens no stretch, so no finding can be about it.
#guard !(Claim.citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/2" ⟨20220601⟩ "2" "eta/2" ⟨20220101⟩
  .repealed 1 0 1 1 2).holds lookup

/-- The provision of `ZZ-T-7` at index `i`, or an empty one. -/
def cited (i : Nat) : Article := (eta.articles[i]?).getD (provision "" "" [])

#guard (cited 0).stretch 1 == some ⟨⟨20210101⟩, some ⟨20220101⟩⟩
#guard (cited 0).stretch 3 == some (Span.from' ⟨20230101⟩)
#guard (cited 1).stretch 1 == some (Span.from' ⟨20210101⟩)

end AuditTests.Stretch
