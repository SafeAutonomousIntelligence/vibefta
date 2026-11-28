#!/usr/bin/env python3
"""Convert an Open-PSA MEF fault tree into an xSAP input pair (stdlib only).

    ft2smv.py model.xml OUTDIR [--mission T] [--order dfs|file] [--encoding static|dynamic] [--top G]

writes  OUTDIR/model.smv   SMV model (combinational system, xSAP manual Sec. 4.1 / 3.1.1)
        OUTDIR/fms.xml     fault-modes file (<compass><fmlist><fm .../></fmlist></compass>)
        OUTDIR/meta.json   names map, top-level event expression, counts

Encoding (xSAP manual, "static (combinational) system": faults are state variables that describe
the failure state directly and play the role of their own history variables):
  * each basic event e  ->  VAR b_e : boolean;  ASSIGN next(b_e) := b_e;
                            (unconstrained initial value, never changes: the single "failure state")
                            <fm name="b_e" nominal_value="FALSE" probability="p" history="b_e"/>
    FROZENVAR would be the natural declaration, but xSAP 1.5.0 rejects it as a history variable
    ("History variable not a state boolean var"), so a self-loop state variable is used.
    --encoding dynamic: VAR b_e : boolean; with no ASSIGN and no history attribute, i.e. the
    manual's general setting where xSAP adds its own history (latch) variables. Same cut sets and
    probability; needed by the IC3/parameter-synthesis engine, which finds no cut set with the
    static encoding (presumably it needs faults to be off in the initial state).
  * each gate g         ->  DEFINE g_g := <boolean expression>;
      and/or/not/xor/nand/nor/iff/imply  -> & | ! xor
      atleast k of n                     -> threshold network of auxiliary DEFINEs
                                            t(i,j) = x_i & t(i+1,j-1) | t(i+1,j)   (O(n*k), exact)
      nested formulas                    -> inline sub-expressions
      house events / constants           -> TRUE / FALSE
  * the top gate (--top, else the first gate in file order that no other gate references; same
    rule as VibeFTA's results[0] and bench/xfta) -> DEFINE TOP := g_top;
    INVARSPEC NAME no_top := !TOP;   and the TLE given to the commands is "TOP".
Probabilities: <float>/<int>, <exponential> with <system-mission-time/> (p = 1-exp(-lambda*T),
T = --mission, default 1), and <parameter> references (define-parameter) are evaluated here, so
xSAP only receives constant probabilities. Only events in the cone of the top gate are emitted.
Variable declaration order (= nuXmv/CUDD initial BDD order): first appearance in a depth-first
traversal of the top gate (--order dfs, default) or order of definition in the file (--order file).
"""
import argparse
import json
import math
import os
import re
import sys
import xml.etree.ElementTree as ET

GATE_OPS = {"and", "or", "not", "xor", "nand", "nor", "iff", "imply", "atleast", "null"}
LEAF_REFS = {"gate", "basic-event", "house-event", "event"}


class ConvError(Exception):
    pass


def local(tag):
    return tag.rsplit("}", 1)[-1]


class Model:
    def __init__(self, root, mission):
        self.mission = mission
        self.gates = {}      # name -> formula element
        self.basic = {}      # name -> probability expression element (or None)
        self.house = {}      # name -> bool
        self.params = {}     # name -> expression element
        self.order = []      # names in file order (basic events)
        for el in root.iter():
            t = local(el.tag)
            if t == "define-gate":
                kids = [c for c in el if local(c.tag) not in ("label", "attributes")]
                if len(kids) != 1:
                    raise ConvError("gate %s: expected exactly one formula" % el.get("name"))
                self.gates[el.get("name")] = kids[0]
            elif t == "define-basic-event":
                kids = [c for c in el if local(c.tag) not in ("label", "attributes")]
                self.basic[el.get("name")] = kids[0] if kids else None
                self.order.append(el.get("name"))
            elif t == "define-house-event":
                kids = [c for c in el if local(c.tag) not in ("label", "attributes")]
                v = kids[0].get("value", "false") if kids else "false"
                self.house[el.get("name")] = (v == "true")
            elif t == "define-parameter":
                kids = [c for c in el if local(c.tag) not in ("label", "attributes")]
                self.params[el.get("name")] = kids[0]

    # ---- probability expressions -------------------------------------------------------------
    def value(self, x, depth=0):
        if depth > 100:
            raise ConvError("parameter recursion too deep")
        t = local(x.tag)
        args = [c for c in x]
        if t in ("float", "int"):
            return float(x.get("value"))
        if t == "bool":
            return 1.0 if x.get("value") == "true" else 0.0
        if t == "system-mission-time":
            return self.mission
        if t == "parameter":
            n = x.get("name")
            if n not in self.params:
                raise ConvError("unknown parameter %s" % n)
            return self.value(self.params[n], depth + 1)
        if t == "exponential":
            if len(args) != 2:
                raise ConvError("exponential: only the 2-argument form is supported")
            lam, tt = (self.value(a, depth + 1) for a in args)
            return -math.expm1(-lam * tt)
        vals = [self.value(a, depth + 1) for a in args]
        if t == "mul":
            r = 1.0
            for v in vals:
                r *= v
            return r
        if t == "add":
            return sum(vals)
        if t == "sub":
            return vals[0] - sum(vals[1:])
        if t == "div":
            r = vals[0]
            for v in vals[1:]:
                r /= v
            return r
        if t == "neg":
            return -vals[0]
        if t == "exp":
            return math.exp(vals[0])
        raise ConvError("unsupported probability expression <%s>" % t)

    def probability(self, name):
        x = self.basic[name]
        if x is None:
            raise ConvError("basic event %s has no probability" % name)
        p = self.value(x)
        if not (0.0 <= p <= 1.0):
            raise ConvError("basic event %s: probability %r outside [0,1]" % (name, p))
        return p

    def top_gate(self):
        referenced = set()
        for f in self.gates.values():
            for el in f.iter():
                if local(el.tag) == "gate" and el is not f:
                    referenced.add(el.get("name"))
                elif local(el.tag) == "event" and el.get("name") in self.gates:
                    referenced.add(el.get("name"))
        tops = [g for g in self.gates if g not in referenced]
        if not tops:
            raise ConvError("no top gate (every gate is referenced); pass --top")
        return tops[0]


