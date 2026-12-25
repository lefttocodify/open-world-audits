# Contract 4: what an audit run publishes

An audit run reads one jurisdiction's collection of legislation, at the text mirror commit that `texts-pin.toml` names, and writes three files. They are published together as a release of this repository, and the website builds a jurisdiction's statute health tab from them alone: the size of the collection, the counts, the findings by check, and the share of candidates that held up when read.

This folder defines the three files. The schemas are the definition; this page explains every field in plain words, and `tools/schemas/check_output.py` checks the rules a schema cannot state.

| File | Contract | Schema | What it holds |
| --- | --- | --- | --- |
| `audit-summary.json` | `audit-summary/2` | `audit-summary.schema.json` | What the run read, which code it ran, and its findings counted |
| `faults.jsonl` | `finding/2`, on each line | `finding.schema.json` | The findings, one per line |
| `complexity.json` | `complexity/1` | `complexity.schema.json` | The measures of each norm the parser read |

`examples/` holds one run of the invented collection of `ZZ`, the jurisdiction the project reserves for invented law: the three files that `tools/audit/run_audit.py` writes for the fixture `fixtures/ZZ`, with the date, the audit commit and the reviews that `examples/example.toml` names. Beside them, `examples/reviews/` holds one [batch of readings](#batches-of-readings), a file that a run reads and does not publish. None of it is real law: the norms, their texts and their publisher are invented, the commit is made up, and `laws.zz.example` stands in for a publisher's site. CI runs the fixture the same way and checks that the run still writes exactly these files, so the example is always what the export writes.

## What the files are not

A finding is a structural observation about published text, as a parser read it. It says what the text does, in plain words, never that a law is wrong or invalid, and never what anyone should do. None of these files is legal advice. Every JSON document carries the same `notice` to say so, and [`DISCLAIMER.md`](../DISCLAIMER.md) says it at length.

## Rules every file follows

- Each file is UTF-8 with LF line endings and a line break at the end. The two JSON documents are indented by two spaces. `faults.jsonl` holds one finding per line and no empty lines.
- Schemas are JSON Schema, draft 2020-12, and strict: an object holds exactly the fields its schema lists, and every field is required. A field with no value is `null`; it is never left out.
- Keys are `snake_case`. A date is `YYYY-MM-DD`. A time is RFC 3339 in UTC with a `Z`, to the second. A SHA-256 is 64 lowercase hexadecimal characters, in a field whose name ends in `_sha256`. A git commit is its full 40 lowercase hexadecimal characters.
- Each JSON document opens with `schema`, the contract it follows. The lines of `faults.jsonl` do not carry it: `audit-summary.json` names their contract in `findings.schema`.
- Findings are sorted by `id` and norms by `norm`, in code-point order, so two runs can be compared line by line.
- A key that appears twice in one object, and the non-JSON values `NaN` and `Infinity`, are refused.

## Names shared with the other repositories

These fields mean the same thing in every contract of the project. This contract uses them and nothing more specific, so it does not depend on the shape of the text mirror's manifest.

| Field | Meaning |
| --- | --- |
| `jurisdiction` | The jurisdiction id, such as `ES`: an ISO 3166-1 or ISO 3166-2 code; such a code, a slash and a lowercase slug, for a place below; or `INT-` and a slug, for a supranational body |
| `norm` | One act or other instrument, under the identifier its publisher gives it, as the text mirror lists it, such as `BOE-A-2015-11430`, or `ZZ-A-2025-7` in the invented world |
| `provision` | The provision id of the text mirror's contract 1: the publisher's own citation form as a lowercase slug, with a slash between subdivisions, such as `wage-act/3` |
| `version` | The date a wording came into force |
| `language` | A BCP 47 tag, such as `es` |
| `raw_sha256` | The SHA-256 of a norm's raw copy as it was fetched, which is also its key in the evidence store |

## The checks

Each check has a fixed id. An id is never renamed or reused; a new check gets a new id, in a new version of this contract.

| Check id | Kind | What a finding says |
| --- | --- | --- |
| `reference-to-repealed` | Fault | A provision in force cites a norm, or a provision, that the publisher marks as repealed |
| `reference-to-nothing` | Fault | A provision cites a provision that the cited norm does not contain |
| `impossible-dates` | Fault | An interval ends before it starts, or an amendment is dated before the norm it amends |
| `duplicate-numbering` | Fault | Two provisions of one norm carry the same number in the same version |
| `reference-chain-depth` | Measure | How many references a reader must follow from a provision before reaching text that cites nothing further |

The four faults make findings, in `faults.jsonl`. The measure makes none: it says nothing is wrong, has no state, and is written to `complexity.json`. The finding schema does not accept `reference-chain-depth` as a check.

## `audit-summary.json`

| Field | Meaning |
| --- | --- |
| `schema` | Always `audit-summary/2`. |
| `notice` | Always the same sentence: not legal advice, no warranty, not an official publication, and what a finding is. |
| `jurisdiction` | The jurisdiction whose collection the run read. |
| `run` | What the run read and which code it ran. `complexity.json` carries the same object. |
| `run.date` | The day the run was made. `on_run_date` in `faults.jsonl` is about this day. |
| `run.audit_commit` | The commit of this repository that the run built and ran. With it and `run.texts`, anyone can repeat the run. |
| `run.model_version` | The version of `AuditCore`, the model every country shares. |
| `run.parser.name` | The parser that read the raw copies. There is one parser for each publisher format. |
| `run.parser.version` | That parser's version. |
| `run.texts.repo` | The text mirror, as `owner/name` on GitHub. A run over a fixture of this repository, such as the example, names this repository instead. |
| `run.texts.commit` | The mirror commit the run read, as `texts-pin.toml` named it, or the commit of this repository a fixture was read from. A run always reads a pinned commit, so all zeros is refused. |
| `run.texts.manifest_sha256` | The SHA-256 of the mirror's manifest at that commit, also from `texts-pin.toml`. |
| `collection.description` | One line saying what the collection is, such as a gazette's collection of consolidated legislation. |
| `collection.authentic` | `false` when the collection's texts are consolidated texts that the publisher marks as informative, not authentic. Spain's are. |
| `collection.norms` | How many norms the mirror's manifest lists in the collection. |
| `collection.norms_parsed` | How many of them the parser read. A norm it could not read has no findings and no measures, so the difference is worth showing. |
| `collection.provisions_parsed` | How many provisions the parser found in the norms it read. |
| `findings.file` | Always `faults.jsonl`. |
| `findings.schema` | Always `finding/2`, the contract of each line of that file. |
| `findings.total` | How many findings the file holds, in every state. A check held back has none of its findings there. |
| `findings.by_state` | The findings in the file counted by state: `candidate`, `confirmed` and `withdrawn`. |
| `findings.by_check` | One entry for each of the four faults, in the order of the table above, even when it found nothing: `check`, then its findings in the file counted by state, then `on_run_date` and `held_back`. |
| `findings.by_check[].on_run_date` | For `reference-to-repealed`, its findings in the file counted by their `on_run_date`: `current`, `past` and `future`, as [Current, past or future](#current-past-or-future) explains. `null` for the other three. |
| `findings.by_check[].held_back` | `null` when the jurisdiction publishes the check. Otherwise the check ran but is held back, as [Checks held back](#checks-held-back) explains: `reason` says why in a sentence or two, and `candidate`, `confirmed`, `withdrawn` and `on_run_date` count the findings the run made of it, none of which is in the file. |
| `measures.file` | Always `complexity.json`. |
| `measures.schema` | Always `complexity/1`. |
| `measures.checks` | The measures that file holds: `reference-chain-depth`. |

The share of candidates that held up when read is `confirmed / (confirmed + withdrawn)`, for the whole run or for one check. Candidates that no one has read yet are left out of it. For a check held back, the counts are those under its `held_back`.

### Checks held back

A check that reads the text of provisions is published for a jurisdiction only once a sample of its candidates, read by hand against their texts, shows that they hold. Until then the jurisdiction holds the check back: it still runs, and the summary says why it is held back and counts what it found, but `faults.jsonl` leaves its findings out. `Countries/<country>/audit.toml` in this repository says which checks each jurisdiction publishes. What a reader of these files must know:

- A check held back is not a check that found nothing. Its entry of `by_check` counts 0 in each state, since the file holds none of its findings; its `held_back` says what it found.
- `findings.total` and `findings.by_state` count only the file, so they leave out every check held back.
- No finding of a check held back can be looked up, in this release or by its id. When the jurisdiction starts to publish the check, its findings appear with their ids, as candidates or with the reviews recorded against them.

## `faults.jsonl`

Each line is one finding.

| Field | Meaning |
| --- | --- |
| `id` | The finding's stable id: see [The finding id](#the-finding-id). |
| `jurisdiction` | The jurisdiction of the run, as in the summary. |
| `check` | The check that made the finding: one of the four faults. |
| `rests_on` | `publisher-data` when the finding rests only on what the publisher gives as data, not read from prose: the status and dates of norms, their relations to other norms, and the dates and order of the versions of their provisions. `parsed-text` when it rests on the parser's reading of the text of provisions. The first kind is the reliable one; the second is where a candidate most needs a reader. The site shows the two apart. |
| `on_run_date` | For `reference-to-repealed`, `current`, `past` or `future`: whether the finding holds on the day of the run. See [Current, past or future](#current-past-or-future). `null` for the other three checks. |
| `texts` | The norms and provisions the finding involves, each with its role, in the order the check sets (see below). |
| `statement` | What the texts do, in one plain sentence that a reader can check against them. Where `on_run_date` is `past` or `future`, a second sentence says until which day the finding held, or from which day it will hold. |
| `theorem` | The full Lean name of the theorem that restates the finding over only the norms involved. The run generates it, and the kernel checks it. |
| `state` | `candidate`, `confirmed` or `withdrawn`: see [States and reviews](#states-and-reviews). |
| `review` | The reading that confirmed or withdrew the finding; `null` while it is a candidate. |

Each entry of `texts`:

| Field | Meaning |
| --- | --- |
| `role` | The part the text plays: `citing` and `cited` for a reference, `amending` and `amended` for an amendment, `dated` for a text whose dates are impossible, `numbered` for each provision that carries a duplicate number. |
| `jurisdiction` | The jurisdiction whose mirror folder lists the norm. It may differ from the run's, when a provision cites another jurisdiction's law. |
| `norm` | The norm, under its publisher's identifier, such as `ZZ-A-2025-7`. |
| `provision` | The provision's id, as contract 1 forms it, such as `wage-act/6`; `null` when the text is the norm as a whole. A provision that the cited norm does not contain has the id it would have. |
| `version` | The date the wording read came into force; `null` for a norm as a whole, and for a provision the cited norm does not contain. |
| `language` | The language of the text read. |
| `raw_sha256` | The hash of the norm's raw copy that the run read. The text can be fetched from the evidence store under it. |
| `official_url` | The publisher's official page for the norm, or for the provision where the publisher gives it a page or an anchor of its own. Always `https`. |
| `authentic` | `false` when the text read is a consolidated text that its publisher marks as informative, not authentic. |

What each check puts in `texts`:

| Check | `texts` |
| --- | --- |
| `reference-to-repealed` | `citing`, then `cited`. Either may be a whole norm, when the finding rests on the publisher's relations between norms. A cited provision that is repealed is in the wording that records its repeal: the first, where several follow one another. |
| `reference-to-nothing` | `citing`, then `cited`. The cited text names a provision and has no `version`, since its norm does not contain it. |
| `impossible-dates` | One `dated` text, whose interval ends before it starts; or `amending`, then `amended`. |
| `duplicate-numbering` | Two or more `numbered` provisions, of one norm, in one version. Two provisions cannot share an id, so the parser tells them apart; in the example, `tax-code-2025/9-2` is the second provision numbered 9. |

`review`, when it is not `null`:

| Field | Meaning |
| --- | --- |
| `account` | The GitHub account that made the review, or that ran the second model. |
| `model` | The second model that read the texts, or `null` when a person read them. |
| `at` | When the review was made. |
| `note` | What the reader found, in one line. A withdrawal says how the parser misread the text. |

### Current, past or future

A finding of `reference-to-repealed` is true of some days: those on which the citing wording and its norm are in force and the cited norm, or the cited provision, is repealed. They are always one unbroken stretch, and `on_run_date` says how they lie beside the day of the run, `run.date` in the summary:

- `current`: the day of the run is one of them. The reference is broken in the law as it stands.
- `past`: the last of them is before the day of the run. The citing wording has been replaced or its norm has ended, or the cited provision has a text again.
- `future`: the first of them is after the day of the run. The repeal, or the citing wording, is published and has not taken effect.

Lean decides the value, and the finding's theorem states it with the day of the run, so the kernel checks both. `Claim.one_timing` in `AuditCore/Candidate.lean` proves that every finding whose theorem holds has exactly one of the three values, whatever the day. A reader who wants the problems in the law as it stands takes the findings that are `current`. The value can change from one run to the next while the finding, its id and its review stay the same.

### One citation, more than one finding

A provision can be repealed, given a text again and repealed again. Each stretch of days from a repeal up to the next text is a finding of its own, about the wording that opens the stretch, if the citing wording was in force on a day of it. So one citation can make more than one finding of `reference-to-repealed`, each with its own `cited` version and its own id: in the example, `wage-act/9` cites `wage-act/8`, which is repealed twice. Wordings that record a repeal and follow one another, with no text between them, are one stretch and one finding.

### The statement

The run renders the statement mechanically from the parsed structure; no person and no model writes it. It names the texts and says what they do, or what the publisher's data says about them, so that a reader with the official pages open can check it. It never says that a law is wrong, invalid or in conflict, and never what should be done about it. For example: "Provision wage-act/6 of ZZ-A-2025-7, in its wording in force from 1 January 2026, cites provision wage-act/5 of ZZ-A-2025-7, whose wording from 1 July 2026 records that it is repealed." A finding that does not hold on the day of the run says so in a second sentence, such as "This is past: it held until 30 September 2026, and provision wage-act/8 was given a text again from 1 October 2026." or "This is still to come: it will hold from 1 January 2027."

### Consolidated texts

A text with `authentic: false` is a consolidated text, which its publisher publishes for information; the authentic text is the gazette issue behind each version. A broken reference in it may come from the consolidation and not from the gazette. The site shows that note on every finding that involves such a text, which for Spain is every finding. The statement does not repeat it.

### Where the text is held

Each text carries what the site needs to show it without another file: the official page, and the hash of the raw copy the run read. The public evidence store serves a raw copy at `https://evidence.lefttocodify.com/sha256/<raw_sha256>`. That address is configuration for the site; nothing in these files or in their checks depends on it.

## The finding id

An id is the jurisdiction, the check and 16 hexadecimal digits, joined by colons: `ZZ:reference-to-repealed:d7a5d9e02d35a753`. The digits are the start of the SHA-256 of the finding's key:

1. Start with the check id.
2. Write one line for each text: its `role`, `jurisdiction`, `norm`, `provision`, `version` and `language`, joined by tabs, with an empty field for a `null`. None of these fields can hold a tab or a line break.
3. Sort those lines in code-point order, and put them after the check id, one per line, with no line break at the end.
4. Take the SHA-256 of the UTF-8 bytes, and keep its first 16 hexadecimal digits.

For the finding a person confirmed in the example, the key is (`\t` stands for a tab):

```text
reference-to-repealed
cited\tZZ\tZZ-A-2025-7\twage-act/5\t2026-07-01\ten
citing\tZZ\tZZ-A-2025-7\twage-act/6\t2026-01-01\ten
```

and this prints `d7a5d9e02d35a753`:

```sh
printf 'reference-to-repealed\ncited\tZZ\tZZ-A-2025-7\twage-act/5\t2026-07-01\ten\nciting\tZZ\tZZ-A-2025-7\twage-act/6\t2026-01-01\ten' \
  | shasum -a 256 | cut -c1-16
```

Why it is formed this way:

- **The same finding keeps its id from one run to the next.** The key holds only the check and the texts, so the run's date, `on_run_date`, the mirror commit, and the versions of the parser and the model do not change it. A review made in one run therefore applies in the next.
- **A new wording is a new finding.** The version is part of the key, so when a provision is amended, a finding about its new wording is a new candidate. A review holds only for the texts it read.
- **What may change without changing the finding is left out.** The raw copy's hash covers a whole norm and changes whenever any of its provisions does; the official link may move; the statement's wording may improve. None of these is in the key.
- **Order does not matter, roles do.** The lines are sorted, so a run may list the texts in any order and get the same id; the role is on each line, so swapping the citing and the cited text gives a different finding.
- **It reads at a glance.** The jurisdiction and the check are in the id, so ids from different jurisdictions or checks can never meet. With 64 bits of hash, two findings of one check in one jurisdiction are vanishingly unlikely to share an id, and the checker refuses a repeated id if they ever do.

Norm ids are the publisher's own, and provision ids are permanent in the project, so the key of a finding does not drift. If a parser ever had to change how it forms them, the findings it touches would get new ids and be read again.

## States and reviews

- A finding starts as a **candidate**, with `review: null`.
- It becomes **confirmed** once a person, or a second model, has read the texts it involves and found what its statement says.
- It becomes **withdrawn** once a reading has shown that the parser misread the text. A withdrawn finding stays in the file, so the share that held up can be counted, and it becomes a test case for the parser.

A finding is the same finding in every run that produces its id, so a review is recorded once, against the id, and every later run that produces the id gives it the same state and review. A finding whose texts a run no longer produces is not in that run's file; earlier releases keep it with its review. Reviews are recorded between runs in this repository, in two places: a maintainer's own in `reviews/<country>.jsonl`, one line for each reviewed finding, with its `id`, its `state` and its `review`; and those of contributors in batches. Where both review a finding, the maintainer's stands. The example's are in `examples/reviews.jsonl` and `examples/reviews/`.

### Batches of readings

An account claims 20 to 25 findings at a time, reads the texts of each, and answers for all of them in one file, `reviews/<country>/<claim>.json`. Its contract is `finding-batch/1`, defined by `finding-batch.schema.json`. A run turns each answer but `unsure` into the finding's state and review. A batch is on `main` only once a maintainer has had some of its answers, and every withdrawal, read a second time, so a withdrawal on `main` is one that was upheld. A batch is never edited once it is merged: a maintainer who decides otherwise writes the finding's review in `reviews/<country>.jsonl`, and a batch that should not count is taken out whole.

| Field | Meaning |
| --- | --- |
| `schema` | Always `finding-batch/1`. |
| `claim` | The number of the issue that granted the batch, which names the file. |
| `jurisdiction` | The jurisdiction whose findings were read. |
| `release` | The tag of the release the claim granted them from. The batch is checked against that release, even once a newer one is out. |
| `account` | The GitHub account that holds the claim: `account_id`, its permanent number, which identifies it, and `login`, its name when the batch was read. |
| `agent` | The agent that ran the model, or `null`. |
| `model` | The model that read the texts, with its version; `null` when a person read them. |
| `read_at` | When the reading ended. |
| `findings` | One entry for each finding the claim granted, sorted by `id`, at most 25. |
| `findings[].id` | The finding's id. |
| `findings[].answer` | `confirmed`, when the texts do what the statement says; `withdrawn`, when the parser misread them; `unsure`, when they do not settle it for the reader. At most 3 are `unsure`: those findings stay candidates until a maintainer decides them. |
| `findings[].quote` | The words of the citing wording that make the citation, or that the parser misread, copied exactly, 20 characters or more; `null` only for `unsure`. A quote is law text, under its publisher's terms, and is not published with the finding. |
| `findings[].note` | One line in English of at most 200 characters, with no link, mention or markup: which law the cited number belongs to and where the text shows it, how the parser misread it, or what the text leaves open. A note that relies on another official wording says which one. It becomes the review's `note`. |

## `complexity.json`

| Field | Meaning |
| --- | --- |
| `schema` | Always `complexity/1`. |
| `notice` | The same notice as in the summary. |
| `jurisdiction` | The jurisdiction of the run. |
| `run` | The same object as in `audit-summary.json`. |
| `norms` | One entry for each norm the parser read, sorted by `norm`. |

Each entry of `norms`:

| Field | Meaning |
| --- | --- |
| `norm` | The norm, under its publisher's identifier. |
| `provisions` | How many provisions the parser found in it. |
| `references_made` | How many references the parser found in its provisions, to any norm or provision. |
| `references_received` | How many references to it, or to its provisions, the parser found in the other norms of the collection. |
| `reference_chain_depth` | The measure `reference-chain-depth` for the norm: the greatest depth of any of its provisions, by the rules below. |
| `deepest_provision` | The id of the provision where that longest chain starts, as contract 1 forms it, the first in code-point order when several do; `null` when the depth is 0. |
| `provisions_in_loops` | How many of its provisions sit on a loop: references that lead back to where they started. |

The depth of a provision is how many references a reader must follow from it, on the longest chain, before reaching text that cites nothing further:

- A provision that cites nothing has depth 0. One that cites only provisions of depth 0 has depth 1.
- A reference to a whole norm, to a provision that its norm does not contain, or to text outside the collection counts as one step and ends the chain there. The audit cannot tell which part of a whole norm a reader would follow.
- Provisions that cite one another in a loop never lead to text that cites nothing, so the provisions of one loop count as one step together: the chain counts the loop once, then goes on from what its provisions cite outside it. A provision's reference to itself is not followed, and does not make a loop.

## Publishing

Each run of one jurisdiction is published as one release of this repository, with the three files as its assets under the names above. Its tag is `<jurisdiction>-<date>-<run>`: the `jurisdiction` and the `run.date` of `audit-summary.json`, and the number of the workflow run that made it, such as `ES-2027-01-04-12`. The tag is on the commit the run audited, `run.audit_commit`. It is made when the run starts, so a tag with no release is a run that has not ended or that failed, and is not to be read. The website reads, for each jurisdiction, the newest release whose tag starts with the jurisdiction and a hyphen. Earlier releases stay, so every earlier run can still be read with its findings and reviews. `.github/workflows/publish.yml` makes the releases, as the [README](../README.md#publishing-a-run) explains, and publishes nothing for a run that read no norm.

## Choices this contract makes

The project's design fixed the three files and most of what they hold. Where it left a field open, this contract chose:

- **The id**, as set out above.
- **`texts`, not a pair of provisions.** An impossible date involves one text, and duplicate numbering may involve more than two.
- **`rests_on`**, to keep findings that rest on what the publisher gives as data apart from findings that rest on the parser's reading of prose.
- **`run.audit_commit`**, so that a run can be repeated from its own files.
- **`collection.norms` beside `collection.norms_parsed`**, so that norms the parser could not read are counted, not hidden.
- **Counts in the summary**, though they follow from `faults.jsonl`, so the site can show them without reading every finding; the checker keeps them equal.
- **Checks held back, counted but not published.** A finding says something about a real text, so a check that reads prose is published only once a sample read by hand shows its candidates hold. The summary still says that it ran, why it is held back and what it found, so that a check held back is never shown as one that found nothing. `held_back` came into `audit-summary/1` before any run was published, so the contract kept its number.
- **`on_run_date`, not only days in the statement.** A reference that was broken for a month in 2010 and one that is broken today are both true findings, and only the second is a problem in the law as it stands. The field tells them apart without reading prose, and the summary counts each. It came with `finding/2` and `audit-summary/2`; no run was published under the first versions.
- **`by_check` as a list in a fixed order**, because check ids hold hyphens and keys are `snake_case`. Check ids are kebab-case values, like the project's other ids.
- **`theorem`**, naming the theorem the kernel checked, so each finding points to its proof.
- **`review.account` and `review.model`**, so that a reading by a second model is told apart from a person's, and is still tied to the account that ran it.
- **No titles and no law text.** A finding names its texts in its statement and links their official pages. Quoted law text stays under its publisher's terms; these files are under CC BY 4.0.
- **Statements rendered mechanically** from the parsed structure, so that no person and no model writes prose about the law.
- **Withdrawn findings kept in the file**, and the share that held up counted as `confirmed / (confirmed + withdrawn)`.
- **The notice in each JSON document**, not on each line of `faults.jsonl`, which the summary accompanies.
- **One file for measures**, with no state, so that a measure can never be read as a fault.

## Checking a run's files

`tools/schemas/check_output.py` reads a folder holding the three files of one run. It validates each JSON document, and each line of `faults.jsonl` on its own, against its schema with [check-jsonschema](https://github.com/python-jsonschema/check-jsonschema). Then it checks what a schema cannot: that each id follows from its check and texts, that no text appears twice in a finding, that a duplicate numbering stays within one norm and one version, that ids and norms are unique and sorted, that the summary's counts match the findings and the norms, that a check held back counts each of its findings by the day of the run, that no check held back has a finding in `faults.jsonl`, and that the three files describe one jurisdiction and one run.

The `lint` job runs it on `examples/` through the pre-commit hook `audit-output-examples`, which installs check-jsonschema pinned by commit:

```sh
uvx --python 3.12 pre-commit run audit-output-examples --all-files
```

Its tests run in the `test` job with the others, and need nothing installed:

```sh
uv run --python 3.12 --no-project python -m unittest discover -s tools/schemas/tests -t tools/schemas/tests
```

## Changing the contract

The website reads these files, so their shape changes only on purpose. Any change to what a file may hold is a new contract number, such as `finding/2`, made in one commit with its schema, its example, the checker and this page.
