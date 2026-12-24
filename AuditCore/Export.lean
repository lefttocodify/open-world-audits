import AuditCore.Checks
import AuditCore.Json
import AuditCore.Sha256
import AuditCore.Statement

/-!
# The export

The three files an audit run publishes: `audit-summary.json`, `faults.jsonl` and
`complexity.json`. Their shapes are contract 4, defined in `schemas/` and explained in
`schemas/README.md`. Each finding gets its id from its check and texts, as the contract sets out,
its statement from `AuditCore.Statement`, the name of the theorem that restates it, and the
review recorded against its id, if there is one.

A finding that something cited is repealed also says whether it holds on the day of the run: see
`Claim.timing`. The id depends on neither the day nor that value, so a review stays with its
finding whatever the day of the run.

A country may hold a check back, with a reason. The check still runs, and its findings are still
proved, but `faults.jsonl` leaves them out: the summary counts them under the check's
`held_back`, with the reason, and every other count in it is of `faults.jsonl`.
-/

namespace AuditCore

namespace Export

/-- The notice every JSON document of a run carries. -/
def notice : String :=
  "Not legal advice, no warranty, and not an official publication. These files describe the \
  structure of published texts as a parser read them. A finding is a structural observation, \
  never a statement that a law is invalid."

/-- The version of `AuditCore`, which a run reports as `run.model_version`. -/
def modelVersion : String := "0.1.0"

/-- What a run read and which code it ran, as contract 4's `run` gives it. -/
structure Run where
  /-- The day the run was made. -/
  date : Day
  /-- The commit of this repository that the run built and ran. -/
  auditCommit : String
  /-- The parser that read the raw copies. -/
  parserName : String
  /-- That parser's version. -/
  parserVersion : String
  /-- The text mirror, as `owner/name`. -/
  textsRepo : String
  /-- The mirror commit the run read. -/
  textsCommit : String
  /-- The SHA-256 of the mirror's manifest at that commit. -/
  manifestSha256 : String
  deriving Repr, Inhabited

/-- What the collection is, as contract 4's `collection` gives it, but for the counts the run
makes itself. -/
structure About where
  /-- One line saying what the collection is. -/
  description : String
  /-- `false` when the publisher marks the collection's texts as informative. -/
  authentic : Bool
  /-- How many norms the mirror's manifest lists in the collection. -/
  norms : Nat
  deriving Repr, Inhabited

/-- A reading that confirmed or withdrew a finding, recorded against its id. -/
structure Review where
  /-- `true` for a confirmation, `false` for a withdrawal. -/
  confirmed : Bool
  /-- The GitHub account that made the review. -/
  account : String
  /-- The second model that read the texts, or `none` for a person. -/
  model : Option String
  /-- When the review was made, in RFC 3339 UTC. -/
  time : String
  /-- What the reader found, in one line. -/
  note : String
  deriving Repr, Inhabited

/-- A finding, as `faults.jsonl` holds it. -/
structure Finding where
  /-- Its id. -/
  id : String
  /-- The candidate it comes from. -/
  candidate : Candidate
  /-- How the days on which it holds lie beside the day of the run; `none` for a check whose
  findings do not say it. -/
  onRunDate : Option Timing
  /-- Its statement. -/
  statement : String
  /-- The full name of the theorem that restates it. -/
  theoremName : String
  /-- The review recorded against its id, if any. -/
  review : Option Review
  deriving Inhabited

/-- The Lean name of the module that holds a norm, from its id: each character that cannot be
in a name becomes `_`, and `N` comes first if the id starts with a digit. The parsers name the
modules they write the same way. -/
def moduleName (id : String) : String :=
  let s := String.ofList (id.toList.map fun c => if c.isAlphanum then c else '_')
  if s.front.isDigit then "N" ++ s else s

