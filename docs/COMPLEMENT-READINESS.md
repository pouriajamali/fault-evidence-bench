# Complement consumption — 0.2.0

G2 owns CMP-01/03; G1 owns CMP-04. G4 owns its adapters/evidence, not the producers or separate complement repositories.

| Complement | Actual G4 route | Meaning |
| --- | --- | --- |
| CMP-01 | consume → pinned Python producer → RPC native projection → G4 admission/oracle | Provider-reported freshness/reorg/availability; no consensus guarantee |
| CMP-03 | Unified API; CCTP Python and LI.FI real dotnet TraceCli.dll replay-stdin | Reported status/threshold/attestation; no verified signature/execute/mint/receive |
| CMP-04 | evidence.replay_record → cmp04.require_match → make_record/execute | Typed OLS evidence bound to exact book artifact/trace/predicate |

G2 public commit: `5a37c19f0338190fedb4690d9bc90519b88e72cd`, API 2.0/profile 1.0. Contract ZIP SHA-256: `6f3d23265841bbf3aa8b88a328b0e527a058396ee7bc8ef6020685047bd9ab6a`; manifest: `fdeae275b2dbeecbad7f2215335ebadc06f2ff571a5d4c8c474a6be4e91c3f60`. Full licensed source ZIP and native closure are checked by g2_assets.py and vendor/g2-native/pins.json. No fake-only compatibility substitute or new network requests.

Tests compare 43 native literal cases and 49 LI.FI vectors: 48 actually execute C#, unknown-profile rejects first. G4's independent partial oracle checks provenance/uncertainty/forbidden truth upgrades, not every producer field; the producer's literal expected fixtures provide separate conformance evidence.

tools/accept_all.py records expected/actual and call counts for 21 native cases: 3 read-only admits (analysis 1 each), 13 HOLDs (analysis 0), 5 preflight rejects (producer 0), effects 0 throughout. HOLD covers stale/expired, reorg/regression/parent mismatch, missing/unknown block, timeout/429/wrong chain, pending/unknown/timeout/low-threshold CCTP. Wrong digest/API/profile/version or missing observation container rejects. Deeper invalid input may enter the parser, then reject before analysis. Runtime problems HOLD as harness errors, never become bug discoveries.

Original raw/native content and native uint256 string units remain intact. ADMIT_READ_ONLY_EVIDENCE permits analysis only; effectDecision always HOLD_NOT_AUTHORIZED. A report's finality/status is not chain truth. G2's exact historical 8-read RPC capture was replayed locally: comparison UNKNOWN/HOLD. Raw external capture is not bundled; this proves no current availability or ranking.

[CMP-04 exact gates and time semantics](CMP04-CONSUMER.md) are separately qualified. Arbitrary producer upgrades need new schema/profile/digest/native/expected gates and independent domain predicates.
