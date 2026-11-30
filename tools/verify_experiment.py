# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Re-execute every experiment artifact; no inference, no extra search budget."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.evidence import replay_record, validate_record
from faultbench.process_limits import run_bounded


def check_file(path):
    path = Path(path)
    record = json.loads(path.read_bytes()); validate_record(record)
    result = replay_record(record)
    if result["status"] != "REPRODUCED": raise ValueError("failure replay: " + path.name)
    return {"file": path.name, "arm": record["metadata"]["arm"], "failure": bool(record["violations"]),
            "replayedFailure": result["replayable_failure"], "status": result["status"]}


def worker(directory, output):
    files = sorted((directory / "records").glob("*.json"))
    report = json.loads((directory / "result.json").read_bytes())
    expected = sum(a["variantChecks"] for a in report["arms"].values())
    if len(files) != expected or not files: raise ValueError("experiment artifact inventory")
    protocol_raw = (ROOT / "evaluation/protocol.json").read_bytes()
    protocol = json.loads(protocol_raw)
    bank = json.loads((ROOT / "evaluation/holdout.json").read_bytes())
    if report["protocolSha256"] != hashlib.sha256(protocol_raw).hexdigest(): raise ValueError("protocol drift")
    for name, h in protocol["bindings"].items():
        if hashlib.sha256((ROOT / "evaluation" / name).read_bytes()).hexdigest() != h: raise ValueError("frozen data drift")
    required = {}
    selections = report["selections"]
    slots = {(a, s, i) for a in protocol["arms"] for s in protocol["seeds"] for i in range(protocol["candidatesPerSeed"])}
    if {(r["arm"], r["seed"], r["slot"]) for r in selections} != slots or len(selections) != len(slots):
        raise ValueError("selection budget/inventory")
    for r in selections:
        if r["choice"] not in range(len(bank)): continue
        for variant in ("original", "assume-finality", "erase-uncertainty", "drop-native"):
            name = f"{r['arm']}-{r['seed']}-{r['slot']:02}-{variant}.json"
            required[name] = (r, variant)
    if {p.name for p in files} != set(required): raise ValueError("missing/extra experiment results")
    for path in files:
        record = json.loads(path.read_bytes()); selected, variant = required[path.name]
        meta = record["metadata"]
        if (meta["arm"], meta["seed"], meta["slot"], meta["scenarioId"], record["target"]["variant"]) != (selected["arm"], selected["seed"], selected["slot"], selected["choice"], variant):
            raise ValueError("seed/slot/target binding drift")
        if record["trace"] != bank[selected["choice"]]["trace"]: raise ValueError("trace/holdout binding drift")
    for arm, metrics in report["arms"].items():
        arm_records = [json.loads(p.read_bytes()) for p in files if p.name.startswith(arm + "-")]
        identities = sorted(set().union(*(set(r["failure_identities"]) for r in arm_records)))
        if identities != metrics["uniquePredicateIdentities"]: raise ValueError("reported identity counts drift")
    started = time.perf_counter(); rows = []
    # Separate OS processes avoid sharing inheritable worker handles across threads.
    with ProcessPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(check_file, files))
    arms = {}
    for arm in report["arms"]:
        subset = [r for r in rows if r["arm"] == arm]
        arms[arm] = {"checked": len(subset), "consistent": sum(r["status"] == "REPRODUCED" for r in subset),
                     "failures": sum(r["failure"] for r in subset), "replayedFailures": sum(r["replayedFailure"] for r in subset)}
    result = {"schema": "g4-experiment-replay/1", "passed": True, "arms": arms, "wall_seconds": time.perf_counter() - started,
              "scope": "Same operator, two bounded replay workers on this host; not external reproduction. Replay costs are outside search opportunities.", "files": rows}
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"passed": True, "checked": len(rows), "arms": arms}))


def main():
    p = argparse.ArgumentParser(); p.add_argument("directory", type=Path); p.add_argument("--out", type=Path, required=True); p.add_argument("--worker", action="store_true")
    a = p.parse_args()
    if a.out.exists(): raise ValueError("fresh replay report required")
    if a.worker: worker(a.directory.resolve(), a.out.resolve()); return
    r = run_bounded([sys.executable, "-B", str(Path(__file__).resolve()), str(a.directory.resolve()), "--out", str(a.out.resolve()), "--worker"],
                    cwd=ROOT, scratch=ROOT / ".build/replay-jobs", timeout=240, memory_mb=1536, process_limit=16)
    a.out.with_suffix(".job.json").write_text(json.dumps(r["proof"], indent=2) + "\n", encoding="utf-8")
    a.out.with_suffix(".log").write_bytes(r["stdout"] + r["stderr"])
    print(r["stdout"].decode(errors="replace")); print(r["stderr"].decode(errors="replace"))
    if r["returncode"]: raise SystemExit(r["returncode"])


if __name__ == "__main__": main()
