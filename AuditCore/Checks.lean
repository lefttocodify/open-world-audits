import AuditCore.Candidate
import AuditCore.Graph

/-!
# The checks

One function for each launch check, under its id in contract 4, run as compiled Lean over a
whole collection. A fault check returns candidates; the measure returns one `Measure` for each
norm. Running a check is evaluation, not proof: each candidate's claim is then restated as a
theorem over only the norms it involves, and the kernel checks that theorem.

What each check decides, in the model's terms (`AuditCore.Span` says when a norm or a version is
in force, and `AuditCore.Facts` states each kind of finding exactly):

- `reference-to-repealed`. (1) The publisher records that a norm cites another norm, which it
  marks as repealed or annulled from a day on which the citing norm is still in force: the two
  norms as a whole, resting on the publisher's data. (2) A wording of a provision, in force on
  some day from the day the cited norm is repealed or annulled, cites that norm as a whole, or a
  number that one of its provisions carries. (3) A wording cites a number that a provision
  carries in a wording which only records that the provision is repealed, annulled or left
  without content, and the citing wording is in force on some day before the provision has a
  text again. There is one finding for each stretch of such days, about the notice that opens
  it: notices that follow one another with no text between them are one stretch, and a provision
  restored and repealed again has two. A norm that is spent is not repealed. (2) and (3) rest on
  the parser's reading. A reference within one norm counts. A reference that is the
  repeal or the amendment itself makes no finding: one from a norm that the publisher records as
  repealing the cited norm, one to a wording that the citing norm made, and one to a stretch
  that such a wording opens.
- `reference-to-nothing`. A wording, in force on at least one day, cites a number of a norm in the
  collection, and no provision of that norm carries the number in any wording that holds on a
  day the citing wording is in force. This covers a number the norm never had, and one cited
  while the provision did not exist: before it was made, or after it was renumbered. A
  reference to a norm as a whole, or to a norm outside the collection, can point to nothing the
  collection shows, and makes no finding.
- `impossible-dates`. A norm ends before it comes into force; a version is followed by one that
  comes into force before it; a version comes into force after its provision expires; or a norm
  that amends or repeals another, by the publisher's relations or as the maker of one of the
  other's versions, is published before the norm it amends. All rest on the publisher's data.
- `duplicate-numbering`. On some day, two or more provisions of one norm each have a wording in
  force that carries the same number and is not a notice of repeal. One finding for each set of
  provisions, dated the first day the set holds; the version of every text is that day.
- `reference-chain-depth`, the measure, follows contract 4's rules over each provision's last
  wording: see `referenceChainDepth`.
-/

namespace AuditCore

namespace Checks

/-- Whether the publisher records that the norm `a` repeals the norm with id `b`. -/
def repeals (a : Norm) (b : String) : Bool :=
  a.relations.any fun r => r.kind == .repeals && r.norm == b

