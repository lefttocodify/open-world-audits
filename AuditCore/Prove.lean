import AuditCore.Export

/-!
# Generating the proofs

For each finding, a theorem that restates its claim as a proposition of `AuditCore.Facts`, over
only the norms it involves, with a proof that gives the places in the data and lets the kernel
evaluate the rest (`decide +kernel`). The theorem of a reference to something repealed names the
day of the run, the `run.date` of the run's files, and the value of `on_run_date` on it. The
theorems about one norm, the norm of each finding's first text, go in one generated file,
`Countries/<country>/Findings/<norm's module>.lean`, which imports only `AuditCore.Facts` and the
modules of the norms its findings involve. So the proofs build apart from one another, and a
country's findings can be checked across as many jobs as it has files. Every theorem of a country
is in the namespace `Countries.<country>.Findings`, named by its finding's check and the digits of
its id.

After each theorem, `#guard_msgs` pins the axioms it rests on: Lean's `propext` alone, or none for
a norm that ends before it starts, whose proof compares two days and no string. A proof that used
`sorry`, `native_decide` or any other axiom fails the build.

The files follow the Lean style of `docs/style.md`: no line is longer than 100 characters, for
norm ids of up to 56 characters, the most the parsers write.
-/

namespace AuditCore

namespace Prove

open Export (Finding)

/-- The longest line a generated file may hold. -/
def lineMax : Nat := 100

/-- One character as a Lean string literal writes it. -/
def escape : Char → String
  | '"' => "\\\""
  | '\\' => "\\\\"
  | '\n' => "\\n"
  | '\r' => "\\r"
  | '\t' => "\\t"
  | c => c.toString

