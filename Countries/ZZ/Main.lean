import AuditCore.Run
import Countries.ZZ.Collection

/-!
# The audit of ZZ

The executable `audit-zz`: it runs the checks over the collection of ZZ, the jurisdiction the
project reserves for invented law, and writes the files of the run and the theorems of its
findings. `tools/audit/run_audit.py` runs it; `AuditCore.Run` says what it does.
-/

/-- Run the audit of ZZ with the arguments `AuditCore.Run.main` takes. -/
def main (args : List String) : IO UInt32 := AuditCore.Run.main "ZZ" Countries.ZZ.collection args
