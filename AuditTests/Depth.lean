import AuditCore.Checks
import AuditTests.World

/-!
# Tests of the depth measure

The measure of each norm of the invented world, by contract 4's rules: a loop counts as one step,
a reference to a whole norm, to a number no provision carries, or to text outside the collection
ends the chain, and a provision's reference to itself is not followed.
-/

namespace AuditTests.Depth

open AuditCore

#guard Checks.referenceChainDepth (Lookup.of World.collection) == #[
  { norm := "ZZ-T-1", provisions := 11, referencesMade := 9, referencesReceived := 0, depth := 3
    deepest := some "alpha/10", inLoops := 2 },
  { norm := "ZZ-T-2", provisions := 2, referencesMade := 0, referencesReceived := 5, depth := 0
    deepest := none, inLoops := 0 },
  { norm := "ZZ-T-3", provisions := 0, referencesMade := 0, referencesReceived := 0, depth := 0
    deepest := none, inLoops := 0 },
  { norm := "ZZ-T-4", provisions := 4, referencesMade := 1, referencesReceived := 0, depth := 1
    deepest := some "delta/4", inLoops := 0 },
  { norm := "ZZ-T-5", provisions := 1, referencesMade := 2, referencesReceived := 0, depth := 1
    deepest := some "epsilon/1", inLoops := 0 }]

-- A chain 0 → 1 → 2 and a loop 3 ⇄ 4 that reaches 0: the chain completes first, sinks first.
#guard Graph.components #[#[1], #[2], #[], #[4], #[3, 0]] == (#[2, 1, 0, 3, 3], 4)

-- A self-loop is its own component, and an edge to a missing node is ignored.
#guard Graph.components #[#[0, 7]] == (#[0], 1)

end AuditTests.Depth
