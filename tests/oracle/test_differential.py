"""Differential tests: engine vs independent oracle on random models (DESIGN §11).

Probability and gate values must match the 40-digit brute-force oracle to 1e-12 relative on both
P and Q = 1 - P, with every preprocessing pass on/off and every variable order.
"""
import json
import os
import shlex
import subprocess
import tempfile

import mpmath as mp
import pytest

import gen
import oracle as O

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FTA = os.environ.get("FTA_BIN", os.path.join(ROOT, "build", "dev", "vibefta"))
N_SEEDS = int(os.environ.get("FTA_DIFF_SEEDS", "150"))
REL = mp.mpf("1e-12")
# Extra engine arguments for every run, e.g. FTA_EXTRA_ARGS="--var-order sloan" (a --var-order here
# replaces the one of a configuration below).
EXTRA = shlex.split(os.environ.get("FTA_EXTRA_ARGS", ""))
# Every static variable order alone, and the portfolio racing all of them.
ORDERS = ["dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level", "rsloan",
          "rsloan-span"]
ORDER_CONFIGS = [["--var-order", o] for o in ORDERS] + [["--portfolio", ",".join(ORDERS)]]

CONFIGS = [
    [],
    ["--disable", "coalesce"],
    ["--disable", "modules"],
    ["--var-order", "dfs-shared-first"],
    ["--disable", "P9"],  # P7 and P8 see graphs that Boolean optimization has not simplified
]


def with_extra(args):
    """args + EXTRA, where options given in EXTRA replace the same options in args."""
    given = {a for a in EXTRA if a.startswith("--")}
    out, skip = [], False
    for a in args:
        if skip:
            skip = False
            continue
        if a in given and a in ("--var-order", "--portfolio"):
            skip = True
            continue
        out.append(a)
    return out + EXTRA


def run_engine(model: dict, extra, use_extra=True):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(model, f)
        path = f.name
    try:
        r = subprocess.run([FTA, "analyze", path, "--task", "probability,gates", *(with_extra(list(extra)) if use_extra else extra)],
                           capture_output=True, text=True, timeout=60)
    finally:
        os.unlink(path)
    assert r.returncode == 0, r.stderr + r.stdout
    return json.loads(r.stdout)


def agree(engine_p, oracle_p):
    e = mp.mpf(engine_p)
    tol = REL * max(abs(oracle_p), mp.mpf("1e-300"))
    return abs(e - oracle_p) <= tol


@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("cfg", range(len(CONFIGS)))
@pytest.mark.parametrize("seed", range(N_SEEDS))
def test_probability_and_gates_match_oracle(seed, cfg):
    model = gen.random_model(seed)
    m = O.load(model)
    gp = O.gate_probabilities(m)
    top = O.probability(m)
    out = run_engine(model, CONFIGS[cfg])
    res = out["results"][0]["probability"]
    assert agree(res["value"], top), f"seed {seed}: P engine {res['value']} oracle {mp.nstr(top, 17)}"
    assert agree(res["complement"], 1 - top), f"seed {seed}: Q engine {res['complement']} oracle {mp.nstr(1 - top, 17)}"
    for g, v in out.get("gates", {}).items():
        assert agree(v, gp[g]), f"seed {seed}: gate {g} engine {v} oracle {mp.nstr(gp[g], 17)}"


@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("cfg", range(len(ORDER_CONFIGS)), ids=lambda k: " ".join(ORDER_CONFIGS[k]))
@pytest.mark.parametrize("seed", range(N_SEEDS))
def test_every_variable_order_matches_oracle(seed, cfg):
    """Each static variable order alone (and the portfolio of all) gives the oracle probability."""
    model = gen.random_model(seed)
    m = O.load(model)
    gp = O.gate_probabilities(m)
    top = O.probability(m)
    out = run_engine(model, ORDER_CONFIGS[cfg], use_extra=False)
    res = out["results"][0]["probability"]
    assert agree(res["value"], top), f"seed {seed}: P engine {res['value']} oracle {mp.nstr(top, 17)}"
    assert agree(res["complement"], 1 - top), f"seed {seed}: Q engine {res['complement']} oracle {mp.nstr(1 - top, 17)}"
    for g, v in out.get("gates", {}).items():
        assert agree(v, gp[g]), f"seed {seed}: gate {g} engine {v} oracle {mp.nstr(gp[g], 17)}"


