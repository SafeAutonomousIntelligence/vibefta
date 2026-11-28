#!/usr/bin/env python3
"""Run manifest (JSON) for every experiment on the server: machine, parallelism, limits, tools, settings, trees,
run times and machine load. Runs on the host (Python 3.8, stdlib only), in ~/fta.

usage: manifest.py OUT.manifest.json --name NAME --kind ab|calib|check [options]
  --cpus "0 1 2"         logical CPUs, one container each (--cpuset-cpus)
  --mem 3g --memswap 3g  container limits (--memswap none = not set, i.e. swap allowed under cgroup v1)
  --timeout 60           time limit per run (s); --budget TEXT other limits (default: VibeFTA default budgets)
  --image fta-dev-next   Docker image
  --configs CFG.json     ab.py configurations (name, bin, env, args) -> binaries hashed, commits from --commit
  --bin PATH --args ".." calib: binary and arguments; --tree PATH (one tree) or --sample TSV (tree list)
  --commit BIN=SHA ...   git commit of a binary (basename of the binary path)
  --reps N --order TEXT  repetitions and interleaving
  --start ISO --end ISO  local times (default end = now); written as local and UTC
  --loadbefore FILE --loadlog FILE   bench/server/loadlog.sh snapshot / watch output (summarised)
  --levels TEXT          calib: the load levels (label: CPUs; ...)
  --note TEXT            discarded runs, retroactive reconstruction, anything else
"""
import argparse
import datetime
import glob
import hashlib
import json
import os
import re
import socket
import subprocess

HOME = os.path.expanduser("~/fta")


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              universal_newlines=True, timeout=60).stdout.strip()
    except Exception:
        return None


def rd(p):
    try:
        return open(p).read().strip()
    except Exception:
        return None


def sha(p):
    try:
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    except Exception:
        return None


def host_path(p):
    if p.startswith("/work/"):
        return os.path.join(HOME, p[6:])
    if p.startswith("/bin0/"):
        return os.path.join(HOME, "bench", "bin", p[6:])
    return p if os.path.isabs(p) else os.path.join(HOME, p)


def cpu_info(c):
    b = "/sys/devices/system/cpu/cpu%d/" % c
    core = int(rd(b + "topology/core_id") or -1)
    l3 = None
    for idx in glob.glob(b + "cache/index*"):
        if rd(idx + "/level") == "3":
            l3 = int(rd(idx + "/id") or -1)
    return {"cpu": c, "core": core, "ccd": l3, "smt_siblings": rd(b + "topology/thread_siblings_list")}


def machine():
    model = re.search(r"model name\s*:\s*(.*)", rd("/proc/cpuinfo") or "")
    os_rel = re.search(r'PRETTY_NAME="([^"]*)"', rd("/etc/os-release") or "")
    mem = re.search(r"MemTotal:\s*(\d+)", rd("/proc/meminfo") or "")
    swap = re.search(r"SwapTotal:\s*(\d+)", rd("/proc/meminfo") or "")
    return {
        "host": socket.gethostname(), "cpu_model": model.group(1) if model else None,
        "logical_cpus": os.cpu_count(), "kernel": sh("uname -r"), "os": os_rel.group(1) if os_rel else None,
        "ram_GB": round(int(mem.group(1)) / 1048576, 1) if mem else None,
        "swap_GB": round(int(swap.group(1)) / 1048576, 1) if swap else None,
        "governor": rd("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor"),
        "boost": {"1": "on", "0": "off"}.get(rd("/sys/devices/system/cpu/cpufreq/boost") or "", None),
        "cpufreq_driver": rd("/sys/devices/system/cpu/cpu0/cpufreq/scaling_driver"),
        "docker": sh("docker version --format '{{.Server.Version}}'"),
        "cgroup": "v2" if os.path.exists("/sys/fs/cgroup/cgroup.controllers") else "v1",
        "topology": "physical core k = logical CPUs k and k+16; cores 0-7 = CCD0 (L3 id 0), 8-15 = CCD1 (L3 id 1)",
    }


def image(name):
    if not name:
        return None
    out = sh("docker image inspect %s --format '{{.Id}} {{json .RepoDigests}} {{.Created}} {{.Architecture}}'" % name)
    if not out:
        return {"name": name}
    i, dig, created, arch = out.split(" ", 3)
    return {"name": name, "id": i, "repo_digests": json.loads(dig), "created": created, "arch": arch}


def tree_list(p):
    rows = [l for l in open(host_path(p)) if l.strip() and not l.startswith("#")]
    return {"file": p, "sha256": sha(host_path(p)), "trees": len(rows) - 1}


