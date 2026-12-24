import AuditCore.Span

/-!
# What a finding states

One proposition for each shape of finding the four fault checks make. A finding's theorem states
one of them about the norms it involves, and nothing else, and the kernel checks it.

Each proposition names what the finding's statement names: norms, provision ids, numbers and
days. It says that these facts hold in the norms' data, and it holds when some places in the data
(the index of a provision in `Norm.articles`, of a version in `Article.versions`, of a reference
in `Version.refs`, of a relation in `Norm.relations`) show them. A theorem gives those places, and
the kernel evaluates the `Bool` function beside each proposition at them. Giving the places keeps
each proof small: the kernel reads only the provisions a finding names, and compares no
identifier that does not match. The one exception is a reference to nothing, whose proof reads
every provision of the cited norm, since it shows that none carries the cited number.
-/

namespace AuditCore

namespace Norm

/-- The `i`th provision of the norm and its `j`th version. -/
def version? (n : Norm) (i j : Nat) : Option (Article × Version) :=
  match n.articles[i]? with
  | none => none
  | some a => (a.versions[j]?).map fun v => (a, v)

/-- The days the `j`th version of the `i`th provision is in force. -/
def spanAt? (n : Norm) (i j : Nat) : Option Span :=
  match n.articles[i]? with
  | none => none
  | some a => n.versionSpan a j

end Norm

namespace Facts

/-- Whether two strings are equal. The kernel decides it with `String.decEq`, which rests on no
axiom; `==` on strings goes through an instance that rests on `Classical.choice`. -/
def same (x y : String) : Bool := decide (x = y)

/-- Whether no two strings of a list are equal. -/
def distinct : List String → Bool
  | [] => true
  | x :: xs => !(xs.any (same x)) && distinct xs

/-- The `j`th version of the `i`th provision of `a` is a wording of provision `p` in force from
`start`, it is not a notice of repeal, and its `k`th reference is `t`. -/
def citingAt (a : Norm) (p : String) (start : Day) (t : Target) (i j k : Nat) : Bool :=
  match a.version? i j with
  | none => false
  | some (art, v) => same art.id p && v.start == start && v.notice.isNone && v.refs[k]? == some t

