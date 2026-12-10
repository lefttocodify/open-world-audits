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

The run then writes three files, published together as a release of this repository: `audit-summary.json`, `faults.jsonl` and `complexity.json`. The website reads the latest release and builds a country's statute health tab from them. [`schemas/README.md`](schemas/README.md) explains every field.

## What it checks at launch

Every check is structural: it can be decided from the shape of the text.

| Check | Id | What a finding says |
| --- | --- | --- |
| Reference to something repealed | `reference-to-repealed` | A provision in force cites a norm, or a provision, that the publisher marks as repealed |
| Reference to nothing | `reference-to-nothing` | A provision cites a provision that the cited norm does not contain |
| Impossible dates | `impossible-dates` | An interval ends before it starts, or an amendment is dated before the norm it amends |
| Duplicate numbering | `duplicate-numbering` | Two provisions of one norm carry the same number in the same version |
| Depth of reference chains | `reference-chain-depth` | How many references a reader must follow from a provision before reaching text that cites nothing further. It is a measure, not a fault |

Reading whole collections for meaning, such as two provisions that contradict each other, needs a model to read every text, and is not part of the audits at launch.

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

This repository holds the foundations and the shared model: the Lean package, with the types every country's data is written in and their tests; the checks of its own style and commits; the text mirror pin; and contract 4, the three files a run publishes, with a made-up example. The checks, the export, the parser and Spain's data come next.

## Build and check

You need [elan](https://github.com/leanprover/elan), Lean's toolchain manager, and [uv](https://docs.astral.sh/uv/). `lean-toolchain` pins Lean 4.36.0, which elan installs on the first build. The package uses Lean's core library only.

```sh
lake build --wfail                                                  # the Lean package and its tests, warnings as errors
uvx --python 3.12 pre-commit run --all-files                        # every lint hook
uv run --python 3.12 --no-project python tools/ci/checks.py tests   # every unit test
```

CI runs the same commands in four jobs: `lint`, `test`, `build`, and `commits`, which checks each commit message and replays the three checks on every commit of a pull request. Each country will be a library of its own, so it builds apart from the others, as in `lake build ES`.

## Layout

```text
AuditCore/       the model, the checks and the export that every country shares
AuditTests/      the tests of AuditCore, which the build runs
schemas/         contract 4: the files an audit run publishes, with examples
texts-pin.toml   the commit of the text mirror that an audit reads
tools/ci/        the helpers CI runs: the test and replay runner, the Lean installer
tools/lint/      the style kit's checks of Lean files and commit messages
tools/pin/       the test of texts-pin.toml
tools/schemas/   the check of an audit run's files against contract 4
docs/style.md    the style rules shared by the three repositories
```

`Countries/`, one folder per country, arrives with Spain's first files, and the parsers arrive under `tools/`.

## Licences

- Code (Lean, Python and the workflows): Apache-2.0, see [`LICENSE`](LICENSE).
- Findings, measures, other data and documentation: CC BY 4.0, see [`LICENSE-DATA`](LICENSE-DATA). Credit them as "Open World Laws contributors, lefttocodify.com".
- Law text is under neither licence. Where it is quoted, it stays under its publisher's terms: see [`NOTICE`](NOTICE).

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md).
