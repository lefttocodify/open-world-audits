/-!
# The structural model

The types every country's data is written in. A parser reads the raw copy of one norm and writes
one Lean file that defines a `Norm`: its status and dates, the relations the publisher records to
other norms, and its provisions (`Article`), each with its versions (`Version`), the numbers each
version carries and the references it makes (`Target`).

The model holds structure only, never the text of a law: identifiers, numbers, dates, and what the
publisher's data or the parser's reading of the text says about them. It holds what the five
launch checks read, and where the text is held, for the files a run publishes; nothing more.

Each fact records where it comes from by its place in the model. The status, dates and relations
of a norm, and the dates, makers and expiry of each version, are the publisher's data. The numbers
a version carries, the references it makes and whether it is a notice of repeal are the parser's
reading of the text.
-/

namespace AuditCore

/-- A calendar day, written as the number `yyyymmdd`: 1 January 2026 is `⟨20260101⟩`. Days
compare as these numbers do, which orders real dates correctly. -/
structure Day where
  /-- The day as the number `yyyymmdd`. -/
  ymd : Nat
  deriving DecidableEq, Repr, Inhabited, Hashable

namespace Day

instance : LT Day := ⟨fun a b => a.ymd < b.ymd⟩
instance : LE Day := ⟨fun a b => a.ymd ≤ b.ymd⟩
instance (a b : Day) : Decidable (a < b) := Nat.decLt a.ymd b.ymd
instance (a b : Day) : Decidable (a ≤ b) := Nat.decLe a.ymd b.ymd

/-- The later of two days. -/
def later (a b : Day) : Day := if a.ymd ≤ b.ymd then b else a

/-- The earlier of two days. -/
def earlier (a b : Day) : Day := if a.ymd ≤ b.ymd then a else b

/-- The day as `YYYY-MM-DD`. -/
def iso (d : Day) : String :=
  let pad (n width : Nat) : String :=
    let s := toString n
    String.ofList (List.replicate (width - s.length) '0') ++ s
  s!"{pad (d.ymd / 10000) 4}-{pad (d.ymd / 100 % 100) 2}-{pad (d.ymd % 100) 2}"

/-- How many days the month `m` of the year `y` has. -/
def monthLength (y m : Nat) : Nat :=
  if m == 2 then if y % 4 == 0 && (y % 100 != 0 || y % 400 == 0) then 29 else 28
  else if m == 4 || m == 6 || m == 9 || m == 11 then 30 else 31

/-- The day that `YYYY-MM-DD` writes, if it is one. -/
def ofIso (s : String) : Option Day := do
  let [y, m, d] ← (s.splitOn "-").mapM (·.toNat?) | none
  let day : Day := ⟨y * 10000 + m * 100 + d⟩
  if 1 ≤ m && m ≤ 12 && 1 ≤ d && d ≤ monthLength y m && day.iso == s then some day else none

/-- The day before `d`, in the calendar. -/
def previous (d : Day) : Day :=
  let (y, m) := (d.ymd / 10000, d.ymd / 100 % 100)
  if d.ymd % 100 > 1 then ⟨d.ymd - 1⟩
  else if m > 1 then ⟨y * 10000 + (m - 1) * 100 + monthLength y (m - 1)⟩
  else ⟨(y - 1) * 10000 + 1231⟩

end Day

/-- A norm's status, as its publisher states it, on the scale the text mirror uses. -/
inductive Status where
  /-- In force. -/
  | inForce
  /-- Repealed by another norm. -/
  | repealed
  /-- Annulled, struck down by a court. -/
  | annulled
  /-- Spent: its effect is exhausted. -/
  | spent
  /-- Published, but not in force yet. -/
  | notYetInForce
  deriving DecidableEq, Repr, Inhabited

/-- What a norm does to another norm, as the publisher's data says. Only the kinds the checks
read are kept. -/
inductive RelationKind where
  /-- The norm cites the other norm. -/
  | cites
  /-- The norm amends the other norm. -/
  | amends
  /-- The norm repeals the other norm, in whole or in part. -/
  | repeals
  deriving DecidableEq, Repr, Inhabited

