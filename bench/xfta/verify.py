#!/usr/bin/env python3
"""Correctness check of XFTA (black box) against fta and the Aralia reference table (stdlib only).

  # 1. XFTA, inside fta-bench-xfta (both versions; results as JSON lines)
  docker run --rm --platform linux/amd64 --cpuset-cpus 4-9 --memory 3g -v $PWD:/work -w /work fta-bench-xfta \
      python3 -I bench/xfta/verify.py xfta OUT/xfta.jsonl MODEL.xml...
  # 2. VibeFTA (build/release/vibefta), inside fta-dev
  docker run --rm --cpuset-cpus 4-9 --memory 3g -v $PWD:/work -w /work fta-dev \
      python3 -I bench/xfta/verify.py fta OUT/fta.jsonl MODEL.xml...
  # 3. table (anywhere)
  python3 -I bench/xfta/verify.py table OUT/xfta.jsonl OUT/fta.jsonl

XFTA prints 6 significant digits, so agreement is judged at relative 5e-6 (half a unit in the 6th digit).
Timings under amd64 emulation are not benchmark numbers and are not reported.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
VERSIONS = ["2.0.1", "2.0.2"]
REL = 5e-6


def run_xfta(out, models, timeout=120):
    import make_script
    with open(out, "w") as f, tempfile.TemporaryDirectory() as tmp:
        for m in models:
            for v in VERSIONS:
                d = os.path.join(tmp, v, os.path.basename(m))
                r = make_script.run(m, d, f"/opt/xfta/{v}/xftar", timeout)
                rec = {"model": m, "version": v, "probability": r.get("probability"),
                       "returncode": r["returncode"], "error": (r.get("error") or "")[-300:]}
                f.write(json.dumps(rec) + "\n")
                f.flush()
                print(v, m, rec["probability"], rec["returncode"], file=sys.stderr)


def run_fta(out, models, fta="./build/release/vibefta", timeout=120):
    with open(out, "w") as f:
        for m in models:
            try:
                p = subprocess.run([fta, "analyze", m, "--mission", "1"], capture_output=True, text=True,
                                   timeout=timeout)
                val = json.loads(p.stdout)["results"][0]["probability"]["value"]
            except (subprocess.TimeoutExpired, ValueError, KeyError, IndexError):
                val = None
            f.write(json.dumps({"model": m, "probability": val}) + "\n")


def aralia_refs():
    refs = {}
    with open(os.path.join(ROOT, "tests", "models", "aralia", "SOURCE_README.md")) as f:
        for line in f:  # same regex as tests/oracle/test_aralia.py
            mm = re.match(r"\|\s*\d+\s*\|\s*(\w+)\s*\|.*\|\s*([\d,.E+]+|unknown)\s*\|\s*([\d.E+-]+|unknown)\s*\|\s*$", line)
            if mm and mm.group(3) != "unknown":
                refs[mm.group(1)] = mm.group(3)
    refs["das9204"] = "2.1694159512165e-11"  # correction, see tests/oracle/test_aralia.py
    return refs


def close(a, b, rel=REL):
    return a is not None and b is not None and abs(a - b) <= rel * max(abs(a), abs(b)) + 1e-300


def table(xfta_path, fta_path):
    xf, ft = {}, {}
    for line in open(xfta_path):
        r = json.loads(line)
        xf[(r["model"], r["version"])] = r
    for line in open(fta_path):
        r = json.loads(line)
        ft[r["model"]] = r["probability"]
    refs = aralia_refs()
    models = list(dict.fromkeys(m for m, _ in xf))
    print("| model | reference | VibeFTA | XFTA 2.0.1 | XFTA 2.0.2 | agree |")
    print("|---|---|---|---|---|---|")
    bad = nores = 0
    for m in models:
        name = os.path.basename(m)[:-4]
        ref = refs.get(name) if "/aralia/" in m else None
        f = ft.get(m)
        xs = [xf[(m, v)] for v in VERSIONS]
        vals = [x["probability"] for x in xs]
        got = [v for v in vals if v is not None]
        ok = all(close(v, f) for v in got) and (ref is None or close(f, float(ref), 5e-6)) if f is not None \
            else all(close(v, float(ref)) for v in got) if ref else True
        bad += not ok
        nores += not got
        ok = ("yes" if ok else "NO") if got else "no XFTA result"
        cell = lambda x: f"{x['probability']:.6g}" if x["probability"] is not None else \
            ("timeout" if x["returncode"] == "timeout" else f"error rc={x['returncode']}")
        print(f"| {name} | {ref or '-'} | {f:.12g} | {cell(xs[0])} | {cell(xs[1])} | {ok} |"
              if f is not None else f"| {name} | {ref or '-'} | - | {cell(xs[0])} | {cell(xs[1])} | ? |")
    print(f"\n{len(models) - nores} models with an XFTA value; {bad} disagreements (relative {REL}); "
          f"{nores} without XFTA result (timeout / out of memory)")


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == "xfta":
        run_xfta(args[0], args[1:])
    elif cmd == "fta":
        run_fta(args[0], args[1:])
    elif cmd == "table":
        table(args[0], args[1])
    else:
        sys.exit(__doc__)
