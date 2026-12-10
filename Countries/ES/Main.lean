import AuditCore.Run
import Countries.ES.Collection

/-!
# The audit of ES

The executable `audit-es`: it runs the checks over the collection of Spain, the consolidated
legislation of the Agencia Estatal Boletín Oficial del Estado as the parser read it, and writes
the files of the run and the theorems of its findings. `tools/audit/run_audit.py` runs it;
`AuditCore.Run` says what it does.
-/

/-- Run the audit of ES with the arguments `AuditCore.Run.main` takes. -/
def main (args : List String) : IO UInt32 := AuditCore.Run.main "ES" Countries.ES.collection args
