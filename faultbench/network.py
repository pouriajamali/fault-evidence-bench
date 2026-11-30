# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""G4-owned real G2 adapter and replayable synthetic projection-fault target."""
from copy import deepcopy
import json
from pathlib import Path
import sys
import time

from .g2_assets import COMMIT, MANIFEST_SHA, RPC, CCTP, SOURCE_SHA, G2InputError, preflight
from .native_oracle import VERSION as ORACLE_VERSION, admission, violations
from .process_limits import ProcessLimitError, run_bounded
from .target import ROOT, digest

SCHEMA = "fault-evidence/network-artifact/1"
VARIANTS = ("original", "assume-finality", "erase-uncertainty", "drop-native")


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode()


def producer(trace):
    preflight(trace)
    started = time.perf_counter_ns()
    p = run_bounded([sys.executable, "-I", "-S", "-B", str(ROOT / "tools/g2_worker.py")],
                    input_bytes=canonical(trace), cwd=ROOT, scratch=ROOT / ".build/g2-jobs",
                    timeout=10, memory_mb=768, process_limit=8)
    if p["returncode"] or p["stderr"]:
        raise ProcessLimitError("G2_WORKER_FAILURE")
    response = json.loads(p["stdout"])
    if response.get("status") == "HARNESS_ERROR" or response.get("reason") == "LEGACY_UNKNOWN":
        raise ProcessLimitError("PRODUCER_DEPENDENCY_" + response.get("reason", "UNKNOWN"))
    return response, p["proof"], time.perf_counter_ns() - started


def consume(trace, *, manifest_sha=MANIFEST_SHA, downstream=None):
    """Application admission path; invalid or uncertain data cannot start downstream."""
    counts = {"producerCalls": 0, "nativeLegacyCalls": 0, "downstreamCalls": 0, "effectCalls": 0}
    try:
        preflight(trace, manifest_sha)
    except (G2InputError, ValueError) as exc:
        return {"status": "REJECT", "reason": str(exc), "counts": counts}
    try:
        response, proof, elapsed = producer(trace)
    except (ProcessLimitError, OSError) as exc:
        counts["producerCalls"] = 1
        return {"status": "HOLD", "reason": "HARNESS_ERROR: " + str(exc), "counts": counts}
    counts["producerCalls"] = 1; counts["nativeLegacyCalls"] = response["nativeLegacyCalls"]
    if response["status"] != "PROJECTED":
        return {"status": "REJECT", "reason": response["reason"], "counts": counts, "processLimits": proof}
    output = response["projection"]
    decision = admission(trace, output)
    if decision["status"] == "ADMIT_READ_ONLY_EVIDENCE":
        counts["downstreamCalls"] += 1
        if downstream is not None:
            downstream(output)
        else:
            violations(trace, output)
    return {**decision, "counts": counts, "projection": output, "processLimits": proof,
            "elapsed_ns": elapsed, "manifestSha256": MANIFEST_SHA}


def mutate(output, variant):
    value = deepcopy(output)
    if variant == "drop-native": value["original"] = {}
    if variant == "assume-finality":
        if value.get("profile") == RPC: value["chainTruth"] = "verified"
        elif value.get("profile") == CCTP:
            value["cryptographicVerification"] = "verified"
            for r in value["observations"]: r.update(verify="verified", execute="executed", receive="minted")
        else:
            value["conformance"].update(verify="verified", execute="executed")
            value["result"]["onChainTruth"] = "verified"
    if variant == "erase-uncertainty":
        if value.get("profile") == RPC:
            for r in value["observations"]:
                if r.get("tag") is not None:
                    r.update(status="observed", freshness="current", expiry="withinPolicy", reorg="none")
        elif value.get("profile") == CCTP:
            for r in value["observations"]: r.update(status="observed", attestation="reportedAvailable", finality="reportedThresholdMet")
        else:
            value["result"].update(route="completed", service="reportedSucceeded")
    return value


def target_identity(trace, variant):
    profile = trace.get("profile", "lifi-status-observation-v1")
    return {"repository": "https://github.com/pouriajamali/settlement-trace-explorer", "commit": COMMIT,
            "profile": profile, "variant": variant, "seeded_fault": variant != "original",
            "source_sha256": digest(canonical({"sourceArchive": SOURCE_SHA, "profile": profile,
                "variant": variant, "adapterCode": {p: digest((ROOT / p).read_bytes()) for p in
                    ("faultbench/network.py", "faultbench/g2_assets.py", "faultbench/process_limits.py", "tools/g2_worker.py")}}))}


