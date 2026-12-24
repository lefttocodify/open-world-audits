import AuditCore.Candidate

/-!
# Statements

The plain statement each finding carries, rendered mechanically from its claim: no person and
no model writes it. It names the norms by their publisher's ids and the provisions by their ids,
gives the days in full, and says what the texts do or what the publisher's data says about them,
so that a reader with the official pages open can check it. Where the finding does not hold on
the day of the run, a second sentence says that it is past, and until which day it held, or that it
is still to come, and from which day it will hold. It never says that a law is wrong,
invalid or in conflict, or what anyone should do.
-/

namespace AuditCore

namespace Statement

/-- A day in full, such as `1 January 2026`. -/
def long (d : Day) : String :=
  let months := ["January", "February", "March", "April", "May", "June", "July", "August",
    "September", "October", "November", "December"]
  let month := months[d.ymd / 100 % 100 - 1]?.getD "?"
  s!"{d.ymd % 100} {month} {d.ymd / 10000}"

/-- How the publisher marks a norm that has ended: repealed, or annulled. -/
def ended (b : Norm) : String :=
  match b.status with
  | .annulled => "annulled"
  | _ => "repealed"

/-- What a notice records about its provision. -/
def notice : Notice → String
  | .repealed => "repealed"
  | .annulled => "annulled"
  | .emptied => "left without content"

/-- A small number in words. -/
def count (n : Nat) : String :=
  match n with
  | 2 => "two"
  | 3 => "three"
  | 4 => "four"
  | 5 => "five"
  | n => toString n

/-- Items joined by commas, with `and` before the last. -/
def listing : List String → String
  | [] => ""
  | [x] => x
  | [x, y] => x ++ " and " ++ y
  | x :: rest => x ++ ", " ++ listing rest

/-- What a claim says the texts do, reading the norms it names from the collection. -/
def sentence (l : Lookup) : Claim → String
  | .citesRepealedNorm a b since _ =>
    s!"The publisher records that {a} cites {b}, which it marks as {status b} from {long since}."
  | .provisionCitesRepealedNorm a b p start since .. =>
    s!"Provision {p} of {a}, in its wording in force from {long start}, cites {b}, which the " ++
      s!"publisher marks as {status b} from {long since}."
  | .citesProvisionOfRepealedNorm a b p start _ q qstart since .. =>
    s!"Provision {p} of {a}, in its wording in force from {long start}, cites provision {q} of " ++
      s!"{b}, in its wording from {long qstart}, and the publisher marks {b} as {status b} " ++
      s!"from {long since}."
  | .citesRepealedProvision a b p start _ q since n .. =>
    s!"Provision {p} of {a}, in its wording in force from {long start}, cites provision {q} of " ++
      s!"{b}, whose wording from {long since} records that it is {notice n}."
  | .citesMissingProvision a b p start n .. =>
    let slug := ((l.find? b).map (·.slug)).getD b
    s!"Provision {p} of {a}, in its wording in force from {long start}, cites provision " ++
      s!"{slug}/{n} of {b}, and no provision of {b} carries that number while that wording " ++
      "is in force."
  | .normEndsBeforeItStarts a from' ended =>
    s!"The publisher dates {a} in force from {long from'}, and dates its end {long ended}, " ++
      "before that."
  | .versionEndsBeforeItStarts a p start next .. =>
    s!"Provision {p} of {a} has a wording in force from {long start}, and the publisher dates " ++
      s!"the wording that replaces it {long next}, before that."
  | .expiresBeforeVersion a p start expiry .. =>
    s!"Provision {p} of {a} has a wording in force from {long start}, and the publisher dates " ++
      s!"the end of the provision {long expiry}, before that."
  | .amendsBeforeItExistsByRelation c a cdate adate k =>
    let verb := match (l.find? c).bind (·.relations[k]?) with
      | some r => if r.kind == RelationKind.repeals then "repeals" else "amends"
      | none => "amends"
    s!"The publisher records that {c} {verb} {a}, and dates the publication of {c} " ++
      s!"{long cdate}, before that of {a}, {long adate}."
  | .amendsBeforeItExistsByVersion c a cdate adate i j =>
    let made := match (l.find? a).bind (·.version? i j) with
      | some (art, v) => s!"the wording of provision {art.id} of {a} in force from {long v.start}"
      | none => s!"a wording of {a}"
    s!"The publisher records {c} as the norm that made {made}, and dates the publication of " ++
      s!"{c} {long cdate}, before that of {a}, {long adate}."
  | .sharedNumber a n d ps _ =>
    s!"In its version in force on {long d}, {a} has {count ps.length} provisions numbered " ++
      s!"{n}, held here as {listing ps}."
where
  /-- How the publisher marks the norm with id `b`. -/
  status (b : String) : String := ((l.find? b).map ended).getD "repealed"

/-- Why the days of a claim ended with `stop`: the cited provision has a text again from it, or the
citing wording or norm was in force no longer. -/
def ending (l : Lookup) (stop : Day) : Claim → String
  | .citesRepealedNorm a .. => s!", the last day {a} was in force"
  | .citesRepealedProvision _ b _ _ _ q _ _ _ _ _ l' m =>
    let gone := ((l.find? b).bind (·.articles[l']?)).bind (·.stretch m)
    if gone.bind (·.stop) == some stop then
      s!", and provision {q} was given a text again from {long stop}"
    else ", the last day that citing wording was in force"
  | _ => ", the last day that citing wording was in force"

/-- What to add where a claim does not hold on the day `d`: that it is past, or still to come. -/
def when (l : Lookup) (d : Day) (c : Claim) : String :=
  match c.timing l d, c.days l with
  | some .past, some ⟨_, some stop⟩ =>
    s!" This is past: it held until {long stop.previous}{ending l stop c}."
  | some .future, some ⟨start, _⟩ =>
    s!" This is still to come: it will hold from {long start}."
  | _, _ => ""

/-- The statement of a claim in a run made on the day `d`. -/
def ofClaim (l : Lookup) (d : Day) (c : Claim) : String := sentence l c ++ when l d c

end Statement

end AuditCore
