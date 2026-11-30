# Copyright (c) 2026 Pouria Jamali
# SPDX-License-Identifier: MIT
"""Owned Windows Job worker: assign while suspended, read back caps, then resume.

This contains no shell, network isolation, untrusted-code security boundary or
host installation. Other platforms fail closed rather than claiming these caps.
"""
import ctypes as C
from ctypes import wintypes as W
import os
from pathlib import Path
import subprocess
import tempfile
import time


class ProcessLimitError(RuntimeError):
    pass


def run_bounded(argv, *, input_bytes=b"", cwd, scratch, timeout=10, memory_mb=768,
                process_limit=8, output_cap=2 * 1024 * 1024):
    if os.name != "nt":
        raise ProcessLimitError("QUALIFIED_WINDOWS_JOB_REQUIRED")
    import msvcrt
    if not 0 < timeout <= 240 or not 64 <= memory_mb <= 1536 or not 1 <= process_limit <= 16:
        raise ProcessLimitError("CAP_CONFIGURATION")
    scratch = Path(scratch).resolve()
    scratch.mkdir(parents=True, exist_ok=True)
    class Basic(C.Structure):
        _fields_ = [("processTime", C.c_longlong), ("jobTime", C.c_longlong), ("flags", W.DWORD),
                    ("minWork", C.c_size_t), ("maxWork", C.c_size_t), ("processes", W.DWORD),
                    ("affinity", C.c_size_t), ("priority", W.DWORD), ("scheduling", W.DWORD)]
    class IO(C.Structure):
        _fields_ = [(name, C.c_ulonglong) for name in ("ro", "wo", "oo", "rb", "wb", "ob")]
    class Extended(C.Structure):
        _fields_ = [("basic", Basic), ("io", IO), ("processMemory", C.c_size_t),
                    ("jobMemory", C.c_size_t), ("peakProcess", C.c_size_t), ("peakJob", C.c_size_t)]
    class Accounting(C.Structure):
        _fields_ = [(n, C.c_longlong) for n in ("user", "kernel", "periodUser", "periodKernel")]
        _fields_ += [(n, W.DWORD) for n in ("faults", "total", "active", "terminated")]
    class Startup(C.Structure):
        _fields_ = [("cb", W.DWORD), ("reserved", W.LPWSTR), ("desktop", W.LPWSTR), ("title", W.LPWSTR)]
        _fields_ += [(n, W.DWORD) for n in ("x", "y", "width", "height", "xc", "yc", "fill", "flags")]
        _fields_ += [("show", W.WORD), ("reservedBytes", W.WORD), ("reservedPtr", C.c_void_p),
                     ("stdin", W.HANDLE), ("stdout", W.HANDLE), ("stderr", W.HANDLE)]
    class Process(C.Structure):
        _fields_ = [("process", W.HANDLE), ("thread", W.HANDLE), ("pid", W.DWORD), ("tid", W.DWORD)]
    kernel = C.WinDLL("kernel32", use_last_error=True)
    def bind(name, args, result):
        f = getattr(kernel, name); f.argtypes = args; f.restype = result
        return f
    create_job = bind("CreateJobObjectW", [C.c_void_p, W.LPCWSTR], W.HANDLE)
    set_job = bind("SetInformationJobObject", [W.HANDLE, C.c_int, C.c_void_p, W.DWORD], W.BOOL)
    query = bind("QueryInformationJobObject", [W.HANDLE, C.c_int, C.c_void_p, W.DWORD, C.c_void_p], W.BOOL)
    create = bind("CreateProcessW", [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD,
                                    C.c_void_p, W.LPCWSTR, C.POINTER(Startup), C.POINTER(Process)], W.BOOL)
    assign = bind("AssignProcessToJobObject", [W.HANDLE, W.HANDLE], W.BOOL)
    member = bind("IsProcessInJob", [W.HANDLE, W.HANDLE, C.POINTER(W.BOOL)], W.BOOL)
    resume = bind("ResumeThread", [W.HANDLE], W.DWORD)
    wait = bind("WaitForSingleObject", [W.HANDLE, W.DWORD], W.DWORD)
    code = bind("GetExitCodeProcess", [W.HANDLE, C.POINTER(W.DWORD)], W.BOOL)
    stop = bind("TerminateJobObject", [W.HANDLE, W.UINT], W.BOOL)
    stop_process = bind("TerminateProcess", [W.HANDLE, W.UINT], W.BOOL)
    close = bind("CloseHandle", [W.HANDLE], W.BOOL)
    current = bind("GetCurrentProcess", [], W.HANDLE)
    get_affinity = bind("GetProcessAffinityMask", [W.HANDLE, C.POINTER(C.c_size_t), C.POINTER(C.c_size_t)], W.BOOL)
    def must(ok):
        if not ok:
            raise ProcessLimitError("WINDOWS_API_" + str(C.get_last_error()))
    mask, system = C.c_size_t(), C.c_size_t()
    must(get_affinity(current(), C.byref(mask), C.byref(system)))
    bits = [1 << i for i in range(C.sizeof(C.c_size_t) * 8) if mask.value & (1 << i)][:2]
    if len(bits) != 2:
        raise ProcessLimitError("TWO_CPUS_REQUIRED")
    job = create_job(None, None); must(job)
    process, startup = Process(), Startup(); startup.cb = C.sizeof(startup)
    flags = 0x2000 | 0x200 | 0x10 | 0x8
    limits = Extended(); limits.basic.flags = flags; limits.basic.processes = process_limit
    limits.basic.affinity = sum(bits); limits.jobMemory = memory_mb * 1024 * 1024
    proof = {"schema": "g4-owned-windows-job/1", "timeoutSeconds": timeout,
             "memoryBytes": limits.jobMemory, "processLimit": process_limit,
             "cpuAffinityCount": 2, "cpuAffinityMask": sum(bits), "killOnClose": True}
    with tempfile.TemporaryDirectory(prefix="job-", dir=scratch) as tmp:
        work = Path(tmp)
        if not work.resolve().is_relative_to(scratch):
            raise ProcessLimitError("SCRATCH_ESCAPE")
        (work / "stdin").write_bytes(input_bytes)
        try:
            must(set_job(job, 9, C.byref(limits), C.sizeof(limits)))
            actual = Extended(); must(query(job, 9, C.byref(actual), C.sizeof(actual), None))
            must(actual.basic.flags == flags and actual.basic.processes == process_limit
                 and actual.basic.affinity == sum(bits) and actual.jobMemory == limits.jobMemory)
            proof["kernelCapsReadBack"] = True
            env = dict(os.environ, TEMP=str(work), TMP=str(work), DOTNET_CLI_HOME=str(work),
                       DOTNET_CLI_TELEMETRY_OPTOUT="1", DOTNET_SKIP_FIRST_TIME_EXPERIENCE="1",
                       PYTHONDONTWRITEBYTECODE="1")
            block = C.create_unicode_buffer("\0".join(k + "=" + v for k, v in sorted(env.items())) + "\0\0")
            with (work / "stdin").open("rb") as inf, (work / "stdout").open("wb") as outf, (work / "stderr").open("wb") as errf:
                handles = [msvcrt.get_osfhandle(f.fileno()) for f in (inf, outf, errf)]
                for handle in handles: os.set_handle_inheritable(handle, True)
                startup.flags = 0x100; startup.stdin, startup.stdout, startup.stderr = handles
                command = C.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in argv]))
                must(create(str(argv[0]), command, None, None, True, 0x4 | 0x400 | 0x08000000,
                            C.cast(block, C.c_void_p), str(cwd), C.byref(startup), C.byref(process)))
                for handle in handles: os.set_handle_inheritable(handle, False)
                must(assign(job, process.process))
                yes = W.BOOL(); must(member(process.process, job, C.byref(yes))); must(yes.value)
                proof["assignedWhileSuspended"] = True
                must(resume(process.thread) != 0xffffffff)
                deadline = time.monotonic() + timeout
                reason = None
                while wait(process.process, 25) != 0:
                    if time.monotonic() >= deadline:
                        reason = "TIMEOUT"; must(stop(job, 124)); break
                    if any((work / n).stat().st_size > output_cap for n in ("stdout", "stderr")):
                        reason = "OUTPUT_LIMIT"; must(stop(job, 125)); break
                wait(process.process, 5000)
                exit_code = W.DWORD(); must(code(process.process, C.byref(exit_code)))
                counts = Accounting(); must(query(job, 1, C.byref(counts), C.sizeof(counts), None))
                # Windows console/runtime teardown can lag the held process handle.
                # Drain for a bounded second before calling surviving children an error.
                for _ in range(40):
                    if not counts.active: break
                    time.sleep(.025)
                    must(query(job, 1, C.byref(counts), C.sizeof(counts), None))
                if counts.active:
                    stop(job, 126)
                    reason = reason or "DESCENDANTS_REMAINED"
                for _ in range(100):
                    must(query(job, 1, C.byref(counts), C.sizeof(counts), None))
                    if not counts.active: break
                    time.sleep(.01)
                must(counts.active == 0)
                must(query(job, 9, C.byref(actual), C.sizeof(actual), None))
                proof.update(terminalActiveProcesses=counts.active, totalOwnedProcesses=counts.total,
                             peakJobMemoryBytes=actual.peakJob, terminationReason=reason)
            stdout = (work / "stdout").read_bytes(); stderr = (work / "stderr").read_bytes()
            if len(stdout) > output_cap or len(stderr) > output_cap:
                reason = "OUTPUT_LIMIT"
                proof["terminationReason"] = reason
            return {"returncode": (125 if reason else exit_code.value), "stdout": stdout[:output_cap],
                    "stderr": stderr[:output_cap], "proof": proof}
        finally:
            stop(job, 127)
            if process.process: stop_process(process.process, 127); wait(process.process, 5000)
            if process.thread: close(process.thread)
            if process.process: close(process.process)
            close(job)
