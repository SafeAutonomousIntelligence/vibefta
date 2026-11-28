#!/usr/bin/env python3
"""In-container job runner (standard library only).

Runs jobs sequentially (one process at a time) and records, per process tree:
wall time, CPU time and peak RSS via os.wait4 (includes waited-for descendants, e.g. Coyan -> GPMC),
with a SIGKILL timeout and a memory cap (RLIMIT_AS). Container start-up is never measured.

usage: runner.py jobs.json results.jsonl
jobs.json: [{"id": ..., "cmd": [...], "cwd": ..., "timeout": s, "mem_mb": n, "out_file": optional}]
"""
import json
import os
import resource
import signal
import subprocess
import sys
import tempfile
import threading
import time


def tail(f, n):
    """Last n bytes of a file as text, without reading the whole file (outputs can be gigabytes)."""
    f.seek(0, os.SEEK_END)
    size = f.tell()
    f.seek(max(0, size - n))
    return f.read().decode(errors="replace")


def head(f, n):
    f.seek(0)
    return f.read(n).decode(errors="replace")


def run(job):
    mem = job.get("mem_mb", 6000) * 1024 * 1024

    def limit():
        resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
        os.setsid()

    with tempfile.TemporaryFile() as fo, tempfile.TemporaryFile() as fe:
        t0 = time.perf_counter()
        p = subprocess.Popen(job["cmd"], cwd=job.get("cwd"), stdout=fo, stderr=fe, preexec_fn=limit)
        timed_out = [False]

        def kill():
            timed_out[0] = True
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

        timer = threading.Timer(job["timeout"], kill)
        timer.start()
        _, status, ru = os.wait4(p.pid, 0)
        wall = time.perf_counter() - t0
        timer.cancel()
        p.returncode = os.waitstatus_to_exitcode(status)
        out = tail(fo, 400000)
        out_head = head(fo, 50000)
        err = tail(fe, 400000)
    rec = {
        "id": job["id"], "wall_s": wall, "cpu_s": ru.ru_utime + ru.ru_stime, "maxrss_kb": ru.ru_maxrss,
        "returncode": p.returncode, "timeout": timed_out[0], "stdout": out, "stderr": err,
    }
    if len(out_head) < len(out) or not out.startswith(out_head):  # long output: keep its beginning too
        rec["stdout_head"] = out_head
    if job.get("out_file") and os.path.exists(job["out_file"]):
        rec["out_file_bytes"] = os.path.getsize(job["out_file"])
        with open(job["out_file"], "rb") as f:
            rec["out_file_text"] = tail(f, 200000)
            if rec["out_file_bytes"] > 200000:
                rec["out_file_head"] = head(f, 50000)
        os.unlink(job["out_file"])
    return rec


def main():
    """Resumable: jobs already in results.jsonl are skipped. A job that was running when the
    container died (marker file) is recorded as an error instead of being retried."""
    jobs = json.load(open(sys.argv[1]))
    done = set()
    if os.path.exists(sys.argv[2]):
        done = {json.loads(l)["id"] for l in open(sys.argv[2]) if l.strip()}
    marker = sys.argv[2] + ".running"
    with open(sys.argv[2], "a") as out:
        if os.path.exists(marker):
            jid = open(marker).read()
            if jid and jid not in done:
                out.write(json.dumps({"id": jid, "wall_s": None, "cpu_s": None, "maxrss_kb": None, "returncode": -9,
                                      "timeout": False, "stdout": "", "stderr": "runner container killed (memory)"}) + "\n")
                done.add(jid)
            os.unlink(marker)
        for i, job in enumerate(jobs):
            if job["id"] in done:
                continue
            with open(marker, "w") as m:
                m.write(job["id"])
            rec = run(job)
            out.write(json.dumps(rec) + "\n")
            out.flush()
            tag = " TIMEOUT" if rec["timeout"] else ("" if rec["returncode"] == 0 else f" rc={rec['returncode']}")
            sys.stderr.write(f"[{i + 1}/{len(jobs)}] {job['id']}: {rec['wall_s']:.3f}s{tag}\n")
        if os.path.exists(marker):
            os.unlink(marker)


if __name__ == "__main__":
    main()