def load_summary(before, log):
    out = {}
    if before and os.path.exists(before):
        t = rd(before)
        out["before_file"] = before
        out["before_load_average"] = re.findall(r"load average: ([^\n]*)", t)
        out["before_users"] = sorted(set(re.findall(r"^(\S+)\s+(?:pts|tty|:)\S*", t, re.M)))
        out["before_foreign_busy"] = [x.strip() for x in re.findall(r"foreign busy processes: ?(.*)", t) if x.strip()]
        gpu = re.findall(r"^\d+, (\d+) %, (\d+) MiB", t, re.M)
        out["before_gpu_util_max_pct"] = max([int(g[0]) for g in gpu], default=None)
    if log and os.path.exists(log):
        rows = [l.rstrip("\n").split("\t") for l in open(log) if l.strip()]
        loads = [float(r[1].replace(",", ".")) for r in rows if len(r) > 1]
        users = sorted({u for r in rows if len(r) > 2 for u in r[2].split(",") if u})
        foreign = [r[0] + " " + r[-1] for r in rows if len(r) >= 4 and r[-1].strip()]
        gpu = [int(x) for r in rows if len(r) >= 5 for x in r[3].split("/") if x.strip().isdigit()]
        out.update({"during_file": log, "samples": len(rows), "interval_s": 30,
                    "load1_min_max": [min(loads), max(loads)] if loads else None,
                    "users_logged_in": users, "gpu_util_max_pct": max(gpu) if gpu else None,
                    "foreign_busy_samples": foreign})
    return out


ap = argparse.ArgumentParser()
ap.add_argument("out")
ap.add_argument("--name", required=True)
ap.add_argument("--kind", required=True)
ap.add_argument("--cpus", default="")
ap.add_argument("--mem", default="3g")
ap.add_argument("--memswap", default="3g")
ap.add_argument("--timeout", type=float)
ap.add_argument("--budget", default="VibeFTA defaults (no --node-budget): full build 50M live BDD nodes, race budgets per policy")
ap.add_argument("--image")
ap.add_argument("--configs")
ap.add_argument("--bin")
ap.add_argument("--args", default="")
ap.add_argument("--tree")
ap.add_argument("--sample")
ap.add_argument("--commit", nargs="*", default=[])
ap.add_argument("--reps", type=int)
ap.add_argument("--order", default="")
ap.add_argument("--start")
ap.add_argument("--end")
ap.add_argument("--loadbefore")
ap.add_argument("--loadlog")
ap.add_argument("--levels")
ap.add_argument("--note", default="")
ap.add_argument("--smt-busy", action="store_true", help="other work of ours ran on the SMT siblings")
a = ap.parse_args()

commits = dict(x.split("=", 1) for x in a.commit)


def binary(p):
    hp = host_path(p)  # commit: --commit, else the file <binary>.commit written when the binary was built
    return {"path": p, "host_path": hp, "sha256": sha(hp),
            "git_commit": commits.get(os.path.basename(p)) or rd(hp + ".commit")}


def when(s):
    t = datetime.datetime.fromisoformat(s) if s else datetime.datetime.now()
    t = t.astimezone()
    return {"local": t.isoformat(timespec="seconds"), "utc": t.astimezone(datetime.timezone.utc).isoformat(timespec="seconds")}


cpus = [int(c) for c in a.cpus.split()]
used = set(cpus)
m = {
    "name": a.name, "kind": a.kind, "machine": machine(),
    "parallelism": {
        "containers": len(cpus), "cpuset_cpus": [cpu_info(c) for c in cpus],
        "smt_siblings_of_used_cpus_left_idle_by_us": False if a.smt_busy else all(
            (c + 16) % 32 not in used for c in cpus),
        "note": "one container per logical CPU (--cpuset-cpus), all started at once",
    },
    "limits": {"docker_memory": a.mem, "docker_memory_swap": a.memswap if a.memswap != "none" else
               "not set (cgroup v1: swap up to the same amount again allowed)",
               "time_limit_s": a.timeout, "tool_limits": a.budget},
    "image": image(a.image),
    "settings": {"task": "probability", "mission_time": 1},
    "run": {"repetitions": a.reps, "order": a.order, "seeds": None, "start": when(a.start) if a.start else None,
            "end": when(a.end)},
    "machine_load": load_summary(a.loadbefore, a.loadlog),
    "note": a.note,
}
if a.configs:
    cfg = json.load(open(host_path(a.configs)))
    m["tool"] = {"name": "VibeFTA", "harness": "bench/p2/ab.py", "configs_file": a.configs}
    m["settings"]["configurations"] = [
        {"name": c["name"], "binary": binary(c["bin"]), "env": c.get("env", {}),
         "command": [c["bin"], "analyze", "/work/<tree>", "--mission", "1"] + c.get("args", [])} for c in cfg]
if a.bin:
    m["tool"] = {"name": "VibeFTA", "harness": "bench/server/calib.sh"}
    m["settings"]["binary"] = binary(a.bin)
    m["settings"]["command"] = "%s analyze %s --mission 1 %s" % (a.bin, a.tree or "<tree>", a.args)
    m["settings"]["env"] = {}
if a.sample:
    m["trees"] = tree_list(a.sample)
if a.tree:
    m["trees"] = {"file": a.tree, "sha256": sha(host_path(a.tree)), "trees": 1}
if a.levels:
    m["parallelism"]["levels"] = a.levels
    m["parallelism"]["note"] = "per level: one container per listed logical CPU, all started at once; levels one after another"
json.dump(m, open(a.out, "w"), indent=1)
print("manifest", a.out)
