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

- **`reference-to-repealed`**, in three cases. The publisher records that a norm cites another norm, which it marks as repealed or annulled from a day on which the citing norm is still in force: a finding about the two norms as a whole, resting on the publisher's data. A wording of a provision, in force on some day after the cited norm is repealed or annulled, cites that norm as a whole, or one of its provisions. A wording cites a provision whose wording at the time only records that it is repealed, annulled or left without content. The last two rest on the parser's reading. A spent norm is not repealed, and a reference within one norm counts. A reference that is the repeal or the amendment itself makes no finding: one from a norm that the publisher records as repealing the cited norm, and one to a wording that the citing norm made.
- **`reference-to-nothing`**. A wording cites a provision of a norm in the collection, and no provision of that norm carries the cited number in any wording that holds on a day the citing wording is in force. This covers a number the norm never had, and a provision cited in a version where it did not exist: before it was made, or after it was renumbered. A reference to a norm as a whole, or to a norm outside the collection, makes no finding.
- **`impossible-dates`**. A norm ends before it comes into force; a version is followed by one that comes into force before it; a version comes into force after its provision expires; or a norm that amends or repeals another, by the publisher's relations or as the maker of one of its versions, is published before the norm it amends. All of these rest on dates and relations the publisher gives as data.
- **`duplicate-numbering`**. On some day, two or more provisions of one norm each have a wording in force that carries the same number, and that does not only record a repeal. There is one finding for each set of provisions, dated the first day the set holds.
- **`reference-chain-depth`**. Each provision is read in its last wording. A reference to a number leads to every provision of the cited norm whose last wording carries it. A reference to a norm as a whole, to a number no provision carries, or to text outside the collection is one step that ends the chain, and a provision's reference to itself is not followed. The provisions of a loop share one depth: one step for the loop, plus the longest chain out of it.

## Running an audit

[`tools/audit/run_audit.py`](tools/audit/run_audit.py) takes one country through the three stages, then checks the three files against contract 4. This runs the invented collection, as CI does; `ES --fixture fixtures/ES` runs Spain's fixture the same way:

```sh
uv run --python 3.12 --no-project python tools/audit/run_audit.py ZZ --fixture fixtures/ZZ --out out/ZZ
```

`Countries/<country>/audit.toml` names the mirror folders that make the country's collection, the parser that reads them, the executable that runs the checks, and the checks the country publishes. The run reads the current entry of each norm through the mirror's manifest, checking every hash on the way, and takes each raw copy from a local folder (`--evidence`) or from the evidence store at the address it is given (`--evidence-address`). No address is set by default, so a run reads no network unless it is told to. A raw copy that no place has leaves its norm out, and the run counts it as not parsed; a store that refuses or fails, after a few tries, stops the run instead. `--texts` reads a checkout of the mirror at the commit `texts-pin.toml` names; `--fixture` reads a fixture of this repository instead, and names this repository and its commit as the texts read.

A run writes:

- `Countries/<country>/Norms/<norm>.lean`, one small data file per norm, and `Collection.lean`, which lists them. [`tools/parser`](tools/parser) writes them with one adapter per publisher format, and leaves out, with a reason, any norm whose raw copy it cannot read or whose structure the model cannot hold.
- `Countries/<country>/Findings/<norm>.lean`, one file for each norm that is the first text of some finding, with the theorems of those findings. Each file imports only the norms its findings involve. Every theorem is in the namespace `Countries.<country>.Findings`, named by its check and the digits of its finding's id, and the finding's `theorem` field gives that name.
- `audit-summary.json`, `faults.jsonl` and `complexity.json`, in the folder `--out` names.

Each step can also run on its own, with `--step parse`, `build`, `join`, `check`, `prove` or `validate`, so a large country splits across jobs. `--step parse --shard i/n` parses the i-th of n shares of the norms, every n-th norm by id from the i-th, and takes only the raw copies of its share. The adapter still knows the name of every norm of the collection, so each norm reads as it does in a parse of the whole. `--step build --shard i/n` then builds the Lean files of the norms that share read, with the object files the country's executable links; each imports only `AuditCore.Model`, so n jobs share the compiler's work. `--step join` joins the shares: it writes `Collection.lean` and the summary of the parse, the same files however the parse was split, and the inputs of the check. Checking needs the whole collection, so one job does it: it builds the executable, which finds each norm built, wherever its share's build ran, as Lake knows a build by the hashes of its inputs, and runs the checks once over every norm. So the findings do not depend on how the run is split. The proofs need only the norms each file imports, so `--step prove --shard i/n` builds the i-th of n shares of the files of theorems, and n jobs share the kernel's work. Within each job, Lake builds the modules in parallel.

