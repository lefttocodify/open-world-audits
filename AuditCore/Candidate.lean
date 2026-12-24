import AuditCore.Facts
import AuditCore.Lookup
import Std.Data.HashSet

/-!
# Candidates and measures

What the checks return. A fault check returns candidates: findings that no one has read yet. Each
candidate holds what the export writes, the check, what the finding rests on, and the texts it
involves, and what the proof generator states, the claim: one proposition of `AuditCore.Facts`,
with its arguments and the places in the data that show it. The measure returns one `Measure`
for each norm.

The names here are contract 4's: the check ids, `rests_on`, and the fields of a finding's texts.
-/

namespace AuditCore

/-- A check that finds faults, with its id in contract 4. -/
inductive Fault where
  /-- A provision in force cites a norm, or a provision, that the publisher marks as repealed. -/
  | referenceToRepealed
  /-- A provision cites a provision that the cited norm does not contain. -/
  | referenceToNothing
  /-- An interval ends before it starts, or an amendment is dated before the norm it amends. -/
  | impossibleDates
  /-- Two provisions of one norm carry the same number in the same version. -/
  | duplicateNumbering
  deriving DecidableEq, Repr, Inhabited

namespace Fault

/-- The check's id in contract 4. -/
def id : Fault → String
  | .referenceToRepealed => "reference-to-repealed"
  | .referenceToNothing => "reference-to-nothing"
  | .impossibleDates => "impossible-dates"
  | .duplicateNumbering => "duplicate-numbering"

/-- The four faults, in the order of contract 4's table. -/
def all : List Fault := [.referenceToRepealed, .referenceToNothing, .impossibleDates,
  .duplicateNumbering]

end Fault

/-- The id in contract 4 of the check that measures reference chains. -/
def referenceChainDepthId : String := "reference-chain-depth"

/-- What a finding rests on, as contract 4's `rests_on` names it. -/
inductive Basis where
  /-- Only what the publisher gives as data, not read from prose. -/
  | publisherData
  /-- The parser's reading of the text of provisions. -/
  | parsedText
  deriving DecidableEq, Repr, Inhabited

/-- The value of `rests_on`. -/
def Basis.name : Basis → String
  | .publisherData => "publisher-data"
  | .parsedText => "parsed-text"

/-- The part a text plays in a finding. -/
inductive Role where
  /-- The text that makes a reference. -/
  | citing
  /-- The text a reference points at. -/
  | cited
  /-- The norm that amends. -/
  | amending
  /-- The norm amended. -/
  | amended
  /-- A text whose dates are impossible. -/
  | dated
  /-- A provision that carries a number another provision of its norm carries too. -/
  | numbered
  deriving DecidableEq, Repr, Inhabited

/-- The role's name in contract 4. -/
def Role.name : Role → String
  | .citing => "citing"
  | .cited => "cited"
  | .amending => "amending"
  | .amended => "amended"
  | .dated => "dated"
  | .numbered => "numbered"

/-- One text a finding involves, with the fields contract 4 gives it. -/
structure Text where
  /-- The part the text plays. -/
  role : Role
  /-- The jurisdiction of its norm. -/
  jurisdiction : String
  /-- Its norm's id. -/
  norm : String
  /-- The provision id, or `none` for the norm as a whole. -/
  provision : Option String
  /-- The day the wording read came into force; `none` for a norm as a whole, and for a
  provision the norm does not contain. -/
  version : Option Day
  /-- The language of the text. -/
  language : String
  /-- The SHA-256 of its norm's raw copy. -/
  rawSha256 : String
  /-- The official page of the norm, or of the provision where the publisher gives it an anchor. -/
  officialUrl : String
  /-- `false` when the publisher marks the text as informative, not authentic. -/
  authentic : Bool
  deriving Repr, Inhabited

namespace Text

/-- The norm `n` as a whole. -/
def ofNorm (role : Role) (n : Norm) : Text :=
  { role, jurisdiction := n.jurisdiction, norm := n.id, provision := none, version := none,
    language := n.source.language, rawSha256 := n.source.rawSha256, officialUrl := n.source.url,
    authentic := n.source.authentic }

/-- The provision `a` of the norm `n`, in its wording in force from `version`. -/
def ofArticle (role : Role) (n : Norm) (a : Article) (version : Day) : Text :=
  let url := match a.anchor with
    | some anchor => n.source.url ++ "#" ++ anchor
    | none => n.source.url
  { ofNorm role n with provision := some a.id, version := some version, officialUrl := url }

/-- The provision `id` that the norm `n` does not contain. -/
def missing (role : Role) (n : Norm) (id : String) : Text :=
  { ofNorm role n with provision := some id }

/-- The text's line in a finding's key: its role, jurisdiction, norm, provision, version and
language, joined by tabs, with an empty field for a value that is absent. -/
def keyLine (t : Text) : String :=
  let version := (t.version.map Day.iso).getD ""
  "\t".intercalate [t.role.name, t.jurisdiction, t.norm, t.provision.getD "", version, t.language]

end Text

