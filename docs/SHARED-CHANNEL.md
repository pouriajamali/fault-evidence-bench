# Shared-channel lane 0.3.0

Author/Maintainer: [Pouria Jamali](https://github.com/pouriajamali). MIT.

`channel_bench.py` is additive to the legacy book CLI. No native-profile or 0.2.0
artifact migration is required. The complete 0.2.0 release remains separately
versioned; old source pins, fixtures and adapter versions are preserved.

The bounded contract admits up to 8 routes, 64 events, integer seed, sequences 1..1000,
and unique event identifiers. Drop/withhold records represent synthetic injected
missing updates. A snapshot clears the recorded cause; an immediate update after
a recorded missing next sequence establishes a bounded expected gap relation.
The fixed target deliberately keeps readiness true on that gap for every route
fed by the channel. The independent input relation requires readiness to clear.
The witness binds route, channel, event, predicate and injection kind/ID/sequence.
This records an injected cause only; it establishes no universal causal diagnosis.

The runner invokes only its fixed local worker with isolated Python, a 5-second
cutoff, 200 KB input and 1 MB captured-output bound. These are trusted-code limits,
not a hardened sandbox or streaming/RSS quota. Harness errors are not failures.
Records seal input, output, config, seed and both source files. Replay re-executes
the target and checks output and the entire witness. Child lineage binds parent
and selection. Minimize deletes events only, with 1..256 attempts (default 64),
fixed route topology, and reports budget exhaustion explicitly. It does not
search route topology, fields or globally shortest inputs.

Run `python -B -m unittest discover -s tests -v`. Negative cases include the same
predicate with a different route, channel, cause kind or injection ID; no fault
after recovery; digest/config drift. Use `examples/shared-channel/expected.json`
for the fixed positive expectation. Source/diagram ownership and prior notices
remain under the repository license. Report non-sensitive bugs through Issues;
use the existing SECURITY.md private-report route for sensitive findings.
