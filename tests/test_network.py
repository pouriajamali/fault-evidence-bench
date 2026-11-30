# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
from copy import deepcopy
import json
import unittest
from unittest.mock import patch

from faultbench.g2_assets import fixture_cases, MANIFEST_SHA
from faultbench.network import consume, make_network_record, producer, record_candidates
from faultbench.evidence import replay_record, canonical
from faultbench.minimize import minimize, catalog
from faultbench.target import digest


class NetworkAcceptance(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {c["id"]: c for c in fixture_cases()}
        cls.legacy = {c["name"]: c for c in fixture_cases(legacy=True)}

    def test_43_native_literal_expectations_and_independent_oracle(self):
        for name, case in self.cases.items():
            with self.subTest(case=name):
                record = make_network_record(case["input"])
                self.assertEqual("NO_ORACLE_MISMATCH", record["outcome"], record.get("reason"))
                result = record["rows"]
                for field, expected in case["expected"].items():
                    actual = (result["duplicates"] if field == "duplicates" else
                              result["comparisons"][-1]["status"] if field == "comparison" else
                              result["observations"][-1][field])
                    self.assertEqual(expected, actual)
                self.assertEqual(case["input"], result["original"])
                self.assertEqual(0, record["process_limits"]["terminalActiveProcesses"])

    def test_49_lifi_vectors_48_native_runs_and_one_preflight_profile_rejection(self):
        native_runs = 0
        for name, case in self.legacy.items():
            with self.subTest(case=name):
                trace = {"apiVersion": "2.0", "kind": "legacy-lifi", "trace": case["trace"]}
                if name == "unknown-profile":
                    result = consume(trace)
                    self.assertEqual("REJECT", result["status"])
                    self.assertEqual("PROFILE_VERSION", result["reason"])
                    self.assertEqual(0, result["counts"]["producerCalls"])
                    continue
                record = make_network_record(trace)
                self.assertEqual(1, record["nativeLegacyCalls"])
                native_runs += 1
                if "error" in case["expected"]:
                    self.assertEqual("REJECTED_INPUT", record["outcome"])
                    self.assertEqual("LEGACY_" + case["expected"]["error"], record["reason"])
                else:
                    self.assertEqual("NO_ORACLE_MISMATCH", record["outcome"])
                    result = record["rows"]["result"]
                    for key, value in case["expected"].items():
                        self.assertEqual(value, result[key])
        self.assertEqual(48, native_runs)

    def test_wrong_schema_version_digest_or_missing_fields_never_start_producer(self):
        trace = self.cases["rpc-current"]["input"]
        malformed = []
        for field, value in [("apiVersion", "3.0"), ("version", "2.0"), ("profile", "invented")]:
            t = deepcopy(trace); t[field] = value; malformed.append(t)
        t = deepcopy(trace); del t["observations"]; malformed.append(t)
        with patch("faultbench.network.producer") as downstream:
            for t in malformed:
                result = consume(t)
                self.assertEqual("REJECT", result["status"])
                self.assertEqual(0, result["counts"]["producerCalls"])
            self.assertEqual("CONTRACT_DIGEST", consume(trace, manifest_sha="0" * 64)["reason"])
            downstream.assert_not_called()

    def test_stale_reorg_unknown_timeout_hold_before_downstream_analysis(self):
        held = ["rpc-observation-expired", "rpc-old-block", "rpc-null", "rpc-timeout",
                "rpc-same-height-change", "rpc-regression", "rpc-parent-change",
                "rpc-wrong-chain", "cctp-pending", "cctp-unknown-status", "cctp-timeout"]
        for name in held:
            with self.subTest(case=name):
                with patch("faultbench.network.violations") as analysis:
                    result = consume(self.cases[name]["input"])
                    self.assertEqual("HOLD", result["status"])
                    self.assertEqual(1, result["counts"]["producerCalls"])
                    self.assertEqual(0, result["counts"]["downstreamCalls"])
                    self.assertEqual(0, result["counts"]["effectCalls"])
                    analysis.assert_not_called()

    def test_positive_rpc_cctp_and_lifi_admit_read_only_analysis_not_effects(self):
        traces = [self.cases[n]["input"] for n in ("rpc-current", "cctp-complete")]
        traces.append({"apiVersion": "2.0", "kind": "legacy-lifi", "trace": self.legacy["freshness-current"]["trace"]})
        for trace in traces:
            calls = []
            result = consume(trace, downstream=lambda r: calls.append(r))
            self.assertEqual("ADMIT_READ_ONLY_EVIDENCE", result["status"])
            self.assertEqual(1, len(calls))
            self.assertEqual("HOLD_NOT_AUTHORIZED", result["effectDecision"])
            self.assertEqual(0, result["counts"]["effectCalls"])
            if trace.get("profile", "").startswith("circle"):
                self.assertEqual("notPerformed", calls[0]["cryptographicVerification"])
                self.assertEqual("unknown", calls[0]["observations"][0]["receive"])

    def test_native_failure_artifact_replay_minimize_and_dedup(self):
        parent = make_network_record(self.cases["rpc-same-height-change"]["input"], "erase-uncertainty")
        self.assertIn("rpc-reorg-preserved", [v["predicate"] for v in parent["violations"]])
        self.assertTrue(replay_record(parent)["replayable_failure"])
        child = minimize(parent, "rpc-reorg-preserved", max_attempts=20)
        selected = child["metadata"]["lineage"]["selected_failure_identity"]
        self.assertIn(selected, parent["failure_identities"])
        self.assertIn(selected, child["failure_identities"])
        self.assertTrue(replay_record(child)["replayable_failure"])
        self.assertEqual(len(parent["failure_identities"]), catalog([parent, parent])["identity_count"])

    def test_mutant_is_seeded_not_upstream_bug_and_resealed_drift_fails(self):
        record = make_network_record(self.cases["cctp-complete"]["input"], "assume-finality")
        self.assertTrue(record["target"]["seeded_fault"])
        self.assertEqual("ORACLE_MISMATCH", record["outcome"])
        record["config"]["contractManifestSha256"] = "0" * 64
        record.pop("artifact_sha256"); record["artifact_sha256"] = digest(canonical(record))
        with self.assertRaisesRegex(ValueError, "config drift"):
            replay_record(record)

    def test_equal_budget_candidate_reuses_one_real_projection_for_four_variants(self):
        with patch("faultbench.network.producer", wraps=producer) as actual:
            records = record_candidates(self.cases["cctp-complete"]["input"], {"seed": 17, "slot": 0})
        self.assertEqual(1, actual.call_count)
        self.assertEqual(4, len(records))
        self.assertEqual("NO_ORACLE_MISMATCH", records[0]["outcome"])
        self.assertTrue(any(r["failure_identities"] for r in records[1:]))
        record = deepcopy(records[0]); record["output_sha256"] = "0" * 64
        record.pop("artifact_sha256"); record["artifact_sha256"] = digest(canonical(record))
        with self.assertRaisesRegex(ValueError, "output digest drift"):
            replay_record(record)

    def test_minimization_checks_last_native_observation_and_retains_seed(self):
        parent = make_network_record(self.cases["cctp-complete"]["input"], "assume-finality", {"seed": 43})
        child = minimize(parent, "attestation-not-signature-verification", max_attempts=8)
        self.assertEqual([], child["trace"]["observations"])
        self.assertEqual(43, child["metadata"]["seed"])
        self.assertEqual(parent["metadata"], child["metadata"]["originMetadata"])
        self.assertEqual("ONE_MINIMAL_UNDER_SINGLE_RECORD_DELETION", child["metadata"]["minimization"]["status"])
        self.assertTrue(replay_record(child)["replayable_failure"])
