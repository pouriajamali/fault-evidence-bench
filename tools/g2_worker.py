# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Owned closed read-only G2 API worker. No payment, capture or lab path exists."""
from pathlib import Path
import json
import subprocess
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.g2_assets import G2InputError, preflight, source_tree, strict_loads, verify_native


def main():
    trace = strict_loads(sys.stdin.buffer.read(1024 * 1024 + 1))
    preflight(trace)
    cli = verify_native()
    with source_tree() as source:
        sys.path.insert(0, str(source))
        from adapters.runner import replay
        from adapters.evidence_profiles import EvidenceError
        original_run = subprocess.run
        with patch("adapters.runner.subprocess.run", wraps=original_run) as native:
            try:
                result = replay(trace, cli)
                response = {"status": "PROJECTED", "projection": result, "nativeLegacyCalls": native.call_count}
            except EvidenceError as exc:
                response = {"status": "REJECTED_INPUT", "reason": str(exc), "nativeLegacyCalls": native.call_count}
    print(json.dumps(response, ensure_ascii=True, separators=(",", ":"), allow_nan=False))


if __name__ == "__main__":
    try:
        main()
    except (G2InputError, OSError, ValueError) as exc:
        reason = str(exc)
        dependency = isinstance(exc, OSError) or any(marker in reason for marker in
            ("PRODUCER_", "NATIVE_", "SCHEMA_DIGEST", "CONTRACT_DIGEST"))
        print(json.dumps({"status": "HARNESS_ERROR" if dependency else "REJECTED_INPUT",
                          "reason": reason, "nativeLegacyCalls": 0}))