/-- The finding id contract 4 defines: the jurisdiction, the check and the first 16 hexadecimal
digits of the SHA-256 of the finding's key. -/
def findingId (jurisdiction : String) (c : Candidate) : String :=
  s!"{jurisdiction}:{c.check.id}:{String.ofList ((Sha256.ofString c.key).toList.take 16)}"

/-- The norm whose module holds a candidate's theorem: the norm of its first text. -/
def home (c : Candidate) : String := (c.texts.head?.map (·.norm)).getD ""

/-- The short name of a finding's theorem: its check and the digits of its id. -/
def theoremShortName (c : Candidate) (id : String) : String :=
  let digits := String.ofList ((id.toList.reverse.take 16).reverse)
  s!"{c.check.id.replace "-" "_"}_{digits}"

/-- The namespace of every theorem about the findings of the country `country`. The theorems
about one norm share a file, but not a namespace: each name ends in the digits of its finding's
id, which keeps the names apart, and short whatever the norm's id. -/
def findingsNamespace (country : String) : String :=
  s!"Countries.{moduleName country}.Findings"

/-- Every finding of a run made on the day `d` over the collection `l` of `jurisdiction`, sorted by
id, each with the review recorded against its id, if any. -/
def findings (jurisdiction : String) (l : Lookup) (d : Day) (reviews : String → Option Review) :
    Array Finding :=
  let all := (Checks.faults l).foldl (fun acc (_, cs) => acc ++ cs) #[]
  let made := all.map fun c =>
    let id := findingId jurisdiction c
    { id, candidate := c, onRunDate := c.claim.timing l d
      statement := Statement.ofClaim l d c.claim
      theoremName := findingsNamespace jurisdiction ++ "." ++ theoremShortName c id
      review := reviews id : Finding }
  made.qsort (·.id < ·.id)

/-- The checks a country holds back, each with the reason it gives. -/
abbrev HeldBack := List (Fault × String)

/-- The findings a run publishes: those of every check the country does not hold back. -/
def published (held : HeldBack) (fs : Array Finding) : Array Finding :=
  fs.filter fun f => (held.lookup f.candidate.check).isNone

/-- A finding's state: `candidate`, `confirmed` or `withdrawn`. -/
def state (f : Finding) : String :=
  match f.review with
  | none => "candidate"
  | some r => if r.confirmed then "confirmed" else "withdrawn"

/-- A text, as contract 4 writes it. -/
def textJson (t : Text) : Json := .obj [
  ("role", .str t.role.name), ("jurisdiction", .str t.jurisdiction), ("norm", .str t.norm),
  ("provision", .opt .str t.provision), ("version", .opt (.str ∘ Day.iso) t.version),
  ("language", .str t.language), ("raw_sha256", .str t.rawSha256),
  ("official_url", .str t.officialUrl), ("authentic", .bool t.authentic)]

/-- A review, as contract 4 writes it. -/
def reviewJson (r : Review) : Json := .obj [
  ("account", .str r.account), ("model", .opt .str r.model), ("at", .str r.time),
  ("note", .str r.note)]

/-- A finding, as one line of `faults.jsonl` writes it. -/
def findingJson (jurisdiction : String) (f : Finding) : Json := .obj [
  ("id", .str f.id), ("jurisdiction", .str jurisdiction), ("check", .str f.candidate.check.id),
  ("rests_on", .str f.candidate.restsOn.name),
  ("on_run_date", .opt (.str ∘ Timing.name) f.onRunDate),
  ("texts", .arr (f.candidate.texts.map textJson)),
  ("statement", .str f.statement), ("theorem", .str f.theoremName), ("state", .str (state f)),
  ("review", .opt reviewJson f.review)]

/-- The run, as both JSON documents write it. -/
def runJson (r : Run) : Json := .obj [
  ("date", .str r.date.iso), ("audit_commit", .str r.auditCommit),
  ("model_version", .str modelVersion),
  ("parser", .obj [("name", .str r.parserName), ("version", .str r.parserVersion)]),
  ("texts", .obj [("repo", .str r.textsRepo), ("commit", .str r.textsCommit),
    ("manifest_sha256", .str r.manifestSha256)])]

