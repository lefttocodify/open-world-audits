import AuditCore.Export
import AuditTests.World

/-!
# Tests of the export

The JSON writer lays values out as Python's `json` module does, ids follow contract 4, module
names follow the rule the parsers share, every finding of the invented world gets its statement,
and a review sets a finding's state.
-/

namespace AuditTests.Export

open AuditCore

-- Escapes as `json.dumps(s, ensure_ascii=False)` writes them; other characters are themselves.
#guard Json.quote "a\"b\\c\nd\te\x01\x7fé" == "\"a\\\"b\\\\c\\nd\\te\\u0001\x7fé\""
-- One line, with the default separators of `json.dumps`.
#guard (Json.obj [("a", .num 1), ("b", .arr [.null, .bool true]), ("c", .obj [])]).compact ==
  "{\"a\": 1, \"b\": [null, true], \"c\": {}}"
-- A document, as `json.dumps(d, indent=2)` writes it.
#guard (Json.obj [("a", .arr [.str "x"]), ("b", .arr [])]).pretty ==
  "{\n  \"a\": [\n    \"x\"\n  ],\n  \"b\": []\n}"

-- Module names, which tools/parser/normdata.py forms by the same rule.
#guard Export.moduleName "ZZ-A-2025-7" == "ZZ_A_2025_7"
#guard Export.moduleName "BOE-A-2015-10565" == "BOE_A_2015_10565"
#guard Export.moduleName "2025/7" == "N2025_7"

/-- The invented world, indexed. -/
def lookup : Lookup := Lookup.of World.collection

/-- The day of the runs these tests make. -/
def day : Day := ⟨20261209⟩

/-- Every finding about the invented world, with no review. -/
def found : Array Export.Finding := Export.findings "ZZ" lookup day fun _ => none

-- One finding for each candidate, sorted by id.
#guard found.map (·.id) == #[
  "ZZ:duplicate-numbering:43cd8a27cb3ebeb3", "ZZ:impossible-dates:6b1a05e3f4990418",
  "ZZ:impossible-dates:6d0bf632e51bd29a", "ZZ:impossible-dates:929b2f35807b244b",
  "ZZ:impossible-dates:b1f1b24af278e318", "ZZ:impossible-dates:b2b309f9e3369b35",
  "ZZ:reference-to-nothing:e6ff5b89ead4b824", "ZZ:reference-to-nothing:eb38ffde3a6d1bad",
  "ZZ:reference-to-repealed:216e8290d3514ee1", "ZZ:reference-to-repealed:6b784af289062b00",
  "ZZ:reference-to-repealed:c231f4feb9f544e5"]

-- The key of the first, which Python's hashlib turns into the same 16 digits.
#guard found[0]!.candidate.key == "duplicate-numbering\n" ++
  "numbered\tZZ\tZZ-T-1\talpha/6\t2020-01-01\ten\n" ++
  "numbered\tZZ\tZZ-T-1\talpha/6-2\t2020-01-01\ten"

-- Statements are rendered from the claims, one for each kind of claim.
#guard found.map (·.statement) == #[
  "In its version in force on 1 January 2020, ZZ-T-1 has two provisions numbered 6, held here \
  as alpha/6 and alpha/6-2.",
  "Provision delta/1 of ZZ-T-4 has a wording in force from 1 January 2021, and the publisher \
  dates the wording that replaces it 1 June 2020, before that.",
  "Provision delta/2 of ZZ-T-4 has a wording in force from 1 March 2021, and the publisher \
  dates the end of the provision 31 December 2020, before that.",
  "The publisher records that ZZ-T-3 amends ZZ-T-2, and dates the publication of ZZ-T-3 \
  1 January 2017, before that of ZZ-T-2, 1 June 2018.",
  "The publisher dates ZZ-T-3 in force from 1 February 2017, and dates its end 15 January \
  2017, before that.",
  "The publisher records ZZ-T-5 as the norm that made the wording of provision delta/3 of \
  ZZ-T-4 in force from 1 January 2020, and dates the publication of ZZ-T-5 1 January 2019, \
  before that of ZZ-T-4, 1 January 2020.",
  "Provision alpha/3 of ZZ-T-1, in its wording in force from 1 January 2020, cites provision \
  beta/9 of ZZ-T-2, and no provision of ZZ-T-2 carries that number while that wording is in \
  force.",
  "Provision alpha/4 of ZZ-T-1, in its wording in force from 1 January 2020, cites provision \
  alpha/5 of ZZ-T-1, and no provision of ZZ-T-1 carries that number while that wording is in \
  force.",
  "Provision alpha/2 of ZZ-T-1, in its wording in force from 1 January 2020, cites provision \
  beta/5 of ZZ-T-2, whose wording from 1 January 2021 records that it is repealed.",
  "The publisher records that ZZ-T-1 cites ZZ-T-2, which it marks as repealed from 1 January \
  2022.",
  "Provision alpha/1 of ZZ-T-1, in its wording in force from 1 January 2020, cites ZZ-T-2, \
  which the publisher marks as repealed from 1 January 2022."]

