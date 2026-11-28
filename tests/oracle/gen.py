"""Seeded random Risk-MEF models for differential testing (engine vs oracle).

Covers all static gate types, shared gates, inline nested formulas, house events, parameters,
rates (with/without repair), and CCF groups. Models are small enough for brute force.
"""
import argparse
import json
import random


def random_model(seed: int, max_events: int = 10, ccf: bool = True, time_models: bool = True,
                 coherent_rates: bool = False) -> dict:
    """coherent_rates: only and/or/atleast gates and non-repairable exponential events (MTTF tests)."""
    r = random.Random(seed)
    n_be = r.randint(2, max_events)
    bes = [f"e{i}" for i in range(n_be)]
    basic, params, ccf_groups, house = {}, {}, {}, {}
    mission = r.choice([1, 10, 100, 1000, 8760])

    def prob():
        u = r.random()
        if u < 0.03:
            return r.choice([0, 1])
        if u < 0.5:
            return float(f"{10 ** r.uniform(-6, -0.05):.6g}")
        return float(f"{r.uniform(0.01, 0.99):.6g}")

    for b in bes:
        u = r.random()
        if coherent_rates:
            basic[b] = {"rate": float(f"{10 ** r.uniform(-4, -2):.4g}")}
            continue
        if time_models and u < 0.25:
            basic[b] = {"rate": float(f"{10 ** r.uniform(-6, -2):.4g}")}
            if r.random() < 0.3:
                basic[b]["repairRate"] = float(f"{10 ** r.uniform(-3, 0):.4g}")
        elif u < 0.35:
            pname = f"p_{b}"
            params[pname] = prob() / 2
            basic[b] = {"probability": f"2 * {pname}" if r.random() < 0.5 else pname}
        else:
            basic[b] = prob()
    if ccf and not coherent_rates and n_be >= 3 and r.random() < 0.3:
        k = r.randint(2, min(4, n_be))
        mem = r.sample(bes, k)
        model = r.choice(["beta-factor", "MGL", "alpha-factor"])
        g = {"model": model, "members": mem}
        if time_models and r.random() < 0.5:
            g["rate"] = float(f"{10 ** r.uniform(-5, -2):.4g}")
        else:
            g["probability"] = float(f"{10 ** r.uniform(-4, -1):.4g}")
        if model == "beta-factor":
            g["beta"] = round(r.uniform(0.01, 0.3), 3)
        elif model == "MGL":
            g["factors"] = [round(r.uniform(0.05, 0.5), 3) for _ in range(r.randint(1, k - 1))]
        else:
            a = [r.uniform(0.5, 1.0)] + [r.uniform(0.0, 0.2) for _ in range(k - 1)]
            s = sum(a)
            g["alpha"] = [round(x / s, 4) for x in a]
        ccf_groups["ccf1"] = g
        for x in mem:
            basic[x] = {}
    if r.random() < 0.25 and not coherent_rates:
        house["h0"] = r.random() < 0.5

    pool = list(bes) + list(house)
    gates = {}
    n_gates = r.randint(1, 7)
    ops = ["or"] * 4 + ["and"] * 4 + ["atleast"] * 2 + ([] if coherent_rates else ["xor", "nand", "nor", "iff", "not"])

    def formula(depth=0):
        op = r.choice(ops)
        if op == "not":
            return {"not": r.choice(pool) if depth > 1 or r.random() < 0.7 else formula(depth + 1)}
        if op in ("xor", "iff"):
            k = 2
        else:
            k = r.randint(2, min(5, len(pool)))
        args = r.sample(pool, min(k, len(pool)))
        if depth < 2 and r.random() < 0.2:
            args[0] = formula(depth + 1)
        if op == "atleast":
            return {"atleast": r.randint(1, len(args)), "of": args}
        return {op: args}

    for i in range(n_gates):
        gname = f"g{i}"
        gates[gname] = formula()
        pool.append(gname)
        if r.random() < 0.5:
            pool.append(gname)  # more likely to be shared
    # top: OR/AND over the gates (ensures every gate is reachable)
    gnames = list(gates)
    top_op = r.choice(["or", "and", "or"])
    gates["top"] = {top_op: gnames + r.sample(bes, min(2, len(bes)))} if len(gnames) > 1 or r.random() < 0.5 else {top_op: gnames + [bes[0]]}
    return {
        "format": "risk-mef", "version": "1.0", "name": f"random-{seed}", "missionTime": mission, "top": "top",
        "parameters": params, "basicEvents": basic, "houseEvents": house, "gates": gates, "ccfGroups": ccf_groups,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int)
    ap.add_argument("--max-events", type=int, default=10)
    a = ap.parse_args()
    print(json.dumps(random_model(a.seed, a.max_events), indent=1))
