import AuditCore.Model

/-!
# A small invented world for the tests

Five invented norms of the reserved jurisdiction `ZZ`, made so that every check has something to
find, and every kind of finding appears once. None of it is law: there is no text, and the ids,
numbers, dates, hashes and links are invented.

- `ZZ-T-1` (`alpha`) cites `ZZ-T-2` by relation and in its provisions, cites a number neither norm
  has, has two provisions numbered 6, a loop between its provisions 8 and 9, and a chain into it.
- `ZZ-T-2` (`beta`) is repealed, and its provisions 5 and 6 have wordings that record their
  repeal, the second made by `ZZ-T-4`.
- `ZZ-T-3` (`gamma`) amends `ZZ-T-2` but is published before it, and ends before it starts.
- `ZZ-T-4` (`delta`) has versions out of order, a version after its provision expires, a
  version made by `ZZ-T-5`, which is published before it, and a provision that cites the
  provision of `ZZ-T-2` whose repeal it made.
- `ZZ-T-5` (`epsilon`) cites a norm outside the collection, and repeals `ZZ-T-2`, which it
  cites by relation and in a provision.
-/

namespace AuditTests.World

open AuditCore

/-- Where an invented norm's text is held: an invented hash and link. -/
def source (path : String) : Source :=
  { rawSha256 := "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    url := "https://laws.zz.example/" ++ path, language := "en", authentic := true }

/-- A wording that comes into force on `ymd`, made by `madeBy`. -/
def wording (ymd : Nat) (madeBy : String) (numbers : List String) (refs : List Target := [])
    (notice : Option Notice := none) : Version :=
  { start := ⟨ymd⟩, madeBy, numbers, refs, notice }

/-- A provision, with an anchor made from its number, and no expiry. -/
def provision (id anchor : String) (versions : List Version) : Article :=
  { id, anchor := some anchor, expires := none, versions }

/-- The citing norm. -/
def alpha : Norm :=
  { jurisdiction := "ZZ", id := "ZZ-T-1", slug := "alpha", status := .inForce
    published := some ⟨20191201⟩, inForceFrom := some ⟨20200101⟩, ended := none
    relations := [⟨.cites, "ZZ-T-2"⟩]
    articles := [
      provision "alpha/1" "s1" [wording 20200101 "ZZ-T-1" ["1"] [.norm "ZZ-T-2"]],
      provision "alpha/2" "s2" [wording 20200101 "ZZ-T-1" ["2"] [.provision "ZZ-T-2" "5"]],
      provision "alpha/3" "s3" [wording 20200101 "ZZ-T-1" ["3"] [.provision "ZZ-T-2" "9"]],
      provision "alpha/4" "s4" [
        wording 20200101 "ZZ-T-1" ["4"] [.provision "ZZ-T-1" "5"],
        wording 20220101 "ZZ-T-1" ["4"]],
      provision "alpha/5" "s5" [wording 20230101 "ZZ-T-1" ["5"]],
      provision "alpha/6" "s6" [wording 20200101 "ZZ-T-1" ["6"]],
      provision "alpha/6-2" "s6-2" [
        wording 20200101 "ZZ-T-1" ["6"],
        wording 20240101 "ZZ-T-1" ["7"]],
      provision "alpha/8" "s8" [wording 20200101 "ZZ-T-1" ["8"] [.provision "ZZ-T-1" "9"]],
      provision "alpha/9" "s9" [
        wording 20200101 "ZZ-T-1" ["9"]
          [.provision "ZZ-T-1" "8", .outside, .provision "ZZ-T-1" "9"]],
      provision "alpha/10" "s10" [wording 20200101 "ZZ-T-1" ["10"] [.provision "ZZ-T-1" "8"]],
      provision "alpha/11" "s11" [wording 20200101 "ZZ-T-1" ["11"] [.provision "ZZ-X-1" "3"]]]
    source := source "alpha" }

/-- The repealed norm. -/
def beta : Norm :=
  { jurisdiction := "ZZ", id := "ZZ-T-2", slug := "beta", status := .repealed
    published := some ⟨20180601⟩, inForceFrom := some ⟨20190101⟩, ended := some ⟨20220101⟩
    relations := []
    articles := [
      provision "beta/5" "s5" [
        wording 20190101 "ZZ-T-2" ["5"],
        wording 20210101 "ZZ-T-3" ["5"] [] (some .repealed)],
      provision "beta/6" "s6" [
        wording 20190101 "ZZ-T-2" ["6"],
        wording 20200601 "ZZ-T-4" ["6"] [] (some .repealed)]]
    source := source "beta" }

/-- The norm that amends `beta` before `beta` is published, and ends before it starts. -/
def gamma : Norm :=
  { jurisdiction := "ZZ", id := "ZZ-T-3", slug := "gamma", status := .repealed
    published := some ⟨20170101⟩, inForceFrom := some ⟨20170201⟩, ended := some ⟨20170115⟩
    relations := [⟨.amends, "ZZ-T-2"⟩]
    articles := []
    source := source "gamma" }

/-- The norm whose versions are dated impossibly. -/
def delta : Norm :=
  { jurisdiction := "ZZ", id := "ZZ-T-4", slug := "delta", status := .inForce
    published := some ⟨20200101⟩, inForceFrom := some ⟨20200101⟩, ended := none
    relations := []
    articles := [
      provision "delta/1" "s1" [
        wording 20210101 "ZZ-T-4" ["1"],
        wording 20200601 "ZZ-T-4" ["1"]],
      { id := "delta/2", anchor := none, expires := some ⟨20201231⟩
        versions := [wording 20200101 "ZZ-T-4" ["2"], wording 20210301 "ZZ-T-4" ["2"]] },
      provision "delta/3" "s3" [wording 20200101 "ZZ-T-5" ["3"]],
      provision "delta/4" "s4" [wording 20200101 "ZZ-T-4" ["4"] [.provision "ZZ-T-2" "6"]]]
    source := source "delta" }

/-- The norm that makes a version of `delta` before `delta` is published. -/
def epsilon : Norm :=
  { jurisdiction := "ZZ", id := "ZZ-T-5", slug := "epsilon", status := .inForce
    published := some ⟨20190101⟩, inForceFrom := some ⟨20190101⟩, ended := none
    relations := [⟨.cites, "ZZ-X-1"⟩, ⟨.cites, "ZZ-T-2"⟩, ⟨.repeals, "ZZ-T-2"⟩]
    articles := [
      provision "epsilon/1" "s1" [
        wording 20190101 "ZZ-T-5" ["1"] [.norm "ZZ-X-1", .norm "ZZ-T-2"]]]
    source := source "epsilon" }

/-- The invented collection. -/
def collection : Collection := [alpha, beta, gamma, delta, epsilon]

end AuditTests.World
