from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from faultbench import cmp04
from faultbench.evidence import canonical, make_record, replay_record
from faultbench.target import ROOT, digest, execute

FIXTURES = ROOT / "tests/fixtures/cmp04"
CASES = {
    "wrong-contract-digest": "MANIFEST_CONTRACT_DIGEST",
    "wrong-cutoff": "MANIFEST_INTENT_BINDING",
    "changed-output": "OUTPUT_DIGEST_MISMATCH",
    "incomplete": "INCOMPLETE_OR_EXTRA_ARTIFACTS",
}


def reseal(record):
    record.pop("artifact_sha256", None)
    record["artifact_sha256"] = digest(canonical(record))
    return record


class CMP04ConsumerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = json.loads((ROOT / "evidence/P3-minimized.json").read_bytes())
        cls.bound = cmp04.bind_record(cls.original, observed_at="2026-11-26T16:00:00Z")

    def assert_blocked_before_replay(self, record, directory, reason):
        with patch("faultbench.evidence.execute", wraps=execute) as downstream:
            with patch("faultbench.evidence.make_record", wraps=make_record) as replay_start:
                with self.assertRaisesRegex(cmp04.CMP04Error, "^" + reason + "$"):
                    replay_record(record, cmp04_run=directory)
                replay_start.assert_not_called()
                downstream.assert_not_called()

    def test_valid_owner_manifest_gates_real_g4_failure_replay(self):
        with patch("faultbench.evidence.execute", wraps=execute) as downstream:
            result = replay_record(self.bound, cmp04_run=FIXTURES / "valid")
        self.assertEqual(1, downstream.call_count)
        self.assertEqual("MATCH", result["cmp04"]["status"])
        self.assertEqual("REPRODUCED", result["status"])
        self.assertTrue(result["replayable_failure"])
        self.assertEqual(self.original["artifact_sha256"], result["cmp04"]["consumer"]["unboundArtifactSha256"])
        self.assertEqual(self.original["failure_identities"], result["cmp04"]["consumer"]["failureIdentities"])
        self.assertEqual(self.original["proposal_sha256"], result["cmp04"]["consumer"]["traceSha256"])
        self.assertEqual(cmp04.MANIFEST_SHA256, result["cmp04"]["manifestSha256"])
        # The producer's pipeline dataset is intentionally not G4's book trace.
        self.assertNotEqual(result["cmp04"]["inputs"]["datasetSha256"], self.original["input_sha256"])

    def test_all_four_owner_negative_cases_stop_before_actual_downstream(self):
        for case, reason in CASES.items():
            with self.subTest(case=case):
                self.assert_blocked_before_replay(self.bound, FIXTURES / case, reason)

    def test_bound_artifact_cannot_replay_without_context_or_skip_its_binding(self):
        self.assert_blocked_before_replay(self.bound, None, "CMP04_RUN_REQUIRED")
        self.assert_blocked_before_replay(self.original, FIXTURES / "valid", "CMP04_BINDING_REQUIRED")

    def test_binding_cannot_be_reused_for_a_different_trace_or_predicate(self):
        other = make_record(["S 20 100 5 200 5", "U 22 B 101 2"], "gap-keeps-ready")
        other["cmp04"] = deepcopy(self.bound["cmp04"])
        self.assert_blocked_before_replay(reseal(other), FIXTURES / "valid", "CMP04_CONSUMER_BINDING")
        altered = deepcopy(self.bound)
        altered["cmp04"]["consumer"]["failureIdentities"] = ["wrong-predicate"]
        self.assert_blocked_before_replay(reseal(altered), FIXTURES / "valid", "CMP04_CONSUMER_BINDING")

    def test_producer_recipe_input_code_config_and_output_are_bound(self):
        for field in ("recipeSha256", "manifestSha256", "expectedOutputSha256"):
            altered = deepcopy(self.bound)
            altered["cmp04"]["producer"][field] = "f" * 64
            with self.subTest(field=field):
                self.assert_blocked_before_replay(reseal(altered), FIXTURES / "valid", "CMP04_PRODUCER_BINDING")
        for field in ("datasetSha256", "configSha256", "codeBundleSha256"):
            altered = deepcopy(self.bound)
            altered["cmp04"]["producer"]["inputs"][field] = "f" * 64
            with self.subTest(field=field):
                self.assert_blocked_before_replay(reseal(altered), FIXTURES / "valid", "CMP04_PRODUCER_BINDING")

    def test_receipt_time_does_not_rewrite_publication_or_revision(self):
        altered = deepcopy(self.bound)
        altered["cmp04"]["receipt"]["observedAt"] = "2026-11-25T12:30:00Z"
        result = replay_record(reseal(altered), cmp04_run=FIXTURES / "valid")
        self.assertIsNone(result["cmp04"]["temporal"]["publicationAt"])
        self.assertEqual(16, result["cmp04"]["temporal"]["maximumAdmittedRevision"])
        self.assertEqual("2026-11-25T12:30:00Z", result["cmp04"]["consumerObservedAt"])
        self.assertEqual(self.original["rows"], execute(self.original["trace"], self.original["target"]["variant"])["rows"])

    def test_time_domain_or_unqualified_scope_claim_changes_fail_closed(self):
        for field in ("revisionDomain", "relationship"):
            altered = deepcopy(self.bound)
            altered["cmp04"][field] = "publication time proves the book replay"
            self.assert_blocked_before_replay(reseal(altered), FIXTURES / "valid", "CMP04_SCOPE_BINDING")
        altered = deepcopy(self.bound)
        altered["cmp04"]["receipt"]["observedAt"] = "not-a-time"
        self.assert_blocked_before_replay(reseal(altered), FIXTURES / "valid", "CMP04_OBSERVED_TIME")

    def test_tampered_binding_breaks_outer_artifact_seal_before_replay(self):
        altered = deepcopy(self.bound)
        altered["cmp04"]["producer"]["temporal"]["maximumAdmittedRevision"] = 17
        with patch("faultbench.evidence.execute", wraps=execute) as downstream:
            with self.assertRaisesRegex(ValueError, "artifact content digest mismatch"):
                replay_record(altered, cmp04_run=FIXTURES / "valid")
            downstream.assert_not_called()

    def test_wrong_kit_hash_is_rejected_before_verifier_or_book_execution(self):
        scratch = ROOT / ".build/tests"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as d:
            archive = Path(d) / "changed.zip"
            archive.write_bytes(b"not the approved owner bundle")
            with patch("faultbench.cmp04.ARCHIVE", archive):
                with patch("faultbench.cmp04.subprocess.run") as owner_process:
                    self.assert_blocked_before_replay(self.bound, FIXTURES / "valid", "CMP04_KIT_DIGEST")
                    owner_process.assert_not_called()

    def test_cli_uses_owned_evidence_replay_path_and_exact_negative_reasons(self):
        scratch = ROOT / ".build/tests"
        scratch.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch) as d:
            artifact = Path(d) / "bound.json"
            artifact.write_text(json.dumps(self.bound), encoding="utf-8")
            for case in ("valid", *CASES):
                with self.subTest(case=case):
                    p = subprocess.run([sys.executable, "-B", str(ROOT / "bench.py"), "replay", str(artifact),
                                        "--cmp04-run", str(FIXTURES / case)], cwd=ROOT,
                                       capture_output=True, text=True, timeout=15)
                    result = json.loads(p.stdout)
                    self.assertEqual("", p.stderr)
                    self.assertEqual(0 if case == "valid" else 1, p.returncode)
                    if case == "valid":
                        self.assertEqual("REPRODUCED", result["status"])
                        self.assertEqual("MATCH", result["cmp04"]["status"])
                    else:
                        self.assertEqual(CASES[case], result["reason"])
                        self.assertFalse(result["downstreamStarted"])


if __name__ == "__main__":
    unittest.main()
