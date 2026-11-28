"""Adapter-overhead measurement of the whole pipeline with --bdd-engine (docs/ENGINES.md, level C).

Runs inside one vibefta-bddreplay container pinned to one core:
    overhead.py <trees.tsv> <out.jsonl> <engine>[,<engine>...] [rounds=3] [timeout=60]
Binary: $VIBEFTA (default: the timing build build/engines-timing/vibefta, compiled with
-DVIBEFTA_ENGINE_CALL_TIMING, which clocks every BddEngine call). Per run the report's timingMs
gives: analysis (analyze() without parsing), bdd (all module builds incl. race and freeze), freeze,
race (discarded order-race attempts), retry (failed preprocessing attempts), engineCalls (time
inside library calls; also raceCalls, retryCalls). Engines alternate per tree; order reversed in
every second round; a timeout is not repeated. Restartable (finished triples are skipped).
"""
import json
import os
import signal
import subprocess
import sys
import time

BIN = os.environ.get("VIBEFTA", "/work/build/engines-timing/vibefta")


def run(engine, path, timeout):
    cmd = [BIN, "analyze", path, "--bdd-engine", engine]
    t0 = time.perf_counter()
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)
        p.communicate()
        return {"status": "timeout"}
    rec = {"wall": time.perf_counter() - t0, "rc": p.returncode}
    try:
        j = json.loads(out)
    except ValueError:
        rec["status"] = "memory" if p.returncode == -9 else "error"
        return rec
    pr = j["results"][0].get("probability") or {}
    rec["status"] = "ok" if pr.get("value") is not None else "budget"
    rec["p"] = pr.get("value")
    rec["timing"] = j.get("timingMs", {})
    rec["timing"].pop("bddModules", None)
    rec["peak"] = j.get("stats", {}).get("bddPeakNodes")
    return rec


def main():
    trees_path, out_path, engines = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
    rounds = int(sys.argv[4]) if len(sys.argv) > 4 else 3
    timeout = float(sys.argv[5]) if len(sys.argv) > 5 else 60.0
    trees = [l.rstrip("\n").split("\t") for l in open(trees_path) if l.strip()]
    done, failed = set(), set()
    if os.path.exists(out_path):
        for line in open(out_path):
            d = json.loads(line)
            done.add((d["tree"], d["engine"], d["round"]))
            if d["status"] not in ("ok", "budget"):
                failed.add((d["tree"], d["engine"]))
    with open(out_path, "a") as f:
        for rnd in range(1, rounds + 1):
            order = engines if rnd % 2 else engines[::-1]
            for tid, rel in trees:
                for eng in order:
                    if (tid, eng, rnd) in done:
                        continue
                    if (tid, eng) in failed:
                        rec = {"status": "skipped"}
                    else:
                        rec = run(eng, "/data/" + rel, timeout)
                        if rec["status"] not in ("ok", "budget"):
                            failed.add((tid, eng))
                    rec.update(tree=tid, engine=eng, round=rnd)
                    f.write(json.dumps(rec) + "\n")
                    f.flush()
                    print(rnd, eng, tid, rec["status"], rec.get("timing", {}).get("bdd"), flush=True)


if __name__ == "__main__":
    main()
