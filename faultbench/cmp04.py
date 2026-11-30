# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Consume the pinned TimeLeak CMP-04 recipe before G4 replay.

The producer's OLS fixture is an evaluation-evidence precondition. It is not
the book trace, book oracle, a model result or a publication-time assertion.
Only the pinned owner code runs, in an isolated local verifier process.
"""
from contextlib import contextmanager
from copy import deepcopy
from datetime import datetime, timezone
import io
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
import zipfile

from .target import ROOT, digest

VERSION = "fault-evidence/cmp04-binding/1"
OWNER_VERSION = "1.1.0"
ARCHIVE_SHA256 = "011fc84f72566d5160272d895bd5eec04fb608a91eea572780ee3bfe19d71435"
RECIPE_SCHEMA_SHA256 = "0663826657ba2789464d5aec2bf4f0f72d6f3064482f315ba9f60f15eb088055"
MANIFEST_SCHEMA_SHA256 = "145ae4bf34b173f38284486de8f4f937a8e7b246a3911e9bd0d7fca0413d8a83"
MANIFEST_SHA256 = "011c59571fbf71c4bec27c491d4d6618d35fbc88ced27582b53ec814940f44f2"
ARCHIVE = ROOT / "vendor/timeleak-offline-1.1.0.zip"
BYTE_CAP = 1024 * 1024
REVISION_DOMAIN = "synthetic-fixture-ingest-revision; not book sequence or receipt time"
RELATIONSHIP = "Separate synthetic OLS evidence gates this exact G4 trace/predicate; it does not describe or prove the book replay."
OBSERVATION_MEANING = "G4-local receipt metadata only"


class CMP04Error(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def need(condition, code):
    if not condition:
        raise CMP04Error(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, "CMP04_DUPLICATE_JSON_KEY")
            result[key] = value
        return result

    def nonfinite(_):
        raise CMP04Error("CMP04_NONFINITE_JSON")

    need(len(raw) <= BYTE_CAP and not raw.startswith(b"\xef\xbb\xbf"), "CMP04_JSON_BYTES")
    try:
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs, parse_constant=nonfinite)
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise CMP04Error("CMP04_JSON_INVALID") from exc
    stack = [(result, 0)]
    while stack:
        value, depth = stack.pop()
        need(depth <= 12, "CMP04_JSON_DEPTH")
        if isinstance(value, dict):
            stack.extend((v, depth + 1) for v in value.values())
        elif isinstance(value, list):
            stack.extend((v, depth + 1) for v in value)
    return result


def _read(path, cap=BYTE_CAP):
    path = Path(path)
    need(not path.is_symlink() and path.is_file(), "CMP04_FILE_TYPE")
    with path.open("rb") as stream:
        raw = stream.read(cap + 1)
    need(len(raw) <= cap, "CMP04_FILE_CAP")
    return raw


@contextmanager
def _kit():
    """Re-extract the exact archive in private D/project-owned scratch each time."""
    raw = _read(ARCHIVE)
    need(digest(raw) == ARCHIVE_SHA256, "CMP04_KIT_DIGEST")
    scratch = ROOT / ".build/cmp04"
    scratch.mkdir(parents=True, exist_ok=True)
    need(scratch.resolve().is_relative_to(ROOT.resolve()), "CMP04_SCRATCH_ESCAPE")
    with tempfile.TemporaryDirectory(prefix="verify-", dir=scratch) as directory:
        base = Path(directory)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            members = archive.infolist()
            names = [m.filename for m in members]
            need(len(names) == len(set(names)) <= 128, "CMP04_KIT_INVENTORY")
            need(sum(m.file_size for m in members) <= 8 * BYTE_CAP, "CMP04_KIT_BYTES")
            for info in members:
                p = PurePosixPath(info.filename)
                need(not p.is_absolute() and p.parts[0] == "timeleak" and ".." not in p.parts
                     and "\\" not in info.filename and ":" not in info.filename
                     and (info.external_attr >> 16) & 0o170000 != 0o120000, "CMP04_KIT_PATH")
            archive.extractall(base)
        root = base / "timeleak"
        sources = _json(_read(root / "SOURCES.json"))
        need(sources["schema"] == "timeleak.source-bundle/v1"
             and sources["version"] == OWNER_VERSION, "CMP04_KIT_VERSION")
        expected = {"timeleak/" + row["path"] for row in sources["files"]}
        need(set(names) == expected | {"timeleak/SOURCES.json"}, "CMP04_KIT_INVENTORY")
        for row in sources["files"]:
            body = _read(root / row["path"])
            need(len(body) == row["bytes"] and digest(body) == row["sha256"], "CMP04_KIT_MEMBER_DIGEST")
        for kind, expected_sha in (("recipe", RECIPE_SCHEMA_SHA256), ("manifest", MANIFEST_SCHEMA_SHA256)):
            body = _read(root / ("schemas/" + kind + ".schema.json"))
            need(digest(body) == expected_sha
                 and _json(body)["$id"] == "urn:timeleak:" + kind + ":v1", "CMP04_SCHEMA_DIGEST")
        yield root


def _producer_identity(root):
    recipe_raw = _read(root / "fixtures/pipeline.recipe.json")
    recipe = _json(recipe_raw)
    return {
        "owner": "G1", "extensionVersion": OWNER_VERSION, "archiveSha256": ARCHIVE_SHA256,
        "recipeContract": {"id": "urn:timeleak:recipe:v1", "sha256": RECIPE_SCHEMA_SHA256},
        "manifestContract": {"id": "urn:timeleak:manifest:v1", "sha256": MANIFEST_SCHEMA_SHA256},
        "manifestSha256": MANIFEST_SHA256,
        "recipeId": recipe["recipeId"], "recipeSha256": digest(recipe_raw),
        "inputs": {"datasetSha256": recipe["dataset"]["sha256"],
                   "configSha256": recipe["config"]["sha256"],
                   "codeBundleSha256": recipe["code"]["bundleSha256"]},
        "baselineCommit": recipe["code"]["baselineCommit"], "source": recipe["source"],
        "temporal": recipe["temporal"], "seed": recipe["seed"], "tolerances": recipe["tolerances"],
        "expectedOutputSha256": recipe["expectedOutputSha256"],
    }


def _consumer_identity(record):
    # Excluding the binding and outer seal avoids a circular artifact digest.
    # The underlying body digest equals the original unbound artifact's seal.
    body = {k: v for k, v in record.items() if k not in ("artifact_sha256", "cmp04")}
    return deepcopy({
        "unboundArtifactSha256": digest(canonical(body)),
        "traceSha256": record["proposal_sha256"], "inputSha256": record["input_sha256"],
        "target": record["target"], "oracle": record["oracle"],
        "executionConfigSha256": record["config_sha256"],
        "failureIdentities": record["failure_identities"],
        "adapterCodeSha256": {name: digest((ROOT / name).read_bytes()) for name in
                              ("faultbench/cmp04.py", "faultbench/evidence.py", "faultbench/target.py")},
    })


def bind_record(record, observed_at=None):
    from .evidence import validate_record
    validate_record(record)
    need("cmp04" not in record, "CMP04_ALREADY_BOUND")
    need(record["outcome"] in ("ORACLE_MISMATCH", "NO_ORACLE_MISMATCH"), "CMP04_RESULT_NOT_REPLAYABLE")
    if observed_at is None:
        observed_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    with _kit() as kit:
        producer = _producer_identity(kit)
    result = deepcopy(record)
    result["cmp04"] = {
        "schema": VERSION, "producer": producer, "consumer": _consumer_identity(record),
        "receipt": {"observedAt": observed_at, "meaning": OBSERVATION_MEANING},
        "revisionDomain": REVISION_DOMAIN, "relationship": RELATIONSHIP,
    }
    result.pop("artifact_sha256")
    result["artifact_sha256"] = digest(canonical(result))
    return result


def require_match(record, directory):
    """All checks run before evidence.replay_record can call make_record/execute."""
    need(directory is not None, "CMP04_RUN_REQUIRED")
    binding = record.get("cmp04")
    need(isinstance(binding, dict) and binding.get("schema") == VERSION, "CMP04_BINDING_REQUIRED")
    need(set(binding) == {"schema", "producer", "consumer", "receipt", "revisionDomain", "relationship"}
         and binding.get("revisionDomain") == REVISION_DOMAIN
         and binding.get("relationship") == RELATIONSHIP, "CMP04_SCOPE_BINDING")
    need(binding.get("consumer") == _consumer_identity(record), "CMP04_CONSUMER_BINDING")
    receipt = binding.get("receipt", {})
    need(isinstance(receipt, dict) and set(receipt) == {"observedAt", "meaning"}
         and receipt["meaning"] == OBSERVATION_MEANING, "CMP04_OBSERVATION_BINDING")
    observed_at = receipt.get("observedAt")
    need(isinstance(observed_at, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", observed_at)
         is not None, "CMP04_OBSERVED_TIME")
    try:
        datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CMP04Error("CMP04_OBSERVED_TIME") from exc
    directory = Path(directory)
    need(directory.is_dir() and {p.name for p in directory.iterdir()} == {"manifest.json", "result.json"},
         "INCOMPLETE_OR_EXTRA_ARTIFACTS")
    captured = {name: _read(directory / name) for name in ("manifest.json", "result.json")}
    with _kit() as kit:
        producer = _producer_identity(kit)
        need(binding.get("producer") == producer, "CMP04_PRODUCER_BINDING")
        # Verify a byte snapshot rather than letting a changing source directory
        # supply different manifest/result bytes to validation and consumer binding.
        snapshot = kit.parent / "producer-run"
        snapshot.mkdir()
        for name, raw in captured.items():
            (snapshot / name).write_bytes(raw)
        try:
            process = subprocess.run(
                [sys.executable, "-I", "-S", "-B", str(kit / "timeleak.py"), "verify",
                 "--recipe", str(kit / "fixtures/pipeline.recipe.json"), "--run", str(snapshot)],
                cwd=kit, capture_output=True, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise CMP04Error("CMP04_VERIFIER_UNAVAILABLE") from exc
        need(len(process.stdout) <= 32768 and not process.stderr, "CMP04_VERIFIER_OUTPUT")
        response = _json(process.stdout)
        if process.returncode != 0:
            reason = response.get("reason") if isinstance(response, dict) else None
            need(isinstance(reason, str) and re.fullmatch(r"[A-Z0-9_]{1,80}", reason), "CMP04_VERIFIER_ERROR")
            raise CMP04Error(reason)
        need(response.get("schema") == "timeleak.verification/v1" and response.get("status") == "MATCH",
             "CMP04_VERIFIER_RESULT")
        manifest = _json(captured["manifest.json"])
        need(digest(captured["manifest.json"]) == producer["manifestSha256"]
             == response.get("manifestSha256"), "CMP04_MANIFEST_BINDING")
        need(digest(captured["result.json"]) == producer["expectedOutputSha256"]
             == response.get("outputSha256"), "CMP04_OUTPUT_BINDING")
        for name, raw in captured.items():
            need(_read(directory / name) == raw, "CMP04_INPUT_CHANGED")
        return {
            "status": "MATCH", "bindingSchema": VERSION, "extensionVersion": OWNER_VERSION,
            "manifestSha256": response["manifestSha256"], "outputSha256": response["outputSha256"],
            "recipeSha256": producer["recipeSha256"], "inputs": producer["inputs"],
            "contract": manifest["contract"], "temporal": manifest["temporal"],
            "consumerObservedAt": observed_at, "revisionDomain": binding["revisionDomain"],
            "consumer": binding["consumer"],
            "scope": binding["relationship"], "nativeProducerExecution": manifest["nativeExecution"],
        }
