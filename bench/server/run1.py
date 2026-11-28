#!/usr/bin/env python3
"""One timed job inside a worker container (standard library only; started by bench/server/fq.py with
`docker exec -i <worker> python3 /work/bench/server/run1.py`, the job as JSON on stdin, the record as JSON on
stdout).

job: {"cmd": [...], "env": {...}, "timeout": s, "out_file": optional (relative = in the job directory)}
The process runs in a fresh job directory under /tmp (its cwd; removed afterwards, as is everything else the
job leaves in /tmp), in its own process group; SIGKILL to the group at the time limit. Measured as in
bench/runner.py (Phase 1): wall (perf_counter around the process), CPU time and peak RSS of the process tree
(os.wait4). Unlike runner.py there is no RLIMIT_AS: the only memory limit is the container's cgroup limit
(--memory = --memory-swap), the same for every tool. Recorded with every job: the CPUs the job may run on
and the container's memory limits and OOM-kill count (cgroup v1), so placement and memory kills are visible
per record."""
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time

CG = "/sys/fs/cgroup/memory/"


def rd(p):
    try:
        return open(p).read().strip()
    except Exception:
        return None


def oom_kills():
    t = rd(CG + "memory.oom_control") or ""
    for line in t.splitlines():
        if line.startswith("oom_kill "):
            return int(line.split()[1])
    return None


def tail(f, n):
    f.seek(0, os.SEEK_END)
    size = f.tell()
    f.seek(max(0, size - n))
    return f.read().decode(errors="replace")


def head(f, n):
    f.seek(0)
    return f.read(n).decode(errors="replace")


def main():
    job = json.load(sys.stdin)
    before = set(os.listdir("/tmp"))
    work = tempfile.mkdtemp(prefix="job-", dir="/tmp")
    env = dict(os.environ, **job.get("env", {}))
    cpus = next((l.split(":", 1)[1].strip() for l in (rd("/proc/self/status") or "").splitlines()
                 if l.startswith("Cpus_allowed_list")), None)
    oom0 = oom_kills()
    rec = {}
    with tempfile.TemporaryFile() as fo, tempfile.TemporaryFile() as fe:
        t_start = time.time()
        t0 = time.perf_counter()
        p = subprocess.Popen(job["cmd"], cwd=work, stdout=fo, stderr=fe, env=env, start_new_session=True)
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
        try:  # leftovers of the group (e.g. a solver started by the tool)
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out = tail(fo, 400000)
        out_head = head(fo, 50000)
        err = tail(fe, 400000)
    rec = {"t_start": t_start, "wall_s": wall, "cpu_s": ru.ru_utime + ru.ru_stime, "maxrss_kb": ru.ru_maxrss,
           "returncode": os.waitstatus_to_exitcode(status), "timeout": timed_out[0], "stdout": out, "stderr": err,
           "cpus_allowed": cpus, "mem_limit": rd(CG + "memory.limit_in_bytes"),
           "memsw_limit": rd(CG + "memory.memsw.limit_in_bytes"), "oom_kills_before": oom0,
           "oom_kills_after": oom_kills()}
    if len(out_head) < len(out) or not out.startswith(out_head):
        rec["stdout_head"] = out_head
    of = job.get("out_file")
    if of:
        of = of if os.path.isabs(of) else os.path.join(work, of)
        if os.path.exists(of):
            rec["out_file_bytes"] = os.path.getsize(of)
            with open(of, "rb") as f:
                rec["out_file_text"] = tail(f, 200000)
                if rec["out_file_bytes"] > 200000:
                    rec["out_file_head"] = head(f, 50000)
            try:
                os.unlink(of)
            except OSError:
                pass
    for x in set(os.listdir("/tmp")) - before:  # the job directory and anything else the job left in /tmp
        x = os.path.join("/tmp", x)
        if os.path.isdir(x) and not os.path.islink(x):
            shutil.rmtree(x, ignore_errors=True)
        else:
            try:
                os.unlink(x)
            except OSError:
                pass
    sys.stdout.write(json.dumps(rec))


if __name__ == "__main__":
    main()