/-- The findings counted by state, as the fields `candidate`, `confirmed` and `withdrawn`. -/
def byState (fs : Array Finding) : List (String × Json) :=
  ["candidate", "confirmed", "withdrawn"].map fun s => (s, .num (fs.filter (state · == s)).size)

/-- The findings of a check counted by how they lie beside the day of the run, or `null` for a check
whose findings do not say it. -/
def byRunDate (f : Fault) (fs : Array Finding) : Json :=
  match f with
  | .referenceToRepealed => .obj ([.current, .past, .future].map fun (t : Timing) =>
      (t.name, .num (fs.filter (·.onRunDate == some t)).size))
  | _ => .null

/-- `faults.jsonl`: one finding on each line. -/
def faultsFile (jurisdiction : String) (fs : Array Finding) : String :=
  String.join (fs.toList.map fun f => (findingJson jurisdiction f).compact ++ "\n")

/-- A check's entry in `by_check`: its findings in `faults.jsonl` counted by state and by the day
of the run, then `held_back`, `null` for a check the country publishes, or the reason and the run's
findings of the check counted the same way. -/
def checkJson (held : HeldBack) (fs : Array Finding) (f : Fault) : Json :=
  let mine := fs.filter (·.candidate.check == f)
  let heldBack : Json := match held.lookup f with
    | none => .null
    | some reason => .obj (("reason", .str reason) :: counts mine)
  .obj (("check", .str f.id) :: counts (published held mine) ++ [("held_back", heldBack)])
where
  /-- Findings counted both ways. -/
  counts (fs : Array Finding) : List (String × Json) :=
    byState fs ++ [("on_run_date", byRunDate f fs)]

/-- `audit-summary.json`, for every finding of the run, of which `faults.jsonl` holds those
`published` gives. -/
def summaryFile (jurisdiction : String) (run : Run) (about : About) (l : Lookup)
    (held : HeldBack) (fs : Array Finding) : String :=
  let provisions := l.norms.foldl (fun n a => n + a.articles.length) 0
  let shown := published held fs
  let byCheck := Fault.all.map (checkJson held fs)
  (Json.obj [
    ("schema", .str "audit-summary/2"), ("notice", .str notice),
    ("jurisdiction", .str jurisdiction),
    ("run", runJson run),
    ("collection", .obj [("description", .str about.description),
      ("authentic", .bool about.authentic), ("norms", .num about.norms),
      ("norms_parsed", .num l.norms.size), ("provisions_parsed", .num provisions)]),
    ("findings", .obj [("file", .str "faults.jsonl"), ("schema", .str "finding/2"),
      ("total", .num shown.size), ("by_state", .obj (byState shown)),
      ("by_check", .arr byCheck)]),
    ("measures", .obj [("file", .str "complexity.json"), ("schema", .str "complexity/1"),
      ("checks", .arr [.str referenceChainDepthId])])]).pretty ++ "\n"

/-- A norm's measures, as `complexity.json` writes them. -/
def measureJson (m : Measure) : Json := .obj [
  ("norm", .str m.norm), ("provisions", .num m.provisions),
  ("references_made", .num m.referencesMade), ("references_received", .num m.referencesReceived),
  ("reference_chain_depth", .num m.depth), ("deepest_provision", .opt .str m.deepest),
  ("provisions_in_loops", .num m.inLoops)]

/-- `complexity.json`, with the norms sorted by id. -/
def complexityFile (jurisdiction : String) (run : Run) (ms : Array Measure) : String :=
  let sorted := ms.qsort (·.norm < ·.norm)
  (Json.obj [
    ("schema", .str "complexity/1"), ("notice", .str notice), ("jurisdiction", .str jurisdiction),
    ("run", runJson run), ("norms", .arr (sorted.toList.map measureJson))]).pretty ++ "\n"

end Export

end AuditCore
