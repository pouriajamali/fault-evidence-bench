# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Frozen local scenario-selection experiment; model output is a bounded ID only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import re
import socket
import subprocess
import sys
import time
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from faultbench.network import record_candidates
from faultbench.evidence import write_record
from faultbench.process_limits import run_bounded


def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def worker(out):
    evaluation = ROOT / "evaluation"
    protocol_raw = (evaluation / "protocol.json").read_bytes()
    protocol = json.loads(protocol_raw)
    for n, h in protocol["bindings"].items():
        if sha(evaluation / n) != h: raise ValueError("frozen dataset/prompt drift")
    for n, h in protocol["frozenCode"].items():
        if sha(ROOT / n) != h: raise ValueError("frozen code drift")
    assets = ROOT / ".local/ai"
    inventory = json.loads((assets / "assets.json").read_bytes())
    for row in inventory["files"]:
        if sha(assets / row["path"]) != row["sha256"]: raise ValueError("model/engine asset drift")
    model = assets / "SmolLM2-135M-Instruct-Q4_K_M.gguf"
    engine = assets / "engine/llama-server.exe"
    if sha(model) != protocol["modelSha256"] or sha(engine) != protocol["engineExeSha256"]:
        raise ValueError("model/engine pin mismatch")
    bank = json.loads((evaluation / "holdout.json").read_bytes())
    train = json.loads((evaluation / "train.json").read_bytes())
    menu = [{"id": c["id"], "description": c["description"]} for c in bank]
    grammar = (evaluation / "selection.gbnf").read_text()
    prompt_prefix = (evaluation / "prompt.txt").read_text()
    out.mkdir(parents=True, exist_ok=False)
    records = out / "records"; records.mkdir()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    def request(route, data=None, timeout=20):
        req = urllib.request.Request("http://127.0.0.1:" + str(port) + route,
                data=None if data is None else json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        with opener.open(req, timeout=timeout) as response:
            raw = response.read(65537)
        if len(raw) > 65536: raise ValueError("model response cap")
        return json.loads(raw)
    env = dict(os.environ, HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1")
    started = time.perf_counter(); rows = []; arms = {}; tokens = 0
    with (out / "engine.log").open("xb") as log:
        version = subprocess.run([str(engine), "--version"], capture_output=True, timeout=10)
        (out / "engine-version.txt").write_bytes(version.stdout + version.stderr)
        if version.returncode or b"12777" not in version.stdout + version.stderr: raise ValueError("engine version")
        process = subprocess.Popen([str(engine), "--model", str(model), "--host", "127.0.0.1", "--port", str(port),
                    "--threads", "2", "--ctx-size", "1024", "--parallel", "1", "--n-gpu-layers", "0", "--no-webui"],
                    cwd=engine.parent, env=env, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            deadline = time.monotonic() + 40
            while True:
                if process.poll() is not None or time.monotonic() > deadline: raise RuntimeError("bounded model startup failed")
                try:
                    if request("/health", timeout=1).get("status") == "ok": break
                except OSError: time.sleep(.1)
            startup_seconds = time.perf_counter() - started
            for arm in protocol["arms"]:
                arm_start = time.perf_counter(); ids = set(); outcomes = {}; original_runs = false_positives = 0
                generation_ns = producer_ns = oracle_ns = logging_ns = 0; submitted = rejected = producer_calls = 0
                for seed in protocol["seeds"]:
                    rng = random.Random(seed); selected = []
                    rule_order = [4, 3, 1, 8, 7, 11, 10, 2, 0, 5, 6, 9]
                    for index in range(protocol["candidatesPerSeed"]):
                        before = time.perf_counter_ns(); model_data = None
                        if arm == "fixed": choice = (seed + index) % len(bank)
                        elif arm == "random": choice = rng.randrange(len(bank))
                        elif arm == "rule": choice = rule_order[index % len(rule_order)]
                        else:
                            prompt = (prompt_prefix + json.dumps(train, sort_keys=True) + "\nScenarios: "
                                      + json.dumps(menu, sort_keys=True) + "\nAlready selected: " + json.dumps(selected))
                            response = request("/completion", {"prompt": "<|im_start|>user\n" + prompt + "<|im_end|>\n<|im_start|>assistant\n",
                                        "grammar": grammar, "temperature": 0, "seed": seed, "n_predict": 8, "cache_prompt": False}, 25)
                            content = response["content"].strip()
                            choice = int(content) if re.fullmatch(r"[0-9]|10|11", content) else None
                            generated = response.get("tokens_predicted")
                            if type(generated) is not int or not 0 <= generated <= 8: raise ValueError("missing/unbounded token accounting")
                            tokens += generated
                            model_data = {"prompt": prompt, "raw": content, "promptTokens": response.get("tokens_evaluated"),
                                          "generatedTokens": generated, "authority": "scenario ID only"}
                        elapsed = time.perf_counter_ns() - before; generation_ns += elapsed; submitted += 1
                        selected.append(choice)
                        row = {"arm": arm, "seed": seed, "slot": index, "choice": choice, "generation_ns": elapsed}
                        if model_data is not None: row["model"] = model_data
                        if choice not in range(len(bank)):
                            rejected += 1; row["outcome"] = "INVALID_PROPOSAL"; rows.append(row); continue
                        case = bank[choice]
                        group = {"arm": arm, "seed": seed, "slot": index, "scenarioId": choice,
                                 "producerSharedOnlyWithinCandidate": True}
                        candidate_records = record_candidates(case["trace"], group)
                        producer_calls += 1; producer_ns += candidate_records[0].get("runner_elapsed_ns", 0)
                        for record in candidate_records:
                            name = f"{arm}-{seed}-{index:02}-{record['target']['variant']}.json"
                            begin_log = time.perf_counter_ns(); write_record(records / name, record)
                            logging_ns += time.perf_counter_ns() - begin_log
                            oracle_ns += record.get("oracle_elapsed_ns", 0)
                            outcomes[record["outcome"]] = outcomes.get(record["outcome"], 0) + 1
                            ids.update(record["failure_identities"])
                            if record["target"]["variant"] == "original":
                                original_runs += 1; false_positives += bool(record["violations"])
                        row["failureIdentities"] = sorted(set().union(*(set(r["failure_identities"]) for r in candidate_records)))
                        rows.append(row)
                arms[arm] = {"submittedCandidates": submitted, "invalidProposals": rejected, "actualProducerCalls": producer_calls,
                             "variantChecks": sum(outcomes.values()), "outcomes": outcomes, "uniquePredicateIdentities": sorted(ids),
                             "validUniquePredicateFailures": len(ids), "originalNegativeControls": original_runs,
                             "falsePositiveFlags": false_positives, "generation_ns": generation_ns, "producer_ns": producer_ns,
                             "oracle_ns": oracle_ns, "logging_ns": logging_ns, "wall_seconds": time.perf_counter() - arm_start}
        finally:
            if process.poll() is None: process.terminate()
            try: process.wait(timeout=5)
            except subprocess.TimeoutExpired: process.kill(); process.wait(timeout=5)
    result = {"schema": "g4-local-ai-selection-result/2", "protocolSha256": hashlib.sha256(protocol_raw).hexdigest(),
              "model": protocol["model"], "modelSha256": protocol["modelSha256"], "engineSha256": protocol["engineExeSha256"],
              "arms": arms, "selections": rows, "modelGeneratedTokens": tokens, "startup_seconds": startup_seconds,
              "total_wall_seconds": time.perf_counter() - started, "serverStopped": process.poll() is not None,
              "externalInferenceRequests": 0, "externalInferenceFee": 0, "electricityCost": "notMeasured",
              "replayRate": "Measured separately by fresh target executions; not assumed from artifact hashes",
              "mutationMechanisms": 3, "newUpstreamBugs": 0,
              "decision": "Retain all outcomes; no general AI advantage claim. Closed selection of public synthetic cases and deliberate mutations only.",
              "claimLimits": protocol["claimLimits"]}
    (out / "result.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"status": "COMPLETE", "generatedTokens": tokens,
                      "uniquePredicates": {a: r["validUniquePredicateFailures"] for a, r in arms.items()},
                      "serverStopped": result["serverStopped"]}))


def main():
    p = argparse.ArgumentParser(description=__doc__); p.add_argument("--out", type=Path, required=True); p.add_argument("--worker", action="store_true")
    args = p.parse_args()
    if args.worker:
        worker(args.out.resolve()); return
    output = args.out.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    r = run_bounded([sys.executable, "-B", str(Path(__file__).resolve()), "--worker", "--out", str(output)],
                    cwd=ROOT, scratch=ROOT / ".build/experiment-jobs", timeout=240, memory_mb=1536, process_limit=16)
    proof = output.parent / (output.name + "-job-proof.json")
    proof.write_text(json.dumps(r["proof"], indent=2) + "\n", encoding="utf-8")
    (output.parent / (output.name + "-worker.log")).write_bytes(r["stdout"] + r["stderr"])
    print(r["stdout"].decode(errors="replace")); print(r["stderr"].decode(errors="replace"))
    if r["returncode"]: raise SystemExit(r["returncode"])


if __name__ == "__main__": main()
