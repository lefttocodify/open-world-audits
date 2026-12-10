/-!
# The checks

One function per check will live here, each run over a whole country as compiled Lean:

- a reference to something repealed;
- a reference to nothing;
- impossible dates;
- duplicate numbering;
- the depth of reference chains, which is a measure and not a fault.

Running a check is evaluation, not proof: it lists candidates. Each candidate is then restated as
a theorem over only the norms involved, and the kernel checks that theorem.

This file holds no definitions yet. The checks are written once the model exists.
-/