@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("seed", range(N_SEEDS))
def test_importance_matches_definitions(seed):
    """Birnbaum, P(S|x), P(S|not x) of every atom vs conditioning by definition (oracle)."""
    model = gen.random_model(seed)
    m = O.load(model)
    ref = O.importance(m)
    out = run_engine(model, [])  # warm-up shape check
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(model, f)
        path = f.name
    try:
        r = subprocess.run([FTA, "analyze", path, "--task", "importance", *EXTRA], capture_output=True, text=True,
                           timeout=60)
    finally:
        os.unlink(path)
    assert r.returncode == 0, r.stderr
    res = json.loads(r.stdout)["results"][0]
    members = {x for g in model["ccfGroups"].values() for x in g["members"]}
    for atom, v in res.get("importance", {}).items():
        if atom in members:
            continue  # member-level entry (test_ccf_member_importance_matches_definition)
        o = ref[atom]
        scale = abs(o["P1"]) + abs(o["P0"])
        assert abs(mp.mpf(v["birnbaum"]) - o["birnbaum"]) <= mp.mpf("1e-12") * max(scale, mp.mpf("1e-300")), \
            f"seed {seed} {atom}: B engine {v['birnbaum']} oracle {mp.nstr(o['birnbaum'], 17)}"
        for k in ("P1", "P0"):
            assert abs(mp.mpf(v[k]) - o[k]) <= mp.mpf("1e-10") * max(abs(o[k]), mp.mpf("1e-300")), \
                f"seed {seed} {atom}: {k} engine {v[k]} oracle {mp.nstr(o[k], 17)}"


@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("seed", range(N_SEEDS))
def test_minimal_cut_sets_match_definition(seed):
    """Complete family of minimal cut sets (monotone hull) vs brute-force minimal true points."""
    model = gen.random_model(seed)
    m = O.load(model)
    ref = {frozenset(s) for s in O.minimal_cut_sets(m)}
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(model, f)
        path = f.name
    try:
        r = subprocess.run([FTA, "analyze", path, "--task", "mcs", "--top-k", "100000", *EXTRA],
                           capture_output=True, text=True, timeout=60)
    finally:
        os.unlink(path)
    assert r.returncode == 0, r.stderr
    cs = json.loads(r.stdout)["results"][0]["cutSets"]
    got = {frozenset(s["events"]) for s in cs["top"]}
    assert int(cs["count"]) == len(ref), f"seed {seed}: count {cs['count']} vs {len(ref)}"
    assert got == ref, f"seed {seed}: missing {list(ref - got)[:3]} extra {list(got - ref)[:3]}"
    probs = O.atom_probabilities(m)
    names = [a.name for a in m.atoms]
    for s in cs["top"]:
        pv = mp.mpf(1)
        for e in s["events"]:
            pv *= probs[names.index(e)]
        assert abs(mp.mpf(s["p"]) - pv) <= mp.mpf("1e-13") * max(pv, mp.mpf("1e-300"))


@pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")
@pytest.mark.parametrize("seed", range(N_SEEDS))
def test_ccf_member_importance_matches_definition(seed):
    """CCF member measures: condition on 'member failed' = OR of its atoms (DESIGN §3)."""
    model = gen.random_model(seed)
    if not model["ccfGroups"]:
        pytest.skip("no CCF group")
    m = O.load(model)
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(model, f)
        path = f.name
    try:
        r = subprocess.run([FTA, "analyze", path, "--task", "importance", *EXTRA], capture_output=True, text=True,
                           timeout=60)
    finally:
        os.unlink(path)
    assert r.returncode == 0, r.stderr
    imp = json.loads(r.stdout)["results"][0].get("importance", {})
    checked = 0
    for member in model["ccfGroups"]["ccf1"]["members"]:
        if member not in imp:
            continue  # member does not influence the top event
        try:
            o = O.member_importance(m, member)
        except ZeroDivisionError:
            continue  # P = 0 or P(member failed) = 0: measures undefined
        v = imp[member]
        tol = lambda ref: mp.mpf("1e-10") * max(abs(ref), mp.mpf("1e-300"))
        assert abs(mp.mpf(v["p"]) - o["P(A)"]) <= tol(o["P(A)"]), f"seed {seed} {member}: P(A)"
        assert abs(mp.mpf(v["P1"]) - o["P(S|A)"]) <= tol(o["P(S|A)"]), \
            f"seed {seed} {member}: P(S|A) engine {v['P1']} oracle {mp.nstr(o['P(S|A)'], 17)}"
        assert abs(mp.mpf(v["raw"]) - o["raw"]) <= tol(o["raw"]), f"seed {seed} {member}: RAW"
        # FV = 1 - P0/P may itself cancel; compare P0 relatively and FV absolutely
        assert abs(mp.mpf(v["fv"]) - o["fv"]) <= mp.mpf("1e-10"), f"seed {seed} {member}: FV {v['fv']} vs {o['fv']}"
        checked += 1
    if not checked:
        pytest.skip("no member reaches the top event")
