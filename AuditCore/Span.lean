import AuditCore.Model

/-!
# Spans of days

When a norm and each version of its provisions are in force, as the model's dates say. Every
check that speaks of time, such as "a provision in force cites a repealed norm", is stated with
these spans.

The functions here return `Bool`, so the kernel can evaluate them when it checks a finding's
theorem, and compiled code can run them over a whole collection.

How a span is read:

- A norm is in force from the day it came into force, or, where the publisher gives no such day,
  the day it was published; up to the day it ended. A norm that the publisher marks as repealed,
  annulled or spent without the day it ended has no day in force here, since the data does not
  say when it stopped.
- A version is in force from its start up to the start of the version that replaces it, within
  the days its norm is in force, and before the day the publisher stops showing the provision.
- The raw span of a version ignores its norm and the provision's expiry: it is the days the
  order of versions alone gives it.
- A stretch is the days one repeal of a provision lasts: from the wording that records it, past
  every wording that follows and records a repeal too, up to the wording that gives the
  provision a text again. It ignores the provision's norm and its expiry, as a raw span does.
-/

namespace AuditCore

/-- The days from `start`, up to but not including `stop`; with no `stop`, every day from `start`
on. A span whose `stop` is not after its `start` holds no day. -/
structure Span where
  /-- The first day. -/
  start : Day
  /-- The first day after the span, if it ends. -/
  stop : Option Day
  deriving DecidableEq, Repr, Inhabited

namespace Span

/-- Every day from `d` on. -/
def from' (d : Day) : Span := ⟨d, none⟩

/-- Whether the span holds at least one day. -/
def nonempty (s : Span) : Bool :=
  match s.stop with
  | none => true
  | some e => s.start.ymd < e.ymd

/-- Whether the span holds the day `d`. -/
def contains (s : Span) (d : Day) : Bool :=
  s.start.ymd ≤ d.ymd &&
    match s.stop with
    | none => true
    | some e => d.ymd < e.ymd

/-- The days two spans share. -/
def inter (a b : Span) : Span :=
  let stop : Option Day :=
    match a.stop, b.stop with
    | none, s => s
    | s, none => s
    | some x, some y => some (Day.earlier x y)
  ⟨Day.later a.start b.start, stop⟩

/-- Whether two spans share at least one day. -/
def overlaps (a b : Span) : Bool := (inter a b).nonempty

end Span

namespace Norm

/-- The day from which the publisher marks the norm as repealed or annulled, if it does and gives
the day. -/
def endedOn (n : Norm) : Option Day :=
  match n.status with
  | .repealed | .annulled => n.ended
  | _ => none

/-- The days the norm is in force, as its data says: see the module comment. -/
def span (n : Norm) : Span :=
  let start := ((n.inForceFrom <|> n.published).getD ⟨0⟩)
  match n.ended with
  | some e => ⟨start, some e⟩
  | none =>
    match n.status with
    | .inForce | .notYetInForce => Span.from' start
    | .repealed | .annulled | .spent => ⟨start, some start⟩

end Norm

namespace Article

/-- The raw span of the `j`th version: from its start up to the start of the next version. -/
def rawSpan (a : Article) (j : Nat) : Option Span :=
  match a.versions[j]? with
  | none => none
  | some v => some ⟨v.start, (a.versions[j + 1]?).map (·.start)⟩

/-- Whether the `j`th version opens a stretch: it is the first, or the one before it is a text.
Only for a version that is a notice of repeal does this say anything. -/
def opensStretch (a : Article) : Nat → Bool
  | 0 => true
  | j + 1 =>
    match a.versions[j]? with
    | some v => v.notice.isNone
    | none => false

/-- The day the first of these versions that is a text, and no notice of repeal, starts. -/
def restoredOn : List Version → Option Day
  | [] => none
  | v :: rest => if v.notice.isNone then some v.start else restoredOn rest

/-- The stretch the `j`th version opens: from its start up to the start of the first later version
that is a text, with every notice of repeal between them. -/
def stretch (a : Article) (j : Nat) : Option Span :=
  match a.versions[j]? with
  | none => none
  | some v => some ⟨v.start, restoredOn (a.versions.drop (j + 1))⟩

end Article

namespace Norm

/-- The days the `j`th version of the article `a` of the norm is in force: its raw span, within
the norm's span, before the day the provision expires. -/
def versionSpan (n : Norm) (a : Article) (j : Nat) : Option Span :=
  match a.rawSpan j with
  | none => none
  | some s =>
    let s := s.inter n.span
    match a.expires with
    | none => some s
    | some x => some (s.inter ⟨⟨0⟩, some x⟩)

end Norm

end AuditCore
