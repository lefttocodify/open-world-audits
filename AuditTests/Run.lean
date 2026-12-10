import AuditCore.Run

/-!
# Tests of the run's inputs

The executable reads the inputs `tools/audit` writes, and refuses a review whose state is not one
a review can set.
-/

namespace AuditTests.Run

open AuditCore

/-- Inputs as `tools/audit/run_audit.py` writes them, with one review. -/
def sample (state : String) : String := "{\"run\": {\"date\": \"2026-12-10\", " ++
  "\"audit_commit\": \"" ++ String.ofList (List.replicate 40 'a') ++ "\", " ++
  "\"parser\": {\"name\": \"zz-consolidated\", \"version\": \"0.1.0\"}, " ++
  "\"texts\": {\"repo\": \"lefttocodify/open-world-texts\", \"commit\": \"" ++
  String.ofList (List.replicate 40 'b') ++ "\", \"manifest_sha256\": \"" ++
  String.ofList (List.replicate 64 'c') ++ "\"}}, " ++
  "\"collection\": {\"description\": \"Invented.\", \"authentic\": false, \"norms\": 7}, " ++
  "\"reviews\": [{\"id\": \"ZZ:impossible-dates:0123456789abcdef\", \"state\": \"" ++ state ++
  "\", \"review\": {\"account\": \"ada-example\", \"model\": null, " ++
  "\"at\": \"2026-12-01T10:00:00Z\", \"note\": \"Read and found as stated.\"}}]}"

#guard match AuditCore.Run.inputs (sample "confirmed") with
  | .ok (run, about, [(id, review)]) =>
    run.parserName == "zz-consolidated" && run.textsRepo == "lefttocodify/open-world-texts" &&
      about.norms == 7 && !about.authentic && id == "ZZ:impossible-dates:0123456789abcdef" &&
      review.confirmed && review.model.isNone && review.account == "ada-example"
  | _ => false

#guard match AuditCore.Run.inputs (sample "withdrawn") with
  | .ok (_, _, [(_, review)]) => !review.confirmed
  | _ => false

#guard match AuditCore.Run.inputs (sample "candidate") with
  | .error _ => true
  | .ok _ => false

end AuditTests.Run
