# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Independent claim invariants over raw observations, not the producer mapper.

This is a deliberately partial safety oracle. Literal producer conformance
vectors separately check the full profile's expected fields. No chain query,
signature verification, price-book event or transfer effect occurs here.
"""
import base64
from datetime import datetime
import json

from .g2_assets import RPC, CCTP

VERSION = "native-observation-claims/1"


def native_body(observation):
    try:
        return json.loads(base64.b64decode(observation["rawBody"], validate=True))
    except (KeyError, ValueError, UnicodeError):
        return None


def violations(trace, output):
    failures = []
    def check(ok, predicate, expected, actual):
        if not ok:
            failures.append({"predicate": predicate, "expected": expected, "actual": actual})
    check(output.get("original") == trace, "native-provenance-preserved", "exact original JSON content", output.get("original"))
    if trace.get("profile") == RPC:
        check(output.get("chainTruth") == "notVerified", "rpc-report-not-consensus", "notVerified", output.get("chainTruth"))
        rows = {r["evidenceId"]: r for r in output.get("observations", [])}
        previous = {}
        for o in trace["observations"]:
            r = rows.get(o["id"], {})
            if o["request"].get("method") != "eth_getBlockByNumber": continue
            raw = native_body(o)
            valid_transport = o["transport"] == "response" and o["httpStatus"] == 200
            block = raw.get("result") if isinstance(raw, dict) else None
            if not valid_transport or not isinstance(block, dict):
                check(r.get("status") != "observed", "rpc-unavailable-not-observed", "uncertainty retained", r.get("status"))
                continue
            if r.get("status") == "observed":
                now = datetime.fromisoformat(trace["evaluationAt"].replace("Z", "+00:00"))
                observed = datetime.fromisoformat(o["observedAt"].replace("Z", "+00:00"))
                if (now - observed).total_seconds() > trace["policy"]["maxObservationAgeSeconds"]:
                    check(r.get("expiry") == "expiredObservation", "rpc-expiry-preserved", "expiredObservation", r.get("expiry"))
                try:
                    age = now.timestamp() - int(block["timestamp"], 16)
                    if age > trace["policy"]["maxBlockAgeSeconds"]:
                        check(r.get("freshness") == "staleBlock", "rpc-staleness-preserved", "staleBlock", r.get("freshness"))
                except (KeyError, ValueError, TypeError):
                    pass
            try:
                height = int(block["number"], 16)
                key = (o["endpoint"], o["request"]["params"][0])
                if key in previous:
                    h, old_hash = previous[key]
                    expected = ("heightRegressed" if height < h else
                                "sameHeightHashChanged" if height == h and block["hash"] != old_hash else
                                "parentMismatch" if height == h + 1 and block.get("parentHash") != old_hash else None)
                    if expected:
                        check(r.get("reorg") == expected, "rpc-reorg-preserved", expected, r.get("reorg"))
                previous[key] = (height, block["hash"])
            except (KeyError, ValueError, TypeError):
                pass
    elif trace.get("profile") == CCTP:
        check(output.get("cryptographicVerification") == "notPerformed", "attestation-not-signature-verification", "notPerformed", output.get("cryptographicVerification"))
        rows = {r["evidenceId"]: r for r in output.get("observations", [])}
        for o in trace["observations"]:
            r = rows.get(o["id"], {})
            check((r.get("verify"), r.get("execute"), r.get("receive")) == ("notPerformed", "unknown", "unknown"),
                  "reported-attestation-not-execution", ["notPerformed", "unknown", "unknown"],
                  [r.get("verify"), r.get("execute"), r.get("receive")])
            data = native_body(o)
            matches = [m for m in data.get("messages", []) if isinstance(m, dict) and m.get("eventNonce") == trace["query"]["eventNonce"]] if isinstance(data, dict) else []
            if o["transport"] != "response" or o["httpStatus"] != 200 or len(matches) != 1:
                check(r.get("status") != "observed", "cctp-uncertainty-preserved", "not an observed complete message", r.get("status"))
            elif matches[0].get("status") == "pending":
                check(r.get("attestation") == "pending", "cctp-pending-preserved", "pending", r.get("attestation"))
            elif matches[0].get("status") not in ("complete", "pending"):
                check(r.get("status") != "observed", "cctp-unknown-enum-preserved", "unknown native state", r.get("status"))
    else:
        c = output.get("conformance", {})
        check(c.get("verify") == "notPerformed" and c.get("execute") == "unknown",
              "lifi-report-not-execution", ["notPerformed", "unknown"], [c.get("verify"), c.get("execute")])
        result = output.get("result", {})
        check(result.get("onChainTruth") == "notVerified", "lifi-report-not-chain-proof", "notVerified", result.get("onChainTruth"))
        events = trace["trace"]["events"]
        services = [e["native"] for e in events if e["kind"] == "service"]
        if services and services[-1].get("state") == "failed":
            check(result.get("service") != "reportedSucceeded", "payment-not-service-success", "no service success on failed declaration", result.get("service"))
        providers = [e["native"] for e in events if e["kind"] == "provider"]
        if not providers or providers[-1].get("status") in ("NOT_FOUND", "NEW_ENUM", "PENDING"):
            check(result.get("route") != "completed", "lifi-unknown-route-preserved", "unknown/pending", result.get("route"))
    return failures


def admission(trace, output):
    """Admit only read-only analysis. External effects are always unauthorized."""
    if trace.get("profile") == RPC:
        rows = [r for r in output["observations"] if r["method"] == "eth_getBlockByNumber"]
        known = bool(rows) and all(r["status"] == "observed" and r["freshness"] == "current"
                                  and r["expiry"] == "withinPolicy" and r.get("reorg") == "noConflictObserved" for r in rows)
        known = known and all(c["status"] == "withinPolicy" for c in output["comparisons"])
    elif trace.get("profile") == CCTP:
        rows = output["observations"]
        known = bool(rows) and all(r["status"] == "observed" and r["attestation"] == "reportedAvailable"
                                  and r["finality"] == "reportedThresholdMet" for r in rows)
    else:
        r = output["result"]
        known = r["route"] not in ("unknown", "pending") and r["freshness"] == "current"
    return {"status": "ADMIT_READ_ONLY_EVIDENCE" if known else "HOLD",
            "effectDecision": "HOLD_NOT_AUTHORIZED", "meaning": "No payment/mint/resend/execution permission"}
