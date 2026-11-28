"""ab_pipeline.py <instances.json: [[id, path], ...]> <out.jsonl> <rounds> <bin>...: whole-pipeline A/B
run (inside one container on one core). Per instance and round every binary runs `analyze <file> --mission 1` (order reversed in every
second round); records timingMs.analysis, the probability and a digest of the report without timing
fields. Restartable (skips finished (instance, bin, round))."""
import hashlib, json, os, re, subprocess, sys, time

inst = json.load(open(sys.argv[1]))
out, rounds, bins = sys.argv[2], int(sys.argv[3]), sys.argv[4:]
TIMEOUT = float(os.environ.get("AB_TIMEOUT", "60"))
done = set()
if os.path.exists(out):
    for l in open(out):
        d = json.loads(l); done.add((d["id"], d["bin"], d["round"]))


def strip(d):
    if isinstance(d, dict):
        return {k: strip(v) for k, v in d.items() if not (k.startswith("timing") or k in ("version", "commit"))}
    if isinstance(d, list):
        return [strip(x) for x in d]
    return d


with open(out, "a") as f:
    for rnd in range(1, rounds + 1):
        for iid, path in inst:
            for b in (bins if rnd % 2 else bins[::-1]):
                if (iid, b, rnd) in done:
                    continue
                t0 = time.perf_counter()
                try:
                    p = subprocess.run([b, "analyze", path, "--mission", "1"], capture_output=True, text=True, timeout=TIMEOUT)
                    rec = {"rc": p.returncode}
                    try:
                        d = json.loads(p.stdout)
                        rec["analysis_ms"] = d.get("timingMs", {}).get("analysis")
                        rec["load_ms"] = d.get("timingMs", {}).get("load")
                        rec["bdd_ms"] = d.get("timingMs", {}).get("bdd")
                        rec["orders"] = {str(m["module"]): m["order"] for m in d.get("timingMs", {}).get("bddModules", [])}
                        r = d["results"][0]
                        rec["p"] = r.get("probability", {}).get("value")
                        rec["digest"] = hashlib.sha1(json.dumps(strip(d), sort_keys=True).encode()).hexdigest()[:16]
                        rec["status"] = "ok"
                    except Exception as e:
                        rec["status"] = "error"; rec["err"] = (p.stderr or str(e))[-200:]
                except subprocess.TimeoutExpired:
                    rec = {"status": "timeout"}
                rec.update(id=iid, bin=b, round=rnd, wall=time.perf_counter() - t0)
                f.write(json.dumps(rec) + "\n"); f.flush()
