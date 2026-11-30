# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Read-only G2 contract/source closure; never installs or executes a network call."""
from contextlib import contextmanager
import io
import json
from pathlib import Path
import tempfile
import zipfile

from .target import ROOT, digest

SOURCE_SHA = "b50ad67b7b4dce80e4003a9829b617381261159fabb7c463872a18742f473776"
CONTRACT_ZIP_SHA = "6f3d23265841bbf3aa8b88a328b0e527a058396ee7bc8ef6020685047bd9ab6a"
MANIFEST_SHA = "fdeae275b2dbeecbad7f2215335ebadc06f2ff571a5d4c8c474a6be4e91c3f60"
COMMIT = "5a37c19f0338190fedb4690d9bc90519b88e72cd"
NATIVE_HASHES = {"TraceCli.dll": "ae7a398f79a59d476f8b1707fbe8f2555396cec9873cfe54ee584b7f317dae7b",
                 "SettlementTrace.dll": "025effe321800cbdcf0c2d502ed440f7531419d86bd6f9746b01e18dd5bea6a2",
                 "TraceCli.runtimeconfig.json": "c230a317a54dd960bcbeb5f347f52e18dc665a26f7efda2159fced9a5ac7e097",
                 "TraceCli.deps.json": "fd517d0ed08e1964f3e643e194f29192d227ab10c170cd3f801db49ea4b5a2a6"}
RPC = "ethereum-mainnet-jsonrpc-observation-v1"
CCTP = "circle-iris-cctp-v2-observation-v1"


class G2InputError(ValueError):
    pass


def strict_loads(raw):
    if len(raw) > 1024 * 1024:
        raise G2InputError("INPUT_LIMIT")
    def pairs(items):
        d = {}
        for k, v in items:
            if k in d: raise G2InputError("DUPLICATE_PROPERTY")
            d[k] = v
        return d
    def bad(_): raise G2InputError("NONFINITE_JSON")
    try:
        result = json.loads(raw, object_pairs_hook=pairs, parse_constant=bad)
        pending = [(result, 0)]
        while pending:
            v, n = pending.pop()
            if n > 20: raise G2InputError("DEPTH_LIMIT")
            if isinstance(v, dict): pending.extend((x, n + 1) for x in v.values())
            if isinstance(v, list): pending.extend((x, n + 1) for x in v)
        return result
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise G2InputError("JSON_INVALID") from exc


def _archive(name, expected):
    raw = (ROOT / "vendor" / name).read_bytes()
    if digest(raw) != expected: raise G2InputError("PRODUCER_ARCHIVE_DIGEST")
    archive = zipfile.ZipFile(io.BytesIO(raw))
    names = archive.namelist()
    if len(names) != len(set(names)) or len(names) > 128:
        raise G2InputError("PRODUCER_INVENTORY")
    for name in names:
        p = Path(name)
        if p.is_absolute() or ".." in p.parts or ":" in name or "\\" in name:
            raise G2InputError("PRODUCER_PATH")
    return archive


def contract():
    with _archive("g2-evidence-contract-api2-profile1.zip", CONTRACT_ZIP_SHA) as z:
        raw = z.read("manifest.json")
        if digest(raw) != MANIFEST_SHA: raise G2InputError("CONTRACT_DIGEST")
        m = json.loads(raw)
        if m["apiVersion"] != "2.0" or m["profileVersion"] != "1.0":
            raise G2InputError("CONTRACT_VERSION")
        for row in m["files"]:
            b = z.read(row["path"])
            if digest(b) != row["sha256"] or len(b) != row["bytes"]:
                raise G2InputError("SCHEMA_DIGEST")
        return m


def preflight(trace, manifest_sha=MANIFEST_SHA):
    if manifest_sha != MANIFEST_SHA: raise G2InputError("CONTRACT_DIGEST")
    contract()
    if not isinstance(trace, dict) or trace.get("apiVersion") != "2.0":
        raise G2InputError("API_VERSION")
    if trace.get("kind") == "legacy-lifi":
        if set(trace) != {"apiVersion", "kind", "trace"}:
            raise G2InputError("SCHEMA_FIELDS")
        if not isinstance(trace["trace"], dict) or trace["trace"].get("traceVersion") != "1.0" or trace["trace"].get("profile") != "lifi-status-observation-v1":
            raise G2InputError("PROFILE_VERSION")
    elif trace.get("profile") in (RPC, CCTP):
        required = ({"apiVersion", "profile", "version", "network", "sdk", "policy", "evaluationAt", "observations"}
                    if trace["profile"] == RPC else {"apiVersion", "profile", "version", "trust", "query", "observations"})
        if set(trace) != required: raise G2InputError("SCHEMA_FIELDS")
        if trace.get("version") != "1.0": raise G2InputError("PROFILE_VERSION")
        if not isinstance(trace["observations"], list) or len(trace["observations"]) > 64:
            raise G2InputError("OBSERVATION_LIMIT")
    else:
        raise G2InputError("PROFILE")
    encoded = json.dumps(trace, ensure_ascii=True, allow_nan=False).encode()
    strict_loads(encoded)


@contextmanager
def source_tree():
    scratch = ROOT / ".build/g2-source"
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as directory:
        root = Path(directory)
        with _archive("settlement-trace-explorer-0.2.0-preview.1-source.zip", SOURCE_SHA) as z:
            m = json.loads(z.read("source-manifest.json"))
            for f in m["files"]:
                b = z.read(f["path"])
                if digest(b) != f["sha256"]: raise G2InputError("PRODUCER_SOURCE_DIGEST")
            for f in contract()["producerSources"]:
                if digest(z.read(f["path"])) != f["sha256"]:
                    raise G2InputError("PRODUCER_SOURCE_DIGEST")
            z.extractall(root)
        yield root


def fixture_cases(legacy=False):
    with _archive("settlement-trace-explorer-0.2.0-preview.1-source.zip", SOURCE_SHA) as z:
        return json.loads(z.read("fixtures/cases.json" if legacy else "fixtures/evidence-v2/cases.json"))["cases"]


def verify_native():
    root = ROOT / "vendor/g2-native"
    pins = json.loads((root / "pins.json").read_bytes())
    if pins["sourceCommit"] != COMMIT or pins["sourceArchiveSha256"] != SOURCE_SHA:
        raise G2InputError("NATIVE_SOURCE_PIN")
    for f in pins["files"]:
        b = (root / f["path"]).read_bytes()
        if digest(b) != f["sha256"] or f["sha256"] != NATIVE_HASHES.get(f["path"]) or len(b) != f["bytes"]:
            raise G2InputError("NATIVE_BINARY_DIGEST")
    if {f["path"] for f in pins["files"]} != set(NATIVE_HASHES): raise G2InputError("NATIVE_INVENTORY")
    return root / "TraceCli.dll"
