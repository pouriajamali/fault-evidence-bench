# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Run G4-owned CMP-04 acceptance, recording actual downstream call counts.

No network/CI/publication. The mocked symbol is a counting spy that delegates
to the actual pinned book subprocess on a permitted replay; it is not a fake
positive response. Invalid producer evidence must not reach either G4 entry.
"""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.cmp04 import ARCHIVE_SHA256, CMP04Error, bind_record
from faultbench.evidence import make_record, replay_record, write_record
from faultbench.target import execute

CASES = {
    "valid": "MATCH",
    "wrong-contract-digest": "MANIFEST_CONTRACT_DIGEST",
    "wrong-cutoff": "MANIFEST_INTENT_BINDING",
    "changed-output": "OUTPUT_DIGEST_MISMATCH",
    "incomplete": "INCOMPLETE_OR_EXTRA_ARTIFACTS",
}


def source_identity():
    manifest = ROOT / "SOURCE-MANIFEST.json"
    if manifest.is_file():
        source = json.loads(manifest.read_bytes())
        for item in source["files"]:
            path = (ROOT / item["path"]).resolve()
            if not path.is_relative_to(ROOT) or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
                raise ValueError("source package member mismatch")
        return "ARCHIVE_NO_GIT", source["sourceCommit"]
    actual = subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=ROOT, text=True).strip()
    if Path(actual).resolve() != ROOT: raise ValueError("source Git root mismatch")
    return (subprocess.check_output(["git", "branch", "--show-current"], cwd=ROOT, text=True).strip(),
            subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="new result directory")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    record = json.loads((ROOT / "evidence/P3-minimized.json").read_bytes())
    bound = bind_record(record)
    write_record(args.out / "bound-artifact.json", bound)
    results = []
    for case, expected in CASES.items():
        with patch("faultbench.evidence.execute", wraps=execute) as downstream:
            with patch("faultbench.evidence.make_record", wraps=make_record) as replay_start:
                try:
                    result = replay_record(bound, cmp04_run=ROOT / "tests/fixtures/cmp04" / case)
                    actual = result["cmp04"]["status"]
                    assert result["status"] == "REPRODUCED" and result["replayable_failure"]
                except CMP04Error as exc:
                    result = {"status": "BLOCKED", "reason": exc.code}
                    actual = exc.code
                required_calls = int(case == "valid")
                assert actual == expected and downstream.call_count == replay_start.call_count == required_calls
                results.append({"case": case, "expected": expected, "actual": actual,
                                "g4_replay_entry_calls": replay_start.call_count,
                                "actual_book_subprocess_calls": downstream.call_count,
                                "result": result})
    source_files = ["faultbench/cmp04.py", "faultbench/evidence.py", "bench.py", "tests/test_cmp04.py",
                    "tools/accept_cmp04.py", "vendor/timeleak-offline-1.1.0.zip"]
    branch, commit = source_identity()
    receipt = {"schema": "g4.cmp04-consumer-acceptance/v1", "status": "PASSED",
               "extensionVersion": "1.1.0", "archiveSha256": ARCHIVE_SHA256,
               "branch": branch, "baseOrCurrentCommit": commit,
               "sourceSha256": {p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in source_files},
               "boundArtifactSha256": bound["artifact_sha256"], "cases": results,
               "counts": {"cases": 5, "positiveActualBookRuns": 1, "negativePreReplayBlocks": 4},
               "scope": "G4-owned evidence.replay_record and real pinned Python book target. Producer's synthetic OLS data and G4 trace remain distinct. No native producer C#/database, AI, network-target conformance, release, CI or independent third-party acceptance claimed."}
    (args.out / "receipt.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": "PASSED", "cases": 5, "positiveActualBookRuns": 1,
                      "negativePreReplayBlocks": 4, "receipt": str(args.out / "receipt.json")}))


if __name__ == "__main__":
    main()
