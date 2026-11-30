# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Offline entry point; proposal text is data, never executable code."""
import argparse
import json
from pathlib import Path
import sys

from faultbench.evidence import make_record, replay_record, write_record
from faultbench.experiment import compare, controls, verify_run
from faultbench.minimize import catalog_directory, minimize
from faultbench.target import VARIANTS
from faultbench.cmp04 import CMP04Error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="five fixed histories against original and approved seeded variants")
    n = sub.add_parser("network", help="real pinned G2 native observation projection and G4 claim oracle")
    n.add_argument("input", type=Path)
    n.add_argument("--variant", choices=("original", "assume-finality", "erase-uncertainty", "drop-native"), default="original")
    n.add_argument("--out", type=Path, required=True)
    a = sub.add_parser("consume-network", help="actual G2 projection gated for read-only G4 analysis")
    a.add_argument("input", type=Path)
    c = sub.add_parser("compare", help="full preregistered fixed/random baseline; no AI arm")
    c.add_argument("--out", type=Path, required=True, help="new directory; existing path is refused")
    r = sub.add_parser("replay", help="validate and replay one sealed artifact")
    r.add_argument("artifact", type=Path)
    r.add_argument("--cmp04-run", type=Path, help="required producer manifest/result pair for a CMP-04-bound artifact")
    b = sub.add_parser("bind-cmp04", help="bind the pinned TimeLeak recipe to one existing G4 artifact without replay")
    b.add_argument("artifact", type=Path)
    b.add_argument("--out", type=Path, required=True, help="new bound artifact file")
    v = sub.add_parser("verify-run", help="freshly replay every original and seeded result in a comparison")
    v.add_argument("directory", type=Path)
    m = sub.add_parser("minimize", help="preserve one exact failure predicate while deleting records")
    m.add_argument("artifact", type=Path)
    m.add_argument("--predicate", required=True)
    m.add_argument("--out", type=Path, required=True, help="new artifact file; parent directory must exist")
    d = sub.add_parser("catalog", help="deduplicate sealed failure records by target/predicate identity")
    d.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "demo":
        result = []
        for case in controls():
            for variant in VARIANTS:
                record = make_record(case["trace"], variant, {"control": case["id"]})
                result.append({"control": case["id"], "variant": variant, "outcome": record["outcome"],
                               "predicates": sorted({v["predicate"] for v in record["violations"]})})
        print(json.dumps({"scope": "seeded faults, not new upstream bugs or AI", "results": result}, indent=2))
        return 0 if all(r["outcome"] == "NO_ORACLE_MISMATCH" for r in result if r["variant"] == "original") else 1
    if args.command == "network":
        from faultbench.network import make_network_record
        from faultbench.g2_assets import strict_loads
        record = make_network_record(strict_loads(args.input.read_bytes()), args.variant)
        write_record(args.out, record)
        result = {"outcome": record["outcome"], "artifact_sha256": record["artifact_sha256"],
                  "failure_identities": record["failure_identities"]}
    elif args.command == "consume-network":
        from faultbench.network import consume
        from faultbench.g2_assets import strict_loads
        result = consume(strict_loads(args.input.read_bytes()))
    elif args.command == "compare":
        result = compare(args.out)
    elif args.command == "replay":
        result = replay_record(json.loads(args.artifact.read_text(encoding="utf-8")), cmp04_run=args.cmp04_run)
    elif args.command == "bind-cmp04":
        from faultbench.cmp04 import bind_record
        bound = bind_record(json.loads(args.artifact.read_text(encoding="utf-8")))
        write_record(args.out, bound)
        result = {"status": "BOUND_NOT_REPLAYED", "artifact_sha256": bound["artifact_sha256"],
                  "cmp04": bound["cmp04"]}
    elif args.command == "minimize":
        child = minimize(json.loads(args.artifact.read_text(encoding="utf-8")), args.predicate)
        write_record(args.out, child)
        result = {"artifact_sha256": child["artifact_sha256"], "metadata": child["metadata"],
                  "replay": replay_record(child)}
    elif args.command == "catalog":
        result = catalog_directory(args.directory)
    else:
        result = verify_run(args.directory)
    print(json.dumps(result, indent=2))
    return 1 if result.get("passed") is False or result.get("status") in ("MISMATCH", "NOT_A_REPLAYABLE_RESULT") else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except CMP04Error as exc:
        print(json.dumps({"status": "BLOCKED", "reason": exc.code, "downstreamStarted": False}))
        sys.exit(1)
    except (ValueError, OSError, KeyError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(2)