/-- One relation the publisher records from a norm to another norm, named by its id. -/
structure Relation where
  /-- What the norm does to the other norm. -/
  kind : RelationKind
  /-- The other norm's id. -/
  norm : String
  deriving DecidableEq, Repr, Inhabited

/-- What a reference in the text points at, as the parser read it. -/
inductive Target where
  /-- A norm as a whole, by its id. -/
  | norm (id : String)
  /-- The provision of a norm that carries a number, such as `5` or `articulo-5`. A text cites
  a provision by its number, so the parser records the number, and the checks look for the
  provisions of the cited norm that carry it. -/
  | provision (norm : String) (number : String)
  /-- Text the parser could not tie to a norm. -/
  | outside
  deriving DecidableEq, Repr, Inhabited

/-- What a version says when its whole text only records that the provision has lost its
content, as the parser read it. -/
inductive Notice where
  /-- The provision is repealed. -/
  | repealed
  /-- The provision is annulled. -/
  | annulled
  /-- The provision is left without content. -/
  | emptied
  deriving DecidableEq, Repr, Inhabited

/-- One version of a provision: one wording, from the day it came into force. -/
structure Version where
  /-- The day this wording came into force, as the publisher dates it. -/
  start : Day
  /-- The id of the norm whose text made this wording, as the publisher records it: the
  provision's own norm for its first wording. -/
  madeBy : String
  /-- The numbers the wording carries in its heading, as the parser read them, such as `["5"]`,
  or the numbers of a range, `["5", "6", "7"]`. -/
  numbers : List String
  /-- The references the wording makes, as the parser read them, in the order of the text. -/
  refs : List Target
  /-- Whether the wording only records that the provision is repealed, annulled or left without
  content, as the parser read it. -/
  notice : Option Notice
  deriving Repr, Inhabited

/-- A provision of a norm, such as an article or a section, with its versions. -/
structure Article where
  /-- The provision id, as contract 1 of the text mirror defines it, such as `wage-act/3`. -/
  id : String
  /-- The provision's anchor on its norm's official page, where the publisher gives one. -/
  anchor : Option String
  /-- The day from which the publisher no longer shows the provision, where it gives one. -/
  expires : Option Day
  /-- Its versions, in order: each one replaces the one before it. -/
  versions : List Version
  deriving Repr, Inhabited

/-- Where a norm's text is held: what the files a run publishes say about each text. -/
structure Source where
  /-- The SHA-256 of the raw copy the parser read, as 64 lowercase hexadecimal characters. -/
  rawSha256 : String
  /-- The norm's official page. -/
  url : String
  /-- The language of the text, as a BCP 47 tag. -/
  language : String
  /-- `false` when the publisher marks the text as informative, not authentic. -/
  authentic : Bool
  deriving Repr, Inhabited

/-- One norm of a collection, as the parser read its raw copy. -/
structure Norm where
  /-- The jurisdiction whose collection the norm belongs to, such as `ZZ`. -/
  jurisdiction : String
  /-- The norm's id, as its publisher gives it, such as `ZZ-A-2025-7`. -/
  id : String
  /-- The first level of the ids of its provisions, such as `wage-act`. When a reference cites a
  number that no provision of the norm carries, the provision it names is `slug/number`. -/
  slug : String
  /-- The norm's status, as the publisher states it. -/
  status : Status
  /-- The day the norm was published, where the publisher gives one. -/
  published : Option Day
  /-- The day the norm came into force, where the publisher gives one. -/
  inForceFrom : Option Day
  /-- The day the norm stopped being in force, where the publisher gives one. -/
  ended : Option Day
  /-- The relations the publisher records from this norm to other norms. -/
  relations : List Relation
  /-- The norm's provisions, in the publisher's order. -/
  articles : List Article
  /-- Where the norm's text is held. -/
  source : Source
  deriving Repr, Inhabited

/-- A collection: every norm of one jurisdiction that the parser read. -/
abbrev Collection := List Norm

end AuditCore
