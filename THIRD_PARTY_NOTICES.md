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
