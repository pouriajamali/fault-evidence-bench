# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Repeat actual CMP-01/03/04 consumer paths under one owned kernel Job."""
import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.process_limits import run_bounded
from faultbench.cmp04 import _kit


def worker(out, capture):
    out.mkdir(parents=True, exist_ok=False)
    commands = [
        [sys.executable, "-B", str(ROOT / "tools/accept_cmp04.py"), "--out", str(out / "cmp04")],
        [sys.executable, "-B", str(ROOT / "tools/accept_network.py"), "--out", str(out / "network.json")],
    ]
    if capture: commands[1] += ["--native-capture", str(capture)]
    for i, command in enumerate(commands):
        r = subprocess.run(command, cwd=ROOT, capture_output=True, timeout=90)
        (out / f"command-{i}.log").write_bytes(r.stdout + r.stderr)
        if r.returncode: raise RuntimeError("consumer acceptance failed: " + str(i))
    with _kit() as kit:
        r = run_bounded([sys.executable, "-I", "-S", "-B", str(kit / "timeleak.py"), "reproduce",
                         "--recipe", str(kit / "fixtures/pipeline.recipe.json"),
                         "--run", str(ROOT / "tests/fixtures/cmp04/valid"), "--out", str(out / "cmp04-producer-reproduced")],
                        cwd=kit, scratch=ROOT / ".build/cmp04-reproduce", timeout=10, memory_mb=256, process_limit=2)
    (out / "cmp04-producer-reproduction.job.json").write_text(json.dumps(r["proof"], indent=2) + "\n", encoding="utf-8")
    (out / "cmp04-producer-reproduction.log").write_bytes(r["stdout"] + r["stderr"])
    if r["returncode"]: raise RuntimeError("producer recipe reproduction failed")
    reproduction = json.loads(r["stdout"])
    if reproduction["status"] != "MATCH": raise RuntimeError("producer reproduction mismatch")
    result = {"schema": "g4-complement-acceptance/1", "status": "PASS",
              "network": json.loads((out / "network.json").read_bytes())["counts"],
              "CMP04": json.loads((out / "cmp04/receipt.json").read_bytes())["counts"],
              "CMP04ProducerReproduction": reproduction,
              "scope": "Consumer-owned actual code paths; TimeLeak OLS and G4 book/native-observation payloads remain distinct. No external effects."}
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); p.add_argument("--native-capture", type=Path); p.add_argument("--worker", action="store_true"); a = p.parse_args()
    if a.worker: worker(a.out.resolve(), a.native_capture); return
    command = [sys.executable, "-B", str(Path(__file__).resolve()), "--worker", "--out", str(a.out.resolve())]
    if a.native_capture: command += ["--native-capture", str(a.native_capture.resolve())]
    r = run_bounded(command, cwd=ROOT, scratch=ROOT / ".build/acceptance-jobs", timeout=180, memory_mb=1536, process_limit=16)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.with_suffix(".job.json").write_text(json.dumps(r["proof"], indent=2) + "\n", encoding="utf-8")
    a.out.with_suffix(".log").write_bytes(r["stdout"] + r["stderr"])
    print(r["stdout"].decode(errors="replace")); print(r["stderr"].decode(errors="replace"))
    if r["returncode"]: raise SystemExit(r["returncode"])


if __name__ == "__main__": main()
