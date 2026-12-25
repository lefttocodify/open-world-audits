# Open World Audits

The corpus audits of [Open World Laws](https://github.com/lefttocodify/open-world-laws), written in Lean 4. A corpus audit reads a country's whole collection of legislation as structure, and reports what is broken in it.

> Not legal advice, no warranty, and not an official publication. A finding is a structural observation about published text, never a statement that a law is invalid. See [`DISCLAIMER.md`](DISCLAIMER.md).

## What a corpus audit is

A cell of Open World Laws answers one chosen question for one jurisdiction. A corpus audit does the opposite: it reads every norm in a publisher's collection, and checks the structure that ties them together, such as which provisions cite which, and when each wording was in force. It needs no reading for meaning.

The audits run on their own schedule, beside the cells, and share nothing with the main repository but the text mirror, [`open-world-texts`](https://github.com/lefttocodify/open-world-texts). `texts-pin.toml` names the mirror commit an audit reads. `AuditCore` imports nothing from the main repository, and no job here holds a key to another repository or needs a secret.

## The three stages

Each country goes through three stages:

1. **Parse.** A pinned parser reads the raw copy of every norm, found through the hashes in the pinned mirror's manifest, and writes one small Lean data file per norm: its provisions, the status and dates of each, and the references each makes. Only structure goes into Lean, never law text.
2. **Check.** The shared check functions run over the whole country as compiled Lean, and list the candidates. This is evaluation, not proof.
3. **Prove.** For each candidate, a generated theorem restates it over only the norms involved, and Lean's kernel checks it. Each proof is small, so a run can split by norm across many jobs.

The run then writes three files, published together as a release of this repository: `audit-summary.json`, `faults.jsonl` and `complexity.json`. The website reads each country's latest release and builds the country's statute health tab from it. [`schemas/README.md`](schemas/README.md) explains every field.

## What it checks at launch

Every check is structural: it can be decided from the shape of the text.

| Check | Id | What a finding says |
| --- | --- | --- |
| Reference to something repealed | `reference-to-repealed` | A provision in force cites a norm, or a provision, that the publisher marks as repealed |
| Reference to nothing | `reference-to-nothing` | A provision cites a provision that the cited norm does not contain |
| Impossible dates | `impossible-dates` | An interval ends before it starts, or an amendment is dated before the norm it amends |
| Duplicate numbering | `duplicate-numbering` | Two provisions of one norm carry the same number in the same version |
| Depth of reference chains | `reference-chain-depth` | How many references a reader must follow from a provision before reaching text that cites nothing further. It is a measure, not a fault |

Nothing unreliable is published. A published finding says something specific about a real text, so a check that reads the text of provisions is published for a country only once a sample of its candidates, each read by hand against the texts it names, shows that they hold. A check held back still runs, and the run's `audit-summary.json` gives the reason and counts what it found, but `faults.jsonl` leaves its findings out. `Countries/<country>/audit.toml` lists the checks a country publishes and gives each other check its reason; [What Spain's data supports](#what-spains-data-supports) says which Spain publishes, and why.

Reading whole collections for meaning, such as two provisions that contradict each other, needs a model to read every text, and is not part of the audits at launch.

## What each check decides

The checks read the model a parser writes for each norm: its status and dates, the relations the publisher records to other norms, and its provisions, each with its versions. A version is one wording of a provision, in force from the day the publisher gives it until the next version, within the days its norm is in force and before the provision expires. A reference cites a norm as a whole, or a provision of a norm by its number; a check looks for the provisions of the cited norm that carry that number. [`AuditCore/Checks.lean`](AuditCore/Checks.lean) holds the checks, and [`AuditCore/Facts.lean`](AuditCore/Facts.lean) states each kind of finding as a proposition.

- **`reference-to-repealed`**, in three cases. The publisher records that a norm cites another norm, which it marks as repealed or annulled from a day on which the citing norm is still in force: a finding about the two norms as a whole, resting on the publisher's data. A wording of a provision, in force on some day after the cited norm is repealed or annulled, cites that norm as a whole, or one of its provisions. A wording cites a provision while a wording that only records that it is repealed, annulled or left without content stands in its place. The last two rest on the parser's reading. A spent norm is not repealed, and a reference within one norm counts. A reference that is the repeal or the amendment itself makes no finding: one from a norm that the publisher records as repealing the cited norm, and one to a repeal that the citing norm made. One citation can make more than one finding: a provision that was repealed, restored and repealed again was gone for two stretches of days, and each stretch that shares a day with the citing wording is one finding, about the notice that opens it. Notices that follow one another with no text between them are one stretch. A finding is true of the days on which the citing wording is in force and what it cites is repealed, and its `on_run_date` says whether the day of the run is one of them (`current`), or they are all before it (`past`) or after it (`future`). Lean decides this, and proves that every finding has exactly one of the three values.
- **`reference-to-nothing`**. A wording cites a provision of a norm in the collection, and no provision of that norm carries the cited number in any wording that holds on a day the citing wording is in force. This covers a number the norm never had, and a provision cited in a version where it did not exist: before it was made, or after it was renumbered. A reference to a norm as a whole, or to a norm outside the collection, makes no finding.
- **`impossible-dates`**. A norm ends before it comes into force; a version is followed by one that comes into force before it; a version comes into force after its provision expires; or a norm that amends or repeals another, by the publisher's relations or as the maker of one of its versions, is published before the norm it amends. All of these rest on dates and relations the publisher gives as data.
- **`duplicate-numbering`**. On some day, two or more provisions of one norm each have a wording in force that carries the same number, and that does not only record a repeal. There is one finding for each set of provisions, dated the first day the set holds.
- **`reference-chain-depth`**. Each provision is read in its last wording. A reference to a number leads to every provision of the cited norm whose last wording carries it. A reference to a norm as a whole, to a number no provision carries, or to text outside the collection is one step that ends the chain, and a provision's reference to itself is not followed. The provisions of a loop share one depth: one step for the loop, plus the longest chain out of it.

## Running an audit

[`tools/audit/run_audit.py`](tools/audit/run_audit.py) takes one country through the three stages, then checks the three files against contract 4. This runs the invented collection, as CI does; `ES --fixture fixtures/ES` runs Spain's fixture the same way:

```sh
uv run --python 3.12 --no-project python tools/audit/run_audit.py ZZ --fixture fixtures/ZZ --out out/ZZ
```

`Countries/<country>/audit.toml` names the mirror folders that make the country's collection, the parser that reads them, the executable that runs the checks, and the checks the country publishes. The run reads the current entry of each norm through the mirror's manifest, checking every hash on the way, and takes each raw copy from a local folder (`--evidence`) or from the evidence store at the address it is given (`--evidence-address`). No address is set by default, so a run reads no network unless it is told to. A raw copy that no place has leaves its norm out, and the run counts it as not parsed; a store that refuses or fails, after a few tries, stops the run instead. `--texts` reads a checkout of the mirror at the commit `texts-pin.toml` names; `--fixture` reads a fixture of this repository instead, and names this repository and its commit as the texts read. A run is dated the day it is made, unless `--date` gives another; a run over a fixture has a fixed date, so that the files it writes do not change from day to day.

A run writes:

- `Countries/<country>/Norms/<norm>.lean`, one small data file per norm, and `Collection.lean`, which lists them. [`tools/parser`](tools/parser) writes them with one adapter per publisher format, and leaves out, with a reason, any norm whose raw copy it cannot read or whose structure the model cannot hold.
- `Countries/<country>/Findings/<norm>.lean`, one file for each norm that is the first text of some finding, with the theorems of those findings. The theorem of a reference to something repealed names the day of the run and says how the finding stands on it. Each file imports only the norms its findings involve. Every theorem is in the namespace `Countries.<country>.Findings`, named by its check and the digits of its finding's id, and the finding's `theorem` field gives that name.
- `audit-summary.json`, `faults.jsonl` and `complexity.json`, in the folder `--out` names.

Each step can also run on its own, with `--step parse`, `build`, `join`, `check`, `prove` or `validate`, so a large country splits across jobs. `--step parse --shard i/n` parses the i-th of n shares of the norms, every n-th norm by id from the i-th, and takes only the raw copies of its share. The adapter still knows the name of every norm of the collection, so each norm reads as it does in a parse of the whole. `--step build --shard i/n` then builds the Lean files of the norms that share read, with the object files the country's executable links; each imports only `AuditCore.Model`, so n jobs share the compiler's work. `--step join` joins the shares: it writes `Collection.lean` and the summary of the parse, the same files however the parse was split, and the inputs of the check. Checking needs the whole collection, so one job does it: it builds the executable, which finds each norm built, wherever its share's build ran, as Lake knows a build by the hashes of its inputs, and runs the checks once over every norm. So the findings do not depend on how the run is split. The proofs need only the norms each file imports, so `--step prove --shard i/n` builds the i-th of n shares of the files of theorems, and n jobs share the kernel's work. Within each job, Lake builds the modules in parallel.

For the invented collection, ZZ, the files a run generates under `Countries/ZZ/` are committed: the build checks its proofs, and CI runs it end to end (`tools/ci/checks.py e2e`) to check that every launch check fires and that the run writes exactly the committed files. That run also remakes contract 4's example, [`schemas/examples`](schemas/examples), with the date, audit commit and reviews the example names, and must write exactly its three files. The same holds for Spain's fixture, ten norms in [`fixtures/ES`](fixtures/ES), whose files under `Countries/ES/` are committed and checked the same way, except that its checks need not all fire. CI runs it step by step, as the publish workflow runs a country, with its parse and its build in three shares and its proofs in two, so its files must not depend on how a run is split. A run of a real country's whole collection parses and proves it in the run's own jobs, writes over those files there, and commits nothing.

Reviews of findings are recorded in `reviews/<country>.jsonl`, one line per reviewed finding: its `id`, its `state`, `confirmed` or `withdrawn`, and its `review` as contract 4 gives it. A maintainer writes that file. The readings of a batch of findings that an account claimed are one file each, `reviews/<country>/<claim>.json`, under the contract [`finding-batch/1`](schemas/README.md#batches-of-readings). A run gives each finding the review recorded against its id, the maintainer's where both files hold one, and reports any review whose finding it no longer makes.

## Publishing a run

[`.github/workflows/publish.yml`](.github/workflows/publish.yml) runs the audit of each country that [`publish.toml`](publish.toml) lists, over the mirror commit that `texts-pin.toml` names, and publishes the three files of each run as a release of this repository. It runs each Monday, whenever `texts-pin.toml` or `publish.toml` changes on `main`, and by hand. It also runs each day at 01:37 UTC, for the countries with new reviews.

The daily run keeps a country only where `reviews/<country>/` or `reviews/<country>.jsonl` on `main` differs from the commit its newest release was made from; a country with no release runs where it has any review. It compares with the newest release and not the newest tag, since a run that failed or has not ended leaves a tag too. Where no country is kept, the run ends after the first job, says so in a notice, and makes no tag and no release. Where it cannot compare, it fails. A change to the parser or the checks alone waits for the weekly run.

- The first job reads `publish.toml` and `texts-pin.toml` with [`tools/audit/publish.py`](tools/audit/publish.py).
- For a run that publishes, the next job tags the commit the run audits, `<jurisdiction>-<date>-<run>`, such as `ES-2027-01-04-12`: the jurisdiction, the day the run started, which `audit-summary.json` gives, and the number of the workflow run. It does so at the start because GitHub refuses the workflow a release that targets a commit whose workflows differ from those of `main`, as after a merge during the run. A release on a tag that exists targets no commit.
- For each country, `parse_shards` jobs share the parse and the build of the norms, each with `--step parse --shard i/n`, then `--step build --shard i/n`: each checks out the manifest of the pinned mirror, takes the raw copies of its share of the norms from the evidence store at the address `publish.toml` gives, and keeps the Lean files of those norms, with what Lake built of them, for a day.
- Then one job gathers the shares and joins them, builds the country's executable from the norms they built, checks the collection, and validates the three files.
- Then `proof_shards` jobs share the country's proofs, each with `--step prove --shard i/n`.
- Once every job has passed, the last job checks that the tag is on the commit the run audited, and creates its release, with the three files as its assets. It publishes only from `main`, nothing for a run that read no norm, and nothing for a run already published.

`publish.toml` lists Spain. While it lists no country, the first job finds nothing to run, the run ends there, and nothing is published.

When only the release job failed, a maintainer runs it again, without the audit: `gh run rerun <run id> --failed`, or "Re-run failed jobs" on the run's page. The run keeps its number, its tag and its three files, so the release is the one it would have made. GitHub allows this for 30 days after the run started, and keeps the files as long. If the job fails again for the same reason, or the tag is gone, start a new run with `gh workflow run publish.yml --ref main`.

A run that fails leaves its tag, which running its failed jobs again needs. The tag is not a release: the claim job reads releases, and [`schemas/README.md`](schemas/README.md#publishing) tells the website to do the same. A maintainer may delete the tag of a run that will not be run again.

A **trial** runs one country through the same jobs without tagging or publishing it, whether or not `publish.toml` lists it, and from any branch: start the workflow by hand with the country as its `trial` input, as below. Its three files, and the summary of its parse, which gives each norm left out with its reason, are kept as the run's artifacts for 30 days, and the last job never runs.

```sh
gh workflow run publish.yml --ref main -f trial=ES
```

## What a run of Spain's whole collection needs

A [trial of 24 December 2026](https://github.com/lefttocodify/open-world-audits/actions/runs/51637377982) ran the whole collection on GitHub's hosted runners, over the mirror commit `aa9c918`, with `parse_shards` and `proof_shards` at 8. Every job passed, and the run took 49 minutes from start to end.

It read 12,507 of the collection's 12,511 norms, with 445,120 provisions. The other 4 are held only as the gazette first published them, with no consolidated text to read: BOE-A-1977-7445, BOE-A-1978-29843, BOE-A-1980-720 and BOE-A-2016-12598.

| Job | Time | Disk in use at its end |
| --- | --- | --- |
| Plan | 9 seconds | Not measured |
| Parse and build, 8 jobs | 10 to 16 minutes each | 65 GB, and an artifact of 229 to 243 MB |
| Join, check and validate, 1 job | 3 minutes 18 seconds | 76 GB, of which the job itself took about 13 GB |
| Prove, 8 jobs | 6 to 12 minutes for seven of them, and 30 minutes for the longest | 65 GB |

The disk of each runner held 145 GB, most of what was in use being there before the job began, so no job came near its end, nor near the six hours after which GitHub stops a job. The memory a job takes was not measured. The three files come to about 32 MB: `faults.jsonl` 29 MB and `complexity.json` 3.2 MB, before the two checks that Spain now holds back left `faults.jsonl`.

## What Spain's data supports

[`tools/parser/es_boe.py`](tools/parser/es_boe.py) reads the raw copies of the Agencia Estatal Boletín Oficial del Estado: each is the answer of its open data API for one norm of its collection of consolidated legislation, in XML, byte for byte. Some of what the checks need, the publisher gives as data; the rest the adapter reads from the text. The table says which is which for each check.

| Check | From the publisher's data | From the text |
| --- | --- | --- |
| `reference-to-repealed`, between two norms (`publisher-data`) | The relations the publisher records (CITA), and each norm's status and end date | Nothing |
| `reference-to-repealed`, from a wording (`parsed-text`) | The day each version comes into force, and the cited norm's status and end date | The norm and the number each reference cites, and the wordings that only record a repeal |
| `reference-to-nothing` (`parsed-text`) | The day each version comes into force | Each reference, and the numbers each provision carries |
| `impossible-dates` (`publisher-data`) | Each norm's dates, the days each version was published and comes into force, the norm that made each, the day the publisher stops showing a provision, and the relations | Nothing |
| `duplicate-numbering` (`parsed-text`) | The provisions, which are the publisher's blocks, and the day each version comes into force | The number each heading carries, and the parts of the norm |
| `reference-chain-depth`, a measure | Nothing | Every reference |

Spain publishes `reference-to-repealed`, whose three cases passed a reading of the third trial's findings, [below](#the-third-trial), and holds the other three checks back.

The [second trial](https://github.com/lefttocodify/open-world-audits/actions/runs/51637377982) of the whole collection made these findings, and samples of them were read against the texts they name. A finding holds if it is true and shows what the check looks for: a true statement about two dates that shows nothing wrong does not hold. A case passes only if at least 29 of 30 hold.

- The first reading was of 30 findings of each case, drawn at random with the seed `2026-12-24-b`, by an AI model, Claude, in the session that also wrote the parser's rules. It leaves out `reference-to-nothing`.
- The second was a review by a reader who had not written the rules, of 24 other findings of each case where a wording cites, drawn with the seed `fable-review-1`.

| Case | Findings | First reading: hold, of 30 | Second reading: hold, of 24 | Passed |
| --- | --- | --- | --- | --- |
| `reference-to-repealed`, one norm citing another, by the publisher's relations | 1,202 | 30 | Not read | In the first reading only |
| `reference-to-repealed`, a wording citing a norm as a whole | 10,139 | 29 | 20 | No |
| `reference-to-repealed`, a wording citing a provision | 13,570 | 30 | 24, of which one does not hold today | In both, with no misreading |
| `impossible-dates` | 81 | 14 | Not read | No |
| `duplicate-numbering` | 129 | 21 | Not read | No |
| `reference-to-nothing` | 10,369 | Not read | Not read | No |

- **`reference-to-repealed`.** The case of a wording that cites a norm did not pass in this trial. In the five findings that do not hold, one in the first reading and four in the second, the parser read as a reference a norm named in the title of another norm (3), the regulation that a decree approves, named before the decree (1), or the change itself, where a law amends another (1). The parser now takes the names of norms from their official titles, and those findings are tests or no longer arise. The case passed in the third trial.
- **Findings of a past day.** In 11 of the 48 findings of the second reading, the citing wording had since been replaced (5) or its whole norm repealed (6), and in one more the cited article had been restored. Each is true of a past day, and a reader could take it for a problem in the law as it stands. Each finding now says in `on_run_date` whether it holds on the day of the run.
- **`impossible-dates`.** Of the 16 that do not hold, 13 name a norm that amends or repeals another published after it. The state gazette published many regional laws, most of them Basque, years after their own gazette did, and not in order. The other 3 name a norm repealed before it was due to come into force. The 14 that hold are slips in the publisher's dates, such as an end in 2003 for BOE-A-2020-5835, an order of 2020.
- **`duplicate-numbering`.** Of the 9 that do not hold, 4 are numbers the adapter reads short, such as "40 bis bis" as "40 bis". Two are the final dispositions of a norm and of the text it approves, which the adapter does not tell apart, and 2 are one article shown both alone and in a range left without effect, "Artículos 56 a 64". The last is a heading of a chapter that the publisher titles as an article.
- **`reference-to-nothing`.** On an earlier sample of 168 norms it made 12 candidates, and none held: each cites a provision of another norm, which the text names where or as the adapter does not read it.
- **`reference-chain-depth`.** The measure found the longest chain at article 136 of BOE-A-1986-10638, 36 references deep. No sample of it was read.

On the fixture, the adapter read the number of each of its 169 provisions correctly, and found the three wordings that only record a repeal or an annulment, and no others. Each of the 170 references it reads in the provisions' last wordings points where the text points, and a reading by hand found none that it misses. Where the publisher stops showing a block, as when it replaces the blocks of several repealed articles with one, it gives the day (`fecha_caducidad`), and the adapter reads that day as the one on which the provision expires.

For a repealed article, that day is not always its last. The publisher often gives the day before the repeal took effect, or the day the repeal was published, though the article held until the repeal took effect: it stops showing article 604 of BOE-A-1882-6036 on 4 November 2009, when Ley 13/2009 was published, and that law emptied the article on 4 May 2010. So where a provision's last wording holds nothing but the notice of its repeal, and the end day is the day before that wording starts or the day it was published, the adapter ends the provision on the day the notice starts. In a first trial of the whole collection, this was so of 615 and of 668 provisions. In 12 more the two days have neither relation: they disagree, and make a finding.

The publisher gives the same day of publication where a norm changes a provision, or gives it another number, and does not end it. So where the last wording is still a text, published on the end day, that day is not read as its end. The provision ends when that wording starts if the wording or the publisher's note on it says that it is repealed, and otherwise has no end day: 44 provisions of that trial. A provision whose end day falls after it was published and before it took effect was never in force, and is left out: 36 provisions, in two norms. The summary of the parse counts each of these cases.

### The third trial

A [third trial](https://github.com/lefttocodify/open-world-audits/actions/runs/51649448608), dated 24 December 2026, ran with those changes, and read 12,507 norms. These are its findings of `reference-to-repealed`, by whether they hold on the day of the run, and how many hold of a sample of each case, 30 drawn at random with the seed `fable-review-3`. An AI model, Claude, read each against the texts it names, in a session that did not write the parser's rules. No person has checked that reading. The bar is the same, 29 of 30:

| Case | Findings | Current | Past | Future | Hold, of 30 read | Passed |
| --- | --- | --- | --- | --- | --- | --- |
| One norm citing another, by the publisher's relations | 1,202 | 1,003 | 199 | 0 | 29, and 12 of 12 more | Yes |
| A wording citing a norm as a whole | 9,850 | 6,819 | 3,024 | 7 | 30 | Yes |
| A wording citing a provision | 13,605 | 8,820 | 4,763 | 22 | 29 | Yes |
| All | 24,657 | 16,642 | 7,986 | 29 | 88 of 90 | |

The 30 of the first case happened to be all current, so 12 of its past findings were read too.

Of the citations of a provision that a notice records as repealed, 61 make two findings and none makes more, since the provision was repealed, restored and repealed again: in 55 the first is past and the second current, and in 6 both are past. In all, 227 findings are past because the cited provision was given a text again. The findings gather on few laws: 4,740 of the 24,657 cite one, Ley 30/1992 (BOE-A-1992-26318), on administrative procedure. A finding does not say that the reference does harm: some are in provisions whose purpose has passed, such as a budget law's for one year.

Where the citing norm itself repealed the provision it cites, there is no finding, even if the notice of another norm follows its own with no text between them. In the second trial's data this leaves out 18 citations. One is article 32 of BOE-A-2014-7064, which cites article 79 of BOE-A-2003-13616: BOE-A-2014-7064 itself repealed that article on 5 July 2014, and the notice of a later law, BOE-A-2014-10517, took the place of its own.

These misreadings are known, and the files Spain publishes hold them:

- **Another law's article taken for the norm's own.** A provision that amends another law often names that law once, and then only the articles it changes: article 27 of BOE-A-2013-10074 amends the income tax law, and the third trial read its "Se añade un nuevo apartado 1 al artículo 68" as article 68 of BOE-A-2013-10074 itself. This is the finding that does not hold in the case of a wording that cites a provision. The release ES-2026-12-24-9 holds these misreadings: of its 1,985 findings where a norm cites a provision of its own, 122, from 41 norms, rest only on words of this form, by a count made with patterns, which is an estimate and not a bound. The parser now reads such an article as the amended law's where the first paragraph of the wording, or else its heading, names one law that it changes. In a [trial with that change](https://github.com/lefttocodify/open-world-audits/actions/runs/51659660317), on the same texts, 81 findings disappeared, 64 current and 17 past, and none appeared, which leaves 24,576. By the same count, 43 of this form remain, from 15 norms. In most of them the wording does not name the amended law by a number that the parser reads, or names two laws, and in doubt the parser keeps the reference. At least one of the 43 is no misreading: final disposition 18 of BOE-A-2015-8469 does cite its own article 1.
- **A law's article taken for the regulation's own.** A regulation that applies a law goes on citing that law's articles by number alone: article 229 of the Reglamento Hipotecario (BOE-A-1947-3843) names "la regla 12 del artículo 131", which is the Ley Hipotecaria's, and the parser read the regulation's own article 131, which had no rules. The first checked batch withdrew two findings of this kind. In a real decreto, a decreto or an orden, the parser now reads one article cited with no norm as text outside the collection where the words name a part that no wording of the regulation's own article has, or where the same wording cites the article of that number of another norm it names. In the release ES-2026-12-24-14, 439 of the 24,576 findings rest only on an article or a disposition that a decree, an order or a decree-law cites with no norm, and that the parser read as its own. The change removes 12 of them, 7 current, 4 past and 1 future. An AI model, Claude, which also wrote the rule, read all 12 against the texts, and none held. Some of this kind remain: article 174 of BOE-A-1986-10638 cites "(artículo 57)" of the water law it has just named, and gives neither sign. Three more are in Real Decreto-ley 6/2022 (BOE-A-2022-4972), which the rule does not cover, as a decree-law is no regulation.
- **A slip in the publisher's data.** The publisher records that BOJA-b-2020-90100 cites BOE-A-2020-4209, which is Real Decreto-ley 12/2020, and its own words beside that id name Real Decreto-ley 11/2020. This is the finding that does not hold in the case of one norm citing another.
- **A law named in another's title.** Where an official title names a law without its number, the parser can read that name as a reference: article 22 of BOE-A-2018-9463 to Ley 12/1989, and article 40 of BOE-A-1966-20178 to Ley 17/2009. Both laws are in force, so neither makes a finding, but both count among the references of `complexity.json`.

[`Countries/ES/audit.toml`](Countries/ES/audit.toml) names `reference-to-repealed` as the check to publish, and holds the other three back, each with its reason. `publish.toml` lists Spain, so a run on `main` publishes.

## What a finding is, and is not

- **A statement about the text as a parser read it.** Lean proves each finding from a structural model of the norms involved, and that model comes from a parser, which can misread. So a finding starts as a **candidate**. It becomes **confirmed** once a person, or a second model, has read the texts it involves, and **withdrawn** if that reading shows the parser misread them. A withdrawn finding becomes a test case for the parser.
- **Plain wording.** A finding says what the text does, such as "this article cites an article of another norm, which the publisher marks as repealed". It never says that a law is wrong or invalid, or what anyone should do about it. It names the provisions involved, with links to their official pages.
- **Not legal advice, and not a cell.** A finding has no trust level and counts toward none of the board's numbers.
- **Consolidated texts.** Spain's consolidated texts are informative, not authentic, so a broken reference in one may come from the consolidation and not from the gazette. Every Spanish finding says so.

To confirm or dispute a finding, open an issue with the "Confirm or dispute a finding" form. [`docs/checking-findings.md`](docs/checking-findings.md) says how an account checks findings in batches, and what a confirmation means.

## Limits

- A structural finding is not a legal defect. A reference to a repealed article may be harmless, or saved by a transitional rule elsewhere.
- The parser is the weak point. The published share of candidates that held up when read is the measure of how far a candidate can be trusted.
- An audit covers a publisher's consolidated collection, which is a selection, and reads informative texts, not the authentic ones.

## Scope at launch

Spain only: the whole of the Spanish official gazette's collection of consolidated legislation, with the checks above. That collection is the gazette's own selection, mainly laws, state and regional, and state norms of other ranks; it is not every norm ever published. Other countries wait until the Spanish audit has shown what the model needs. A new country is then a parser for one publisher's format, and nothing else.

## Where it stands

This repository holds the shared model and the five checks, with their tests over a small invented world; the export and the generated proofs; the parser, with the adapters of the invented publisher's format and of the BOE's consolidated legislation; and the run, which takes the invented collection and ten Spanish norms end to end in CI. It also holds the checks of its own style and commits, the text mirror pin, and contract 4, the three files a run publishes, with an example that the run of the invented collection writes. The workflow has run the whole of Spain's collection as a trial, with every proof checked, and samples of its findings have been read against the texts they name. The three cases of `reference-to-repealed` passed the last reading, and the other three checks are held back. `publish.toml` lists Spain, so the workflow publishes a run of it each week, and whenever the pin of the text mirror moves.

## Build and check

You need [elan](https://github.com/leanprover/elan), Lean's toolchain manager, and [uv](https://docs.astral.sh/uv/). `lean-toolchain` pins Lean 4.36.0, which elan installs on the first build. The package uses Lean's core library only.

```sh
lake build --wfail                                                  # the Lean package and its tests, warnings as errors
uvx --python 3.12 pre-commit run --all-files                        # every lint hook
uv run --python 3.12 --no-project python tools/ci/checks.py tests   # every unit test
uv run --python 3.12 --no-project --with "check-jsonschema@git+https://github.com/python-jsonschema/check-jsonschema@5cd68003238a7d47422b94d96a5fa492667cc92c" \
  python tools/ci/checks.py e2e                                     # each fixture, end to end
```

CI runs the same commands in four jobs: `lint`, `test`, `build`, which also runs each fixture end to end, and `commits`, which checks each commit message and replays the other checks on every commit of a pull request. The run end to end validates its files with check-jsonschema, pinned as the lint hooks pin it. The unit tests of Spain's provision ids read the mirror's test vectors at the commit `texts-pin.toml` names: the first run fetches that commit from GitHub, with the contents of only the files it reads, into `.lake/texts`, or into the folder `TEXTS_CACHE` names. Each country is a library of its own, so it builds apart from the others, as in `lake build ZZ` or `lake build ES`.

## Layout

```text
AuditCore/       the model, the checks, the export and the proofs that every country shares
AuditTests/      the tests of AuditCore, which the build runs
Countries/       one library per country: its audit.toml, its executable, and the files a run generates
fixtures/        raw copies and norm entries that a run can read without the mirror: ZZ is invented, ES is Spain's
schemas/         contract 4: the files an audit run publishes, with an example the invented run writes
texts-pin.toml   the commit of the text mirror that an audit reads
publish.toml     the countries the scheduled workflow runs and publishes, and where it takes raw copies from
tools/audit/     the run: reading the mirror, gathering raw copies, the six steps, and publishing a run
tools/ci/        the helpers CI runs: the test, replay and end-to-end runner, the Lean installer
tools/lint/      the style kit's checks of Lean files and commit messages
tools/parser/    the parser: one adapter per publisher format, the Lean data files it writes, and the join of its shares
tools/pin/       reading a file of the mirror at the commit texts-pin.toml names, and the test of the pin
tools/schemas/   the check of an audit run's files against contract 4
docs/style.md    the style rules shared by the three repositories
```

## Licences

- Code (Lean, Python and the workflows): Apache-2.0, see [`LICENSE`](LICENSE).
- Findings, measures, other data and documentation: CC BY 4.0, see [`LICENSE-DATA`](LICENSE-DATA). Credit them as "Open World Laws contributors, lefttocodify.com".
- Law text is under neither licence. Where it is quoted, it stays under its publisher's terms: see [`NOTICE`](NOTICE).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md).
