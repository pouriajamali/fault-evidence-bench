# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Copy/check existing licensed local assets only; no downloader or installer."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(); p.add_argument("source", type=Path); p.add_argument("--check-only", action="store_true"); a = p.parse_args()
    pins = json.loads((ROOT / "evaluation/model-assets.json").read_bytes())
    source = a.source.resolve(); target = ROOT / ".local/ai"
    for item in pins["files"]:
        path = (source / item["path"]).resolve()
        if not path.is_relative_to(source) or hashlib.sha256(path.read_bytes()).hexdigest() != item["sha256"]:
            raise ValueError("existing model/engine asset mismatch")
    if not a.check_only:
        target.mkdir(parents=True, exist_ok=False)
        for item in pins["files"]:
            to = target / item["path"]; to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / item["path"], to)
        (target / "assets.json").write_text(json.dumps(pins, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"verifiedAssets": len(pins["files"]), "modelSha256": pins["modelSha256"], "downloads": 0, "copied": not a.check_only}))


if __name__ == "__main__": main()