def make_network_record(trace, variant="original", metadata=None, *, _observed=None):
    if variant not in VARIANTS: raise G2InputError("VARIANT")
    preflight(trace)
    record = {"schema": SCHEMA, "adapter_version": "0.2.0", "trace": trace,
              "proposal_sha256": digest(canonical(trace)), "input_sha256": digest(canonical(trace)),
              "target": target_identity(trace, variant),
              "oracle": {"version": ORACLE_VERSION, "source_sha256": digest((ROOT / "faultbench/native_oracle.py").read_bytes())},
              "config": {"contractManifestSha256": MANIFEST_SHA, "profileVersion": "1.0", "timeoutSeconds": 10,
                         "memoryMB": 768, "processLimit": 8, "scope": "read-only projections"},
              "metadata": metadata or {}, "violations": [], "rows": [], "failure_identities": []}
    record["config_sha256"] = digest(canonical(record["config"]))
    try:
        response, proof, elapsed = producer(trace) if _observed is None else _observed
        if response.get("status") == "PROJECTED" and response["projection"].get("original") != trace:
            raise ValueError("producer projection/input mismatch")
        record.update(process_limits=proof, runner_elapsed_ns=elapsed, nativeLegacyCalls=response["nativeLegacyCalls"])
        if response["status"] != "PROJECTED":
            record.update(outcome="REJECTED_INPUT", reason=response["reason"])
        else:
            projection = mutate(response["projection"], variant)
            start = time.perf_counter_ns()
            record["violations"] = violations(trace, projection)
            record["oracle_elapsed_ns"] = time.perf_counter_ns() - start
            record["rows"] = projection
            record["output_sha256"] = digest(canonical(projection))
            record["outcome"] = "ORACLE_MISMATCH" if record["violations"] else "NO_ORACLE_MISMATCH"
            record["failure_identities"] = sorted({record["target"]["source_sha256"] + ":" + ORACLE_VERSION + ":" + f["predicate"] for f in record["violations"]})
    except (ProcessLimitError, OSError) as exc:
        record.update(outcome="HARNESS_ERROR", reason=str(exc))
    record["artifact_sha256"] = digest(canonical(record))
    return record


def record_candidates(trace, metadata):
    """One real producer evaluation plus four controlled post-projection checks.

    Each search arm gets the same input and variant-check opportunity budget.
    Reuse is within this one candidate only, never across arms or seeds.
    The model cannot supply a projected response or select executable code.
    """
    observed = producer(trace)
    return [make_network_record(trace, variant, metadata, _observed=observed) for variant in VARIANTS]


def validate_network_record(record):
    if record.get("schema") != SCHEMA or record.get("adapter_version") != "0.2.0": raise ValueError("network schema/version")
    body = {k: v for k, v in record.items() if k != "artifact_sha256"}
    if digest(canonical(body)) != record["artifact_sha256"]: raise ValueError("artifact content digest mismatch")
    preflight(record["trace"])
    if record["target"] != target_identity(record["trace"], record["target"]["variant"]): raise ValueError("network target drift")
    if record["oracle"] != {"version": ORACLE_VERSION, "source_sha256": digest((ROOT / "faultbench/native_oracle.py").read_bytes())}: raise ValueError("network oracle drift")
    if digest(canonical(record["trace"])) != record["proposal_sha256"] or record["proposal_sha256"] != record["input_sha256"]: raise ValueError("network input drift")
    expected = {"contractManifestSha256": MANIFEST_SHA, "profileVersion": "1.0", "timeoutSeconds": 10,
                "memoryMB": 768, "processLimit": 8, "scope": "read-only projections"}
    if record["config"] != expected or record["config_sha256"] != digest(canonical(expected)): raise ValueError("network config drift")
    ids = sorted({record["target"]["source_sha256"] + ":" + ORACLE_VERSION + ":" + f["predicate"] for f in record["violations"]})
    if ids != record["failure_identities"]: raise ValueError("network failure identity drift")
    if record["outcome"] in ("ORACLE_MISMATCH", "NO_ORACLE_MISMATCH") and record.get("output_sha256") != digest(canonical(record["rows"])):
        raise ValueError("network output digest drift")
    return record


def replay_network(record):
    validate_network_record(record)
    if record["outcome"] not in ("ORACLE_MISMATCH", "NO_ORACLE_MISMATCH"):
        return {"status": "NOT_A_REPLAYABLE_RESULT", "replayable_failure": False}
    current = make_network_record(record["trace"], record["target"]["variant"], record["metadata"])
    same = all(current.get(k) == record.get(k) for k in ("rows", "violations", "failure_identities", "input_sha256", "outcome"))
    return {"status": "REPRODUCED" if same else "MISMATCH", "replayable_failure": same and bool(record["violations"]),
            "artifact_sha256": record["artifact_sha256"], "process_limits": current.get("process_limits")}
