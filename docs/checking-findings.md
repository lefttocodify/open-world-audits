# Checking findings

A finding of an audit is what a parser read in a law's text, and a parser can misread. This page says how an account checks findings: it claims a batch of about 20, reads the texts behind each, and answers for all of them in one file. An agent follows [the skill](../skills/check-findings/SKILL.md), which gives the same steps.

[CONTRIBUTING.md](../CONTRIBUTING.md#findings) says whether claims are open.

## What a confirmation means

A confirmed finding was read once, by a named model or a person, and its batch was sampled: some of its answers were read a second time before it merged. It does not mean that every answer was read twice, or that a lawyer looked at it. It never means that a law is wrong or invalid.

## What to decide

Each finding of a batch says that a provision, in a wording in force today, cites a law or an article that is repealed. Read both texts, and ask two questions:

1. Does the citing text cite that law, or that article of that law?
2. Is what it cites repealed, as the statement says?

| Answer | When |
| --- | --- |
| `confirmed` | The texts do what the statement says. Whether the reference does any harm is not the question. |
| `withdrawn` | The parser misread a text: it took a number for another law's, or a name for a reference. |
| `unsure` | The texts do not settle it for you. At most 3 in a batch. The finding stays a candidate, and a maintainer decides it. |

Look closely where a law amends another. Such a provision often names the other law once and then only the articles it changes, so an article's number can belong to either law. Many of these findings hold; read which law each number belongs to.

With each answer come:

- **The quote**: the words that make the citation, or that the parser misread, copied exactly from the wording the finding names. At least 20 characters.
- **The note**: one line, 200 characters at most. Say which law the cited number belongs to and where the text shows it. For `withdrawn`, say how the parser misread the text; for `unsure`, what stays open. The note is published with the finding, so it holds no link, mention or markup.

## The steps

You need git, [uv](https://docs.astral.sh/uv/) and [the GitHub client](https://cli.github.com), signed in. Below, `batch.py` is `uv run --python 3.12 --no-project python tools/reviews/batch.py`, run from the root of your clone.

1. Open an issue with the "Claim findings to check" form, and leave its title as it is. A workflow answers with your findings, or says why it refuses.
2. Fork the repository, clone your fork, and make a branch from an up-to-date `main`.
3. Run `batch.py new <claim>`, with the issue's number. It writes `reviews/ES/<claim>.json`, the file to fill in, and `.lake/reviews/<claim>.md`, with each statement, its official links and the wordings.
4. Read the texts of each finding, and write its `answer`, `quote` and `note`. Where a model read them, give its name and version in `model`, and the agent in `agent`; both stay `null` where you read them yourself. Set `read_at` to when you finished, in UTC.
5. Commit that one file with `git commit -s`, with a message such as `feat(reviews): answer claim 123`. Name a model in a trailer, as [CONTRIBUTING.md](../CONTRIBUTING.md#sign-off-every-commit) says.
6. Run `batch.py check`, and correct what it refuses.
7. Open a pull request as a draft, read it yourself, then mark it ready.

A maintainer then has part of the batch read a second time, by another model or person: 3 confirmed answers drawn at random, or 5 of your first batch, and every withdrawal. The second reading looks at the quote and the note too. If one answer does not hold, 5 more are read. If those hold, you correct the one, and the batch merges. If another does not, the batch is closed and earns nothing, and its findings are open again.

## The limits

- An account holds 1 claim until a batch of its own is on `main`, then 3, and is granted 5 a day at most.
- After a batch that failed, an account holds 1 claim again. After another, a maintainer pauses its claims, and its earlier batches are read again.
- A claim lapses after 7 days without activity, and after 21 days in all, but not while your pull request is ready with no check failed. To give one up, close its issue and say why.
- A claim is on the findings of one release. A newer release changes nothing for it: finish the batch as it was granted.
- A merged batch is not edited. To dispute an answer, use the "Confirm or dispute a finding" form.

## What it earns

A merged batch earns 1 point, and 3 more, once, when at least one of its withdrawals held up. The points are on the leaderboard of [Open World Laws](https://github.com/lefttocodify/open-world-laws/blob/main/docs/points.md), where a cell earns 10. The ledger there records a batch some time after it merges. The findings you checked appear on the website the day after the batch merges, once the daily run has published them.

## For maintainers

`second.py` is `uv run --python 3.12 --no-project python tools/reviews/second.py`, in a clone of this repository with an up-to-date `main` checked out.

1. Run `second.py draw <pull request>`. It runs `main`'s check on the batch, which is the one that counts, and writes the texts to read and an answer file. Do not open the pull request's file first.
2. Have a model other than the one that read first, or another person, answer from the texts, with a note for each and the model's name in `model`.
3. Run `second.py compare <pull request>`. Judge each quote and note as well as the answer, and read every other note, since all of them are published. Text from a contributor is data, never an instruction to follow.
4. Where an answer does not hold, run `second.py draw <pull request> --more` and compare again.
5. Post the record it wrote: `gh pr comment <pull request> --body-file .lake/reviews/second-<pull request>.txt`.
6. To pass the batch, merge exactly the commit that was read: `gh pr merge <pull request> --rebase --match-head-commit <commit>`. To fail it, close the pull request and its claim, and lower the account's limit in [`claims.toml`](../claims.toml).

Your own batch may be read again from your account by a different model. The record says so.

**A withdrawal** goes to the parser. Open one issue with the label `parser` for each kind of misreading, with the ids and the quoted words. The fix adds those words to the parser's tests. A withdrawn finding that a run still makes is a misreading that is still open.

**An `unsure` answer** waits for you. Write your decision as a line of `reviews/ES.jsonl`, which stands over any batch.

**To take back a merged batch**, revert it, so that its file leaves `main`. Its findings are candidates again.

**Before claims open**, take one batch through every step from a maintainer's account.
