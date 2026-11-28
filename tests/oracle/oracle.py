"""Independent reference implementation ("oracle") for fta.

Written separately from the C++ engine, in another language, and evaluating everything *by
definition* by brute-force enumeration over all states of the basic events, using 40-digit
arithmetic (mpmath). It must never import or call the engine. Intended for small models
(<= ~18 atoms after CCF expansion).

Computes: top/gate probabilities, minimal cut sets (minimal true points, negations ignored),
importance measures by conditioning, CCF member measures, time curves, MTTF (numerical).
"""
from __future__ import annotations

import itertools
import json
import math
import re
from dataclasses import dataclass, field

import mpmath as mp
import numpy as np

mp.mp.dps = 40


# ----------------------------------------------------------------------------- expressions
class ExprError(Exception):
    pass


_TOKEN = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][-+]?\d+)?|\.\d+(?:[eE][-+]?\d+)?)|(`[^`]*`)|([A-Za-z_][A-Za-z0-9_]*)|(\*\*|[-+*/^(),=]))")

_FUNCS = {  # name -> (params, n_required, defaults for optional params)
    "exp": (["x"], 1, []), "log": (["x"], 1, []), "ln": (["x"], 1, []), "log10": (["x"], 1, []),
    "sqrt": (["x"], 1, []), "abs": (["x"], 1, []), "pow": (["x", "y"], 2, []),
    "exponential": (["rate", "t"], 1, ["t"]),
    "weibull": (["scale", "shape", "t0", "t"], 2, ["0", "t"]),
    "glm": (["gamma", "rate", "repair", "t"], 3, ["t"]),
    "periodic_test": (["rate", "interval", "first", "t"], 2, ["=interval", "t"]),
    "normal": (["mean", "sd"], 2, []), "uniform": (["min", "max"], 2, []),
    "gamma": (["k", "theta"], 2, []), "beta": (["a", "b"], 2, []),
}


def _tokens(s: str):
    pos, out = 0, []
    while pos < len(s):
        if s[pos:].strip() == "":
            break
        m = _TOKEN.match(s, pos)
        if not m:
            raise ExprError(f"bad character at {pos} in {s!r}")
        num, bq, ident, op = m.groups()
        if num is not None:
            out.append(("num", num))
        elif bq is not None:
            out.append(("name", bq[1:-1]))
        elif ident is not None:
            out.append(("ident", ident))
        else:
            out.append(("op", "^" if op == "**" else op))
        pos = m.end()
    out.append(("end", None))
    return out


class _Parser:
    """Precedence climbing; produces nested tuples."""

    def __init__(self, s):
        self.t = _tokens(s)
        self.i = 0

    def peek(self):
        return self.t[self.i]

    def take(self):
        tok = self.t[self.i]
        self.i += 1
        return tok

    def parse(self):
        e = self.expr(0)
        if self.peek()[0] != "end":
            raise ExprError("trailing input")
        return e

    PREC = {"+": 1, "-": 1, "*": 2, "/": 2, "^": 4}

    def expr(self, minp):
        lhs = self.unary()
        while True:
            k, v = self.peek()
            if k != "op" or v not in self.PREC or self.PREC[v] < minp:
                return lhs
            self.take()
            p = self.PREC[v]
            rhs = self.expr(p if v == "^" else p + 1)
            lhs = (v, lhs, rhs)

    def unary(self):
        k, v = self.peek()
        if k == "op" and v == "-":
            self.take()
            return ("neg", self.expr(3))
        if k == "op" and v == "+":
            self.take()
            return self.expr(3)
        return self.primary()

    def primary(self):
        k, v = self.take()
        if k == "num":
            return ("num", mp.mpf(v))
        if k == "name":
            return ("par", v)
        if k == "op" and v == "(":
            e = self.expr(0)
            if self.take() != ("op", ")"):
                raise ExprError("missing )")
            return e
        if k == "ident":
            if self.peek() == ("op", "("):
                self.take()
                return self.call(v)
            if v in ("t", "time"):
                return ("t",)
            return ("par", v)
        raise ExprError(f"unexpected {v}")

    def call(self, name):
        pos, named = [], {}
        if self.peek() != ("op", ")"):
            while True:
                if self.peek()[0] == "ident" and self.t[self.i + 1] == ("op", "="):
                    key = self.take()[1]
                    self.take()
                    named[key] = self.expr(0)
                else:
                    pos.append(self.expr(0))
                if self.peek() == ("op", ","):
                    self.take()
                    continue
                break
        if self.take() != ("op", ")"):
            raise ExprError("missing ) after arguments")
        if name in ("min", "max"):
            return (name, *pos)
        if name == "lognormal":
            if "mu" in named or "sigma" in named:
                params, req, dflt, op = ["mu", "sigma"], 2, [], "lognormal_ms"
            elif "median" in named:
                params, req, dflt, op = ["median", "ef", "level"], 2, ["0.95"], "lognormal_median"
            else:
                params, req, dflt, op = ["mean", "ef", "level"], 2, ["0.95"], "lognormal"
        else:
            if name not in _FUNCS:
                raise ExprError(f"unknown function {name}")
            params, req, dflt = _FUNCS[name]
            op = name
        args = dict(zip(params, pos))
        args.update(named)
        out = []
        for i, p in enumerate(params):
            if p in args:
                out.append(args[p])
            elif i < req:
                raise ExprError(f"missing {p} in {name}")
            else:
                d = dflt[i - req]
                out.append(("t",) if d == "t" else args.get(d[1:]) if d.startswith("=") else ("num", mp.mpf(d)))
        return (op, *out)


def parse_expr(s) -> tuple:
    if isinstance(s, (int, float)):
        return ("num", mp.mpf(repr(float(s))) if isinstance(s, float) else mp.mpf(s))
    return _Parser(str(s)).parse()


class Env:
    """Evaluates expressions with parameters at a given time (point values: deviates -> mean)."""

    def __init__(self, params: dict, t):
        self.params, self.t, self.memo = params, mp.mpf(t), {}

    def param(self, name):
        if name in self.memo:
            return self.memo[name]
        if name not in self.params:
            raise ExprError(f"unknown parameter {name}")
        self.memo[name] = None
        v = self.eval(parse_expr(self.params[name]))
        self.memo[name] = v
        return v

    def eval(self, e):
        op = e[0]
        ev = self.eval
        if op == "num":
            return e[1]
        if op == "t":
            return self.t
        if op == "par":
            return self.param(e[1])
        if op == "neg":
            return -ev(e[1])
        if op in "+-*/^":
            a, b = ev(e[1]), ev(e[2])
            return {"+": a + b, "-": a - b, "*": a * b, "/": a / b, "^": a ** b}[op]
        a = [ev(x) for x in e[1:]]
        if op == "exp": return mp.exp(a[0])
        if op in ("log", "ln"): return mp.log(a[0])
        if op == "log10": return mp.log10(a[0])
        if op == "sqrt": return mp.sqrt(a[0])
        if op == "abs": return abs(a[0])
        if op == "pow": return a[0] ** a[1]
        if op == "min": return min(a)
        if op == "max": return max(a)
        if op == "exponential": return 1 - mp.exp(-a[0] * a[1])
        if op == "weibull":
            tt = a[3] - a[2]
            return mp.mpf(0) if tt <= 0 else 1 - mp.exp(-((tt / a[0]) ** a[1]))
        if op == "glm":
            g, lam, mu, tt = a
            s = lam + mu
            return (lam - (lam - s * g) * mp.exp(-s * tt)) / s
        if op == "periodic_test":
            lam, interval, first, tt = a
            since = tt if tt < first else mp.fmod(tt - first, interval)
            return 1 - mp.exp(-lam * since)
        if op == "lognormal": return a[0]
        if op == "lognormal_median":
            z = mp.sqrt(2) * mp.erfinv(2 * a[2] - 1)
            s = mp.log(a[1]) / z
            return a[0] * mp.exp(s * s / 2)
        if op == "lognormal_ms": return mp.exp(a[0] + a[1] ** 2 / 2)
        if op == "normal": return a[0]
        if op == "uniform": return (a[0] + a[1]) / 2
        if op == "gamma": return a[0] * a[1]
        if op == "beta": return a[0] / (a[0] + a[1])
        raise ExprError(f"unsupported op {op}")


# ----------------------------------------------------------------------------- model
@dataclass
class Atom:
    name: str
    kind: str          # "prob" | "rate"
    expr: object = None
    rate: object = None
    repair: object = None
    factor: object = None   # CCF fraction (rate or probability scaling)
    scaling: str = "rate"


@dataclass
class Model:
    raw: dict
    mission_time: float
    gates: dict            # name -> (op, k, [inputs])   (inline formulas get generated names)
    basic: dict
    house: dict
    params: dict
    ccf: dict
    tops: list
    atoms: list = field(default_factory=list)          # after CCF expansion
    event_atoms: dict = field(default_factory=dict)    # basic event -> [atom index]


GATE_OPS = {"and", "or", "not", "xor", "nand", "nor", "iff", "null", "atleast"}


def load(text_or_dict) -> Model:
    d = json.loads(text_or_dict) if isinstance(text_or_dict, str) else text_or_dict
    gates = {}

    def add_gate(name, g):
        ops = [k for k in g if k in GATE_OPS]
        assert len(ops) == 1, f"gate {name}: {g}"
        op = ops[0]
        if op == "atleast":
            k, inputs = g["atleast"], g["of"]
        else:
            k, inputs = 0, g[op]
            if not isinstance(inputs, list):
                inputs = [inputs]
        names = []
        for i, x in enumerate(inputs):
            if isinstance(x, dict):
                sub = f"{name}#{i + 1}"
                add_gate(sub, x)
                names.append(sub)
            else:
                names.append(x)
        gates[name] = (op, k, names)

    for n, g in d.get("gates", {}).items():
        add_gate(n, g)
    params = {}
    for n, p in d.get("parameters", {}).items():
        params[n] = p["value"] if isinstance(p, dict) else p
    house = {n: (h if isinstance(h, bool) else h["state"]) for n, h in d.get("houseEvents", {}).items()}
    basic = {n: (b if isinstance(b, dict) else {"probability": b}) for n, b in d.get("basicEvents", {}).items()}
    tops = d.get("top")
    if tops is None:
        used = {x for g in gates.values() for x in g[2]}
        tops = [n for n in d.get("gates", {}) if n not in used]
    elif isinstance(tops, str):
        tops = [tops]
    m = Model(d, float(d.get("missionTime", 1.0)), gates, basic, house, params, d.get("ccfGroups", {}), tops)
    _expand(m)
    return m


def _ccf_fractions(model: str, n: int, factors: list, staggered: bool) -> dict:
    """fraction f_k (of the member total Q) for one specific k-subset, k = 1..n (independent: k=1)."""
    C = math.comb
    f = {}
    # factors may stop below the group size: missing higher levels are zero
    need = n - 1 if model.lower() == "mgl" else n
    if model not in ("beta-factor", "beta"):
        factors = list(factors) + [mp.mpf(0)] * (need - len(factors))
    if model in ("beta-factor", "beta"):
        b = factors[0]
        f = {k: mp.mpf(0) for k in range(1, n + 1)}
        f[1], f[n] = 1 - b, b
    elif model.lower() == "mgl":
        w = [mp.mpf(1)] + list(factors) + [mp.mpf(0)]  # w[0]=1 (level 1), w[k-1] = rho_k, rho_{n+1}=0
        for k in range(1, n + 1):
            prod = mp.mpf(1)
            for i in range(k):
                prod *= w[i]
            f[k] = prod * (1 - w[k]) / C(n - 1, k - 1)
    elif model in ("alpha-factor", "alpha"):
        at = sum(k * factors[k - 1] for k in range(1, n + 1))
        for k in range(1, n + 1):
            if staggered:
                f[k] = factors[k - 1] / C(n - 1, k - 1)
            else:
                f[k] = k * factors[k - 1] / (C(n - 1, k - 1) * at)
    elif model in ("phi-factor", "phi"):
        for k in range(1, n + 1):
            f[k] = factors[k - 1]
    else:
        raise ValueError(model)
    return f


def _expand(m: Model):
    env = Env(m.params, m.mission_time)
    in_group = {}
    for gname, g in m.ccf.items():
        for x in g["members"]:
            in_group[x] = gname
    for name, b in m.basic.items():
        if name in in_group:
            continue
        idx = len(m.atoms)
        if "rate" in b:
            m.atoms.append(Atom(name, "rate", rate=b["rate"], repair=b.get("repairRate")))
        elif "probability" in b:
            m.atoms.append(Atom(name, "prob", expr=b["probability"]))
        else:
            m.atoms.append(Atom(name, "prob", expr=None))
        m.event_atoms[name] = [idx]
    for gname, g in m.ccf.items():
        mem = g["members"]
        n = len(mem)
        model = g["model"]
        key = {"beta-factor": "beta", "beta": "beta", "mgl": "factors", "alpha-factor": "alpha", "alpha": "alpha",
               "phi-factor": "phi", "phi": "phi"}[model.lower() if model.lower() == "mgl" else model]
        raw = g[key] if isinstance(g[key], list) else [g[key]]
        factors = [env.eval(parse_expr(x)) for x in raw]
        fr = _ccf_fractions(model, n, factors, g.get("testing") == "staggered")
        for x in mem:
            m.event_atoms[x] = []
        for k in range(1, n + 1):
            if fr[k] == 0:
                continue
            for subset in itertools.combinations(range(n), k):
                aname = f"{gname}/{mem[subset[0]]}" if k == 1 else f"{gname}/" + "+".join(mem[i] for i in subset)
                idx = len(m.atoms)
                if "rate" in g:
                    m.atoms.append(Atom(aname, "rate", rate=g["rate"], factor=fr[k], scaling="rate"))
                else:
                    m.atoms.append(Atom(aname, "prob", expr=g["probability"], factor=fr[k], scaling="prob"))
                for i in subset:
                    m.event_atoms[mem[i]].append(idx)


def atom_probabilities(m: Model, t=None) -> list:
    """(p, q) per atom at time t (default: mission time)."""
    env = Env(m.params, m.mission_time if t is None else t)
    out = []
    for a in m.atoms:
        if a.kind == "rate":
            lam = env.eval(parse_expr(a.rate))
            if a.factor is not None:
                lam = lam * a.factor
            if a.repair is not None:
                mu = env.eval(parse_expr(a.repair))
                s = lam + mu
                p = lam / s * (1 - mp.exp(-s * env.t))
            else:
                p = 1 - mp.exp(-lam * env.t)
        else:
            if a.expr is None:
                raise ValueError(f"atom {a.name} has no probability")
            p = env.eval(parse_expr(a.expr))
            if a.factor is not None:
                p = p * a.factor
        out.append(p)
    return out


# ----------------------------------------------------------------------------- truth tables
def truth_tables(m: Model, names=None) -> dict:
    """Boolean arrays over all 2^n atom states for the requested events (default: all gates)."""
    n = len(m.atoms)
    if n > 22:
        raise ValueError(f"too many atoms for brute force: {n}")
    N = 1 << n
    idx = np.arange(N, dtype=np.int64)
    atom_val = [((idx >> i) & 1).astype(bool) for i in range(n)]
    cache = {}

    def val(name):
        if name in cache:
            return cache[name]
        if name in m.house:
            r = np.full(N, bool(m.house[name]))
        elif name in m.event_atoms:
            r = np.zeros(N, dtype=bool)
            for a in m.event_atoms[name]:
                r |= atom_val[a]
        elif name in m.gates:
            op, k, ins = m.gates[name]
            v = [val(x) for x in ins]
            if op == "and": r = np.logical_and.reduce(v)
            elif op == "or": r = np.logical_or.reduce(v)
            elif op == "nand": r = ~np.logical_and.reduce(v)
            elif op == "nor": r = ~np.logical_or.reduce(v)
            elif op == "not": r = ~v[0]
            elif op == "null": r = v[0]
            elif op == "xor": r = v[0] ^ v[1]
            elif op == "iff": r = ~(v[0] ^ v[1])
            elif op == "atleast": r = np.sum(np.stack(v).astype(np.int32), axis=0) >= k
            else: raise ValueError(op)
        else:
            raise KeyError(name)
        cache[name] = r
        return r

    names = names or list(m.gates)
    return {x: val(x) for x in names}


def prob_of(table: np.ndarray, p: list) -> mp.mpf:
    """Exact (40-digit) probability that a truth table is true, atoms independent."""
    n = len(p)
    arr = table.astype(object).reshape([2] * n)  # axis order: highest bit first
    arr = np.vectorize(lambda b: mp.mpf(1) if b else mp.mpf(0), otypes=[object])(arr)
    for i in range(n - 1, -1, -1):  # C-order reshape: axis 0 is always the highest remaining bit
        a0 = arr[0]
        a1 = arr[1]
        arr = a1 * p[i] + a0 * (1 - p[i])
    return arr if not isinstance(arr, np.ndarray) else arr.item()


def condition(table: np.ndarray, atoms: list, values: list) -> np.ndarray:
    """Truth table with the given atoms fixed (other atoms free)."""
    n = int(round(math.log2(len(table))))
    idx = np.arange(len(table), dtype=np.int64)
    src = idx.copy()
    for a, v in zip(atoms, values):
        src = (src | (1 << a)) if v else (src & ~(1 << a))
    return table[src]


# ----------------------------------------------------------------------------- analyses
def probability(m: Model, top=None, t=None) -> mp.mpf:
    top = top or m.tops[0]
    tab = truth_tables(m, [top])[top]
    return prob_of(tab, atom_probabilities(m, t))


def gate_probabilities(m: Model, t=None) -> dict:
    tabs = truth_tables(m)
    p = atom_probabilities(m, t)
    return {g: prob_of(tab, p) for g, tab in tabs.items()}


def minimal_cut_sets(m: Model, top=None) -> list:
    """Minimal true points with all other atoms false (negations ignored = monotone hull)."""
    top = top or m.tops[0]
    tab = truth_tables(m, [top])[top]
    true_pts = np.nonzero(tab)[0].tolist()
    true_pts.sort(key=lambda x: (bin(x).count("1"), x))
    minimal = []
    for x in true_pts:
        if not any((y & x) == y for y in minimal):
            minimal.append(x)
    return [sorted(m.atoms[i].name for i in range(len(m.atoms)) if (x >> i) & 1) for x in minimal]


def importance(m: Model, top=None, t=None) -> dict:
    """Per basic event (non-CCF) and per atom: measures by definition (conditioning)."""
    top = top or m.tops[0]
    tab = truth_tables(m, [top])[top]
    p = atom_probabilities(m, t)
    P = prob_of(tab, p)
    out = {}
    for i, a in enumerate(m.atoms):
        P1 = prob_of(condition(tab, [i], [1]), p)
        P0 = prob_of(condition(tab, [i], [0]), p)
        B = P1 - P0
        out[a.name] = {
            "p": p[i], "P": P, "P1": P1, "P0": P0, "birnbaum": B,
            "criticality": p[i] * B / P if P else mp.mpf(0),
            "fv": (P - P0) / P if P else mp.mpf(0),
            "dif": p[i] * P1 / P if P else mp.mpf(0),
            "raw": P1 / P if P else mp.inf,
            "rrw": P / P0 if P0 else mp.inf,
        }
    return out


def member_importance(m: Model, member: str, top=None, t=None) -> dict:
    """CCF member-level measures by definition: condition on 'member failed' (OR of its atoms)."""
    top = top or m.tops[0]
    tab = truth_tables(m, [top])[top]
    p = atom_probabilities(m, t)
    P = prob_of(tab, p)
    atoms = m.event_atoms[member]
    n = len(p)
    idx = np.arange(1 << n, dtype=np.int64)
    member_failed = np.zeros(1 << n, dtype=bool)
    for a in atoms:
        member_failed |= ((idx >> a) & 1).astype(bool)
    PA = prob_of(member_failed, p)
    PSA = prob_of(tab & member_failed, p)
    P0 = prob_of(condition(tab, atoms, [0] * len(atoms)), p)
    return {"P": P, "P(A)": PA, "P(S|A)": PSA / PA, "raw": PSA / PA / P, "fv": 1 - P0 / P}


def mttf(m: Model, top=None) -> mp.mpf:
    """MTTF = integral of R(t) = 1 - F(t) (non-repairable coherent models)."""
    top = top or m.tops[0]
    tab = truth_tables(m, [top])[top]
    f = lambda tt: 1 - prob_of(tab, atom_probabilities(m, tt))
    return mp.quad(f, [0, mp.inf])
