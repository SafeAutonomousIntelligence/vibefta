"""Loading the order-study snapshot into one per-module table (pandas), shared by the analysis scripts.

Every row is one distinct module (duplicates removed by the data pipeline). Sizes are BDD nodes of VibeFTA's
package (terminal included). Capped builds (4M nodes or 5 s) are NaN in size_<h> and flagged in capped_<h>.
"""
import glob
import gzip
import json
import os
from collections import Counter, defaultdict

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
SNAP = os.path.join(HERE, "snapshot")
OUT = os.path.join(HERE, "out")
ORDERS = ["dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level", "topo"]
PORTFOLIO = ["dfs", "dfs-shared-first", "force"]
DEV_SETS = ["core", "wang200", "robotics"]
TEST_SETS = ["ncsu", "openpra"]
CLASSES = [(4, 16, "4-16"), (17, 20, "17-20"), (21, 50, "21-50"), (51, 200, "51-200"), (201, 1000, "201-1000"),
           (1001, 10**9, ">1000")]
COARSE = [(4, 16, "small 4-16 (exact)"), (17, 50, "medium 17-50"), (51, 200, "large 51-200"), (201, 10**9, "very large >200")]

# module features used as predictors (features.jsonl 'module' + derived); raw counts are logged where skewed
FEATURES = [
    "inputs", "events", "submodule_inputs", "submodule_share", "gates", "outputs",
    "share_and", "share_or", "share_atleast", "share_xor", "gates_atleast", "gates_xor",
    "atleast_k_mean", "atleast_k_max", "atleast_n_mean", "atleast_n_max", "atleast_ratio_mean",
    "branching_mean", "branching_max", "edges", "negation_share",
    "shared_input_share", "shared_gate_share", "input_parents_mean", "input_parents_max",
    "excess_edges", "reconvergence", "input_depth_mean", "input_depth_max", "depth_max",
    "width_max", "width_level_count", "dfs_span_total", "dfs_span_norm", "cone_size_mean", "cone_size_max",
    "sym_groups", "sym_share",
    # derived (order_metrics.py and below)
    "gates_eventonly_share", "gates_gateonly_share", "top_is_and", "top_arity", "rep_occ_share",
    "var_depth_spread", "var_parents_cv", "sym_largest_share", "cone_size_ratio", "gates_per_input",
]
LOG_FEATURES = {"inputs", "events", "submodule_inputs", "gates", "outputs", "branching_mean", "branching_max", "edges",
                "excess_edges", "width_max", "dfs_span_total", "cone_size_mean", "cone_size_max", "sym_groups",
                "input_parents_max", "top_arity", "gates_atleast", "gates_xor", "atleast_n_max", "atleast_n_mean"}


def size_class(n, classes=CLASSES):
    for lo, hi, name in classes:
        if lo <= n <= hi:
            return name
    return "1-3"


def _load_gz(path):
    if not os.path.exists(path):
        return []
    with gzip.open(path, "rt") as f:
        return [json.loads(l) for l in f if l.strip()]


def load_sizes(snap=SNAP):
    """Merge sizes.jsonl.gz and in-progress shard files by key; a full record beats a timeout/error record."""
    ev = {}
    paths = [os.path.join(snap, "sizes.jsonl.gz")] + sorted(glob.glob(os.path.join(snap, "sizes.*.jsonl")))
    for p in paths:
        if not os.path.exists(p):
            continue
        lines = _load_gz(p) if p.endswith(".gz") else [json.loads(l) for l in open(p) if l.strip()]
        for e in lines:
            old = ev.get(e["key"])
            if old is None or "orders" in e or "orders" not in old:
                ev[e["key"]] = e
    return ev


def _var_features(v):
    """Aggregates of the variable-level features."""
    par = np.array(v.get("parents", []), dtype=float)
    dmax = np.array(v.get("depth_max", []), dtype=float)
    sym = np.array(v.get("sym_partners", []), dtype=float)
    n = len(par)
    out = {}
    out["var_depth_spread"] = float(dmax.max() - dmax.min()) if n else 0.0
    out["var_parents_cv"] = float(par.std() / par.mean()) if n and par.mean() > 0 else 0.0
    out["sym_largest_share"] = float((sym.max() + 1) / n) if n and sym.max() > 0 else 0.0
    return out


