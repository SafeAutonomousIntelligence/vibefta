"""Time curves, frequency, MTTF and uncertainty vs the oracle (definitions)."""
import json
import os
import subprocess
import tempfile

import mpmath as mp
import pytest

import gen
import oracle as O

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
FTA = os.environ.get("FTA_BIN", os.path.join(ROOT, "build", "dev", "vibefta"))
N = int(os.environ.get("FTA_DIFF_SEEDS", "60"))
pytestmark = pytest.mark.skipif(not os.path.exists(FTA), reason="engine not built")


def run(model, *args):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(model, f)
        path = f.name
    try:
        r = subprocess.run([FTA, "analyze", path, *args], capture_output=True, text=True, timeout=120)
    finally:
        os.unlink(path)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["results"][0]


def rel_ok(a, b, tol):
    return abs(mp.mpf(a) - b) <= tol * max(abs(b), mp.mpf("1e-300"))


@pytest.mark.parametrize("seed", range(N))
def test_curve_and_frequency(seed):
    model = gen.random_model(seed)
    m = O.load(model)
    T = m.mission_time
    res = run(model, "--task", "curve,frequency", "--curve", f"0:{T}:4")
    for t, v in zip(res["curve"]["t"], res["curve"]["unavailability"]):
        assert rel_ok(v, O.probability(m, t=t), mp.mpf("1e-11")), f"seed {seed} t={t}"
    # frequency by definition: sum over exponential atoms of B_a * lambda_a * (1 - p_a)
    env_atoms = m.atoms
    for t, w in zip(res["curve"]["t"], res["curve"]["frequency"]):
        imp = O.importance(m, t=t)
        env = O.Env(m.params, t)
        ref = mp.mpf(0)
        scale = mp.mpf(0)  # mixed tolerance (DESIGN R3): B = T1 - T0 is accurate relative to P1 + P0
        for a in env_atoms:
            if a.kind != "rate":
                continue
            lam = env.eval(O.parse_expr(a.rate)) * (a.factor if a.factor is not None else 1)
            B = imp[a.name]["birnbaum"]
            if res["curve"]["frequencyMethod"] != "exact" and B < 0:
                continue
            ref += B * lam * (1 - imp[a.name]["p"])
            scale += (imp[a.name]["P1"] + imp[a.name]["P0"]) * lam * (1 - imp[a.name]["p"])
        assert abs(mp.mpf(w) - ref) <= mp.mpf("1e-10") * abs(ref) + mp.mpf("1e-13") * scale + mp.mpf("1e-300"), \
            f"seed {seed} t={t}: w {w} ref {mp.nstr(ref, 15)}"


@pytest.mark.parametrize("seed", range(min(N, 30)))
def test_mttf(seed):
    model = gen.random_model(seed, max_events=7, coherent_rates=True)
    m = O.load(model)
    res = run(model, "--task", "mttf")
    ref = O.mttf(m)
    assert rel_ok(res["mttf"]["value"], ref, mp.mpf("1e-8")), f"seed {seed}: {res['mttf']} ref {mp.nstr(ref, 15)}"


def test_mttf_two_unit_parallel_and_refusals():
    lam = 1e-3
    base = {"format": "risk-mef", "version": "1.0", "top": "T", "gates": {"T": {"and": ["a", "b"]}}}
    res = run({**base, "basicEvents": {"a": {"rate": lam}, "b": {"rate": lam}}}, "--task", "mttf")
    assert rel_ok(res["mttf"]["value"], mp.mpf(1.5) / lam, mp.mpf("1e-10"))
    res = run({**base, "basicEvents": {"a": {"rate": lam, "repairRate": 0.1}, "b": {"rate": lam}}}, "--task", "mttf")
    assert res["mttf"]["value"] is None and "repairable" in res["mttf"]["reason"]
    res = run({**base, "basicEvents": {"a": {"rate": lam}, "b": {"probability": 0.5}}}, "--task", "mttf")
    assert res["mttf"]["value"] == "inf"  # the system survives forever with probability 0.5


def test_uncertainty_mean_and_reproducibility():
    model = {"format": "risk-mef", "version": "1.0", "top": "T", "missionTime": 1,
             "parameters": {"p": {"value": 1e-3, "uncertainty": "lognormal(mean=1e-3, ef=3)"}},
             "basicEvents": {"a": {"probability": "p"}}, "gates": {"T": {"or": ["a"]}}}
    r1 = run(model, "--task", "uncertainty", "--samples", "20000", "--seed", "7")
    r2 = run(model, "--task", "uncertainty", "--samples", "20000", "--seed", "7")
    assert r1["uncertainty"] == r2["uncertainty"]
    u = r1["uncertainty"]
    assert abs(u["mean"] - 1e-3) < 4 * u["sd"] / (20000 ** 0.5)
    # median of lognormal with mean m and EF 3 (level 0.95): m * exp(-sigma^2/2)
    sigma = mp.log(3) / mp.sqrt(2) / mp.erfinv(0.9)
    assert abs(u["median"] / float(1e-3 * mp.exp(-sigma ** 2 / 2)) - 1) < 0.03
