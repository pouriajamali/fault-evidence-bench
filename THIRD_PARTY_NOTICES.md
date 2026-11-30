# Public source reuse

`vendor/book_replay.py` and `vendor/upstream-fixtures.json` are exact bytes
from Pouria Jamali's public MIT `book-replay-lab` at commit
`7909d6ddf46e5631a0a6c586c47ab994d7b57132` (`book_replay.py` and `fixtures.json`).
The original notice is retained as `vendor/LICENSE.book-replay-lab`.

Runner SHA-256: `d2063b08f0f7e4108642acded4d90434095b7bc3d4e773ddc06e817f83226513`.
Seeded fault variants are exact, approved textual mutations of that public
runner in temporary worker directories. They are synthetic sensitivity tests,
not claims of existing upstream bugs. No private handoff or employer source is included.

The independent bounded oracle, controls and experiment harness are new work.
No upstream repository or historical benchmark output is modified.

`vendor/timeleak-offline-1.1.0.zip` is the exact G1-owned TimeLeak 1.1.0
source/fixture kit supplied for local consumer qualification, SHA-256
`011fc84f72566d5160272d895bd5eec04fb608a91eea572780ee3bfe19d71435`.
Its original MIT software notice and CC0-1.0 synthetic fixture declaration remain
inside the archive. The five producer result-pair fixtures in
`tests/fixtures/cmp04/` retain the supplied byte encodings, including deliberately
invalid cases. They contain synthetic results, not private source snapshots,
native binaries or real market/account data. This local copy is not an upstream
release/publication claim; G1's contracts and original handoff are not changed.

## G2 native producers

The unchanged API 2.0/profile 1.0 contract and full MIT source ZIPs in vendor/
come from https://github.com/pouriajamali/settlement-trace-explorer at public
commit 5a37c19f0338190fedb4690d9bc90519b88e72cd. Source ZIP SHA-256:
b50ad67b7b4dce80e4003a9829b617381261159fabb7c463872a18742f473776;
contract ZIP: 6f3d23265841bbf3aa8b88a328b0e527a058396ee7bc8ef6020685047bd9ab6a.
Original licenses, native-unit and public fixture declarations and inventories
remain inside. vendor/g2-native/ contains accepted TraceCli/SettlementTrace
assemblies/configs, individual hashes in pins.json, and the original MIT notice.
The runtime is not bundled. No private ledgers/source snapshots are included.
The Job helper design adapts the same licensed producer's Windows Job approach,
with G4-owned limits, diagnostics and tests; stronger isolation is not claimed.

## Optional local inference assets (not distributed)

Measured assets: [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/blob/main/README.md)
Q4_K_M (Apache-2.0), [llama.cpp b12777 CPU](https://github.com/ggml-org/llama.cpp/blob/b12777/LICENSE)
(MIT). Model/engine files are checked against the 53-file
evaluation/model-assets.json inventory. Weights, engine and shared caches are
excluded from distribution. Exact hashes are in the protocol; existing local
asset reuse does not change upstream authorship.