/-- `s` as a Lean string literal whose opening quote is at column `indent`, with `tail` more
characters after it on its line. A literal too long for its line is cut with string gaps: each
piece but the last ends with a backslash, and the next starts its own line at column `indent`.
A gap skips the spaces that start a line, so a piece that starts with a space writes it `\x20`.
-/
def literal (indent : Nat) (s : String) (tail : Nat := 0) : String :=
  let room := lineMax - indent - 2 - tail
  let whole := String.join (s.toList.map escape)
  if whole.length ≤ room then "\"" ++ whole ++ "\"" else
    let pieces := s.toList.foldl (init := #[""]) fun pieces c =>
      let last := pieces.back!
      if last.length + (escape c).length ≤ room then pieces.pop.push (last ++ escape c)
      else pieces.push (if c == ' ' then "\\x20" else escape c)
    let pad := String.ofList (List.replicate indent ' ')
    "\"" ++ ("\\\n" ++ pad).intercalate pieces.toList ++ "\""

/-- A day as the model writes it. -/
def day (d : Day) : String := s!"⟨{d.ymd}⟩"

/-- A notice as the model writes it. -/
def notice : Notice → String
  | .repealed => ".repealed"
  | .annulled => ".annulled"
  | .emptied => ".emptied"

/-- A list whose bracket is at column `column`, with `tail` more characters after it: on one line
if it fits, or else one item on each line, each after the bracket's column. -/
def list (column tail : Nat) (items : List String) : String :=
  let line := "[" ++ ", ".intercalate items ++ "]"
  if column + line.length + tail ≤ lineMax && !line.contains '\n' then line else
    let pad := String.ofList (List.replicate (column + 1) ' ')
    "[" ++ (",\n" ++ pad).intercalate items ++ "]"

/-- The proposition's name, its arguments and its proof, for a claim. Norms are named by `norm`;
other arguments are written for lines that start with `indent` spaces, the last followed by
` :=`. A claim that something cited is repealed ends with `when`, the day of the run and the value
the claim has on it. -/
def parts (norm : String → String) (indent : Nat) (when : List String) :
    Claim → String × List String × String
  | .citesRepealedNorm a b since k =>
    ("CitesRepealedNorm", [norm a, norm b, day since] ++ when, s!"⟨{k}, by decide +kernel⟩")
  | .provisionCitesRepealedNorm a b p start since i j k =>
    ("ProvisionCitesRepealedNorm", [norm a, norm b, lit p, day start, day since] ++ when,
      s!"⟨{i}, {j}, {k}, by decide +kernel⟩")
  | .citesProvisionOfRepealedNorm a b p start n q qstart since i j k l m =>
    ("CitesProvisionOfRepealedNorm",
      [norm a, norm b, lit p, day start, lit n, lit q, day qstart, day since] ++ when,
      s!"⟨{i}, {j}, {k}, {l}, {m}, by decide +kernel⟩")
  | .citesRepealedProvision a b p start n q since x i j k l m =>
    ("CitesRepealedProvision",
      [norm a, norm b, lit p, day start, lit n, lit q, day since, notice x] ++ when,
      s!"⟨{i}, {j}, {k}, {l}, {m}, by decide +kernel⟩")
  | .citesMissingProvision a b p start n i j k =>
    ("CitesMissingProvision", [norm a, norm b, lit p, day start, lit n],
      s!"⟨{i}, {j}, {k}, by decide +kernel⟩")
  | .normEndsBeforeItStarts a from' ended =>
    ("NormEndsBeforeItStarts", [norm a, day from', day ended], "by decide +kernel")
  | .versionEndsBeforeItStarts a p start next i j =>
    ("VersionEndsBeforeItStarts", [norm a, lit p, day start, day next],
      s!"⟨{i}, {j}, by decide +kernel⟩")
  | .expiresBeforeVersion a p start expiry i j =>
    ("ExpiresBeforeVersion", [norm a, lit p, day start, day expiry],
      s!"⟨{i}, {j}, by decide +kernel⟩")
  | .amendsBeforeItExistsByRelation c a cdate adate k =>
    ("AmendsBeforeItExists", [norm c, norm a, day cdate, day adate],
      s!"⟨by decide +kernel, .inl ⟨{k}, by decide +kernel⟩⟩")
  | .amendsBeforeItExistsByVersion c a cdate adate i j =>
    ("AmendsBeforeItExists", [norm c, norm a, day cdate, day adate],
      s!"⟨by decide +kernel, .inr ⟨{i}, {j}, by decide +kernel⟩⟩")
  | .sharedNumber a n d ps ws =>
    ("SharedNumber", [norm a, lit n, day d, list indent 3 (ps.map (literal (indent + 1) · 4))],
      -- The proof's line is `  ⟨[...], by decide +kernel⟩`.
      s!"⟨{list 3 20 (ws.map fun (i, j) => s!"({i}, {j})")}, by decide +kernel⟩")
where
  /-- A string argument, with room for ` :=` after it. -/
  lit (s : String) : String := literal indent s 3

/-- A word cut into pieces of at most `width` characters. -/
def cut (width : Nat) (word : String) : List String :=
  if word.length ≤ width || width == 0 then [word] else
    (List.range ((word.length + width - 1) / width)).map fun i =>
      String.ofList ((word.toList.drop (i * width)).take width)

/-- Words wrapped into lines of at most `width` characters, each after `pad`; a word longer than
a line is cut. -/
def wrap (pad : String) (width : Nat) (text : String) : List String := Id.run do
  let mut lines : Array String := #[]
  let mut line := ""
  for word in (text.splitOn " ").flatMap (cut (width - pad.length)) do
    if line.isEmpty then line := word
    else if pad.length + line.length + 1 + word.length ≤ width then line := line ++ " " ++ word
    else
      lines := lines.push line
      line := word
  return (lines.push line).toList.map (pad ++ ·)

/-- What `#print axioms` says of the theorem of a claim, after its name. The norms a parser writes
are plain data, which rests on no axiom, so the axioms are those of the claim's proposition. -/
def axioms : Claim → String
  | .normEndsBeforeItStarts .. => "does not depend on any axioms"
  | _ => "depends on axioms: [propext]"

/-- The theorem of one finding of a run made on the day `d`, and the check of its axioms. -/
def theoremText (country : String) (d : Day) (f : Finding) : String :=
  let short := Export.theoremShortName f.candidate f.id
  let norm (id : String) := s!"Norms.{Export.moduleName id}.norm"
  let when := match f.onRunDate with
    | some t => [day d, s!".{t.name}"]
    | none => []
  let (name, args, proof) := parts norm 6 when f.candidate.claim
  -- Room for `/-- ` before the first line and ` -/` after the last, which can be the same.
  let doc := "/-- " ++ "\n".intercalate (wrap "" (lineMax - 7) s!"`{f.id}`: {f.statement}") ++ " -/"
  let full := Export.findingsNamespace country ++ "." ++ short
  "\n".intercalate [
    doc,
    s!"theorem {short} :",
    s!"    Facts.{name}",
    "\n".intercalate (args.map ("      " ++ ·)) ++ " :=",
    s!"  {proof}",
    "",
    "/--",
    s!"info: '{full}'",
    axioms f.candidate.claim,
    "-/",
    "#guard_msgs (whitespace := lax) in",
    s!"#print axioms {short}"]

/-- The generated file of the theorems about the norm `home`, in the country `country`, of a run
made on the day `d`. -/
def file (country home : String) (d : Day) (fs : List Finding) : String :=
  let space := Export.findingsNamespace country
  let norms := (fs.flatMap (·.candidate.claim.norms)).eraseDups.mergeSort (· ≤ ·)
  let imports := "import AuditCore.Facts" ::
    norms.map fun n => s!"import Countries.{Export.moduleName country}.Norms.{Export.moduleName n}"
  "\n".intercalate imports ++ "\n\n" ++
  s!"/-!\n# Findings about {home}\n\n" ++
  "Generated by the audit run; do not edit. Each theorem restates one finding of the run,\n" ++
  "named in its doc comment, over only the norms it involves, and the kernel checks it.\n-/\n\n" ++
  s!"namespace {space}\n\nopen AuditCore Countries.{Export.moduleName country}\n\n" ++
  "\n\n".intercalate (fs.map (theoremText country d)) ++
  s!"\n\nend {space}\n"

/-- Every generated file of a run made on the day `d`: the module name of each norm that is the
home of some finding, and the file of the theorems about it. -/
def files (country : String) (d : Day) (fs : Array Finding) : List (String × String) :=
  let homes := (fs.toList.map (Export.home ·.candidate)).eraseDups.mergeSort (· ≤ ·)
  homes.map fun h =>
    (Export.moduleName h, file country h d (fs.toList.filter (Export.home ·.candidate == h)))

end Prove

end AuditCore
