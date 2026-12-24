import AuditCore.Prove
import Lean.Data.Json

/-!
# Running an audit

What a country's executable does with its collection: run the checks, write a theorem for each
finding into the country's `Findings` folder, and write the three files of the run. The
executable takes three arguments: the run's inputs, a JSON file that `tools/audit` writes; the
folder for the three files; and the folder for the generated proofs, which it empties first.

The inputs hold the run's `run` object and `collection` description as contract 4 names them;
the reviews recorded for the jurisdiction, each with a finding's `id`, its `state` (`confirmed`
or `withdrawn`) and its `review`; and the checks the country publishes, `publish`, and those it
holds back, `held_back`, each with its `check` and its `reason`. Every check that finds faults is
in exactly one of the two. A review whose id no finding of the run has is reported and not used.
The kernel checks the proofs when `tools/audit` builds them next; a run whose proofs do not build
publishes nothing.
-/

namespace AuditCore

namespace Run

/-- A string field, or an error that names it. -/
def field (j : Lean.Json) (path : List String) : Except String String :=
  match path with
  | [] => j.getStr?
  | key :: rest => do field (← j.getObjVal? key) rest

/-- The check a contract 4 id names, or an error. -/
def fault (id : String) : Except String Fault :=
  match Fault.all.find? (·.id == id) with
  | some f => pure f
  | none => throw s!"no check that finds faults is named {id}"

/-- The checks held back, each with its reason, from the checks published and those held back,
once every check that finds faults is in exactly one of them. -/
def heldBack (publish : List String) (held : List (String × String)) :
    Except String Export.HeldBack := do
  let published ← publish.mapM fault
  let found ← held.mapM fun (id, reason) => do
    if reason.trimAscii.isEmpty then throw s!"the check {id} is held back with no reason"
    return (← fault id, reason)
  for f in Fault.all do
    match published.count f, (found.filter (·.1 == f)).length with
    | 1, 0 | 0, 1 => pure ()
    | 0, 0 => throw s!"the check {f.id} is neither published nor held back"
    | _, _ => throw s!"the check {f.id} is named more than once"
  return found

/-- The run's inputs, read from their JSON. -/
def inputs (text : String) : Except String
    (Export.Run × Export.About × List (String × Export.Review) × Export.HeldBack) := do
  let j ← Lean.Json.parse text
  let date ← field j ["run", "date"]
  let some day := Day.ofIso date | throw s!"the date {date} is not a day, as YYYY-MM-DD"
  let run : Export.Run := {
    date := day, auditCommit := ← field j ["run", "audit_commit"]
    parserName := ← field j ["run", "parser", "name"]
    parserVersion := ← field j ["run", "parser", "version"]
    textsRepo := ← field j ["run", "texts", "repo"]
    textsCommit := ← field j ["run", "texts", "commit"]
    manifestSha256 := ← field j ["run", "texts", "manifest_sha256"] }
  let collection ← j.getObjVal? "collection"
  let about : Export.About := {
    description := ← field collection ["description"]
    authentic := ← (← collection.getObjVal? "authentic").getBool?
    norms := ← (← collection.getObjVal? "norms").getNat? }
  let mut reviews := []
  for r in ← (← j.getObjVal? "reviews").getArr? do
    let id ← field r ["id"]
    let state ← field r ["state"]
    unless state == "confirmed" || state == "withdrawn" do
      throw s!"the review of {id}: the state {state} is neither confirmed nor withdrawn"
    let review ← r.getObjVal? "review"
    let model := (review.getObjValAs? String "model").toOption
    reviews := reviews ++ [(id, {
      confirmed := state == "confirmed", account := ← field review ["account"], model
      time := ← field review ["at"], note := ← field review ["note"] : Export.Review })]
  let publish ← (← (← j.getObjVal? "publish").getArr?).toList.mapM (·.getStr?)
  let held ← (← (← j.getObjVal? "held_back").getArr?).toList.mapM fun h =>
    return (← field h ["check"], ← field h ["reason"])
  return (run, about, reviews, ← heldBack publish held)

/-- Run the audit of `collection`, of the jurisdiction `jurisdiction`, with the arguments the
module comment describes. -/
def main (jurisdiction : String) (collection : Collection) (args : List String) : IO UInt32 := do
  let [inputsPath, outFolder, proofFolder] := args
    | IO.eprintln "usage: <inputs.json> <output folder> <proof folder>"
      return 2
  let (run, about, reviews, held) ← match inputs (← IO.FS.readFile inputsPath) with
    | .ok found => pure found
    | .error e =>
      IO.eprintln s!"{inputsPath}: {e}"
      return 2
  let l := Lookup.of collection
  let fs := Export.findings jurisdiction l run.date (reviews.lookup ·)
  for (id, _) in reviews do
    unless fs.any (·.id == id) do
      IO.eprintln s!"no finding of this run has the id {id}, so its review is not used"
  IO.FS.createDirAll outFolder
  IO.FS.writeFile (outFolder ++ "/faults.jsonl")
    (Export.faultsFile jurisdiction (Export.published held fs))
  IO.FS.writeFile (outFolder ++ "/audit-summary.json")
    (Export.summaryFile jurisdiction run about l held fs)
  IO.FS.writeFile (outFolder ++ "/complexity.json")
    (Export.complexityFile jurisdiction run (Checks.referenceChainDepth l))
  if ← System.FilePath.pathExists proofFolder then IO.FS.removeDirAll proofFolder
  IO.FS.createDirAll proofFolder
  for (module, text) in Prove.files jurisdiction run.date fs do
    IO.FS.writeFile s!"{proofFolder}/{module}.lean" text
  let shown := (Export.published held fs).size
  IO.println s!"{fs.size} findings of {l.norms.size} norms, of which {fs.size - shown} held \
    back, written to {outFolder}"
  return 0

end Run

end AuditCore