/-- What a candidate claims: one proposition of `AuditCore.Facts`, with the ids of its norms, its
other arguments, and the places in the data that show it. Each constructor is named after its
proposition, and its arguments come in the same order, followed by the places. -/
inductive Claim where
  /-- `Facts.CitesRepealedNorm`, shown by the relation `k` of `a`. -/
  | citesRepealedNorm (a b : String) (since : Day) (k : Nat)
  /-- `Facts.ProvisionCitesRepealedNorm`, shown by reference `k` of version `j` of provision `i`
  of `a`. -/
  | provisionCitesRepealedNorm (a b p : String) (start since : Day) (i j k : Nat)
  /-- `Facts.CitesProvisionOfRepealedNorm`, shown by reference `k` of version `j` of provision
  `i` of `a`, and version `m` of provision `l` of `b`. -/
  | citesProvisionOfRepealedNorm (a b p : String) (start : Day) (n q : String) (qstart since : Day)
    (i j k l m : Nat)
  /-- `Facts.CitesRepealedProvision`, shown by reference `k` of version `j` of provision `i` of
  `a`, and version `m` of provision `l` of `b`. -/
  | citesRepealedProvision (a b p : String) (start : Day) (n q : String) (since : Day)
    (notice : Notice) (i j k l m : Nat)
  /-- `Facts.CitesMissingProvision`, shown by reference `k` of version `j` of provision `i` of
  `a`. -/
  | citesMissingProvision (a b p : String) (start : Day) (n : String) (i j k : Nat)
  /-- `Facts.NormEndsBeforeItStarts`. -/
  | normEndsBeforeItStarts (a : String) (from' ended : Day)
  /-- `Facts.VersionEndsBeforeItStarts`, shown by versions `j` and `j + 1` of provision `i`. -/
  | versionEndsBeforeItStarts (a p : String) (start next : Day) (i j : Nat)
  /-- `Facts.ExpiresBeforeVersion`, shown by version `j` of provision `i`. -/
  | expiresBeforeVersion (a p : String) (start expiry : Day) (i j : Nat)
  /-- `Facts.AmendsBeforeItExists`, shown by the relation `k` of `c`. -/
  | amendsBeforeItExistsByRelation (c a : String) (cdate adate : Day) (k : Nat)
  /-- `Facts.AmendsBeforeItExists`, shown by version `j` of provision `i` of `a`. -/
  | amendsBeforeItExistsByVersion (c a : String) (cdate adate : Day) (i j : Nat)
  /-- `Facts.SharedNumber`, shown by version `j` of provision `i` for each pair `(i, j)`. -/
  | sharedNumber (a n : String) (d : Day) (ps : List String) (ws : List (Nat × Nat))
  deriving DecidableEq, Repr, Inhabited

namespace Claim

/-- The ids of the norms the claim is about, each once, in the order of its arguments. -/
def norms : Claim → List String
  | .citesRepealedNorm a b .. | .provisionCitesRepealedNorm a b .. => [a, b].eraseDups
  | .citesProvisionOfRepealedNorm a b .. | .citesRepealedProvision a b .. => [a, b].eraseDups
  | .citesMissingProvision a b .. => [a, b].eraseDups
  | .normEndsBeforeItStarts a .. | .versionEndsBeforeItStarts a .. => [a]
  | .expiresBeforeVersion a .. | .sharedNumber a .. => [a]
  | .amendsBeforeItExistsByRelation c a .. | .amendsBeforeItExistsByVersion c a .. => [c, a]

/-- The days on which a claim that something cited is repealed holds, which are one stretch;
`none` for every other claim, and where the collection lacks a place the claim gives. -/
def days (l : Lookup) : Claim → Option Span
  | .citesRepealedNorm a _ since _ => (l.find? a).map (Facts.normDays · since)
  | .provisionCitesRepealedNorm a _ _ _ since i j _
  | .citesProvisionOfRepealedNorm a _ _ _ _ _ _ since i j .. =>
    (l.find? a).bind (Facts.wordingDays · i j since)
  | .citesRepealedProvision a b _ _ _ _ _ _ i j _ l' m =>
    match l.find? a, l.find? b with
    | some a, some b => Facts.provisionDays a b i j l' m
    | _, _ => none
  | _ => none

/-- How the days on which the claim holds lie beside the day `d`: a run writes it as
`on_run_date`. `none` for a claim that does not say that something cited is repealed. -/
def timing (l : Lookup) (d : Day) (c : Claim) : Option Timing := (c.days l).map (·.timing d)

/-- Whether the claim holds in the collection, at the places it gives, with the timing `t` on the
day `d`: `none` for a claim that has no timing. This is the same `Bool` the kernel evaluates when it
checks the claim's theorem. -/
def holds (l : Lookup) (d : Day) (t : Option Timing) : Claim → Bool
  | .citesRepealedNorm a b since k =>
    timed fun t => two a b fun a b => Facts.citesRepealedNormAt a b since d t k
  | .provisionCitesRepealedNorm a b p start since i j k =>
    timed fun t => two a b fun a b => Facts.provisionCitesRepealedNormAt a b p start since d t i j k
  | .citesProvisionOfRepealedNorm a b p start n q qstart since i j k l' m =>
    timed fun t => two a b fun a b =>
      Facts.citesProvisionOfRepealedNormAt a b p start n q qstart since d t i j k l' m
  | .citesRepealedProvision a b p start n q since notice i j k l' m =>
    timed fun t => two a b fun a b =>
      Facts.citesRepealedProvisionAt a b p start n q since notice d t i j k l' m
  | .citesMissingProvision a b p start n i j k =>
    t.isNone && two a b fun a b => Facts.citesMissingProvisionAt a b p start n i j k
  | .normEndsBeforeItStarts a from' ended =>
    t.isNone && one a fun a => Facts.normEndsBeforeItStarts a from' ended
  | .versionEndsBeforeItStarts a p start next i j =>
    t.isNone && one a fun a => Facts.versionEndsBeforeItStartsAt a p start next i j
  | .expiresBeforeVersion a p start expiry i j =>
    t.isNone && one a fun a => Facts.expiresBeforeVersionAt a p start expiry i j
  | .amendsBeforeItExistsByRelation c a cdate adate k =>
    t.isNone && two c a fun c a =>
      Facts.amendmentDated c a cdate adate && Facts.amendsByRelationAt c a k
  | .amendsBeforeItExistsByVersion c a cdate adate i j =>
    t.isNone && two c a fun c a =>
      Facts.amendmentDated c a cdate adate && Facts.amendsByVersionAt c a i j
  | .sharedNumber a n d ps ws => t.isNone && one a fun a => Facts.sharedNumberAt a n d ps ws
where
  /-- Apply `f` to the timing, or give `false` if there is none. -/
  timed (f : Timing → Bool) : Bool :=
    match t with
    | some t => f t
    | none => false
  /-- Apply `f` to the norm with id `a`, or give `false` if the collection does not hold it. -/
  one (a : String) (f : Norm → Bool) : Bool :=
    match l.find? a with
    | some a => f a
    | none => false
  /-- Apply `f` to the norms with ids `a` and `b`, or give `false` if one is missing. -/
  two (a b : String) (f : Norm → Norm → Bool) : Bool :=
    match l.find? a, l.find? b with
    | some a, some b => f a b
    | _, _ => false

/-- A claim that holds, whatever its timing and the day, has on every day `d` exactly one timing:
the one `timing` gives. So every finding whose theorem the kernel checks has exactly one value of
`on_run_date`, and none falls between the three. -/
theorem one_timing {l : Lookup} {c : Claim} {d₀ : Day} {t₀ : Option Timing}
    (h : c.holds l d₀ t₀ = true) (d : Day) (t : Option Timing) :
    c.holds l d t = true ↔ t = c.timing l d := by
  cases c <;> simp only [holds, holds.timed, holds.two, timing, days] at h ⊢ <;>
    try (cases t₀ <;> cases t <;> simp_all; done)
  all_goals
    rcases t₀ with _ | t₀
    · simp at h
    · simp only at h
      split at h
      · rename_i found_a _
        try simp only [found_a]
        exact Facts.timed_one h d t
      · simp at h

end Claim

/-- A finding that no one has read yet, as a check returns it. -/
structure Candidate where
  /-- The check that made it. -/
  check : Fault
  /-- What it rests on. -/
  restsOn : Basis
  /-- The texts it involves, in the order the check sets. -/
  texts : List Text
  /-- What it claims, for the proof generator. -/
  claim : Claim
  deriving Repr, Inhabited

namespace Candidate

/-- The finding's key, as contract 4 defines it: the check id, then the key line of each text,
sorted in code-point order, one per line, with no line break at the end. -/
def key (c : Candidate) : String :=
  "\n".intercalate (c.check.id :: (c.texts.map Text.keyLine).mergeSort (· ≤ ·))

/-- The candidates, with each key kept once: where two candidates share a key, and so would
share an id, the first is kept. -/
def dedupe (cs : Array Candidate) : Array Candidate := Id.run do
  let mut seen : Std.HashSet String := {}
  let mut out := #[]
  for c in cs do
    let k := c.key
    if !seen.contains k then
      seen := seen.insert k
      out := out.push c
  return out

end Candidate

/-- The measures of one norm, as contract 4's `complexity.json` lists them. -/
structure Measure where
  /-- The norm's id. -/
  norm : String
  /-- How many provisions the parser found in it. -/
  provisions : Nat
  /-- How many references its provisions make. -/
  referencesMade : Nat
  /-- How many references the other norms of the collection make to it or its provisions. -/
  referencesReceived : Nat
  /-- The greatest depth of any of its provisions. -/
  depth : Nat
  /-- The provision where a chain of that depth starts, the first in code-point order when
  several do; `none` when the depth is 0. -/
  deepest : Option String
  /-- How many of its provisions sit on a loop. -/
  inLoops : Nat
  deriving DecidableEq, Repr, Inhabited

end AuditCore
