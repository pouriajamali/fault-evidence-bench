# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Create three sealed, minimized native witnesses using real pinned producers."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.g2_assets import fixture_cases
from faultbench.network import make_network_record
from faultbench.minimize import minimize
from faultbench.evidence import replay_record, write_record


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    cases = {c["id"]: c["input"] for c in fixture_cases()}
    legacy = {c["name"]: c["trace"] for c in fixture_cases(legacy=True)}
    # This service-failure vector is public synthetic data, not a payment execution.
    service = next(v for v in legacy.values() if any(e["kind"] == "service" and e["native"].get("state") == "failed" for e in v["events"]))
    jobs = [
        ("rpc", cases["rpc-same-height-change"], "erase-uncertainty", "rpc-reorg-preserved"),
        ("cctp", cases["cctp-complete"], "assume-finality", "attestation-not-signature-verification"),
        ("lifi", {"apiVersion": "2.0", "kind": "legacy-lifi", "trace": service}, "erase-uncertainty", "payment-not-service-success"),
    ]
    summary = []
    for name, trace, variant, predicate in jobs:
        parent = make_network_record(trace, variant, {"seed": 17, "origin": "public independent example"})
        child = minimize(parent, predicate, max_attempts=24)
        write_record(a.out / (name + "-parent.json"), parent)
        write_record(a.out / (name + "-minimized.json"), child)
        result = replay_record(child)
        if not result["replayable_failure"]: raise ValueError("example did not replay")
        summary.append({"example": name, "predicate": predicate, "expected": "REPRODUCED", "actual": result,
                        "lineage": child["metadata"]["lineage"], "minimization": child["metadata"]["minimization"]})
    (a.out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary))


if __name__ == "__main__": main()
