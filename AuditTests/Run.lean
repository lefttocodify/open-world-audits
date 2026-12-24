import AuditCore.Run

/-!
# Tests of the run's inputs

The executable reads the inputs `tools/audit` writes, and refuses a review whose state is not one
a review can set, and a choice of checks to publish that leaves a check out, names one twice,
names one that does not exist, or holds one back with no reason.
-/

namespace AuditTests.Run

open AuditCore

/-- Every check published, as Zedland's are. -/
def allPublished : String :=
  "\"publish\": [\"reference-to-repealed\", \"reference-to-nothing\", " ++
  "\"impossible-dates\", \"duplicate-numbering\"], \"held_back\": []"

/-- Inputs as `tools/audit/run_audit.py` writes them, with one review and a choice of checks. -/
def sample (state : String) (checks : String := allPublished) (date : String := "2026-12-10") :
    String :=
  "{\"run\": {\"date\": \"" ++ date ++ "\", " ++
  "\"audit_commit\": \"" ++ String.ofList (List.replicate 40 'a') ++ "\", " ++
  "\"parser\": {\"name\": \"zz-consolidated\", \"version\": \"0.1.0\"}, " ++
  "\"texts\": {\"repo\": \"lefttocodify/open-world-texts\", \"commit\": \"" ++
  String.ofList (List.replicate 40 'b') ++ "\", \"manifest_sha256\": \"" ++
  String.ofList (List.replicate 64 'c') ++ "\"}}, " ++
  "\"collection\": {\"description\": \"Invented.\", \"authentic\": false, \"norms\": 7}, " ++
  "\"reviews\": [{\"id\": \"ZZ:impossible-dates:0123456789abcdef\", \"state\": \"" ++ state ++
  "\", \"review\": {\"account\": \"ada-example\", \"model\": null, " ++
  "\"at\": \"2026-12-01T10:00:00Z\", \"note\": \"Read and found as stated.\"}}], " ++
  checks ++ "}"

#guard match AuditCore.Run.inputs (sample "confirmed") with
  | .ok (run, about, [(id, review)], []) =>
    run.date == ⟨20261210⟩ && run.parserName == "zz-consolidated" &&
      run.textsRepo == "lefttocodify/open-world-texts" && about.norms == 7 && !about.authentic &&
      id == "ZZ:impossible-dates:0123456789abcdef" &&
      review.confirmed && review.model.isNone && review.account == "ada-example"
  | _ => false

#guard match AuditCore.Run.inputs (sample "withdrawn") with
  | .ok (_, _, [(_, review)], _) => !review.confirmed
  | _ => false

-- A date that is no day is refused.
#guard ["2026-02-30", "2026-13-01", "2026-1-1", "20261210", "today"].all fun date =>
  match AuditCore.Run.inputs (sample "confirmed" (date := date)) with
  | .error _ => true
  | .ok _ => false

/-- Three checks published, and one held back with a reason, as Spain's are. -/
def oneHeldBack (reason : String) : String :=
  "\"publish\": [\"reference-to-repealed\", \"impossible-dates\", " ++
  "\"duplicate-numbering\"], \"held_back\": [{\"check\": \"reference-to-nothing\", " ++
  "\"reason\": \"" ++ reason ++ "\"}]"

#guard match AuditCore.Run.inputs (sample "confirmed" (oneHeldBack "Not yet shown to hold.")) with
  | .ok (_, _, _, held) => held == [(.referenceToNothing, "Not yet shown to hold.")]
  | _ => false

-- A choice that leaves a check out, names one twice, names one that does not exist, or holds
-- one back with no reason is refused.
#guard [
    "\"publish\": [\"reference-to-repealed\"], \"held_back\": []",
    allPublished.replace "\"held_back\": []"
      "\"held_back\": [{\"check\": \"impossible-dates\", \"reason\": \"Twice.\"}]",
    allPublished.replace "\"duplicate-numbering\"" "\"duplicate-numbering\", \"loops\"",
    oneHeldBack " "].all fun checks =>
  match AuditCore.Run.inputs (sample "confirmed" checks) with
  | .error _ => true
  | .ok _ => false

#guard match AuditCore.Run.inputs (sample "candidate") with
  | .error _ => true
  | .ok _ => false

end AuditTests.Run
