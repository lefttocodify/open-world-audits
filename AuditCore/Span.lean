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
- The timing of a span on a day says whether the day is one of the span's, comes after them all,
  or comes before them all. For a span that holds a day, exactly one of the three is so, which
  the theorems `timing_current`, `timing_past` and `timing_future` prove.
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

/-- How the days on which something holds lie beside one day, such as the day of a run. -/
inductive Timing where
  /-- The day is one of them. -/
  | current
  /-- The last of them is before the day. -/
  | past
  /-- The first of them is after the day. -/
  | future
  deriving DecidableEq, Repr, Inhabited

/-- The timing's name in contract 4. -/
def Timing.name : Timing → String
  | .current => "current"
  | .past => "past"
  | .future => "future"

namespace Span

/-- How the days of the span lie beside the day `d`. -/
def timing (s : Span) (d : Day) : Timing :=
  if d.ymd < s.start.ymd then .future
  else
    match s.stop with
    | none => .current
    | some e => if d.ymd < e.ymd then .current else .past

/-- The timing is `current` when `d` is one of the span's days. -/
theorem timing_current (s : Span) (d : Day) : s.timing d = .current ↔ s.contains d = true := by
  rcases s with ⟨a, _ | e⟩ <;> simp only [timing, contains] <;> split <;> simp <;>
    first | omega | (split <;> simp <;> omega)

/-- For a span that holds a day, the timing is `past` when every day of it is before `d`. -/
theorem timing_past (s : Span) (d : Day) (some_day : s.nonempty = true) :
    s.timing d = .past ↔ ∀ x, s.contains x = true → x.ymd < d.ymd := by
  rcases s with ⟨a, _ | e⟩ <;> simp only [timing, contains, nonempty, decide_eq_true_eq] at *
  · constructor
    · intro t; split at t <;> simp at t
    · intro all
      have far := all ⟨a.ymd + d.ymd⟩
      simp at far
      omega
  · constructor
    · intro t x hx
      simp at hx
      repeat' split at t
      all_goals first | omega | simp at t
    · intro all
      have last := all ⟨e.ymd - 1⟩
      simp at last
      rw [ite_eq_right (by omega), ite_eq_right (by omega)]

/-- For a span that holds a day, the timing is `future` when every day of it is after `d`. -/
theorem timing_future (s : Span) (d : Day) (some_day : s.nonempty = true) :
    s.timing d = .future ↔ ∀ x, s.contains x = true → d.ymd < x.ymd := by
  rcases s with ⟨a, _ | e⟩ <;> simp only [timing, contains, nonempty, decide_eq_true_eq] at *
  all_goals
    constructor
    · intro t x hx
      simp at hx
      repeat' split at t
      all_goals first | omega | simp at t
    · intro all
      have first := all a
      simp at first
      rw [ite_eq_left (by omega)]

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