class Writer:
    """Emits DEFINEs; gates are shared by name, nested formulas become inline expressions."""

    def __init__(self, model):
        self.m = model
        self.names = {}       # (kind, mef name) -> smv identifier
        self.used = set()
        self.defines = []     # (ident, expr)
        self.gate_done = {}   # gate name -> ident
        self.events = []      # basic events in first-use order
        self.aux = 0
        self.coherent = True  # False if a negation (not/nand/nor/xor/iff/imply) is reachable

    def ident(self, kind, name):
        key = (kind, name)
        if key not in self.names:
            base = kind + "_" + re.sub(r"[^A-Za-z0-9_]", "_", name)
            s, i = base, 1
            while s in self.used:
                i += 1
                s = "%s__%d" % (base, i)
            self.used.add(s)
            self.names[key] = s
        return self.names[key]

    def new_aux(self, expr):
        self.aux += 1
        a = self.ident("x", str(self.aux))
        self.defines.append((a, expr))
        return a

    def ref(self, el):
        t = local(el.tag)
        n = el.get("name")
        if t == "event":  # untyped reference
            t = "gate" if n in self.m.gates else "basic-event" if n in self.m.basic else \
                "house-event" if n in self.m.house else None
            if t is None:
                raise ConvError("undefined event %s" % n)
        if t == "gate":
            return self.gate(n)
        if t == "basic-event":
            if n not in self.m.basic:
                raise ConvError("undefined basic event %s" % n)
            key = ("b", n)
            if key not in self.names:
                self.events.append(n)
            return self.ident("b", n)
        if t == "house-event":
            if n not in self.m.house:
                raise ConvError("undefined house event %s" % n)
            return "TRUE" if self.m.house[n] else "FALSE"
        raise ConvError("bad reference <%s>" % t)

    def gate(self, n):
        if n in self.gate_done:
            return self.gate_done[n]
        if n not in self.m.gates:
            raise ConvError("undefined gate %s" % n)
        g = self.ident("g", n)
        self.gate_done[n] = None  # cycle guard
        expr = self.formula(self.m.gates[n])
        self.gate_done[n] = g
        self.defines.append((g, expr))
        return g

    def atom(self, el):
        """Expression for an argument; complex nested formulas are parenthesised."""
        t = local(el.tag)
        if t in LEAF_REFS:
            r = self.ref(el)
            if r is None:
                raise ConvError("cycle through gate %s" % el.get("name"))
            return r
        if t == "constant":
            return "TRUE" if el.get("value") == "true" else "FALSE"
        return "(" + self.formula(el) + ")"

    def formula(self, f):
        t = local(f.tag)
        if t in LEAF_REFS or t == "constant":
            return self.atom(f)
        if t not in GATE_OPS:
            raise ConvError("unsupported formula <%s>" % t)
        if t in ("not", "nand", "nor", "xor", "iff", "imply"):
            self.coherent = False
        args = [self.atom(c) for c in f]
        if not args:
            raise ConvError("<%s> without arguments" % t)
        if t in ("and", "nand"):
            e = " & ".join(args)
        elif t in ("or", "nor"):
            e = " | ".join(args)
        elif t == "xor":
            e = " xor ".join(args)  # n-ary = parity (MEF defines xor for 2 arguments)
        elif t == "iff":
            if len(args) != 2:
                raise ConvError("iff needs 2 arguments")
            e = "%s xnor %s" % tuple(args)
        elif t == "imply":
            if len(args) != 2:
                raise ConvError("imply needs 2 arguments")
            e = "!%s | %s" % tuple(args)
        elif t in ("not", "null"):
            if len(args) != 1:
                raise ConvError("<%s> needs 1 argument" % t)
            e = args[0]
        elif t == "atleast":
            e = self.atleast(int(f.get("min")), args)
        if t in ("nand", "nor", "not"):
            e = "!(" + e + ")"
        return e

    def atleast(self, k, xs):
        n = len(xs)
        if k <= 0:
            return "TRUE"
        if k > n:
            return "FALSE"
        if k == 1:
            return " | ".join(xs)
        if k == n:
            return " & ".join(xs)
        # arguments that are not plain identifiers get a name so they are not duplicated
        xs = [x if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", x) else self.new_aux(x) for x in xs]
        memo = {}

        def t(i, j):  # at least j of xs[i:]
            if j <= 0:
                return "TRUE"
            if n - i < j:
                return "FALSE"
            if j == n - i:
                return " & ".join(xs[i:]) if j > 1 else xs[i]
            if (i, j) in memo:
                return memo[(i, j)]
            a, b = t(i + 1, j - 1), t(i + 1, j)
            left = xs[i] if a == "TRUE" else "%s & %s" % (xs[i], a)
            r = self.new_aux("%s | %s" % (left, b))
            memo[(i, j)] = r
            return r

        return t(0, k)


def convert(src, outdir, mission=1.0, order="dfs", encoding="static", top=None):
    root = ET.parse(src).getroot()
    m = Model(root, mission)
    top = top or m.top_gate()
    w = Writer(m)
    tg = w.gate(top)
    events = w.events if order == "dfs" else [e for e in m.order if ("b", e) in w.names]
    probs = {e: m.probability(e) for e in events}
    os.makedirs(outdir, exist_ok=True)
    smv = os.path.join(outdir, "model.smv")
    with open(smv, "w") as f:
        f.write("-- generated by bench/xsap/ft2smv.py from %s\n" % os.path.basename(src))
        f.write("-- combinational fault tree (%s encoding, see ft2smv.py)\n" % encoding)
        f.write("MODULE main\n")
        if events:
            f.write("VAR\n")
            for e in events:
                f.write("  %s : boolean;\n" % w.names[("b", e)])
            if encoding == "static":
                f.write("ASSIGN\n")
                for e in events:
                    b = w.names[("b", e)]
                    f.write("  next(%s) := %s;\n" % (b, b))
        f.write("DEFINE\n")
        for d, e in w.defines:
            f.write("  %s := %s;\n" % (d, e))
        f.write("  TOP := %s;\n" % tg)
        f.write("INVARSPEC NAME no_top := !TOP;\n")
    with open(os.path.join(outdir, "fms.xml"), "w") as f:
        f.write('<?xml version="1.0"?>\n<compass>\n  <fmlist>\n')
        for e in events:
            b = w.names[("b", e)]
            hist = ' history="%s"' % b if encoding == "static" else ""
            f.write('    <fm name="%s" nominal_value="FALSE" probability="%r"%s/>\n'
                    % (b, probs[e], hist))
        f.write("  </fmlist>\n</compass>\n")
    meta = {
        "source": os.path.abspath(src), "top_gate": top, "tle": "TOP", "mission_time": mission,
        "basic_events": len(events), "defines": len(w.defines) + 1,
        "aux_defines": w.aux, "order": order, "encoding": encoding,
        "coherent": w.coherent,
        "events": {w.names[("b", e)]: e for e in events},
        "gates": {g: n for n, g in w.gate_done.items()},
    }
    with open(os.path.join(outdir, "meta.json"), "w") as f:
        json.dump(meta, f, indent=1)
    return meta


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model")
    ap.add_argument("outdir")
    ap.add_argument("--mission", type=float, default=1.0)
    ap.add_argument("--order", choices=("dfs", "file"), default="dfs")
    ap.add_argument("--encoding", choices=("static", "dynamic"), default="static")
    ap.add_argument("--top", default=None, help="top gate name (default: first unreferenced gate)")
    a = ap.parse_args()
    sys.setrecursionlimit(100000)
    try:
        meta = convert(a.model, a.outdir, a.mission, a.order, a.encoding, a.top)
    except (ConvError, ET.ParseError) as e:
        print("ft2smv: error: %s" % e, file=sys.stderr)
        return 2
    print(json.dumps({k: meta[k] for k in ("top_gate", "basic_events", "defines", "aux_defines", "coherent")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
