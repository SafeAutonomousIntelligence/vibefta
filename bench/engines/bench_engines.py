"""Sequential timing driver for the BDD-engine comparison (docs/ENGINES.md).

Runs inside one vibefta-engines container pinned to one core:
    bench_engines.py <trees.tsv> <out.jsonl> <engine>[,<engine>...] [rounds=2]
Trees: id<TAB>path relative to /data (the main repository, mounted read-only). Every (tree, engine,
round) is one process (60 s timeout, memory = the container limit). Engines alternate per tree and
the engine order is reversed in round 2 to reduce drift; a tree that timed out on an engine in
round 1 is not rerun on it (recorded as "skipped-timeout"). Results are appended; finished
(tree, engine, round) triples are skipped, so the script can be restarted.
Recorded: wall time of the process, timingMs from the report (analysis = analyze() call without
parsing; compile; bdd = module BDD builds incl. the order race and freeze; freeze), peak RSS
(/usr/bin/time), BDD peak nodes, circuit nodes, probability.
"""
import json
import os
import re
import signal
import subprocess
import sys
import time

TIMEOUT = 60.0
BIN = os.environ.get("VIBEFTA", "/work/build/engines/vibefta")


def run(engine, path):
    cmd = ["/usr/bin/time", "-v", BIN, "analyze", path, "--bdd-engine", engine]
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(timeout=TIMEOUT)
        wall = time.perf_counter() - t0
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return {"status": "timeout", "wall": TIMEOUT}
    err = err.decode(errors="replace")
    rec = {"wall": wall, "rc": p.returncode}
    m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", err)
    if m:
        rec["rss_mb"] = int(m.group(1)) / 1024.0
    if "Command terminated by signal" in err or p.returncode < 0:
        sig = re.search(r"terminated by signal (\d+)", err)
        rec["status"] = "killed%s" % (sig.group(1) if sig else -p.returncode)
        return rec
    try:
        j = json.loads(out)
    except Exception:
        rec["status"] = "error"
        rec["stderr"] = err[-300:]
        return rec
    r = j["results"][0]
    pr = r.get("probability") or {}
    st = j.get("stats", {})
    tm = j.get("timingMs", {})
    rec.update(peak=st.get("bddPeakNodes"), circuit=st.get("circuitNodes"), modules=st.get("modules"),
               engine_name=st.get("bddEngine"), analysis_ms=tm.get("analysis"), compile_ms=tm.get("compile"),
               bdd_ms=tm.get("bdd"), freeze_ms=tm.get("freeze"), preprocess_ms=tm.get("preprocess"),
               orders=[(x["module"], x["order"]) for x in tm.get("bddModules", [])])
    if pr.get("value") is None:
        rec["status"] = "budget"
        rec["note"] = str(r.get("error", r.get("note", "")))[:200]
    else:
        rec["status"] = "ok"
        rec["p"] = pr["value"]
        rec["q"] = pr.get("complement")
    return rec


def main():
    trees_path, out_path, engines = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
    rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 2
    done, timed_out = set(), set()
    if os.path.exists(out_path):
        for line in open(out_path):
            d = json.loads(line)
            done.add((d["tree"], d["engine"], d["round"]))
            if d["status"] in ("timeout", "skipped-timeout"):
                timed_out.add((d["tree"], d["engine"]))
    trees = [l.rstrip("\n").split("\t") for l in open(trees_path) if l.strip()]
    with open(out_path, "a") as f:
        for rnd in range(1, rounds + 1):
            order = engines if rnd % 2 else engines[::-1]
            for tid, rel in trees:
                for eng in order:
                    if (tid, eng, rnd) in done:
                        continue
                    if (tid, eng) in timed_out:
                        rec = {"status": "skipped-timeout", "wall": TIMEOUT}
                    else:
                        rec = run(eng, "/data/" + rel)
                        if rec["status"] == "timeout":
                            timed_out.add((tid, eng))
                    rec.update(tree=tid, engine=eng, round=rnd)
                    f.write(json.dumps(rec) + "\n")
                    f.flush()
                    print(rnd, eng, tid, rec["status"], "%.3f" % rec["wall"], rec.get("bdd_ms"), rec.get("peak"),
                          rec.get("rss_mb"), flush=True)


if __name__ == "__main__":
    main()
