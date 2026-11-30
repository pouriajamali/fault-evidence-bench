# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Curate only this release's synthetic result files; no private packet ingestion."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(); p.add_argument("qualification", type=Path); a = p.parse_args()
    q = a.qualification.resolve(); e = ROOT / "evidence"
    def load(name): return json.loads((q / name).read_bytes())
    result = load("ai-run-01/result.json")
    archive = e / "controlled-experiment-0.2.0.zip"
    if archive.exists(): raise ValueError("refuse evidence overwrite")
    files = {"result.json": (q / "ai-run-01/result.json").read_bytes(),
             "replay.json": (q / "experiment-replay.json").read_bytes(),
             "inference-job.json": (q / "ai-run-01-job-proof.json").read_bytes(),
             "replay-job.json": (q / "experiment-replay.job.json").read_bytes()}
    for path in sorted((q / "ai-run-01/records").glob("*.json")):
        files["records/" + path.name] = path.read_bytes()
    if len(files) != 388: raise ValueError("sealed experiment inventory")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for name, raw in files.items():
            info = zipfile.ZipInfo(name, (2026, 11, 30, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, raw)
    with zipfile.ZipFile(archive) as z:
        for name, raw in files.items():
            if z.read(name) != raw: raise ValueError("evidence byte mismatch")
    shutil.copytree(q / "native-examples", e / "native-examples")
    native = load("final-consumers/network.json")
    cmp04 = load("final-consumers/cmp04/receipt.json")
    receipt = {k: cmp04[k] for k in ("schema", "status", "extensionVersion", "archiveSha256", "sourceSha256", "boundArtifactSha256", "cases", "counts")}
    report = {"schema": "fault-evidence-delivery-results/1", "version": "0.2.0",
              "author": "Pouria Jamali", "maintainer": "https://github.com/pouriajamali",
              "environment": {"os": platform.platform(), "python": sys.version, "dotnetRuntime": "10.0.15", "operator": "same source owner; no external reviewer"},
              "commands": ["python -B tools/verify.py --out <new-tests.json>",
                           "python -B tools/accept_all.py --out <new-consumer-directory> [--native-capture <pinned historical capture>]",
                           "python -B tools/ai_experiment.py --out <new-ai-directory>",
                           "python -B tools/verify_experiment.py <recorded-experiment> --out <new-replay.json>"],
              "tests": load("final-tests.json"), "complements": load("final-consumers/summary.json"),
              "nativeAcceptance": native, "CMP04": receipt,
              "processProofs": {"acceptance": load("final-consumers.job.json"), "inference": load("ai-run-01-job-proof.json"),
                                "replay": load("experiment-replay.job.json")},
              "experiment": {k: v for k, v in result.items() if k != "selections"},
              "replay": {k: v for k, v in load("experiment-replay.json").items() if k != "files"},
              "experimentArchive": {"path": archive.name, "sha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "members": len(files)},
              "limits": ["Three planted native mutation mechanisms; zero novel upstream bugs", "Partial independent oracle; public self-authored holdout", "Same-host extraction is not independent external reproduction", "Windows trusted-code Job quotas, not a hardened security sandbox", "No current CI or external effects"]}
    (e / "RESULTS-0.2.0.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"experimentSha256": report["experimentArchive"]["sha256"], "tests": report["tests"]["tests"], "status": report["complements"]["status"]}))


if __name__ == "__main__": main()