For the invented collection, ZZ, the files a run generates under `Countries/ZZ/` are committed: the build checks its proofs, and CI runs it end to end (`tools/ci/checks.py e2e`) to check that every launch check fires and that the run writes exactly the committed files. That run also remakes contract 4's example, [`schemas/examples`](schemas/examples), with the date, audit commit and reviews the example names, and must write exactly its three files. The same holds for Spain's fixture, ten norms in [`fixtures/ES`](fixtures/ES), whose files under `Countries/ES/` are committed and checked the same way, except that its checks need not all fire. CI runs it step by step, as the publish workflow runs a country, with its parse and its build in three shares and its proofs in two, so its files must not depend on how a run is split. A run of a real country's whole collection parses and proves it in the run's own jobs, writes over those files there, and commits nothing.

Reviews of findings are recorded in `reviews/<country>.jsonl`, one line per reviewed finding: its `id`, its `state`, `confirmed` or `withdrawn`, and its `review` as contract 4 gives it. A run gives each finding the review recorded against its id, and reports any review whose finding it no longer makes.

## Publishing a run

[`.github/workflows/publish.yml`](.github/workflows/publish.yml) runs the audit of each country that [`publish.toml`](publish.toml) lists, over the mirror commit that `texts-pin.toml` names, and publishes the three files of each run as a release of this repository. It runs each Monday, whenever `texts-pin.toml` or `publish.toml` changes on `main`, and by hand.

- The first job reads `publish.toml` and `texts-pin.toml` with [`tools/audit/publish.py`](tools/audit/publish.py).
- For each country, `parse_shards` jobs share the parse and the build of the norms, each with `--step parse --shard i/n`, then `--step build --shard i/n`: each checks out the manifest of the pinned mirror, takes the raw copies of its share of the norms from the evidence store at the address `publish.toml` gives, and keeps the Lean files of those norms, with what Lake built of them, for a day.
- Then one job gathers the shares and joins them, builds the country's executable from the norms they built, checks the collection, and validates the three files.
- Then `proof_shards` jobs share the country's proofs, each with `--step prove --shard i/n`.
- Once every job has passed, the last job creates the release `<jurisdiction>-<date>-<run>`, such as `ES-2027-01-04-12`: the jurisdiction and the date of `audit-summary.json`, and the number of the workflow run. Its tag is on the commit the run audited, and its assets are the three files. It publishes only from `main`, nothing for a run that read no norm, and nothing for a run already published.

While `publish.toml` lists no country, the first job finds nothing to run, the run ends there, and nothing is published. To switch it on for Spain, set `countries = ["ES"]` in `publish.toml`. Merging that change starts the first run that publishes.

A **trial** runs one country through the same jobs without publishing it, whether or not `publish.toml` lists it, and from any branch: start the workflow by hand with the country as its `trial` input, as below. Its three files, and the summary of its parse, which gives each norm left out with its reason, are kept as the run's artifacts for 30 days, and the last job never runs.

```sh
gh workflow run publish.yml --ref main -f trial=ES
```

## What a run of Spain's whole collection needs

