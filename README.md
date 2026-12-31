# Fault Evidence Bench

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

**Turn a planted fault into replayable evidence.**

An event stream can look healthy after a missing update. Fault Evidence Bench checks a runner against a separately implemented, bounded predicate oracle and saves the exact evidence needed to reproduce a mismatch. Pin the target, replay the failure, then minimize the input while preserving the selected predicate.

**Author/Maintainer: [Pouria Jamali](https://github.com/pouriajamali)** · [MIT license](LICENSE) · [source attribution](THIRD_PARTY_NOTICES.md)

[**Run the saved witness**](#quickstart-reproduce-one-planted-book-failure) · [**Get 0.3.0**](https://github.com/pouriajamali/fault-evidence-bench/releases/tag/v0.3.0) · [**Versioned documentation**](https://github.com/pouriajamali/fault-evidence-bench/blob/fault-evidence-v0.2.0/README.md)

![Snapshot 10 then update 12 creates a gap: the independent oracle expects readiness false, while the deliberately faulty variant reports true. The saved readiness-mismatch predicate replays as REPRODUCED.](assets/replay-witness.svg)

*The diagram uses the existing synthetic witness below; it is not a newly discovered upstream bug. Original project illustration by Pouria Jamali, MIT.*

## Shared-channel evidence: 0.3.0

A missing update on one channel can affect several routes. The new offline lane
minimizes an event history while preserving the exact selected route, channel,
recorded injection cause and predicate, then replays the resulting witness in a
fresh target process. A failure on another route or channel, or caused by a
different recorded injection, does not satisfy that selection.

![Two routes share alpha; minimization removes unrelated events and retains snapshot10, dropped11, update12 and the selected route/channel/cause.](assets/shared-channel.svg)

[Download 0.3.0 source](https://github.com/pouriajamali/fault-evidence-bench/releases/tag/v0.3.0)
· [Upgrade and contract](docs/SHARED-CHANNEL.md)

```sh
python -B channel_bench.py examples/shared-channel/trace.json --out local-results/shared-channel
```

Use a new output directory. Expected: `PASS`, `before=6`, `after=3`,
`replay.status=REPRODUCED`, route `spread-a`, channel `alpha`, cause
`drop / fault-11 / sequence11`. Exit0 means the selected witness reproduced.
The output directory contains machine-readable parent, minimized and result JSON.
A [fixed minimized record](examples/shared-channel/minimized.json) and
[recorded result](examples/shared-channel/result.json) are included for inspection.
Requires Python 3.12+ only; no service, network, model or dataset installation.

This is a synthetic, explicitly recorded injection cause, not an inference of a
real-world root cause or a claim of globally shortest input. This lane is added
to the latest default-branch book harness. The unchanged full 0.2.0 native profile
remains on its separate version branch below;0.3.0 does not silently replace or
merge that profile. Legacy `bench.py` and its artifact/adapter versions remain
available unchanged.

## Earlier full 0.2.0 package

[**Download the 0.2.0 source ZIP**](https://raw.githubusercontent.com/pouriajamali/fault-evidence-bench/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba/releases/0.2.0/fault-evidence-bench-0.2.0-source.zip) · [SHA256SUMS](https://github.com/pouriajamali/fault-evidence-bench/blob/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba/releases/0.2.0/SHA256SUMS) · [Source and full guide](https://github.com/pouriajamali/fault-evidence-bench/tree/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba) · [Package reproduction evidence](https://github.com/pouriajamali/fault-evidence-bench/blob/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba/releases/0.2.0/REPRODUCTION.json)

ZIP SHA-256: `4262049915e02def0b268678057934a7256b8c74ae99e9aeccaaaf7975c1e864`.

Version 0.2.0 includes the book runner, native CMP-01/03 observation adapters,
CMP-04 replay admission, Windows Job limits and the measured local-model
experiment, including its negative result. It is published on
`fault-evidence-v0.2.0`; the links above pin its exact delivery commit.
This `main` checkout retains the earlier 0.1.0 book harness and its separate
exploratory example. Download the package for the full 0.2.0 functionality.
This README update does not replace versioned code, pins, artifacts or demos.

| Starting point | Prerequisites and scope |
| --- | --- |
| This main checkout: book replay below | Python 3.12+; standard library only; no .NET, model, wallet, credentials or network call |
| Extracted 0.2.0 package | Qualified on Windows x64 with CPython 3.13.1; book replay needs no model; full native checks additionally require the .NET 10 runtime (10.0.15 was tested) |
| Existing exploratory AI example | Separate pinned evaluator and .NET SDK 11.0.100; follow its own guide below |

## Quickstart: reproduce one planted book failure

From the project root of this checkout, or the extracted 0.2.0 ZIP:

```sh
python -B bench.py replay evidence/P3-minimized.json
```

Expected output contains these exact fields; elapsed time varies:

```json
{
  "status": "REPRODUCED",
  "replayable_failure": true,
  "artifact_sha256": "f44b82da09dfd72175c1e584b024dc7a5e8809e8e9edb4b7a16c4ffacc3e1a91"
}
```

The replay command exits with code `0` when the saved result is reproduced.
A mismatched replay exits `1`; invalid or altered artifact input exits `2`.

The existing [two-record witness](evidence/P3-minimized.json) is:

```text
S 10 100 5 200 5
U 12 B 101 2
```

After a snapshot at sequence 10, update 12 creates a gap. The independent
`recovery-fold/1` oracle expects readiness `false`; the deliberately modified
`gap-keeps-ready` runner reports `true`. This violates `readiness-mismatch`.
Replay first checks the artifact, input, source, configuration and oracle
identities, then executes the pinned variant and compares its rows, predicates
and outcome with the saved witness. `REPRODUCED` shows that this exact bounded
predicate failure recurs. It does not prove a new upstream bug, identical root
cause across other failures, general book correctness or an AI advantage.

The original runner is pinned to public MIT
[book-replay-lab commit 7909d6d](https://github.com/pouriajamali/book-replay-lab/tree/7909d6ddf46e5631a0a6c586c47ab994d7b57132).
The mutation is an explicit synthetic fault. The main harness covers only its
registered grammar of at most 32 records and separates malformed proposals,
timeouts and harness errors from predicate failures.

For the five known controls and the main checkout's regression suite:

```sh
python -B bench.py demo
python -B -m unittest discover -s tests -v
```

All five `original` controls must report `NO_ORACLE_MISMATCH`. Planted variants
may report `ORACLE_MISMATCH`; the demo exits successfully when original controls
agree with the oracle. The suite checks the upstream 32 scenarios / 74 literal
states, independent recovery controls, replay identities and minimization.
Temporary files stay under the checkout's `.build/`.

For the extracted 0.2.0 package's full, Windows-only integration suite, follow
[its guide](https://github.com/pouriajamali/fault-evidence-bench/blob/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba/README.md):
`python -B tools/verify.py --out local-results/tests.json`.
Choose a new output path. Do not run this 0.2.0-only command in the older main checkout.

## Existing exploratory Book Recovery example

The [Book Replay AI example](examples/book-replay-ai-eval/) retains the .NET 11
coordinator, 72 recorded contextual Codex inputs, comparison and replayable
witnesses for the existing
[Book Recovery web demo](https://pouriajamali.site/playground/book-recovery/).
Its [recorded outputs](examples/book-replay-ai-eval/observed/comparison.json)
are available in this checkout. Its guide lists the exact pinned evaluator and
runtime requirements.

The web demo is optional; the local replay above does not depend on it. Its
availability could not be verified in this update (the check returned HTTP 403).
This contextual Codex batch is separate from the frozen, identified local-model
experiment in 0.2.0. It does not establish equal inference cost or AI superiority.

## More book replay and minimization

The original fixed/random baseline remains runnable from this checkout:

```sh
python -B bench.py compare --out local-results/first-run
python -B bench.py verify-run local-results/first-run
python -B bench.py minimize local-results/first-run/fixed-17-00-gap-keeps-ready.json --predicate readiness-mismatch --out local-results/minimized.json
python -B bench.py replay local-results/minimized.json
```

Use a new comparison directory and output file. Each arm gets 24 candidates per
seed for seeds 17, 43 and 101, with the original and three seeded variants:
288 executions per arm. Replay validation is a separate cost. This command has
no AI arm. Generation, target, oracle and write times remain separate.

Minimization retains exact target/predicate identity and parent/input lineage,
with at most 256 deletion attempts. One-record-deletion minimality is not a
globally shortest input or proof of the same root cause. Repeated observations
and multiple predicates are not distinct real-world bugs.

[Historical P2 results](evidence/P2-results.json),
[raw baseline evidence](evidence/p2-baseline.zip),
[the book experiment contract](docs/EXPERIMENT.json) and
[the main harness artifact boundary](docs/ARTIFACTS.md) describe the earlier
book-only scope. Historical CI is dated evidence, not a run for this update.
For current delivery and complement status use the
[0.2.0 P0–P6 matrix](https://github.com/pouriajamali/fault-evidence-bench/blob/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba/docs/ROADMAP.md)
and [consumer guide](https://github.com/pouriajamali/fault-evidence-bench/blob/d66002018dac4aa2b4d2c0ff07f9e48e6ba7d9ba/docs/COMPLEMENT-READINESS.md).

Oracles are independent bounded implementations, not an external audit.
Development used AI assistance. Neither version establishes general production
security; independent external adoption and production use remain unobserved.

## Report a bug or contribute

Use [GitHub Issues](https://github.com/pouriajamali/fault-evidence-bench/issues)
for non-sensitive bugs and questions. Include the checkout commit or package
version, Python/OS, exact command, expected and actual result, and a minimal
synthetic trace. Remove credentials, private datasets and account details.
A planted mismatch that replays as documented is expected behavior; distinguish
harness faults from target predicates when reporting unexpected results.

For a contribution, describe the proposed change and affected predicate in an
issue, preserve source pins, licenses and existing evidence, and run the relevant
local tests. Follow the versioned target-admission guide for any target change.
Do not trigger GitHub Actions, dispatch/rerun workflows or open a PR as a
validation shortcut. No response-time or acceptance guarantee is offered.

## Security reporting and support scope

Use the [private reporting instructions](SECURITY.md) for security issues. This is a research harness for trusted, pinned code and synthetic
inputs. The documented version profiles are the qualified scope, not a promise
of production security or a supported-version/security-update schedule.

GitHub Actions is disabled. Workflow links describe earlier runs or configuration. Use the local checks above for this revision.
