import AuditCore.Export
import AuditTests.World

/-!
# Tests of a provision repealed more than once

An invented provision that is repealed, restored and repealed again, and one whose repeal two
notices record one after the other: a citation makes one finding for each stretch of days that it
shares with the citing wording, about the notice that opens the stretch, and each finding has
exactly one value on the day of the run, whichever day that is.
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

#guard found.all fun c => c.claim.holds lookup ⟨20210601⟩ (c.claim.timing lookup ⟨20210601⟩)

-- The two findings of one citation have two ids.
#guard (found.map (Export.findingId "ZZ")).toList.eraseDups.length == found.size

-- A notice that follows another opens no stretch, so no finding can be about it.
#guard !(Claim.citesRepealedProvision "ZZ-T-6" "ZZ-T-7" "zeta/2" ⟨20220601⟩ "2" "eta/2" ⟨20220101⟩
  .repealed 1 0 1 1 2).holds lookup ⟨20230601⟩ (some .current)

/-- The provision of `ZZ-T-7` at index `i`, or an empty one. -/
def cited (i : Nat) : Article := (eta.articles[i]?).getD (provision "" "" [])

#guard (cited 0).stretch 1 == some ⟨⟨20210101⟩, some ⟨20220101⟩⟩
#guard (cited 0).stretch 3 == some (Span.from' ⟨20230101⟩)
#guard (cited 1).stretch 1 == some (Span.from' ⟨20210101⟩)

/-- The values of the findings in a run made on the day `d`. -/
def timings (d : Day) : List (Option Timing) := (found.map (·.claim.timing lookup d)).toList

-- `zeta/1` cites `eta/1`, repealed in 2021, restored in 2022 and repealed again in 2023. The day of
-- the run is in the first stretch, in the gap, and in the second.
#guard (timings ⟨20210601⟩).take 2 == [some .current, some .future]
#guard (timings ⟨20220601⟩).take 2 == [some .past, some .future]
#guard (timings ⟨20230601⟩).take 2 == [some .past, some .current]
-- The first and the last day of the first stretch, and the days beside them.
#guard [⟨20201231⟩, ⟨20210101⟩, ⟨20211231⟩, ⟨20220101⟩].map (fun d => (timings d).head?) ==
  [some (some .future), some (some .current), some (some .current), some (some .past)]
-- Two notices, one after the other, are one stretch, and the second does not end it.
#guard (timings ⟨20220101⟩)[2]? == some (some .current)

/-- The statement of the finding at `i` in a run made on the day `d`. -/
def statement (i : Nat) (d : Day) : String :=
  ((found[i]?).map (Statement.ofClaim lookup d ·.claim)).getD ""

-- A finding that holds on the day of the run says no more than what the texts do.
#guard statement 0 ⟨20210601⟩ ==
  "Provision zeta/1 of ZZ-T-6, in its wording in force from 1 January 2020, cites provision eta/1 \
  of ZZ-T-7, whose wording from 1 January 2021 records that it is repealed."
-- A finding that is past because the provision was restored says so.
#guard statement 0 ⟨20220601⟩ == statement 0 ⟨20210601⟩ ++
  " This is past: it held until 31 December 2021, and provision eta/1 was given a text again from \
  1 January 2022."
-- One that is still to come says from which day it will hold.
#guard statement 1 ⟨20220601⟩ == statement 1 ⟨20230601⟩ ++
  " This is still to come: it will hold from 1 January 2023."

/-- A norm that `ZZ-T-9` cites as a whole, repealed in 2023. -/
def theta : Norm :=
  { norm "ZZ-T-8" "theta" [] with status := .repealed, ended := some ⟨20230101⟩ }

/-- A norm that ends in 2024, whose provision cites `theta` in a wording replaced in July 2023. -/
def iota : Norm :=
  { norm "ZZ-T-9" "iota" [provision "iota/1" "s1" [
      wording 20200101 "ZZ-T-9" ["1"] [.norm "ZZ-T-8"],
      wording 20230701 "ZZ-T-9" ["1"]]] with
    status := .repealed, ended := some ⟨20240101⟩, relations := [⟨.cites, "ZZ-T-8"⟩] }

/-- The two norms, indexed. -/
def ended : Lookup := Lookup.of [iota, theta]

-- A finding past because the citing norm ended, or its wording was replaced, gives that last day.
#guard (Checks.referenceToRepealed ended).map (Statement.when ended ⟨20260101⟩ ·.claim) == #[
  " This is past: it held until 31 December 2023, the last day ZZ-T-9 was in force.",
  " This is past: it held until 30 June 2023, the last day that citing wording was in force."]

/-- The repeal of `eta/1` in 2021, cited by `zeta/1`, is past in a run made in the gap. -/
theorem past_in_the_gap : Facts.CitesRepealedProvision zeta eta "zeta/1" ⟨20200101⟩ "1" "eta/1"
    ⟨20210101⟩ .repealed ⟨20220601⟩ .past :=
  ⟨0, 0, 0, 0, 1, by decide +kernel⟩

/-- The repeal of 2023 is current in a run made after it. -/
theorem current_after_the_second_repeal : Facts.CitesRepealedProvision zeta eta "zeta/1"
    ⟨20200101⟩ "1" "eta/1" ⟨20230101⟩ .emptied ⟨20230601⟩ .current :=
  ⟨0, 0, 0, 0, 3, by decide +kernel⟩

/-- In any collection and on any day, a claim that holds has one timing and no other. -/
theorem one_and_no_other {l : Lookup} {c : Claim} {d : Day} {t t' : Option Timing}
    (h : c.holds l d t = true) (h' : c.holds l d t' = true) : t = t' :=
  ((Claim.one_timing h d t).mp h).trans ((Claim.one_timing h d t').mp h').symm

end AuditTests.Stretch