No run of the whole collection has been made, as the evidence store does not serve its raw copies yet. The publisher lists 12,507 norms, whose raw copies come to about 2.1 GB, the largest about 92 MB (BOE-A-2023-26631). What could be measured was measured on a laptop with 10 processor cores, over the sample of 168 norms that [What Spain's data supports](#what-spains-data-supports) describes, over that largest raw copy, and over a synthetic collection of 12,600 norms, the sample copied 75 times under other ids, which built and ran whole. With `parse_shards` and `proof_shards` at 8:

| Step | Measured | In each job |
| --- | --- | --- |
| Parse | The sample's 26 MB of raw copies in 3.5 seconds, one norm at a time. The 92 MB raw copy in 1.2 seconds, with 1 GB of memory | 1 of 8 parse jobs: about 1,600 norms, from about 260 MB of raw copies |
| Build | The 12,600 norms in 16 minutes, 2 hours of processor time, with 10.8 GB of what Lake builds, which zips to 1.75 GB | The same parse job: about 1.4 GB, kept as an artifact of about 220 MB |
| Check | From the built norms, `Collection.lean` and the executable, 0.8 GB, in 30 seconds, with 4.9 GB of memory. The checks in 6 seconds, with 0.4 GB | The one check job, which holds what every share built |
| Prove | One eighth of the 3,000 files of theorems in 30 seconds, with 0.5 GB | 1 of 8 prove jobs |
| Validate | The three files, with 8,400 findings, in 5 seconds | The check job |

What could not be measured:

- **Time on a hosted runner.** A hosted runner for a public repository has 4 processors and 16 GB of memory, and stops a job after six hours. This package builds from scratch in 9 seconds in CI and in 3.8 on the laptop. At that ratio or a little worse, the build of the whole collection would take one runner about 40 to 80 minutes, so each of the 8 parse jobs about 5 to 10 minutes, and the check job, which links and runs what they built, a few minutes. No job should come near six hours, but none has run.
- **Disk.** The check job holds what every share built, about 11 GB for 12,600 norms, beside the executable and the Lean toolchain, which take about 4 GB on the laptop: about 15 GB in all, against the 14 GB of disk GitHub states for such a runner. How much room a runner has free has not been measured, so this job is the first to watch. If it runs out of disk, it needs room made on the runner, such as by removing preinstalled tools it does not use, or a larger runner.
- **The real norms.** The synthetic collection repeats 168 real norms. The real collection holds larger ones, such as the codes, whose files take longer to build and whose proofs take more memory: a finding about a synthetic norm of 6,000 provisions took 4.2 GB to prove. A norm of more than 1,000 provisions is listed in parts, so no norm stops the build, but how long the largest take is not known.
- **The evidence store.** How long a share takes to download its raw copies depends on the store.

## What Spain's data supports

[`tools/parser/es_boe.py`](tools/parser/es_boe.py) reads the raw copies of the Agencia Estatal Boletín Oficial del Estado: each is the answer of its open data API for one norm of its collection of consolidated legislation, in XML, byte for byte. Some of what the checks need, the publisher gives as data; the rest the adapter reads from the text. The table says which is which for each check, and how the adapter did on the fixture's ten norms and on a wider sample of 168 norms of the collection, which the repository does not keep: the 68 norms of an earlier sample, the fixture's among them, and 100 more drawn at random from the publisher's list of the collection. Each candidate was read by hand against the texts it names.

| Check | From the publisher's data | From the text | On the fixture, and on the sample |
| --- | --- | --- | --- |
| `reference-to-repealed`, between two norms (`publisher-data`) | The relations the publisher records (CITA), and each norm's status and end date | Nothing | 1 candidate, which holds; 6 of 6 hold on the sample |
| `reference-to-repealed`, from a wording (`parsed-text`) | The day each version comes into force, and the cited norm's status and end date | The norm and the number each reference cites, and the wordings that only record a repeal | 2 candidates, which hold; 87 of 87 hold on the sample |
| `reference-to-nothing` (`parsed-text`) | The day each version comes into force | Each reference, and the numbers each provision carries | No candidate on the fixture. On the sample, 12, none of which holds: each cites a provision of another norm, which the text names where or as the adapter does not read it, as in "artículo 34.1.g) 2. i) de la Ley 10/2014", in "artículo 89.1 y las denuncias del artículo 86 del Estatuto de los Trabajadores", in "artículo 13 de este reglamento" for a regulation of the European Union, or in an earlier sentence |
| `impossible-dates` (`publisher-data`) | Each norm's dates, the days each version was published and comes into force, the norm that made each, the day the publisher stops showing a provision, and the relations | Nothing | No candidate; on the sample, 1 of 1 holds: article 123 of BOE-A-1997-21040 has a wording in force from a month after the day the publisher stops showing it. Three provisions whose wordings the publisher lists out of order, article 5 of BOE-A-2021-5771, article 11 of BOE-A-1975-9248 and article 55 of BORM-s-2000-90008, make no finding: in the order they were published, their days follow one another |
| `duplicate-numbering` (`parsed-text`) | The provisions, which are the publisher's blocks, and the day each version comes into force | The number each heading carries, and the parts of the norm | No candidate; on the sample, 1 of 1 holds: in 2013 and 2014, the annex of BOA-d-2005-90006 has two final dispositions, titled "Disposición final única ante" and "Disposición final única" |
| `reference-chain-depth`, a measure | Nothing | Every reference | The longest chain is 4 references, from article 6 of BOE-A-2020-3692 through BOE-A-1981-12774, and the one loop joins article 4 of BOE-A-2011-17402 and its fourth transitional disposition, both as the texts read |

On the fixture, the adapter read the number of each of its 169 provisions correctly, and found the three wordings that only record a repeal or an annulment, and no others. Each of the 170 references it reads in the provisions' last wordings points where the text points, and a reading by hand found none that it misses. Where the publisher stops showing a block, as when it replaces the blocks of several repealed articles with one, it gives the day (`fecha_caducidad`), and the adapter reads that day as the one on which the provision expires.

For a repealed article, that day is not always its last. The publisher often gives the day before the repeal took effect, or the day the repeal was published, though the article held until the repeal took effect: it stops showing article 604 of BOE-A-1882-6036 on 4 November 2009, when Ley 13/2009 was published, and that law emptied the article on 4 May 2010. So where a provision's last wording holds nothing but the notice of its repeal, and the end day is the day before that wording starts or the day it was published, the adapter ends the provision on the day the notice starts. In the first run of the whole collection, this was so of 615 and of 668 provisions. In 12 more the two days have neither relation: they disagree, and make a finding.

The publisher gives the same day of publication where a norm changes a provision, or gives it another number, and does not end it. So where the last wording is still a text, published on the end day, that day is not read as its end. The provision ends when that wording starts if the wording or the publisher's note on it says that it is repealed, and otherwise has no end day: 44 provisions of the first run. A provision whose end day falls after it was published and before it took effect was never in force, and is left out: 36 provisions, in two norms. The summary of the parse counts each of these cases.

Spain publishes `reference-to-repealed`, `impossible-dates` and `duplicate-numbering`, whose candidates held on the sample, and holds `reference-to-nothing` back, as [`Countries/ES/audit.toml`](Countries/ES/audit.toml) records: no sample read by hand has yet shown that its candidates hold, and none of the 12 it made on the sample does.

## What a finding is, and is not

- **A statement about the text as a parser read it.** Lean proves each finding from a structural model of the norms involved, and that model comes from a parser, which can misread. So a finding starts as a **candidate**. It becomes **confirmed** once a person, or a second model, has read the texts it involves, and **withdrawn** if that reading shows the parser misread them. A withdrawn finding becomes a test case for the parser.
- **Plain wording.** A finding says what the text does, such as "this article cites an article of another norm, which the publisher marks as repealed". It never says that a law is wrong or invalid, or what anyone should do about it. It names the provisions involved, with links to their official pages.
- **Not legal advice, and not a cell.** A finding has no trust level and counts toward none of the board's numbers.
- **Consolidated texts.** Spain's consolidated texts are informative, not authentic, so a broken reference in one may come from the consolidation and not from the gazette. Every Spanish finding says so.

To confirm or dispute a finding, open an issue with the "Confirm or dispute a finding" form.

## Limits

- A structural finding is not a legal defect. A reference to a repealed article may be harmless, or saved by a transitional rule elsewhere.
- The parser is the weak point. The published share of candidates that held up when read is the measure of how far a candidate can be trusted.
- An audit covers a publisher's consolidated collection, which is a selection, and reads informative texts, not the authentic ones.

## Scope at launch

Spain only: the whole of the Spanish official gazette's collection of consolidated legislation, with the checks above. That collection is the gazette's own selection, mainly laws, state and regional, and state norms of other ranks; it is not every norm ever published. Other countries wait until the Spanish audit has shown what the model needs. A new country is then a parser for one publisher's format, and nothing else.

## Where it stands

This repository holds the shared model and the five checks, with their tests over a small invented world; the export and the generated proofs; the parser, with the adapters of the invented publisher's format and of the BOE's consolidated legislation; and the run, which takes the invented collection and ten Spanish norms end to end in CI. It also holds the checks of its own style and commits, the text mirror pin, and contract 4, the three files a run publishes, with an example that the run of the invented collection writes. The run of Spain's whole collection waits for the evidence store, and so does the workflow that publishes each run as a release: `publish.toml` lists no country until then.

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
