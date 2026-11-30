# Evidence identity and replay

Book artifacts retain fault-evidence/artifact/1 and compatible adapter 0.1.0/0.2.0. Native records use fault-evidence/network-artifact/1, adapter 0.2.0 and native-observation-claims/1. Domains remain separate.

Records seal proposal/executed input, source/profile/variant, oracle/config/output digests, metadata/seed, predicates and resource proof. Native target identity includes source ZIP and consumer/worker/limiter bytes. Replay checks these before fresh execution and compares semantic output/predicates/outcome; timing and diagnostic memory peaks need not match. Digests are consistency checks, not authentication/signatures/truth.

Outcomes distinguish NO_ORACLE_MISMATCH, ORACLE_MISMATCH, INVALID_PROPOSAL (book), REJECTED_INPUT (native) and HARNESS_ERROR. Crashes, missing runtime, timeouts, transport uncertainty and invalid proposals are not upstream bugs.

Failure identity is target source/profile/variant digest + oracle version + predicate. Repeated seeds/observations do not add identities; several predicates may expose one planted mutation. Minimized children retain parent artifact/input, selected identity, original metadata/seed and attempts. Native empty rows may be valid; book empty input is outside its grammar. Budget exhaustion is explicit. One-record minimality is not global shortestness or same root cause.

The experiment verifier checks exact inventory/seed/slot/scenario/variant/protocol/identity bindings, then actually re-executes all 384 records. Replay cost is separate from search. Inference ran once, without retries for improved outcomes.

Jobs enforce committed-memory/active-process limits, affinity, suspended assignment, kill-on-close, timeout and monitored output. Output can exceed the threshold between polls before termination; there is no filesystem quota or byte-perfect streaming cap. Peak memory is not an RSS cap. Trusted pinned sources/fixed argv execute; model/trace strings never become code. No hardened filesystem/network sandbox is claimed.

CMP-04 is a separately sealed optional binding; bound artifacts require the exact producer run before target replay. Unbound legacy records carry no CMP-04 claim. OLS output never replaces the G4 oracle/trace.