/-- The candidate a reference makes when it cites a provision of `b` that a notice of repeal
holds, or a provision of `b` while `b` is repealed: case (3), then case (2), of
`reference-to-repealed`. A wording that `a` made itself is left out. -/
def citedProvisionFindings (l : Lookup) (a : Norm) (art : Article) (v : Version) (cs : Span)
    (i j k : Nat) (b : Norm) (place : Nat) (n : String) : Array Candidate := Id.run do
  let citing := Text.ofArticle .citing a art v.start
  let mut out := #[]
  let carriers := l.carrying place n
  -- Case (3): each stretch of a provision, by the notice that opens it.
  for (lq, m) in carriers do
    let some qa := b.articles[lq]? | continue
    let some w := qa.versions[m]? | continue
    let some gone := qa.stretch m | continue
    let some notice := w.notice | continue
    if w.madeBy == a.id then continue
    if qa.opensStretch m && gone.overlaps cs then
      out := out.push
        { check := .referenceToRepealed, restsOn := .parsedText
          texts := [citing, Text.ofArticle .cited b qa w.start]
          claim := .citesRepealedProvision a.id b.id art.id v.start n qa.id w.start notice
            i j k lq m }
  -- Case (2): the last wording of each provision that holds while the citing wording does.
  if let some since := b.endedOn then
    if cs.overlaps (Span.from' since) && !repeals a b.id then
      let mut last : Array (Nat × Nat) := #[]
      for (lq, m) in carriers do
        let some ws := b.articles[lq]? >>= (·.rawSpan m) | continue
        if ws.overlaps cs then
          last := match last.findIdx? (·.1 == lq) with
            | some x => last.set! x (lq, m)
            | none => last.push (lq, m)
      for (lq, m) in last do
        let some qa := b.articles[lq]? | continue
        let some w := qa.versions[m]? | continue
        if w.madeBy == a.id then continue
        out := out.push
          { check := .referenceToRepealed, restsOn := .parsedText
            texts := [citing, Text.ofArticle .cited b qa w.start]
            claim := .citesProvisionOfRepealedNorm a.id b.id art.id v.start n qa.id w.start since
              i j k lq m }
  return out

/-- `reference-to-repealed`: see the module comment. -/
def referenceToRepealed (l : Lookup) : Array Candidate := Id.run do
  let mut out := #[]
  for a in l.norms do
    for (r, k) in a.relations.zipIdx do
      if r.kind != .cites then continue
      let some b := l.find? r.norm | continue
      let some since := b.endedOn | continue
      if a.span.overlaps (Span.from' since) && !repeals a b.id then
        out := out.push
          { check := .referenceToRepealed, restsOn := .publisherData
            texts := [Text.ofNorm .citing a, Text.ofNorm .cited b]
            claim := .citesRepealedNorm a.id b.id since k }
    for (art, i) in a.articles.zipIdx do
      for (v, j) in art.versions.zipIdx do
        let some cs := a.versionSpan art j | continue
        if v.notice.isSome || !cs.nonempty then continue
        for (t, k) in v.refs.zipIdx do
          match t with
          | .outside => pure ()
          | .norm bid =>
            let some b := l.find? bid | continue
            let some since := b.endedOn | continue
            if cs.overlaps (Span.from' since) && !repeals a b.id then
              out := out.push
                { check := .referenceToRepealed, restsOn := .parsedText
                  texts := [Text.ofArticle .citing a art v.start, Text.ofNorm .cited b]
                  claim := .provisionCitesRepealedNorm a.id b.id art.id v.start since i j k }
          | .provision bid n =>
            let some place := l.place? bid | continue
            let some b := l.norms[place]? | continue
            out := out ++ citedProvisionFindings l a art v cs i j k b place n
  return Candidate.dedupe out

/-- `reference-to-nothing`: see the module comment. -/
def referenceToNothing (l : Lookup) : Array Candidate := Id.run do
  let mut out := #[]
  for a in l.norms do
    for (art, i) in a.articles.zipIdx do
      for (v, j) in art.versions.zipIdx do
        let some cs := a.versionSpan art j | continue
        if v.notice.isSome || !cs.nonempty then continue
        for (t, k) in v.refs.zipIdx do
          let .provision bid n := t | continue
          let some place := l.place? bid | continue
          let some b := l.norms[place]? | continue
          let held := (l.carrying place n).any fun (lq, m) =>
            match b.articles[lq]? >>= (·.rawSpan m) with
            | some ws => ws.overlaps cs
            | none => false
          if !held then
            out := out.push
              { check := .referenceToNothing, restsOn := .parsedText
                texts := [Text.ofArticle .citing a art v.start,
                  Text.missing .cited b (b.slug ++ "/" ++ n)]
                claim := .citesMissingProvision a.id b.id art.id v.start n i j k }
  return Candidate.dedupe out

/-- `impossible-dates`: see the module comment. -/
def impossibleDates (l : Lookup) : Array Candidate := Id.run do
  let mut out := #[]
  for a in l.norms do
    if let (some from', some ended) := (a.inForceFrom, a.ended) then
      if ended.ymd < from'.ymd then
        out := out.push
          { check := .impossibleDates, restsOn := .publisherData, texts := [Text.ofNorm .dated a]
            claim := .normEndsBeforeItStarts a.id from' ended }
    for (art, i) in a.articles.zipIdx do
      for (v, j) in art.versions.zipIdx do
        if let some w := art.versions[j + 1]? then
          if w.start.ymd < v.start.ymd then
            out := out.push
              { check := .impossibleDates, restsOn := .publisherData
                texts := [Text.ofArticle .dated a art v.start]
                claim := .versionEndsBeforeItStarts a.id art.id v.start w.start i j }
        if let some expiry := art.expires then
          if expiry.ymd < v.start.ymd then
            out := out.push
              { check := .impossibleDates, restsOn := .publisherData
                texts := [Text.ofArticle .dated a art v.start]
                claim := .expiresBeforeVersion a.id art.id v.start expiry i j }
  -- An amendment published before the norm it amends, by the amending norm's relations first.
  let amendment (c a : Norm) (claim : Day → Day → Claim) : Option Candidate :=
    match c.published, a.published with
    | some cdate, some adate =>
      if c.id != a.id && cdate.ymd < adate.ymd then
        some { check := .impossibleDates, restsOn := .publisherData
               texts := [Text.ofNorm .amending c, Text.ofNorm .amended a]
               claim := claim cdate adate }
      else none
    | _, _ => none
  for c in l.norms do
    for (r, k) in c.relations.zipIdx do
      if r.kind == .cites then continue
      let some a := l.find? r.norm | continue
      if let some found := amendment c a (.amendsBeforeItExistsByRelation c.id a.id · · k) then
        out := out.push found
  for a in l.norms do
    for (art, i) in a.articles.zipIdx do
      for (v, j) in art.versions.zipIdx do
        if v.madeBy == a.id then continue
        let some c := l.find? v.madeBy | continue
        if let some found := amendment c a (.amendsBeforeItExistsByVersion c.id a.id · · i j) then
          out := out.push found
  return Candidate.dedupe out

/-- The findings of `duplicate-numbering` for the number `n` of the norm `a`, given the versions
that carry it, each with its days in force. -/
def sharedNumberFindings (a : Norm) (n : String) (held : Array (Nat × Nat × Span)) :
    Array Candidate := Id.run do
  let mut bounds : Array Nat := #[]
  for (_, _, s) in held do
    bounds := bounds.push s.start.ymd
    if let some e := s.stop then bounds := bounds.push e.ymd
  let days := (bounds.qsort (· < ·)).toList.eraseDups
  let mut out := #[]
  let mut before : List Nat := []
  for ymd in days do
    let d : Day := ⟨ymd⟩
    -- The versions in force on `d`, the first for each provision, in the publisher's order. Only
    -- versions whose dates are out of order can hold on the same day as another of their own.
    let mut now : List (Nat × Nat) := []
    for (i, j, s) in held do
      if s.contains d && !(now.any (·.1 == i)) then now := now ++ [(i, j)]
    let provisions := now.map (·.1)
    if provisions.length ≥ 2 && provisions != before then
      let arts := now.filterMap fun (i, _) => a.articles[i]?
      out := out.push
        { check := .duplicateNumbering, restsOn := .parsedText
          texts := arts.map fun art => Text.ofArticle .numbered a art d
          claim := .sharedNumber a.id n d (arts.map (·.id)) now }
    before := provisions
  return out

/-- `duplicate-numbering`: see the module comment. -/
def duplicateNumbering (l : Lookup) : Array Candidate := Id.run do
  let mut out := #[]
  for (a, place) in l.norms.toList.zipIdx do
    let table := (l.carriers[place]?).getD {}
    let numbers := (table.keys.toArray.qsort (· < ·))
    for n in numbers do
      let mut held : Array (Nat × Nat × Span) := #[]
      for (i, j) in table.getD n #[] do
        let some art := a.articles[i]? | continue
        let some v := art.versions[j]? | continue
        let some s := a.versionSpan art j | continue
        if v.notice.isNone && s.nonempty then
          held := held.push (i, j, s)
      if (held.map (·.1)).toList.eraseDups.length ≥ 2 then
        out := out ++ sharedNumberFindings a n held
  return Candidate.dedupe out

/-- The four fault checks, in the order of contract 4's table, each with what it returns. -/
def faults (l : Lookup) : List (Fault × Array Candidate) :=
  Fault.all.map fun f => (f, match f with
    | .referenceToRepealed => referenceToRepealed l
    | .referenceToNothing => referenceToNothing l
    | .impossibleDates => impossibleDates l
    | .duplicateNumbering => duplicateNumbering l)

/-- `reference-chain-depth`: the measures of each norm, in the collection's order.

Each provision is read in its last wording, the one the publisher shows last. A wording that
only records a repeal cites nothing. A reference to a number of a norm in the collection leads to
each provision of that norm whose last wording carries the number; one to a provision of itself
is not followed. A reference to a norm as a whole, to text outside the collection, or to a number
that no provision's last wording carries, is one step that ends the chain. A provision that
cites nothing has depth 0. Otherwise its depth is the greatest over its references of one step
plus the depth of the provision reached, or one step for a reference that ends the chain. The
provisions of a loop share one depth: one for the loop, plus the greatest such value over the
references they make out of it. -/
def referenceChainDepth (l : Lookup) : Array Measure := Id.run do
  -- Number every provision of the collection: `offsets[p]` is the node of the first provision of
  -- the norm at place `p`.
  let mut offsets : Array Nat := #[]
  let mut total := 0
  for a in l.norms do
    offsets := offsets.push total
    total := total + a.articles.length
  let mut succ : Array (Array Nat) := Array.replicate total #[]
  let mut ends : Array Bool := Array.replicate total false
  let mut made : Array Nat := Array.replicate l.norms.size 0
  let mut received : Array Nat := Array.replicate l.norms.size 0
  for (a, place) in l.norms.toList.zipIdx do
    for (art, i) in a.articles.zipIdx do
      let u := offsets[place]! + i
      let some v := art.versions.getLast? | continue
      if v.notice.isSome then continue
      made := made.modify place (· + v.refs.length)
      for t in v.refs do
        match t with
        | .outside => ends := ends.set! u true
        | .norm bid =>
          ends := ends.set! u true
          if let some p := l.place? bid then
            if p != place then received := received.modify p (· + 1)
        | .provision bid n =>
          let some p := l.place? bid | ends := ends.set! u true
          if p != place then received := received.modify p (· + 1)
          let some b := l.norms[p]? | continue
          let targets := (l.carrying p n).filter fun (lq, m) =>
            (b.articles[lq]?.map (·.versions.length == m + 1)).getD false
          if targets.isEmpty then
            ends := ends.set! u true
          for (lq, _) in targets do
            let w := offsets[p]! + lq
            if w != u then succ := succ.modify u (·.push w)
  let (comp, count) := Graph.components succ
  let mut members : Array (Array Nat) := Array.replicate count #[]
  for u in [0:total] do
    members := members.modify comp[u]! (·.push u)
  let mut depth : Array Nat := Array.replicate total 0
  -- A component's number is greater than those of the components it reaches, so the depths of
  -- the provisions it cites outside it are known when it is reached.
  for c in [0:count] do
    let nodes := members[c]!
    let mut outward := 0
    for u in nodes do
      if ends[u]! then outward := max outward 1
      for w in succ[u]! do
        if comp[w]! != c then outward := max outward (1 + depth[w]!)
    let d := if nodes.size ≥ 2 then 1 + outward else outward
    for u in nodes do
      depth := depth.set! u d
  let mut out := #[]
  for (a, place) in l.norms.toList.zipIdx do
    let mut best := 0
    let mut deepest : Option String := none
    let mut inLoops := 0
    for (art, i) in a.articles.zipIdx do
      let u := offsets[place]! + i
      if members[comp[u]!]!.size ≥ 2 then inLoops := inLoops + 1
      let d := depth[u]!
      if d > best then
        best := d
        deepest := some art.id
      else if d == best && d > 0 then
        if let some x := deepest then
          if art.id < x then deepest := some art.id
    out := out.push
      { norm := a.id, provisions := a.articles.length, referencesMade := made[place]!
        referencesReceived := received[place]!, depth := best, deepest, inLoops }
  return out

end Checks

end AuditCore
