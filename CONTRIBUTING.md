# Contributing

## Sign off every commit

Make every commit with `git commit -s`. The `Signed-off-by` line it adds is the [Developer Certificate of Origin](https://developercertificate.org): it says that you have the right to contribute the change. The owner of the account signs off and is the contributor of record; an agent never signs in its own name. There is no contributor agreement to sign. The `commits` job refuses a commit without the line.

Work done with a model's help says so in a trailer that names the model, such as `Assisted-by:` or `Co-Authored-By:`.

## Run the checks

CI runs these on every pull request, and replays them on each of its commits, so a commit that passes here passes there:

```sh
uvx --python 3.12 pre-commit install                                # once: check each commit as you make it
uvx --python 3.12 pre-commit run --all-files                        # every lint hook
uv run --python 3.12 --no-project python tools/ci/checks.py tests   # every unit test
lake build --wfail                                                  # the Lean package
```

## Follow the style

[`docs/style.md`](docs/style.md) holds the rules the three Open World Laws repositories share: one change per commit, every commit passing on its own, the form of a commit message, and the style of each language.

## What you contribute

What you contribute is licensed as this repository is: code under Apache-2.0, and findings, other data and documentation under CC BY 4.0. By contributing, you agree that your contribution is credited with the project's shared line, "Open World Laws contributors, lefttocodify.com", and not by name.

## Findings

Any GitHub account will be able to claim a batch of about 20 findings, check each against the texts, and earn points for it. [`docs/checking-findings.md`](docs/checking-findings.md) is the guide, and [`skills/check-findings`](skills/check-findings/SKILL.md) is the same for an agent. **Claims are not open yet.** Until this page says that they are, do not open one.

To confirm or dispute a single finding, open an issue with the "Confirm or dispute a finding" form. Read the texts on the publisher's official pages first, and say which texts you read and what they do. Nothing here is legal advice, and a finding never says that a law is invalid.
