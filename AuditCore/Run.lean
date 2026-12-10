import AuditCore.Prove
import Lean.Data.Json

/-!
# Running an audit

What a country's executable does with its collection: run the checks, write a theorem for each
finding into the country's `Findings` folder, and write the three files of the run. The
executable takes three arguments: the run's inputs, a JSON file that `tools/audit` writes; the
folder for the three files; and the folder for the generated proofs, which it empties first.

The inputs hold the run's `run` object and `collection` description as contract 4 names them, and
the reviews recorded for the jurisdiction, each with a finding's `id`, its `state` (`confirmed`
or `withdrawn`) and its `review`. A review whose id no finding of the run has is reported and
not used. The kernel checks the proofs when `tools/audit` builds them next; a run whose proofs
do not build publishes nothing.
-/

namespace AuditCore

namespace Run

/-- A string field, or an error that names it. -/
def field (j : Lean.Json) (path : List String) : Except String String :=
  match path with
  | [] => j.getStr?
  | key :: rest => do field (← j.getObjVal? key) rest

/-- The run's inputs, read from their JSON. -/
def inputs (text : String) :
    Except String (Export.Run × Export.About × List (String × Export.Review)) := do
  let j ← Lean.Json.parse text
  let run : Export.Run := {
    date := ← field j ["run", "date"], auditCommit := ← field j ["run", "audit_commit"]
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
  return (run, about, reviews)

/-- Run the audit of `collection`, of the jurisdiction `jurisdiction`, with the arguments the
module comment describes. -/
def main (jurisdiction : String) (collection : Collection) (args : List String) : IO UInt32 := do
  let [inputsPath, outFolder, proofFolder] := args
    | IO.eprintln "usage: <inputs.json> <output folder> <proof folder>"
      return 2
  let (run, about, reviews) ← match inputs (← IO.FS.readFile inputsPath) with
    | .ok found => pure found
    | .error e =>
      IO.eprintln s!"{inputsPath}: {e}"
      return 2
  let l := Lookup.of collection
  let fs := Export.findings jurisdiction l (reviews.lookup ·)
  for (id, _) in reviews do
    unless fs.any (·.id == id) do
      IO.eprintln s!"no finding of this run has the id {id}, so its review is not used"
  IO.FS.createDirAll outFolder
  IO.FS.writeFile (outFolder ++ "/faults.jsonl") (Export.faultsFile jurisdiction fs)
  IO.FS.writeFile (outFolder ++ "/audit-summary.json")
    (Export.summaryFile jurisdiction run about l fs)
  IO.FS.writeFile (outFolder ++ "/complexity.json")
    (Export.complexityFile jurisdiction run (Checks.referenceChainDepth l))
  if ← System.FilePath.pathExists proofFolder then IO.FS.removeDirAll proofFolder
  IO.FS.createDirAll proofFolder
  for (module, text) in Prove.files jurisdiction fs do
    IO.FS.writeFile s!"{proofFolder}/{module}.lean" text
  IO.println s!"{fs.size} findings of {l.norms.size} norms, written to {outFolder}"
  return 0

end Run

end AuditCore