-- Every theorem of a country shares one namespace, named by its check and its id's digits.
#guard found[0]!.theoremName == "Countries.ZZ.Findings.duplicate_numbering_43cd8a27cb3ebeb3"

-- `faults.jsonl` holds one line for each finding, and every line ends with a line feed.
#guard ((Export.faultsFile "ZZ" found).splitOn "\n").length == found.size + 1
#guard (Export.faultsFile "ZZ" found).endsWith "}\n"

/-- The findings of a run made on another day. -/
def earlier : Array Export.Finding := Export.findings "ZZ" lookup ⟨20210601⟩ fun _ => none

-- A finding that something cited is repealed says how it stands on the day of the run, and no
-- other finding does.
#guard found.map (·.onRunDate) ==
  (List.replicate 8 none ++ List.replicate 3 (some Timing.current)).toArray
#guard earlier.map (·.onRunDate) ==
  (List.replicate 8 none ++ [some Timing.current, some .future, some .future]).toArray
#guard ((Export.findingJson "ZZ" found[0]!).compact.splitOn "\"on_run_date\": null").length == 2
#guard ((Export.findingJson "ZZ" found[8]!).compact.splitOn "\"on_run_date\": \"current\"").length
  == 2

-- The ids, and the names of the theorems, do not depend on the day of the run or on that value:
-- the reviews are recorded against the ids.
#guard earlier.map (·.id) == found.map (·.id)
#guard earlier.map (·.theoremName) == found.map (·.theoremName)
#guard earlier.map (·.onRunDate) != found.map (·.onRunDate)

/-- A withdrawal of the first finding. -/
def withdrawal : Export.Review :=
  { confirmed := false, account := "ada-example", model := none, time := "2026-12-01T10:00:00Z"
    note := "The parser read one provision twice." }

/-- The findings again, with the first one withdrawn. -/
def reviewed : Array Export.Finding :=
  Export.findings "ZZ" lookup day fun id => if id == found[0]!.id then some withdrawal else none

#guard reviewed.map Export.state == #["withdrawn"] ++ (List.replicate 10 "candidate").toArray
#guard ((Export.findingJson "ZZ" reviewed[0]!).compact.splitOn "\"review\": {\"account\"").length
  == 2

/-- Impossible dates held back, with a reason. -/
def heldBack : Export.HeldBack := [(.impossibleDates, "Not yet shown to hold.")]

-- A check held back leaves `faults.jsonl`, and every other check stays in it.
#guard (Export.published heldBack found).map (·.id) ==
  (found.filter (·.candidate.check != .impossibleDates)).map (·.id)
#guard (Export.published heldBack found).size == found.size - 5
#guard (Export.published [] found).map (·.id) == found.map (·.id)

-- In the summary, a check's counts are of `faults.jsonl`, and `held_back` counts the run's
-- findings of a check held back, by state, with the reason.
#guard (Export.checkJson heldBack reviewed .impossibleDates).compact ==
  "{\"check\": \"impossible-dates\", \"candidate\": 0, \"confirmed\": 0, \"withdrawn\": 0, " ++
  "\"on_run_date\": null, \"held_back\": {\"reason\": \"Not yet shown to hold.\", " ++
  "\"candidate\": 5, \"confirmed\": 0, \"withdrawn\": 0, \"on_run_date\": null}}"
#guard (Export.checkJson heldBack reviewed .duplicateNumbering).compact ==
  "{\"check\": \"duplicate-numbering\", \"candidate\": 0, \"confirmed\": 0, " ++
  "\"withdrawn\": 1, \"on_run_date\": null, \"held_back\": null}"

-- The findings of `reference-to-repealed` are counted by that value too, held back or not.
#guard (Export.checkJson [] earlier .referenceToRepealed).compact ==
  "{\"check\": \"reference-to-repealed\", \"candidate\": 3, \"confirmed\": 0, " ++
  "\"withdrawn\": 0, \"on_run_date\": {\"current\": 1, \"past\": 0, \"future\": 2}, " ++
  "\"held_back\": null}"
#guard (Export.checkJson [(.referenceToRepealed, "Why.")] earlier .referenceToRepealed).compact ==
  "{\"check\": \"reference-to-repealed\", \"candidate\": 0, \"confirmed\": 0, " ++
  "\"withdrawn\": 0, \"on_run_date\": {\"current\": 0, \"past\": 0, \"future\": 0}, " ++
  "\"held_back\": {\"reason\": \"Why.\", \"candidate\": 3, \"confirmed\": 0, " ++
  "\"withdrawn\": 0, \"on_run_date\": {\"current\": 1, \"past\": 0, \"future\": 2}}}"

end AuditTests.Export
