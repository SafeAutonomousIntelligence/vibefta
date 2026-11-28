"""Hand-computed examples that validate the oracle itself (DESIGN §11)."""
import json
import math

import mpmath as mp
import pytest

import oracle as O


def model(gates, basic=None, house=None, params=None, ccf=None, top=None, mission=1.0):
    d = {"format": "risk-mef", "version": "1.0", "missionTime": mission, "gates": gates,
         "basicEvents": basic or {}, "houseEvents": house or {}, "parameters": params or {},
         "ccfGroups": ccf or {}}
    if top:
        d["top"] = top
    return O.load(d)


def close(a, b, rel=1e-30):
    return abs(a - b) <= rel * max(abs(a), abs(b), mp.mpf("1e-300"))


def test_two_of_three():
    p = mp.mpf("0.1")
    m = model({"T": {"atleast": 2, "of": ["a", "b", "c"]}}, {"a": 0.1, "b": 0.1, "c": 0.1})
    assert close(O.probability(m), 3 * p**2 * (1 - p) + p**3)


def test_and_or_and_minimal_cut_sets():
    # T = (A or B) and (A or C) = A or (B and C)
    m = model({"T": {"and": ["G1", "G2"]}, "G1": {"or": ["A", "B"]}, "G2": {"or": ["A", "C"]}},
              {"A": 0.01, "B": 0.1, "C": 0.2})
    assert O.minimal_cut_sets(m) == [["A"], ["B", "C"]]
    pa, pb, pc = mp.mpf("0.01"), mp.mpf("0.1"), mp.mpf("0.2")
    assert close(O.probability(m), pa + (1 - pa) * pb * pc)


def test_conditionals_of_a_noncoherent_function():
    # f = a ? not c : (b and c)   (R2 verification example)
    m = model({"T": {"or": [{"and": ["a", {"not": "c"}]}, {"and": [{"not": "a"}, "b", "c"]}]}},
              {"a": 0.3, "b": 0.6, "c": 0.2})
    pa, pb, pc = mp.mpf("0.3"), mp.mpf("0.6"), mp.mpf("0.2")
    qa, qc = 1 - pa, 1 - pc
    imp = O.importance(m)
    assert close(imp["a"]["P1"], qc)
    assert close(imp["a"]["P0"], pb * pc)
    assert close(imp["b"]["P1"], qa * pc + pa * qc)
    assert close(imp["b"]["P0"], pa * qc)
    assert close(imp["c"]["P1"], qa * pb)
    assert close(imp["c"]["P0"], pa)
    # minimal cut sets with negations ignored: {a}, {b, c}
    assert O.minimal_cut_sets(m) == [["a"], ["b", "c"]]


def test_monotone_hull_example():
    # f = a and not c  or  b and c   -> minimal true points {a}, {b,c}
    m = model({"T": {"or": [{"and": ["a", {"not": "c"}]}, {"and": ["b", "c"]}]}}, {"a": 0.1, "b": 0.1, "c": 0.1})
    assert O.minimal_cut_sets(m) == [["a"], ["b", "c"]]


def test_xor_not_nand_nor_iff():
    m = model({"X": {"xor": ["a", "b"]}, "N": {"not": "a"}, "NA": {"nand": ["a", "b"]}, "NO": {"nor": ["a", "b"]},
               "I": {"iff": ["a", "b"]}}, {"a": 0.25, "b": 0.5})
    g = O.gate_probabilities(m)
    a, b = mp.mpf("0.25"), mp.mpf("0.5")
    assert close(g["X"], a * (1 - b) + (1 - a) * b)
    assert close(g["N"], 1 - a)
    assert close(g["NA"], 1 - a * b)
    assert close(g["NO"], (1 - a) * (1 - b))
    assert close(g["I"], a * b + (1 - a) * (1 - b))


def test_house_event_switches_branch():
    m1 = model({"T": {"or": ["a", {"and": ["b", "H"]}]}}, {"a": 0.1, "b": 0.5}, house={"H": True})
    m0 = model({"T": {"or": ["a", {"and": ["b", "H"]}]}}, {"a": 0.1, "b": 0.5}, house={"H": False})
    assert close(O.probability(m1), mp.mpf("0.1") + mp.mpf("0.9") * mp.mpf("0.5"))
    assert close(O.probability(m0), mp.mpf("0.1"))


def test_exponential_and_repairable_and_parameters():
    m = model({"T": {"or": ["a", "b"]}},
              {"a": {"rate": "lam"}, "b": {"rate": 1e-3, "repairRate": 0.1}},
              params={"lam": "2 * base", "base": 1e-4}, mission=100)
    pa = 1 - mp.exp(-mp.mpf("2e-4") * 100)
    lam, mu = mp.mpf("1e-3"), mp.mpf("0.1")
    pb = lam / (lam + mu) * (1 - mp.exp(-(lam + mu) * 100))
    assert close(O.probability(m), 1 - (1 - pa) * (1 - pb), 1e-25)


def test_beta_factor_member_raw_is_about_101():
    # S = B; group {A, B}, beta = 0.1, Q = 1e-3 (probability scaling).  R3: RAW_A ~ 0.1008/1e-3 ~ 101
    m = model({"S": {"or": ["B"]}}, {"A": {}, "B": {}},
              ccf={"g": {"model": "beta-factor", "members": ["A", "B"], "probability": 1e-3, "beta": 0.1}})
    r = O.member_importance(m, "A")
    Q, beta = mp.mpf("1e-3"), mp.mpf("0.1")
    qi, qc = (1 - beta) * Q, beta * Q
    p_s = 1 - (1 - qi) * (1 - qc)                    # B fails: its independent part or the CCF event
    p_a = p_s                                        # symmetric
    p_sa = qc + qi * qi * (1 - qc)                   # both: CCF event, or both independent parts
    assert close(r["P"], p_s, 1e-25)
    assert close(r["P(S|A)"], p_sa / p_a, 1e-25)
    assert 100 < float(r["raw"]) < 102


def test_mgl_and_alpha_fractions_sum_to_one():
    for model_name, key, factors in (("MGL", "factors", [0.1, 0.3]), ("alpha-factor", "alpha", [0.9, 0.07, 0.03])):
        fr = O._ccf_fractions(model_name if model_name != "MGL" else "mgl", 3, [mp.mpf(x) for x in factors], False)
        total = sum(math.comb(2, k - 1) * fr[k] for k in range(1, 4))
        assert close(total, mp.mpf(1), 1e-30)


def test_mttf_two_unit_parallel():
    lam = 1e-3
    m = model({"T": {"and": ["a", "b"]}}, {"a": {"rate": lam}, "b": {"rate": lam}})
    assert close(O.mttf(m), mp.mpf(1.5) / mp.mpf(lam), 1e-15)


def test_expressions_named_arguments():
    env = O.Env({"lam": "1e-3"}, 10)
    ev = lambda s: env.eval(O.parse_expr(s))
    assert close(ev("exponential(rate=lam)"), 1 - mp.exp(-mp.mpf("1e-2")))
    assert close(ev("weibull(scale=100, shape=2)"), 1 - mp.exp(-mp.mpf("0.01")))
    assert close(ev("2 ^ 3 ^ 2"), mp.mpf(512))
    assert close(ev("lognormal(mean=2e-5, ef=3)"), mp.mpf("2e-5"))
