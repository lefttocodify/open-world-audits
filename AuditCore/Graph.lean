/-!
# Loops in a graph

The strongly connected components of a directed graph, by Tarjan's algorithm, written with an
explicit stack so that a country's whole graph of references, with a million provisions or more,
does not exhaust the call stack. The depth measure reads loops of references from them.
-/

namespace AuditCore

namespace Graph

/-- The strongly connected components of the graph whose nodes are `0` to `succ.size - 1` and
whose edges go from each node `u` to each node in `succ[u]`. Returns the component of each node,
and how many components there are. Components are numbered in the order Tarjan's algorithm
completes them, so a component's number is greater than the number of every other component it
reaches. An edge to a node that does not exist is ignored. -/
def components (succ : Array (Array Nat)) : Array Nat × Nat := Id.run do
  let n := succ.size
  -- `order[u]` is 0 while `u` is unvisited, and one more than its visiting order after.
  let mut order : Array Nat := Array.replicate n 0
  let mut low : Array Nat := Array.replicate n 0
  let mut onStack : Array Bool := Array.replicate n false
  let mut stack : Array Nat := #[]
  let mut comp : Array Nat := Array.replicate n 0
  let mut next := 1
  let mut count := 0
  for root in [0:n] do
    if order[root]! != 0 then continue
    order := order.set! root next
    low := low.set! root next
    next := next + 1
    stack := stack.push root
    onStack := onStack.set! root true
    -- Each frame is a node and the position of the next edge to follow from it.
    let mut frames : Array (Nat × Nat) := #[(root, 0)]
    while !frames.isEmpty do
      let (u, pos) := frames.back!
      let edges := succ[u]!
      if pos < edges.size then
        frames := frames.set! (frames.size - 1) (u, pos + 1)
        let w := edges[pos]!
        if w ≥ n then continue
        if order[w]! == 0 then
          order := order.set! w next
          low := low.set! w next
          next := next + 1
          stack := stack.push w
          onStack := onStack.set! w true
          frames := frames.push (w, 0)
        else if onStack[w]! then
          low := low.set! u (min low[u]! order[w]!)
      else
        frames := frames.pop
        if let some (parent, _) := frames.back? then
          low := low.set! parent (min low[parent]! low[u]!)
        if low[u]! == order[u]! then
          let mut done := false
          while !done do
            let w := stack.back!
            stack := stack.pop
            onStack := onStack.set! w false
            comp := comp.set! w count
            done := w == u
          count := count + 1
  return (comp, count)

end Graph

end AuditCore
