"""Records the fault-tree BDD trace dataset (docs/BDD_TRACES.md).

Runs inside the vibefta-bddreplay image with the main repository mounted read-only at /data:
    record.py <trees.tsv> <out dir> <vibefta commit> [orders=auto,dfs] [timeout=300]
trees.tsv: id<TAB>path relative to /data. For every tree and order, `vibefta analyze <tree>
--record-trace` writes <out>/<id>/<order>.trace, which is gzipped; <out>/<id>/meta.json collects the
source (path, sha256), the VibeFTA commit, and per order the trace file, its size, the module
orders (atom names by level), the reference node counts and the top-event probability. Trees that
VibeFTA does not solve within the timeout have no trace (status in meta.json and index.json).
Existing complete entries are skipped (restartable).
"""
import gzip
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

BIN = os.environ.get("VIBEFTA", "/work/build/engines/vibefta")
ORDER_ARGS = {"auto": [], "dfs": ["--var-order", "dfs"]}  # more orders: add a name -> CLI args here


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def summarize(trace_path):
    """Modules, node counts, expected values and operation counts of a trace."""
    mods, counts, expect, ops = [], [], [], {}
    with open(trace_path) as f:
        for line in f:
            w = line.split()
            if not w:
                continue
            k = w[0]
            if k == "module":
                mods.append({"inputs": int(w[3]), "gates": int(w[5]), "outputs": int(w[7]), "portfolio_order": int(w[9])})
            elif k == "nodes":
                counts.append({"module": int(w[1]), "output": int(w[2]), "nodes": int(w[3]), "nodes_plain": int(w[4])})
            elif k == "expect":
                expect.append({"P": float(w[2]), "Q": float(w[3])})
            elif k in ("var", "const", "not", "and", "or", "xor", "ite", "free"):
                ops[k] = ops.get(k, 0) + 1
    return mods, counts, expect, ops


def compact(mods, counts):
    """Per-order summary for meta.json (the per-module details are in the trace itself)."""
    return ({"count": len(mods), "max_inputs": max((x["inputs"] for x in mods), default=0),
             "gates": sum(x["gates"] for x in mods),
             "portfolio_orders_chosen": {str(k): sum(1 for x in mods if x["portfolio_order"] == k)
                                         for k in sorted({x["portfolio_order"] for x in mods})}},
            {"outputs": len(counts), "sum": sum(x["nodes"] for x in counts),
             "sum_plain": sum(x["nodes_plain"] for x in counts), "max": max((x["nodes"] for x in counts), default=0)})


def recompact(out_dir):
    """Rewrites meta.json files written with per-module lists (record.py --compact <out>)."""
    import glob
    for p in glob.glob(os.path.join(out_dir, "**", "meta.json"), recursive=True):
        m = json.load(open(p))
        for e in m["orders"].values():
            if isinstance(e.get("modules"), list):
                e["modules"], e["nodes"] = compact(e["modules"], e["nodes"])
        json.dump(m, open(p, "w"), indent=1)


def write_index(trees_path, out_dir):
    """index.json of all trees in trees.tsv (after sharded runs: record.py --index trees.tsv out)."""
    index = []
    for l in open(trees_path):
        if not l.strip() or l.startswith("#"):
            continue
        tid = l.split("\t")[0]
        meta = json.load(open(os.path.join(out_dir, tid, "meta.json")))
        index.append({"id": tid, "orders": {o: e["status"] for o, e in meta["orders"].items()},
                      "bytes_gz": {o: e.get("bytes_gz") for o, e in meta["orders"].items()}})
    json.dump(index, open(os.path.join(out_dir, "index.json"), "w"), indent=1)


def main():
    if sys.argv[1] == "--index":
        return write_index(sys.argv[2], sys.argv[3])
    if sys.argv[1] == "--compact":
        return recompact(sys.argv[2])
    trees_path, out_dir, commit = sys.argv[1], sys.argv[2], sys.argv[3]
    orders = sys.argv[4].split(",") if len(sys.argv) > 4 else ["auto", "dfs"]
    timeout = float(sys.argv[5]) if len(sys.argv) > 5 else 300.0
    trees = [l.rstrip("\n").split("\t") for l in open(trees_path) if l.strip() and not l.startswith("#")]
    index = []
    for tid, rel in trees:
        src = "/data/" + rel
        d = os.path.join(out_dir, tid)
        os.makedirs(d, exist_ok=True)
        meta_path = os.path.join(d, "meta.json")
        meta = json.load(open(meta_path)) if os.path.exists(meta_path) else {}
        if meta.get("sha256") != sha256(src):
            meta = {"id": tid, "source": rel, "sha256": sha256(src), "vibefta_commit": commit, "orders": {}}
        for o in orders:
            if o in meta["orders"]:
                continue
            raw = os.path.join(d, o + ".trace")
            cmd = [BIN, "analyze", src, "--record-trace", raw] + ORDER_ARGS[o]
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, capture_output=True, timeout=timeout)
                wall = time.perf_counter() - t0
                ok = p.returncode == 0 and os.path.exists(raw) and open(raw).read().rstrip().endswith("end-trace")
                status = "ok" if ok else "failed (exit %d: %s)" % (p.returncode, p.stderr.decode()[-200:].strip())
            except subprocess.TimeoutExpired:
                wall, status = timeout, "timeout %.0f s" % timeout
            entry = {"status": status, "args": ORDER_ARGS[o], "record_wall_s": round(wall, 3)}
            if status == "ok":
                rep = json.loads(p.stdout)
                mods, counts, expect, ops = summarize(raw)
                with open(raw, "rb") as fi, gzip.open(raw + ".gz", "wb", compresslevel=9) as fo:
                    shutil.copyfileobj(fi, fo)
                entry.update(file=o + ".trace.gz", bytes=os.path.getsize(raw), bytes_gz=os.path.getsize(raw + ".gz"),
                             operations=ops, modules=compact(mods, counts)[0], nodes=compact(mods, counts)[1], expect=expect,
                             report_probability=rep["results"][0]["probability"]["value"],
                             vibefta_timing_ms={k: rep["timingMs"].get(k) for k in ("analysis", "compile", "bdd")})
            if os.path.exists(raw):
                os.remove(raw)
            meta["orders"][o] = entry
            json.dump(meta, open(meta_path, "w"), indent=1)
            print(tid, o, status, "%.1fs" % wall, entry.get("bytes_gz"), flush=True)
        index.append({"id": tid, "orders": {o: meta["orders"][o]["status"] for o in meta["orders"]}})
    json.dump(index, open(os.path.join(out_dir, "index.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
