import AuditCore.Model
import Std.Data.HashMap

/-!
# Finding norms and numbers

A collection indexed for the checks: each norm by its id, and in each norm, the versions that
carry each number. A check over a whole country then finds a cited norm, or the provisions that
carry a cited number, without searching every norm and every provision.
-/

namespace AuditCore

/-- A collection, with its norms indexed by id and their numbers indexed by norm. -/
structure Lookup where
  /-- The norms, in the collection's order. -/
  norms : Array Norm
  /-- The place of each norm in `norms`, by its id. -/
  places : Std.HashMap String Nat
  /-- For the norm at each place, the versions that carry each number: pairs of the index of a
  provision in `Norm.articles` and of a version in `Article.versions`, in the publisher's order. -/
  carriers : Array (Std.HashMap String (Array (Nat × Nat)))

namespace Lookup

/-- The versions of the norm's provisions that carry each number. -/
def numbersOf (n : Norm) : Std.HashMap String (Array (Nat × Nat)) := Id.run do
  let mut table : Std.HashMap String (Array (Nat × Nat)) := {}
  for (a, i) in n.articles.zipIdx do
    for (v, j) in a.versions.zipIdx do
      for number in v.numbers do
        table := table.insert number ((table.getD number #[]).push (i, j))
  return table

/-- Index a collection. Were two norms to share an id, the first would be kept. -/
def of (c : Collection) : Lookup := Id.run do
  let norms := c.toArray
  let mut places : Std.HashMap String Nat := {}
  for (n, place) in c.zipIdx do
    places := places.insertIfNew n.id place
  return { norms, places, carriers := norms.map numbersOf }

/-- The place of the norm with id `id`, if the collection holds it. -/
def place? (l : Lookup) (id : String) : Option Nat := l.places[id]?

/-- The norm with id `id`, if the collection holds it. -/
def find? (l : Lookup) (id : String) : Option Norm := (l.place? id).bind (l.norms[·]?)

/-- The versions of the norm at `place` that carry the number `number`. -/
def carrying (l : Lookup) (place : Nat) (number : String) : Array (Nat × Nat) :=
  match l.carriers[place]? with
  | some table => table.getD number #[]
  | none => #[]

end Lookup

end AuditCore
