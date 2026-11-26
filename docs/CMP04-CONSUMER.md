# CMP-04 consumer acceptance: TimeLeak 1.1.0

This local consumer lane binds a separately supplied TimeLeak evaluation result
to one exact G4 failure artifact. It runs inside `faultbench.evidence.replay_record`
before `make_record` can start the book subprocess. It is not just a standalone
producer wrapper followed by an unrelated replay.

With CPython 3.13 and a full source checkout, from the project root:

```sh
python -B bench.py bind-cmp04 evidence/P3-minimized.json --out .build/my-bound-artifact.json
python -B bench.py replay .build/my-bound-artifact.json --cmp04-run tests/fixtures/cmp04/valid
python -B -m unittest discover -s tests -p test_cmp04.py -v
python -B tools/accept_cmp04.py --out local-results/cmp04-acceptance
```

Choose new output files/directories. Binding creates a sealed artifact and does
not execute the book. Successful replay reports `status=REPRODUCED`,
`replayable_failure=true` and `cmp04.status=MATCH`. A bound artifact without its
producer run is rejected. Supplying a producer run to an unbound artifact is
also rejected: ownership of the actual trace/predicate binding is required.
Legacy unbound replay remains available, and carries no CMP-04 claim.

## Exact inputs and checks

| Input | Pinned version/digest |
| --- | --- |
| Owner kit | TimeLeak 1.1.0; ZIP `011fc84f72566d5160272d895bd5eec04fb608a91eea572780ee3bfe19d71435` |
| Recipe contract | `urn:timeleak:recipe:v1`; `0663826657ba2789464d5aec2bf4f0f72d6f3064482f315ba9f60f15eb088055` |
| Manifest contract | `urn:timeleak:manifest:v1`; `145ae4bf34b173f38284486de8f4f937a8e7b246a3911e9bd0d7fca0413d8a83` |
| Owner recipe | `fixed-leakage-ols/v1`; `4332a7e095947157cb2d9bb78b32c3ad4e7374127629f84ed2b6341608e654dc` |
| Expected manifest | `011c59571fbf71c4bec27c491d4d6618d35fbc88ced27582b53ec814940f44f2` |
| Expected producer output | `10df290d21b01cfff814d02a274879b835bb573ff998778a28c829cc3b7bf773` |

Every validation extracts the hash-pinned ZIP into fresh project-owned `.build/`
scratch, checks its complete source inventory and schema bytes, and runs the
owner's full `verify` command with isolated CPython. The producer run is copied
as a two-file byte snapshot; full verification checks recipe, dataset, code,
configuration, cutoff, environment, seed, tolerances, completion and output.
Original bytes are checked again before proceeding. Missing or extra files
fail closed. No network, package installation, database or hosted CI is used.

G4 additionally binds its original artifact body digest, exact trace/proposal and
executed input digests, pinned target/variant, oracle, execution configuration,
failure identities and consumer adapter code digests. The binding is inside the
artifact seal. It cannot be reused on another trace/predicate, changed code,
different producer recipe or altered scope without rejection. These are local
byte/intent checks, not source authentication or a hostile-filesystem atomic
snapshot guarantee. Editing/resealing data is not a cryptographic signature.

| Producer fixture | Required result | G4 book execution |
| --- | --- | --- |
| valid | MATCH and actual G4 replay REPRODUCED | Once |
| wrong-contract-digest | MANIFEST_CONTRACT_DIGEST | Never |
| wrong-cutoff | MANIFEST_INTENT_BINDING | Never |
| changed-output | OUTPUT_DIGEST_MISMATCH | Never |
| incomplete | INCOMPLETE_OR_EXTRA_ARTIFACTS | Never |

The acceptance runner and tests put counting spies on both G4's replay entry
and actual target invocation. Positive calls delegate to the real subprocess;
the four negatives assert both counts are zero. CLI negatives exit 1 and
report the reason and `downstreamStarted=false`.

## Meaning of the fixture connection

The producer result is a fixed synthetic OLS leakage example. Its dataset and
code/configuration are not the book trace, book oracle or target code. The G4
binding deliberately joins two separately typed sets of bytes; it neither maps
OLS samples into book events nor claims that the producer manifest proves the
book failure. The predicate/trace remain governed by G4's recovery oracle.

Producer cutoff 16 is in a **synthetic fixture ingest-revision domain**. It is
not a database attestation or the book's accepted sequence. `publicationAt=null`
remains unknown. The binding's `observedAt` is G4 receipt metadata and never
fills publication time or determines the admitted revision. Receipt time can
change without changing cutoff or expected output; changing the cutoff fails.
The producer manifest's `nativeExecution=NOT_RUN` is preserved. G1's separately
reported native build/database acceptance was not rerun by this consumer.

Acceptance covers this pinned local profile, including its exact manifest and
CPython 3.13 environment, not arbitrary TimeLeak recipes, other environments,
AI advantage, CMP-01/03 network adapters or completion of G4's whole P3 phase.
All work is local on the consumer branch. CI and publication remain prohibited;
historical CI evidence is retained without presenting it as validation of this change.
