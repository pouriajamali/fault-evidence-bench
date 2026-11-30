# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
from pathlib import Path
import sys
import unittest

from faultbench.process_limits import run_bounded
from faultbench.target import ROOT


class RealKernelLimits(unittest.TestCase):
    def run_code(self, code, **limits):
        return run_bounded([sys.executable, "-I", "-B", "-c", code], cwd=ROOT,
                           scratch=ROOT / ".build/cap-tests", **limits)

    def test_real_timeout_kills_worker_and_descendants(self):
        result = self.run_code("import time; time.sleep(10)", timeout=.25, memory_mb=128, process_limit=2)
        self.assertNotEqual(0, result["returncode"])
        self.assertEqual("TIMEOUT", result["proof"]["terminationReason"])
        self.assertEqual(0, result["proof"]["terminalActiveProcesses"])

    def test_real_memory_cap_refuses_large_allocation(self):
        code = "try:\n x=[bytearray(64*1024*1024) for _ in range(8)]\nexcept MemoryError:\n print('MEMORY_CAP_ENFORCED')"
        result = self.run_code(code, timeout=5, memory_mb=64, process_limit=2)
        self.assertEqual(0, result["returncode"])
        self.assertIn(b"MEMORY_CAP_ENFORCED", result["stdout"])
        self.assertEqual(64 * 1024 * 1024, result["proof"]["memoryBytes"])
        self.assertTrue(result["proof"]["kernelCapsReadBack"])
        # Keep the raw kernel peak in the proof; it is not a physical-RSS quota.
        # The actual failed allocation, not an inferred peak inequality, is tested.

    def test_real_process_cap_denies_extra_worker(self):
        code = "import subprocess,sys\nchildren=[]\ntry:\n for _ in range(8):\n  children.append(subprocess.Popen([sys.executable,'-I','-B','-c','import time;time.sleep(3)']))\nexcept OSError:\n print('PROCESS_CAP_ENFORCED')\nfinally:\n for p in children:\n  p.terminate();p.wait()"
        result = self.run_code(code, timeout=5, memory_mb=128, process_limit=2)
        self.assertEqual(0, result["returncode"])
        self.assertIn(b"PROCESS_CAP_ENFORCED", result["stdout"])
        self.assertTrue(result["proof"]["assignedWhileSuspended"])
        self.assertTrue(result["proof"]["kernelCapsReadBack"])

    def test_output_limit_is_harness_failure_not_target_bug(self):
        result = self.run_code("import sys; sys.stdout.buffer.write(b'x'*100000)", timeout=5,
                               memory_mb=128, process_limit=2, output_cap=4096)
        self.assertNotEqual(0, result["returncode"])
        self.assertEqual("OUTPUT_LIMIT", result["proof"]["terminationReason"])
        self.assertLessEqual(len(result["stdout"]), 4096)
