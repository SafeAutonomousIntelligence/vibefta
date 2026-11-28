"""Measurement driver of the BDD trace replay benchmark (docs/BDD_TRACES.md).

Runs inside one vibefta-bddreplay container pinned to one core (--cpuset-cpus 5 --memory 3g), one
replay process at a time:
    measure.py <traces dir> <order> <out.jsonl> <runs> [rounds=5] [trees=all|file] [timeout=60]
<runs>: comma-separated lib:config[:key=value;key=value], e.g. own:defaults,cudd:equal,
buddy:tuned:nodes=4194304;ratio=4. Every (tree, run) is executed `rounds` times as a separate
process; the run order is reversed in every second round (library order alternated); a run that
timed out, ran out of memory or failed in an earlier round is not repeated (recorded as
"skipped-<status>"). Results are appended; finished (tree, run, round) triples are skipped, so the
script can be restarted. Status: ok | wrong | memory | timeout | error.
"""
import json
import os
import signal
import subprocess
import sys
import time

BIN = os.environ.get("REPLAY_BIN", "/work/build/bddreplay")


def run(spec, trace, timeout):
    lib, config, *rest = spec.split(":")
    args = ["config=" + config] + (rest[0].split(";") if rest and rest[0] else [])
    cmd = [os.path.join(BIN, "replay-" + lib), trace] + args
    if lib == "sylvan-mt4":
        cmd = [os.path.join(BIN, "replay-sylvan"), trace] + args + ["workers=4"]
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
        wall = time.perf_counter() - t0
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return {"status": "timeout", "wall": timeout}
    err = err.decode(errors="replace")
    rec = {"wall": wall, "rc": p.returncode}
    line = out.decode(errors="replace").strip().splitlines()
    if line:
        try:
            rec.update(json.loads(line[-1]))
        except ValueError:
            pass
    if p.returncode < 0:  # killed: the container's OOM killer (SIGKILL) or a crash
        rec["status"] = "memory" if p.returncode == -9 else "error"
        rec["note"] = "signal %d" % -p.returncode
    elif "status" not in rec:
        low = err.lower()
        rec["status"] = "memory" if ("memory" in low or "table full" in low or "unable to allocate" in low) else "error"
    if rec["status"] not in ("ok", "wrong", "memory", "timeout"):
        rec["status"] = "error"
    if rec["status"] != "ok":
        rec["stderr"] = err[-300:]
    return rec


def main():
    traces, order, out_path, runs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(",")
    rounds = int(sys.argv[5]) if len(sys.argv) > 5 else 5
    tree_sel = sys.argv[6] if len(sys.argv) > 6 else "all"
    timeout = float(sys.argv[7]) if len(sys.argv) > 7 else 60.0
    index = json.load(open(os.path.join(traces, "index.json")))
    trees = [x["id"] for x in index if x["orders"].get(order) == "ok"]
    if tree_sel != "all":
        wanted = [l.split("\t")[0].strip() for l in open(tree_sel) if l.strip()]
        trees = [t for t in wanted if t in set(trees)]
    done, failed = set(), {}
    if os.path.exists(out_path):
        for line in open(out_path):
            d = json.loads(line)
            done.add((d["tree"], d["run"], d["round"]))
            if d["status"] not in ("ok", "wrong") and not d["status"].startswith("skipped"):
                failed[(d["tree"], d["run"])] = d["status"]
    with open(out_path, "a") as f:
        for rnd in range(1, rounds + 1):
            seq = runs if rnd % 2 else runs[::-1]
            for tid in trees:
                trace = os.path.join(traces, tid, order + ".trace.gz")
                for spec in seq:
                    if (tid, spec, rnd) in done:
                        continue
                    if (tid, spec) in failed:
                        rec = {"status": "skipped-" + failed[(tid, spec)]}
                    else:
                        rec = run(spec, trace, timeout)
                        if rec["status"] not in ("ok", "wrong"):
                            failed[(tid, spec)] = rec["status"]
                    rec.update(tree=tid, run=spec, round=rnd, order=order)
                    f.write(json.dumps(rec) + "\n")
                    f.flush()
                    print(rnd, spec, tid, rec["status"], rec.get("build_ms"), flush=True)


if __name__ == "__main__":
    main()
