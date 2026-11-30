# Fault Evidence Bench 0.2.0

Replay, deduplicate and minimize bounded synthetic failures with a separately implemented predicate oracle. Targets cover book recovery and native RPC/LI.FI/CCTP observation claims. A measured small local model selects scenarios; its negative result is retained.

**Author/Maintainer: [Pouria Jamali](https://github.com/pouriajamali)** · [MIT license](LICENSE) · [source attribution](THIRD_PARTY_NOTICES.md)

This research harness uses public synthetic fixtures and deliberately planted faults. It found **zero new upstream bugs**. Provider observations and reported attestations never authorize payment, mint, receive, resend or service success.

## Reproduce the core and integrations

Qualified host: Windows x64, CPython 3.13.1, installed .NET 10.0.15 runtime. Python 3.13+ and .NET 10 runtime are prerequisites; no SDK, Python packages, credentials, wallet or network service is needed. Extract the full source package into a writable project directory, preferably on D:. Process limiting fails closed on other platforms. Historical Linux CI covers older source only.

```powershell
python -B tools/verify.py --out local-results/tests.json
python -B bench.py demo
python -B tools/accept_all.py --out local-results/consumers
python -B bench.py consume-network examples/rpc-current.json
python -B bench.py consume-network examples/rpc-same-height-change.json
```

Choose new output paths. The suite has 44 tests, including original book fixture states, five correct recovery controls, three seeded book mechanisms, CMP-04 gate spies, 43 native literal expected cases, 49 LI.FI vectors (48 actual C# calls and one profile rejected before producer), drift/regression tests and four actual kernel-cap checks. Acceptance runs pinned G2 producers/native C# LI.FI and the G1 recipe. Expected results: 3 read-only admissions, 13 HOLDs, 5 preflight rejects; CMP-04 MATCH/actual replay and four pre-replay blocks. Effects remain zero.

```powershell
python -B bench.py network examples/rpc-same-height-change.json --variant erase-uncertainty --out local-results/reorg.json
python -B bench.py replay local-results/reorg.json
python -B bench.py minimize local-results/reorg.json --predicate rpc-reorg-preserved --out local-results/reorg-small.json
python -B tools/examples.py --out local-results/native-examples
python -B bench.py catalog local-results/native-examples
```

Catalog directories contain sealed artifacts only (summary.json is skipped). [Recorded examples](evidence/native-examples/) include RPC 3→2 rows, CCTP 1→0 and LI.FI 2→1. Empty CCTP exposes a top-level synthetic verification claim in the valid empty-observation grammar; it is not an observed message. Minimization preserves exact target/predicate, seed and parent digests, with at most 256 attempts. One-deletion minimality is not global shortestness or identical root cause.

The earlier book comparison remains runnable: `python -B bench.py compare --out local-results/book-run` then `python -B bench.py verify-run local-results/book-run`. Its separate [original budget](docs/EXPERIMENT.json) must not be mixed with the smaller native experiment.

## Measured local model result

[Protocol](evaluation/protocol.json), prompt, grammar, train/dev/holdout and target/oracle hashes were frozen in commit `8e866ed6987df893fa1e72c2d25a4e7204f67508` before inference. Train contains old book provenance/examples; dev checks format only; holdout has 12 public native scenarios disjoint from examples. No weight training occurred. This is a self-authored/public split, not blind or independent.

Each arm received seeds 17/43/101 × 8 candidates: 24 actual producer calls and 96 controlled post-projection checks. Reuse is only between four variants of one candidate. Generation overhead is additional, not declared equal. The model selected scenario IDs using a closed grammar, without target feedback, tools or executable-code authority.

| Arm | Unique target/predicate failures | Failing checks | Original false flags | Failure replays | Generation seconds | Arm wall seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 15 | 65 | 0/24 | 65/65 | 0.000033 | 14.134 |
| random | 16 | 66 | 0/24 | 66/66 | 0.000137 | 15.742 |
| rule | 16 | 72 | 0/24 | 72/72 | 0.000029 | 14.811 |
| local model | 4 | 72 | 0/24 | 72/72 | 40.518 | 56.250 |

All 384 artifacts replayed consistently, including 275 failing checks. There are three deliberate projection mutations. Predicate identities and repeated observations are not independent bugs/root causes. The model had worse coverage and added cost; this closed pilot supports no general AI advantage or statistical ranking.

Model: SmolLM2-135M-Instruct Q4_K_M, CPU llama.cpp b12777, two threads, context 1024, temperature 0, maximum 8 tokens/call. Actual totals: 24 model calls, 72 generated tokens, zero external inference requests/fees; electricity unmeasured. Whole experiment wall time: 101.523 seconds. CPU affinity is not exclusive CPU allocation. Predictions, timings and all records are in [the experiment ZIP](evidence/controlled-experiment-0.2.0.zip); hashes/results are in [the evidence index](evidence/RESULTS-0.2.0.json).

Recorded evidence replay needs no model. Extract the experiment ZIP into a new directory and run:

```powershell
python -B tools/verify_experiment.py local-results/recorded-experiment --out local-results/replay.json
```

To repeat inference, supply already licensed exact assets listed in [model-assets.json](evaluation/model-assets.json): `python -B tools/prepare_model.py D:/your-existing-assets`, then `python -B tools/ai_experiment.py --out local-results/new-ai-run`. The helper copies verified existing files only. Weights, engine and runtime are not bundled/downloaded. The server binds loopback and stops at completion. Different model/CPU results must be retained separately.

## Contracts and execution boundaries

[CMP-01/03](docs/COMPLEMENT-READINESS.md) use actual G2 API 2.0/profile 1.0 producers with digest/schema/profile gates. Their JSON is observation evidence, not book events. RPC evidence is not consensus; stale/reorg/timeout/unknown data HOLDs before analysis. CCTP reports are not signature verification or execution. Native units/raw evidence stay intact.

[CMP-04](docs/CMP04-CONSUMER.md) binds TimeLeak 1.1.0 recipe/schema/manifest/input/code/config/cutoff/output to the G4 artifact/trace/predicate before replay. OLS producer data and book trace remain distinct. Publication time, receipt time and knowledge/ingest revision are never substituted.

Windows Jobs assign workers while suspended, enforce committed-memory/active-process caps, kill owned trees on close, read kernel limits back, and monitor time/output. Book: 2 seconds/256 MiB/2 processes; native: 10 seconds/768 MiB/8 processes; full verification: 240 seconds/1536 MiB/16 processes, two allowed CPUs. Real tests cover timeout, allocation denial, child-cap denial and output termination. Peak-memory diagnostics are not an RSS guarantee. Trusted pinned sources only; no hardened filesystem/network sandbox or production security claim. Harness errors are separate from predicate failures.

See [artifact semantics](docs/ARTIFACTS.md), [target guide](docs/TARGETS.md), and [P0–P6 matrix](docs/ROADMAP.md). Independent external reproduction, reviewers and production use remain unobserved. AI-assisted development and separately implemented oracles do not constitute an external audit.

No current CI runs. Actions are disabled; active workflow source is removed and retained as disabled history. [Historical P2 evidence](evidence/P2-results.json) remains dated evidence. Public delivery uses the existing repository's `fault-evidence-v0.2.0` branch and source package, without dispatch/rerun/PR/tag/hosted release.
