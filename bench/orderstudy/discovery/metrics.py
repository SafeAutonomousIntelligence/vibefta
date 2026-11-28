"""Cheap static metrics of an (order, module) pair, computed without building a BDD.

For an order (top first) and a cut after position l (inputs 0..l above):
  complete node = gate (or input) whose whole cone lies above the cut;
  open gate     = gate whose cone is partly above and partly below.
Metrics per cut:
  open_l   = number of open gates (cone-cut; total over l = total cone span, FORCE-span objective)
  wires_l  = number of complete nodes that have at least one parent that is not complete (McMillan forward cut)
  bits_l   = number of open gates with at least one complete argument (each holds a partial AND/OR value), with
             k-of-n gates counting log2(k+1) bits; arguments that are complete and shared by several open
             gates are counted once per gate (upper-bound style)
Aggregates: sum, max, and log2(sum 2^x) ("lse")."""
import math

import numpy as np

import orders as O


class MetricCtx:
    def __init__(self, m):
        self.m = m
        n, G = m.n, m.G
        self.n, self.G = n, G
        self.args, self.par = O.graph(m)
        self.ops = [g[0] for g in m.gates]
        self.ks = [g[1] for g in m.gates]
        # cone as bitmask (python int) per node
        cone = [1 << i for i in range(n)]
        for a in self.args:
            c = 0
            for x in a:
                c |= cone[x]
            cone.append(c)
        self.cone = cone
        self.conesize = [bin(c).count("1") for c in cone]

    def profile(self, order):
        """per cut l = 1..n-1 (after the first l inputs): open_l, wires_l, bits_l (lists)."""
        n, G = self.n, self.G
        rank = [0] * n
        for i, x in enumerate(order):
            rank[x] = i
        # last rank in cone (completion time) and first rank (opening time) per node
        first = [0] * (n + G)
        last = [0] * (n + G)
        for i in range(n):
            first[i] = last[i] = rank[i]
        for gi, a in enumerate(self.args):
            first[n + gi] = min(first[c] for c in a)
            last[n + gi] = max(last[c] for c in a)
        # node is complete at cut l (inputs 0..l-1 above) iff last < l; open iff first < l <= last
        opn = np.zeros(n + 1)
        for g in range(n, n + G):
            opn[first[g] + 1] += 1
            opn[last[g] + 1] -= 1
        open_l = np.cumsum(opn)[1:n]
        # wires: complete node v (last[v] < l) with a parent p that is not complete (last[p] >= l):
        # v counts for l in (last[v], max_parent_last]
        w = np.zeros(n + 1)
        b = np.zeros(n + 1)
        outs = {o >> 1 for o in self.m.outputs}
        for v in range(n + G):
            ps = self.par[v]
            if not ps:
                continue
            hi = max(last[p] for p in ps)
            if hi > last[v]:
                w[last[v] + 1] += 1
                w[hi + 1] -= 1
        # bits: open gate g has a complete argument from cut min_c(last[c]) + 1 until last[g]
        for gi, a in enumerate(self.args):
            g = n + gi
            lo = min(last[c] for c in a) + 1
            if lo <= last[g]:
                wt = math.log2(self.ks[gi] + 1) if self.ops[gi] == "atleast" else 1.0
                b[lo] += wt
                b[last[g] + 1] -= wt
        wires_l = np.cumsum(w)[1:n]
        bits_l = np.cumsum(b)[1:n]
        return open_l, wires_l, bits_l

    def metrics(self, order):
        o, w, b = self.profile(order)
        out = {}
        for name, x in (("open", o), ("wires", w), ("bits", b)):
            x = np.asarray(x, float)
            out[name + "_sum"] = float(x.sum())
            out[name + "_max"] = float(x.max()) if len(x) else 0.0
            out[name + "_lse"] = float(np.log2(np.sum(np.exp2(np.minimum(x, 60))))) if len(x) else 0.0
        return out
