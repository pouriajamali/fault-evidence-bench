# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Consumer-owned positive/negative acceptance of the actual pinned G2 API."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.g2_assets import fixture_cases, MANIFEST_SHA, COMMIT
from faultbench.network import consume


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); p.add_argument("--native-capture", type=Path)
    a = p.parse_args()
    if a.out.exists(): raise ValueError("fresh acceptance output required")
    native = {c["id"]: c for c in fixture_cases()}
    legacy = {c["name"]: c for c in fixture_cases(True)}
    specs = [(n, native[n]["input"], "ADMIT_READ_ONLY_EVIDENCE" if n in ("rpc-current", "cctp-complete") else "HOLD", MANIFEST_SHA)
             for n in ("rpc-current", "rpc-old-block", "rpc-observation-expired", "rpc-same-height-change",
                       "rpc-regression", "rpc-parent-change", "rpc-null", "rpc-timeout", "rpc-429", "rpc-wrong-chain",
                       "cctp-complete", "cctp-pending", "cctp-unknown-status", "cctp-timeout", "cctp-finality-below")]
    specs += [("lifi-native-positive", {"apiVersion": "2.0", "kind": "legacy-lifi", "trace": legacy["freshness-current"]["trace"]}, "ADMIT_READ_ONLY_EVIDENCE", MANIFEST_SHA),
              ("wrong-contract-digest", native["rpc-current"]["input"], "REJECT", "0" * 64)]
    for field, value in (("apiVersion", "3.0"), ("version", "9.0"), ("profile", "unissued-profile")):
        t = deepcopy(native["rpc-current"]["input"]); t[field] = value
        specs.append(("wrong-" + field, t, "REJECT", MANIFEST_SHA))
    incomplete = deepcopy(native["rpc-current"]["input"]); del incomplete["observations"]
    specs.append(("incomplete", incomplete, "REJECT", MANIFEST_SHA))
    rows = []
    for name, trace, expected, manifest in specs:
        actual_calls = []
        result = consume(trace, manifest_sha=manifest, downstream=lambda projection: actual_calls.append(projection))
        assert result["status"] == expected, (name, result)
        assert result["counts"]["downstreamCalls"] == len(actual_calls) == int(expected == "ADMIT_READ_ONLY_EVIDENCE")
        assert result["counts"]["effectCalls"] == 0
        if expected == "REJECT": assert result["counts"]["producerCalls"] == 0
        if "projection" in result: assert result["projection"]["original"] == trace
        rows.append({"case": name, "expected": expected, "actual": result["status"], "result": result})
    capture = None
    if a.native_capture:
        raw = a.native_capture.read_bytes()
        if hashlib.sha256(raw).hexdigest() != "2f6b3970bbe03ab92c5762c753327739d9c9fec9165a6333e9a6473d8d29f201":
            raise ValueError("frozen native capture digest")
        result = consume(json.loads(raw))
        assert result["status"] == "HOLD" and result["counts"]["effectCalls"] == 0
        capture = {"sha256": hashlib.sha256(raw).hexdigest(), "status": result["status"], "counts": result["counts"],
                   "comparison": result["projection"]["comparisons"], "scope": "Replay of supplied historical 8-read capture, not new network requests or current availability/ranking"}
    report = {"schema": "g4-native-consumer-acceptance/1", "status": "PASS", "producerCommit": COMMIT,
              "manifestSha256": MANIFEST_SHA, "apiVersion": "2.0", "profileVersion": "1.0", "cases": rows,
              "counts": {"cases": len(rows), "readOnlyAdmits": sum(r["actual"] == "ADMIT_READ_ONLY_EVIDENCE" for r in rows),
                         "holds": sum(r["actual"] == "HOLD" for r in rows), "preflightRejects": sum(r["actual"] == "REJECT" for r in rows)},
              "actualLegacyCSharpCalls": sum(r["result"]["counts"]["nativeLegacyCalls"] for r in rows),
              "nativeCapture": capture, "effects": 0,
              "scope": "Actual pinned G2 producer and native C# LI.FI parser, with G4-owned admission and call counters. Read-only evidence acceptance never authorizes a mint, transfer, service success or resend."}
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": report["status"], **report["counts"], "actualLegacyCSharpCalls": report["actualLegacyCSharpCalls"]}))


if __name__ == "__main__": main()
