# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Run all consumer/core/regression/kernel-cap tests inside an owned native Job."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.process_limits import run_bounded


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); args = p.parse_args()
    if args.out.exists(): raise ValueError("new verification output required")
    r = run_bounded([sys.executable, "-B", "-m", "unittest", "discover", "-s", "tests", "-v"],
                    cwd=ROOT, scratch=ROOT / ".build/verification-jobs", timeout=240, memory_mb=1536, process_limit=16)
    log = (r["stdout"] + r["stderr"]).decode(errors="replace")
    match = re.search(r"Ran (\d+) tests", log)
    result = {"schema": "g4-local-verification/1", "passed": r["returncode"] == 0,
              "tests": int(match[1]) if match else None, "returncode": r["returncode"], "processLimits": r["proof"], "log": log}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in result.items() if k != "log"}))
    if not result["passed"]:
        print(log); raise SystemExit(1)


if __name__ == "__main__": main()
