#!/usr/bin/env python3
"""Open-PSA MEF XML with CCF groups -> the same model with every CCF group expanded into explicit basic events
and gates (Python 3 stdlib only). Purpose: tools without CCF support (PRAXIS, XFTA, Storm-dft, Coyan) can be
given the CCF trees of the benchmark (research/rerun_plan.md, item 8).

The expansion is the one SCRAM applies with --ccf (SCRAM 0.16.2, ccf_group.cc; Open-PSA MEF 5.2.2) and the
one VibeFTA applies internally (core/src/instance.cpp):
- every member M of a group with n members becomes a gate M = OR of the CCF events of all member subsets that
  contain M; the subsets of size k get one basic event each, with probability p_k = f_k * Q
  (Q = the group's <distribution>, the total failure probability of one member);
- f_k per model (factors as given in the file; a missing level counts as 0, and subsets with f_k = 0 get no event):
    beta-factor   f_1 = 1 - beta, f_n = beta, else 0
    MGL           f_k = rho_1 ... rho_k (1 - rho_{k+1}) / C(n-1, k-1), rho_1 = 1, rho_{n+1} = 0
                  (factor level k = rho_k, levels 2..)
    alpha-factor  f_k = k alpha_k / (C(n-1, k-1) alpha_t), alpha_t = sum_j j alpha_j (non-staggered testing)
    phi-factor    f_k = phi_k
- event names: <group>_<member>_<member>..., members in the order of <members>, subsets in lexicographic order
  of member positions; probabilities written with 17 significant digits.
Only <float> distributions and factors are supported (all CCF trees of the benchmark); anything else is refused.
The member's own <define-basic-event> (if any) is dropped (SCRAM ignores it for members, as does VibeFTA).
Everything else of the file is kept as is (the generator's comment header is replaced by a short note).

usage: ccf_expand.py in.xml out.xml          (prints: groups, members, new events)
"""
import itertools
import math
import sys
import xml.etree.ElementTree as ET


class Unsupported(Exception):
    pass


def num(el, what):
    f = [c for c in el if c.tag not in ("label", "attributes")]
    if len(f) != 1 or f[0].tag != "float":
        raise Unsupported("%s: only <float> is supported" % what)
    return float(f[0].get("value"))


def fractions(model, n, factors):
    """f_k for k = 1..n (list index k-1)."""
    F = lambda lvl: factors.get(lvl, 0.0)  # noqa: E731
    out = []
    for k in range(1, n + 1):
        if model == "beta-factor":
            if len(factors) != 1:
                raise Unsupported("beta-factor needs exactly one factor")
            beta = list(factors.values())[0]
            f =(1 - beta) if k == 1 else (beta if k == n else 0.0)
        elif model == "MGL":
            prod = 1.0
            for i in range(2, k + 1):
                prod *= F(i)
            nxt = F(k + 1) if k < n else 0.0
            f = prod * (1 - nxt) / math.comb(n - 1, k - 1)
        elif model == "alpha-factor":
            at = sum(j * F(j) for j in range(1, n + 1))
            f = k * F(k) / (math.comb(n - 1, k - 1) * at)
        elif model == "phi-factor":
            f = F(k)
        else:
            raise Unsupported("CCF model %r" % model)
        out.append(f)
    return out


def expand(src, dst):
    tree = ET.parse(src)
    root = tree.getroot()
    groups = []
    for parent in list(root.iter()):
        for g in [c for c in parent if c.tag == "define-CCF-group"]:
            groups.append((parent, g))
    if not groups:
        raise Unsupported("no CCF groups")
    member_gate = {}  # member name -> list of CCF event names
    new_events = []   # (name, probability)
    stats = []
    for parent, g in groups:
        name, model = g.get("name"), g.get("model")
        members = [m.get("name") for m in g.find("members") if m.tag in ("basic-event", "event")]
        n = len(members)
        q = num(g.find("distribution"), "group %s distribution" % name)
        factors = {}
        fs = g.find("factors")
        if fs is not None:
            for f in fs:
                if f.tag == "factor":
                    factors[int(f.get("level", "1"))] = num(f, "group %s factor" % name)
        f1 = g.find("factor")
        if f1 is not None:  # single <factor> (beta-factor)
            factors[1] = num(f1, "group %s factor" % name)
        fr = fractions(model, n, factors)
        for m in members:
            if m in member_gate:
                raise Unsupported("event %s in two CCF groups" % m)
            member_gate[m] = []
        cnt = 0
        for k in range(1, n + 1):
            if fr[k - 1] == 0.0:
                continue
            p = fr[k - 1] * q
            for sub in itertools.combinations(range(n), k):
                ev = "%s_%s" % (name, "_".join(members[i] for i in sub))
                new_events.append((ev, p))
                for i in sub:
                    member_gate[members[i]].append(ev)
                cnt += 1
        stats.append((name, model, n, cnt))
        parent.remove(g)
    # references to members: basic-event -> gate
    for el in root.iter():
        for c in el:
            if c.tag in ("basic-event", "event") and c.get("name") in member_gate and el.tag != "members":
                c.tag = "gate"
                if "type" in c.attrib:
                    del c.attrib["type"]
    # drop the members' own definitions
    for parent in list(root.iter()):
        for c in [c for c in parent if c.tag == "define-basic-event" and c.get("name") in member_gate]:
            parent.remove(c)
    ft = root.find("define-fault-tree")
    if ft is None:
        raise Unsupported("no define-fault-tree")
    for m, evs in member_gate.items():
        dg = ET.SubElement(ft, "define-gate", {"name": m})
        if len(evs) == 1:
            ET.SubElement(dg, "basic-event", {"name": evs[0]})
        else:
            o = ET.SubElement(dg, "or")
            for e in evs:
                ET.SubElement(o, "basic-event", {"name": e})
    md = root.find("model-data")
    if md is None:
        md = ET.SubElement(root, "model-data")
    for e, p in new_events:
        d = ET.SubElement(md, "define-basic-event", {"name": e})
        ET.SubElement(d, "float", {"value": "%.17g" % p})
    ET.indent(tree, space="")
    with open(dst, "w", encoding="utf-8") as f:
        f.write('<?xml version="1.0"?>\n<!-- %s with its CCF groups expanded into explicit basic events and gates '
                '(bench/gen/ccf_expand.py): %s -->\n' % (
                    src.split("/")[-1], "; ".join("%s %s n=%d events=%d" % s for s in stats)))
        f.write(ET.tostring(root, encoding="unicode"))
        f.write("\n")
    return stats


if __name__ == "__main__":
    s = expand(sys.argv[1], sys.argv[2])
    print("; ".join("%s %s n=%d events=%d" % x for x in s))