def load_table(snap=SNAP, derived=os.path.join(OUT, "derived.jsonl.gz")):
    mods = _load_gz(os.path.join(snap, "modules.jsonl.gz"))
    feats = {f["key"]: f for f in _load_gz(os.path.join(snap, "features.jsonl.gz"))}
    der = {d["key"]: d for d in _load_gz(derived)}
    ev = load_sizes(snap)
    rows = []
    for m in mods:
        k = m["key"]
        e = ev.get(k, {})
        o = e.get("orders", {})
        r = {"key": k, "n": m["n"], "gates_n": m["gates"], "iso": m["iso"], "split": m["split"],
             "sets": ",".join(m["sets"]), "families": ",".join(m["families"]), "evaluated": bool(o)}
        # primary family / set / tree: among the development occurrences when there are any (a module shared by a
        # development and a test set is a development module; the test evaluation uses test-only modules)
        occ = [oc for oc in m["occ"] if oc["set"] in DEV_SETS] or m["occ"]
        fc = Counter(oc["family"] for oc in occ)
        sc = Counter(oc["set"] for oc in occ)
        r["family"] = fc.most_common(1)[0][0]
        r["set"] = sc.most_common(1)[0][0]
        r["occ"] = len(m["occ"])
        r["trees"] = sorted({oc["set"] + ":" + oc["tree"] for oc in m["occ"]})
        tc = Counter(oc["set"] + ":" + oc["tree"] for oc in occ)
        r["tree"] = sorted(tc.items(), key=lambda x: (-x[1], x[0]))[0][0]  # primary tree (most occurrences)
        for h in ORDERS:
            x = o.get(h, {})
            r[f"size_{h}"] = x.get("size", np.nan)
            r[f"peak_{h}"] = x.get("peak", np.nan)
            r[f"capped_{h}"] = bool(x) and "size" not in x
        s = e.get("sift") or {}
        r["sift"] = s.get("size", np.nan)
        r["sift_from"] = s.get("from")
        x = e.get("exact") or {}
        r["exact_status"] = x.get("status")
        r["opt"] = x["size"] if x.get("status") in ("ok", "ok_lower_bound") else np.nan
        r["opt_trivial"] = x.get("status") == "ok_lower_bound"
        chosen = None
        for oc in m["occ"]:
            if oc.get("status") == "ok":
                chosen = chosen or oc.get("chosen")
        r["race_chosen"] = chosen
        f = feats.get(k, {})
        r.update(f.get("module", {}))
        r.update(_var_features(f.get("vars", {})))
        d = der.get(k)
        if d:
            for c in ("gates_eventonly_share", "gates_gateonly_share", "top_arity", "rep_occ_share"):
                r[c] = d[c]
            r["top_is_and"] = 1.0 if d["top_op"] == "and" else 0.0
            r["top_op"] = d["top_op"]
            for h, mm in d["metrics"].items():
                for mk, mv in mm.items():
                    r[f"{mk}_{h}"] = mv
        rows.append(r)
    df = pd.DataFrame(rows).set_index("key")
    S = df[[f"size_{h}" for h in ORDERS]]
    df["best_heur"] = S.min(axis=1)
    df["all10"] = S.notna().all(axis=1)
    df["best_known"] = df[["best_heur", "sift", "opt"]].min(axis=1)
    df["race_size"] = [r[f"size_{c}"] if isinstance(c, str) and f"size_{c}" in df.columns else np.nan
                       for c, (_, r) in zip(df["race_chosen"], df.iterrows())]
    df["portfolio_best"] = df[[f"size_{h}" for h in PORTFOLIO]].min(axis=1, skipna=False)
    df["cls"] = df["n"].map(size_class)
    df["coarse"] = df["n"].map(lambda n: size_class(n, COARSE))
    df["cone_size_ratio"] = df["cone_size_mean"] / df["inputs"].clip(lower=1)
    df["gates_per_input"] = df["gates"] / df["inputs"].clip(lower=1)
    # difficulty: best known size relative to the minimum possible for n essential inputs (n + 1 nodes)
    df["blowup"] = np.log2(df["best_known"] / (df["n"] + 1))
    # CV groups: the primary tree of each module (a distinct module that occurs in several trees is one row, assigned
    # to the tree where it occurs most often). Connected components over shared trees are reported only: on this
    # data they form one giant component (491 of 504 non-trivial modules), so they cannot serve as CV groups.
    df["cv_group"] = df["tree"]
    df["tree_component"] = tree_components(df)
    return df


def tree_components(df):
    """Union-find over trees: two modules are in one group when they occur in a common tree (directly or through a
    chain). Computed over all modules with n >= 4; tiny modules (n <= 3) are left out."""
    parent = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    use = df["n"] >= 4
    for trees in df.loc[use, "trees"]:
        for t in trees[1:]:
            ra, rb = find(trees[0]), find(t)
            if ra != rb:
                parent[ra] = rb
    return [find(t[0]) if n >= 4 else "tiny" for t, n in zip(df["trees"], df["n"])]


def dev(df):
    """Modules occurring in at least one development set (also those shared with a test set)."""
    return df[df["sets"].map(lambda s: any(x in DEV_SETS for x in s.split(",")))]


def test_only(df):
    """Modules occurring only in test sets (never seen in development)."""
    return df[df["sets"].map(lambda s: not any(x in DEV_SETS for x in s.split(",")))]


def gm(x):
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x) & (x > 0)]
    return float(np.exp(np.log(x).mean())) if len(x) else float("nan")


def md_table(head, rows):
    out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
    for r in rows:
        out.append("| " + " | ".join(fmt(x) for x in r) + " |")
    return "\n".join(out)


def fmt(x):
    if isinstance(x, (float, np.floating)):
        if not np.isfinite(x):
            return "–"
        if abs(x) >= 1000:
            return f"{x:.0f}"
        if abs(x) >= 100:
            return f"{x:.1f}"
        return f"{x:.3f}"
    return str(x)
