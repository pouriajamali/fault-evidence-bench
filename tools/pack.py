# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Deterministic source package from an exact local Git commit; never publishes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def git(*args):
    return subprocess.check_output(["git", "-C", str(ROOT), *args])


def main():
    p = argparse.ArgumentParser(); p.add_argument("--out", type=Path, required=True); a = p.parse_args()
    if git("status", "--porcelain").strip(): raise ValueError("commit final source first; dirty tree refused")
    commit = git("rev-parse", "HEAD").decode().strip()
    tree = git("rev-parse", "HEAD^{tree}").decode().strip()
    paths = git("ls-tree", "-rz", "--name-only", "HEAD").decode().split("\0")
    files = {}
    for name in filter(None, paths):
        if name.startswith((".git/", ".local/", ".build/", "local-results/", "releases/", "coordination/")):
            raise ValueError("private/output path in source tree")
        files[name] = git("show", "HEAD:" + name)
    inventory = [{"path": n, "sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b)} for n, b in sorted(files.items())]
    manifest = {"schema": "fault-evidence-source/1", "version": "0.2.0", "sourceCommit": commit,
                "sourceTree": tree, "author": "Pouria Jamali", "maintainer": "https://github.com/pouriajamali",
                "license": "MIT; third-party notices and fixture declarations retained",
                "prerequisites": ["Windows x64", "CPython 3.13+", ".NET 10 runtime"],
                "modelAndRuntimeBundled": False, "files": inventory}
    manifest_bytes = (json.dumps(manifest, indent=2) + "\n").encode()
    files["SOURCE-MANIFEST.json"] = manifest_bytes
    out = a.out.resolve(); out.mkdir(parents=True, exist_ok=False)
    archive = out / "fault-evidence-bench-0.2.0-source.zip"
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name, raw in sorted(files.items()):
            info = zipfile.ZipInfo(name, (2026, 11, 30, 0, 0, 0)); info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw)
    with zipfile.ZipFile(archive) as z:
        if set(z.namelist()) != set(files): raise ValueError("archive inventory mismatch")
        for name, raw in files.items():
            if z.read(name) != raw: raise ValueError("archive byte mismatch")
    (out / "SOURCE-MANIFEST.json").write_bytes(manifest_bytes)
    (out / "SHA256SUMS").write_text("".join(hashlib.sha256(path.read_bytes()).hexdigest() + "  " + path.name + "\n"
                                           for path in (archive, out / "SOURCE-MANIFEST.json")), encoding="utf-8", newline="\n")
    print(json.dumps({"sourceCommit": commit, "sourceTree": tree, "files": len(inventory),
                      "archiveSha256": hashlib.sha256(archive.read_bytes()).hexdigest(), "bytes": archive.stat().st_size}))


if __name__ == "__main__": main()