/-- Whether the `j`th version of the `i`th provision of `a` is in force on some day on or after
`since`. -/
def inForceSince (a : Norm) (i j : Nat) (since : Day) : Bool :=
  match a.spanAt? i j with
  | none => false
  | some s => s.overlaps (Span.from' since)

/-! ## A reference to something repealed -/

/-- `citesRepealedNorm a b since k`: the `k`th relation of `a` says that it cites `b`; the
publisher marks `b` as repealed or annulled from `since`; and `a` is in force on some day from
`since` on. -/
def citesRepealedNormAt (a b : Norm) (since : Day) (k : Nat) : Bool :=
  a.relations[k]? == some ⟨.cites, b.id⟩ && b.endedOn == some since &&
    a.span.overlaps (Span.from' since)

/-- The publisher records that the norm `a` cites the norm `b`, and marks `b` as repealed or
annulled from `since`, while `a` is in force. -/
def CitesRepealedNorm (a b : Norm) (since : Day) : Prop :=
  ∃ k, citesRepealedNormAt a b since k = true

/-- `provisionCitesRepealedNormAt a b p start since i j k`: see `ProvisionCitesRepealedNorm`. -/
def provisionCitesRepealedNormAt (a b : Norm) (p : String) (start since : Day) (i j k : Nat) :
    Bool :=
  citingAt a p start (.norm b.id) i j k && b.endedOn == some since && inForceSince a i j since

/-- Provision `p` of `a`, in its wording in force from `start`, cites the norm `b` as a whole;
the publisher marks `b` as repealed or annulled from `since`; and that wording is in force on
some day from `since` on. -/
def ProvisionCitesRepealedNorm (a b : Norm) (p : String) (start since : Day) : Prop :=
  ∃ i j k, provisionCitesRepealedNormAt a b p start since i j k = true

/-- `citesProvisionOfRepealedNormAt`: see `CitesProvisionOfRepealedNorm`. -/
def citesProvisionOfRepealedNormAt (a b : Norm) (p : String) (start : Day) (n q : String)
    (qstart since : Day) (i j k l m : Nat) : Bool :=
  citingAt a p start (.provision b.id n) i j k && b.endedOn == some since &&
    inForceSince a i j since &&
    match b.articles[l]?, a.spanAt? i j with
    | some qa, some cs =>
      same qa.id q &&
        match qa.versions[m]?, qa.rawSpan m with
        | some w, some ws => w.start == qstart && w.numbers.any (same n) && ws.overlaps cs
        | _, _ => false
    | _, _ => false

/-- Provision `p` of `a`, in its wording in force from `start`, cites the provision of `b` that
carries the number `n`; provision `q` of `b` carries it in its wording from `qstart`, which holds
on some day that wording of `p` does; the publisher marks `b` as repealed or annulled from
`since`; and the wording of `p` is in force on some day from `since` on. -/
def CitesProvisionOfRepealedNorm (a b : Norm) (p : String) (start : Day) (n q : String)
    (qstart since : Day) : Prop :=
  ∃ i j k l m, citesProvisionOfRepealedNormAt a b p start n q qstart since i j k l m = true

/-- `citesRepealedProvisionAt`: see `CitesRepealedProvision`. -/
def citesRepealedProvisionAt (a b : Norm) (p : String) (start : Day) (n q : String)
    (since : Day) (notice : Notice) (i j k l m : Nat) : Bool :=
  citingAt a p start (.provision b.id n) i j k &&
    match b.articles[l]?, a.spanAt? i j with
    | some qa, some cs =>
      same qa.id q &&
        match qa.versions[m]?, qa.stretch m with
        | some w, some gone =>
          w.start == since && w.notice == some notice && w.numbers.any (same n) &&
            qa.opensStretch m && gone.overlaps cs
        | _, _ => false
    | _, _ => false

/-- Provision `p` of `a`, in its wording in force from `start`, cites the provision of `b` that
carries the number `n`; provision `q` of `b` carries it in a wording from `since` that only
records that `q` is repealed, annulled or left without content (`notice`), and follows a text or
nothing; and the wording of `p` is in force on some day before `q` has a text again. -/
def CitesRepealedProvision (a b : Norm) (p : String) (start : Day) (n q : String) (since : Day)
    (notice : Notice) : Prop :=
  ∃ i j k l m, citesRepealedProvisionAt a b p start n q since notice i j k l m = true

/-! ## A reference to nothing -/

/-- Whether some provision of `b` carries the number `n` in a version whose raw span shares a
day with `s`. -/
def carriesDuring (b : Norm) (n : String) (s : Span) : Bool :=
  b.articles.any fun qa =>
    (List.range qa.versions.length).any fun m =>
      match qa.versions[m]?, qa.rawSpan m with
      | some w, some ws => w.numbers.any (same n) && ws.overlaps s
      | _, _ => false

/-- `citesMissingProvisionAt`: see `CitesMissingProvision`. -/
def citesMissingProvisionAt (a b : Norm) (p : String) (start : Day) (n : String) (i j k : Nat) :
    Bool :=
  citingAt a p start (.provision b.id n) i j k &&
    match a.spanAt? i j with
    | none => false
    | some cs => cs.nonempty && !carriesDuring b n cs

/-- Provision `p` of `a`, in its wording in force from `start`, cites the provision of `b` that
carries the number `n`; that wording is in force on at least one day; and no provision of `b`
carries `n` in any version that holds on a day that wording is in force. -/
def CitesMissingProvision (a b : Norm) (p : String) (start : Day) (n : String) : Prop :=
  ∃ i j k, citesMissingProvisionAt a b p start n i j k = true

/-! ## Impossible dates -/

/-- `normEndsBeforeItStarts a from' ended`: see `NormEndsBeforeItStarts`. -/
def normEndsBeforeItStarts (a : Norm) (from' ended : Day) : Bool :=
  a.inForceFrom == some from' && a.ended == some ended && ended.ymd < from'.ymd

/-- The publisher dates the norm `a` in force from `from'`, and dates its end `ended`, before. -/
abbrev NormEndsBeforeItStarts (a : Norm) (from' ended : Day) : Prop :=
  normEndsBeforeItStarts a from' ended = true

/-- `versionEndsBeforeItStartsAt`: see `VersionEndsBeforeItStarts`. -/
def versionEndsBeforeItStartsAt (a : Norm) (p : String) (start next : Day) (i j : Nat) : Bool :=
  match a.articles[i]? with
  | none => false
  | some art =>
    same art.id p &&
      match art.versions[j]?, art.versions[j + 1]? with
      | some v, some w => v.start == start && w.start == next && next.ymd < start.ymd
      | _, _ => false

/-- Provision `p` of `a` has a version in force from `start`, and the version that replaces it
is in force from `next`, before. -/
def VersionEndsBeforeItStarts (a : Norm) (p : String) (start next : Day) : Prop :=
  ∃ i j, versionEndsBeforeItStartsAt a p start next i j = true

/-- `expiresBeforeVersionAt`: see `ExpiresBeforeVersion`. -/
def expiresBeforeVersionAt (a : Norm) (p : String) (start expiry : Day) (i j : Nat) : Bool :=
  match a.articles[i]? with
  | none => false
  | some art =>
    same art.id p && art.expires == some expiry &&
      match art.versions[j]? with
      | some v => v.start == start && expiry.ymd < start.ymd
      | none => false

/-- Provision `p` of `a` has a version in force from `start`, and the publisher stops showing the
provision from `expiry`, before. -/
def ExpiresBeforeVersion (a : Norm) (p : String) (start expiry : Day) : Prop :=
  ∃ i j, expiresBeforeVersionAt a p start expiry i j = true

/-- `amendmentDated c a cdate adate`: `c` and `a` are two norms, published on `cdate` and `adate`,
and `cdate` is before `adate`. -/
def amendmentDated (c a : Norm) (cdate adate : Day) : Bool :=
  !same c.id a.id && c.published == some cdate && a.published == some adate && cdate.ymd < adate.ymd

/-- The `k`th relation of `c` says that it amends or repeals `a`. -/
def amendsByRelationAt (c a : Norm) (k : Nat) : Bool :=
  match c.relations[k]? with
  | some r => same r.norm a.id && (r.kind == .amends || r.kind == .repeals)
  | none => false

/-- The `j`th version of the `i`th provision of `a` is a wording that `c` made. -/
def amendsByVersionAt (c a : Norm) (i j : Nat) : Bool :=
  match a.version? i j with
  | some (_, v) => same v.madeBy c.id
  | none => false

/-- The norm `c` amends or repeals the norm `a`, as a relation of `c` or a version of a provision
of `a` records, and the publisher dates `c`'s publication `cdate`, before `a`'s, `adate`. -/
def AmendsBeforeItExists (c a : Norm) (cdate adate : Day) : Prop :=
  amendmentDated c a cdate adate = true ∧
    ((∃ k, amendsByRelationAt c a k = true) ∨ (∃ i j, amendsByVersionAt c a i j = true))

/-! ## Duplicate numbering -/

/-- The `j`th version of the `i`th provision of `a` is a wording of provision `p`, in force on the
day `d`, that carries the number `n` and is not a notice of repeal. -/
def carriesOnAt (a : Norm) (p n : String) (d : Day) (i j : Nat) : Bool :=
  match a.articles[i]? with
  | none => false
  | some art =>
    same art.id p &&
      match art.versions[j]?, a.versionSpan art j with
      | some v, some s => v.notice.isNone && v.numbers.any (same n) && s.contains d
      | _, _ => false

/-- `sharedNumberAt`: see `SharedNumber`. -/
def sharedNumberAt (a : Norm) (n : String) (d : Day) (ps : List String) (ws : List (Nat × Nat)) :
    Bool :=
  2 ≤ ps.length && ps.length == ws.length && distinct ps &&
    (ps.zip ws).all fun (p, i, j) => carriesOnAt a p n d i j

/-- On the day `d`, the provisions `ps` of `a`, two or more and all different, each have a
wording in force that carries the number `n` and is not a notice of repeal. -/
def SharedNumber (a : Norm) (n : String) (d : Day) (ps : List String) : Prop :=
  ∃ ws, sharedNumberAt a n d ps ws = true

end Facts

end AuditCore
