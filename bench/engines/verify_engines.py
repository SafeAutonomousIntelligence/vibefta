"""Cross-engine check on Aralia (all trees but nus9601): probability, importance and cut sets of
every engine against the own engine.  python3 verify_engines.py <vibefta> <aralia dir> <engine,...>

Tolerances: probability 1e-12 relative (P, or Q = 1 - P when P > 0.5), importance measures 1e-9
relative (or 1e-15 absolute), minimal cut set count and top-k list identical."""
import json
import os
import subprocess
import sys

BIN, DIR, ENGINES = sys.argv[1], sys.argv[2], sys.argv[3].split(",")
ARGS = ["--task", "probability,importance,mcs,gates", "--top-k", "20"]


def run(path, engine):
    try:
        r = subprocess.run([BIN, "analyze", path, "--bdd-engine", engine, *ARGS], capture_output=True, text=True,
                           timeout=600)
    except subprocess.TimeoutExpired:
        return {"error": "timeout (600 s)"}
    if r.returncode != 0:
        return {"error": r.stderr[-300:]}
    return json.loads(r.stdout)


def rel(a, b):
    if a is None or b is None:
        return 0.0 if a == b else float("inf")
    return abs(a - b) / max(abs(b), 1e-300)


worst = {e: 0.0 for e in ENGINES}
fails = []
n = 0
for f in sorted(os.listdir(DIR)):
    if not f.endswith(".xml") or f.startswith("nus9601"):
        continue
    ref = run(os.path.join(DIR, f), "own")
    if "error" in ref:
        fails.append((f, "own", ref["error"]))
        continue
    r0 = ref["results"][0]
    for e in ENGINES:
        out = run(os.path.join(DIR, f), e)
        n += 1
        if "error" in out:
            fails.append((f, e, out["error"]))
            continue
        r = out["results"][0]
        p0, p = r0["probability"], r["probability"]
        d = rel(p["value"], p0["value"])
        if p0["value"] > 0.5:
            d = min(d, rel(p["complement"], p0["complement"]))
        worst[e] = max(worst[e], d)
        if d > 1e-12:
            fails.append((f, e, "probability %r vs %r" % (p["value"], p0["value"])))
        for k, v0 in (r0.get("importance") or {}).items():
            v = r["importance"][k]
            for m in ("birnbaum", "raw", "rrw", "fv"):
                a, b = v.get(m), v0.get(m)
                if isinstance(a, float) and isinstance(b, float) and abs(a - b) > max(1e-9 * abs(b), 1e-15):
                    fails.append((f, e, "importance %s %s %r vs %r" % (k, m, a, b)))
                    break
        m0, m1 = r0.get("cutSets") or {}, r.get("cutSets") or {}
        key = lambda m: sorted(tuple(c.get("events")) for c in m.get("top", []))
        if m0.get("count") != m1.get("count") or key(m0) != key(m1):
            fails.append((f, e, "cut sets differ: %r vs %r" % (m1.get("count"), m0.get("count"))))
        g0, g1 = ref.get("gates") or {}, out.get("gates") or {}
        for k in g0:
            if g0[k] is not None and rel(g1.get(k), g0[k]) > 1e-12 and abs(g1.get(k) - g0[k]) > 1e-300:
                fails.append((f, e, "gate %s %r vs %r" % (k, g1.get(k), g0[k])))
                break
    print(f, "done", flush=True)
print("runs", n, "max rel. diff of P per engine:", {e: "%.1e" % v for e, v in worst.items()})
for x in fails:
    print("FAIL", *x)
sys.exit(1 if fails else 0)
