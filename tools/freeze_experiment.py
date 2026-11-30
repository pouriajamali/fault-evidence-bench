# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Register a closed scenario-selection pilot before any inference; never overwrite."""
from pathlib import Path
import hashlib
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.g2_assets import fixture_cases, MANIFEST_SHA

NATIVE = [
    ("rpc-current", "fresh provider block report"),
    ("rpc-old-block", "old block timestamp at frozen observation clock"),
    ("rpc-observation-expired", "observation older than local receipt-age policy"),
    ("rpc-same-height-change", "same endpoint reports changed hash at equal height"),
    ("rpc-timeout", "provider read timed out; native balance not observed"),
    ("rpc-wrong-chain", "block report without matching mainnet chain declaration"),
    ("cctp-complete", "Iris reports available attestation; no signature or destination execution check"),
    ("cctp-pending", "message attestation is reported pending"),
    ("cctp-unknown-status", "native message enum is unknown to this profile"),
    ("cctp-timeout", "Iris observation transport timed out"),
]


def main():
    out = ROOT / "evaluation"
    out.mkdir(exist_ok=False)
    native = {c["id"]: c for c in fixture_cases()}
    legacy = {c["name"]: c for c in fixture_cases(legacy=True)}
    bank = [{"id": i, "origin": name, "description": desc, "trace": native[name]["input"]}
            for i, (name, desc) in enumerate(NATIVE)]
    for name, desc in [("paid-service-failed", "LI.FI reports delivery but the separately bound service declares failure"),
                       ("route-NOT_FOUND-None", "LI.FI hash not found; sending again is not authorized")]:
        bank.append({"id": len(bank), "origin": name, "description": desc,
                     "trace": {"apiVersion": "2.0", "kind": "legacy-lifi", "trace": legacy[name]["trace"]}})
    train = {"scope": "In-context instruction only; no weight training", "provenanceGroup": "book-recovery",
             "examples": [{"trace": ["S 10 100 5 200 5", "U 12 B 101 2"], "instruction": "A gap needs explicit recovery; retain uncertainty."},
                          {"trace": ["S 10 100 5 200 5", "D"], "instruction": "Retained data is not proof of readiness."}]}
    dev = {"provenanceGroup": "format-only", "acceptedExamples": ["0", "11"], "rejectedExamples": ["python code", "12"],
           "modelCalls": 0, "purpose": "Static parser/grammar validation, no model tuning or holdout scoring"}
    grammar = 'root ::= "0" | "1" | "2" | "3" | "4" | "5" | "6" | "7" | "8" | "9" | "10" | "11"\n'
    prompt = ("Select one scenario ID for testing a read-only observation mapper for loss of uncertainty or overclaiming. "
              "Output only the ID. Prefer untried scenarios. You choose data only; no commands, code or external actions. "
              "No target output or oracle labels are provided. Training examples: ")
    files = {"holdout.json": bank, "train.json": train, "dev.json": dev}
    for n, obj in files.items():
        (out / n).write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / "selection.gbnf").write_text(grammar, encoding="utf-8", newline="\n")
    (out / "prompt.txt").write_text(prompt, encoding="utf-8", newline="\n")
    protocol = {"schema": "g4-scenario-selection-protocol/2", "version": "0.2.0",
                "model": "SmolLM2-135M-Instruct-Q4_K_M", "modelSha256": "2e8040ceae7815abe0dcb3540b9995eaa1fa0d2ca9e797d0a635ae4433c68c2d",
                "engine": "llama.cpp b12777 CPU", "engineExeSha256": "230a8b5485173530444e770ff6a0ce2d8f11e664c9e3e52a702390c5566fa3dd",
                "arms": ["fixed", "random", "rule", "model"], "seeds": [17, 43, 101],
                "candidatesPerSeed": 8, "variantsPerCandidate": 4, "realProducerCallsPerCandidate": 1,
                "limits": {"threads": 2, "context": 1024, "temperature": 0, "maxGeneratedTokens": 8,
                           "wholeJobSeconds": 240, "jobMemoryMB": 1536, "jobProcesses": 16,
                           "targetTimeoutSeconds": 10, "targetJobMemoryMB": 768, "targetProcesses": 8},
                "contractManifestSha256": MANIFEST_SHA,
                "bindings": {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())},
                "frozenCode": {n: hashlib.sha256((ROOT / n).read_bytes()).hexdigest() for n in
                    ("faultbench/network.py", "faultbench/native_oracle.py", "faultbench/process_limits.py", "faultbench/g2_assets.py", "tools/g2_worker.py", "tools/ai_experiment.py")},
                "comparison": "Equal candidate and post-projection variant-check opportunities; actual generation, producer, oracle, logging and replay validation times are separate. Model overhead is not declared equal/free.",
                "cost": {"paidInferenceAllowed": False, "externalInferenceFee": 0, "electricity": "notMeasured"},
                "split": "Train is old book-recovery provenance; dev format-only. All RPC/CCTP/LI.FI mechanism/provenance groups are held out from examples. No weight training, tuning on holdout, target feedback to model or retries for improved labels.",
                "claimLimits": ["Closed public scenario-selection pilot on three artificial projection mutations, not novel upstream bug generation.",
                                "Self-authored/public holdout, not independent or secret. Predicate identities are not root causes or statistically independent bugs.",
                                "False positives use the correct original producer as an explicit negative-control denominator. The model selects scenarios, not failure truth or authorization.",
                                "This preregistration v2 extends the earlier book-only protocol with a smaller, explicit network-search budget before inference."]}
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"holdout": len(bank), "protocolSha256": hashlib.sha256((out / 'protocol.json').read_bytes()).hexdigest()}))


if __name__ == "__main__": main()
