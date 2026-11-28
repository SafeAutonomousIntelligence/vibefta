#!/usr/bin/env python3
"""Parameterised variable-order generator for fault-tree modules (Track B, step B5a).

One order = base traversal + optional span refinement + optional group constraints, all switches:

    <base>[:key=value]*        e.g.  sloan   dfs:child=heavy   sloan:fit=20:fobj=span:kofn=args

Input: one module record of the order-study dataset (FTA_DUMP_STUDY format, bench/orderstudy/README.md):
inputs 0..n-1 in the module's canonical depth-first order, gates n..n+G-1 children before parents.
Output: a permutation of the inputs, top variable first. Pure Python, deterministic (ties: canonical rank).

Switches (rule ids R1-R19 of research/order_rules_literature.md):

  base      dfs     depth-first first visit from the outputs                          R1 (locality)
            bfs     breadth-first first visit (top-down left-right, TDLR)             R2
            level   by longest path from an output, deepest first (Malik)             R6
            dwa     dynamic weight assignment (Minato et al.)                         R6, R14
            sloan   Sloan profile / wavefront reduction on the gate/argument graph    R10
            rcm     (reverse) Cuthill-McKee on the same graph                         R10
  child     child order of dfs / bfs / level ties, comma list of keys, lexicographic, ties canonical:
            canon (none), heavy / light (leaf weight per occurrence)                  R4
            shared (more parent occurrences first)                                    R3 (sibling level)
            gates / events (gate arguments first / input arguments first)             R5
            evonly (gates whose arguments are all inputs first; priority DFS)         R5
            deep (higher sub-graph first)                                             R4 (depth as weight)
  ldir      level: deep (default) | shallow                                            R6
  ltie      level ties: dfs (default, using `child`) | sloan | shared                  R6 + R1/R10/R3
  w1, w2    Sloan weights (default 1, 2)                                              R10
  sstart    Sloan / rcm start: pp (pseudo-peripheral pair, default) | root            R10
  rev       rcm: 1 reversed (default) | 0 plain Cuthill-McKee                         R10
  fit       FORCE refinement: maximum iterations (0 = off, default)                   R7
  fobj      objective that picks the kept iterate: span (total cone span, R7),
            maxcut (max number of open gate cones, R9), wspan (span weighted by
            closeness to the top, R8), last (no filter: plain FORCE)                  R7/R8/R9, R19
  fstarts   base (default) | 4dfs (canonical, shared, heavy, light dfs: force-span)
            | base+4dfs                                                               R19 (multi-start)
  rep       repeated inputs (> 1 parent occurrence): none | first | last (stable)     R3 (global)
  sub       sub-module inputs: none | first | last | block (adjacent at the first)    R13
  kofn      k-of-n groups adjacent at the first member: none | args (direct input
            arguments of each atleast gate) | cone (all inputs below it)              R13
  sym       symmetric input groups (identical parent occurrences) adjacent: 0 | 1     R13

Application order: base -> refinement -> rep -> sub -> kofn -> sym (later constraints win).
VibeFTA's orders: dfs = `dfs`, dfs-heavy = `dfs:child=heavy`, dfs-light = `dfs:child=light`,
dfs-shared-first ~ `dfs:child=shared`, topo ~ `dfs:child=gates,shared`, dwa = `dwa`, level = `level`,
sloan = `sloan`, force-span = `dfs:fit=50:fobj=span:fstarts=4dfs`, force ~ `dfs:fit=20:fobj=last`
(dfs-shared-first, topo and force are global in VibeFTA: computed on the whole tree, restricted to the
module; the generator computes them on the module).
"""
import heapq
import sys

DEFAULTS = {"base": "dfs", "child": "canon", "ldir": "deep", "ltie": "dfs", "w1": "1", "w2": "2", "sstart": "pp",
            "rev": "1", "fit": "0", "fobj": "span", "fstarts": "base", "rep": "none", "sub": "none", "kofn": "none",
            "sym": "0"}


class Module:
    """One module record; local ids: inputs 0..n-1, gates n..n+G-1 (children before parents)."""

    def __init__(self, text):
        self.text = text
        self.key = None
        self.n = 0
        self.kind = []
        self.horder = {}
        self.ops, self.ks, self.args, self.lits = [], [], [], []
        self.outputs = []
        for line in text.splitlines():
            t = line.split()
            if not t:
                continue
            if t[0] == "key":
                self.key = t[1]
            elif t[0] == "module":
                self.n = int(t[4])
            elif t[0] == "inkind":
                self.kind = t[1:]
            elif t[0] == "horder":
                self.horder[t[1]] = [int(x) for x in t[2:]]
            elif t[0] == "gate":
                lits = [int(x) for x in t[4:]]
                self.ops.append(t[1])
                self.ks.append(int(t[2]))
                self.lits.append(lits)
                self.args.append([l >> 1 for l in lits])
            elif t[0] == "output":
                self.outputs.append(int(t[1]) >> 1)
        self.I = self.n
        self.G = len(self.args)
        self.N = self.I + self.G
        self._cache = {}

    def gate(self, v):
        return v >= self.I

    def a(self, v):
        return self.args[v - self.I]

    # ---- cached structural quantities -------------------------------------------------------------
    def parents(self):
        if "pc" not in self._cache:
            pc = [0] * self.N
            for ar in self.args:
                for c in ar:
                    pc[c] += 1
            self._cache["pc"] = pc
        return self._cache["pc"]

    def leafweight(self):
        if "w" not in self._cache:
            w = [1.0] * self.N
            for g in range(self.I, self.N):
                s = 0.0
                for c in self.a(g):
                    s += w[c]
                w[g] = s
            self._cache["w"] = w
        return self._cache["w"]

    def height(self):
        if "h" not in self._cache:
            h = [0] * self.N
            for g in range(self.I, self.N):
                h[g] = 1 + max((h[c] for c in self.a(g)), default=0)
            self._cache["h"] = h
        return self._cache["h"]

    def depth(self):
        """Longest path from an output (Malik level)."""
        if "d" not in self._cache:
            d = [0] * self.N
            for g in range(self.N - 1, self.I - 1, -1):
                for c in self.a(g):
                    if d[g] + 1 > d[c]:
                        d[c] = d[g] + 1
            self._cache["d"] = d
        return self._cache["d"]

    def adjacency(self):
        """Undirected gate/argument graph, neighbours sorted by id, with multiplicity (as the CSR in VibeFTA)."""
        if "adj" not in self._cache:
            adj = [[] for _ in range(self.N)]
            for g in range(self.I, self.N):
                for c in self.a(g):
                    adj[g].append(c)
                    adj[c].append(g)
            for l in adj:
                l.sort()
            self._cache["adj"] = adj
        return self._cache["adj"]


# ---- base traversals ---------------------------------------------------------------------------------
def child_lists(m, spec):
    keys = [k for k in spec.split(",") if k and k != "canon"]
    if not keys:
        return m.args
    pc, w, h = None, None, None
    fns = []
    for k in keys:
        if k == "heavy":
            w = m.leafweight()
            fns.append(lambda c, w=w: -w[c])
        elif k == "light":
            w = m.leafweight()
            fns.append(lambda c, w=w: w[c])
        elif k == "shared":
            pc = m.parents()
            fns.append(lambda c, pc=pc: -pc[c])
        elif k == "gates":
            fns.append(lambda c: 0 if c >= m.I else 1)
        elif k == "gatesm":  # gates and sub-module inputs (gates in the whole tree) first: VibeFTA's topo
            fns.append(lambda c: 0 if c >= m.I or m.kind[c] != "e" else 1)
        elif k == "events":
            fns.append(lambda c: 1 if c >= m.I else 0)
        elif k == "evonly":
            def f(c):
                if c < m.I:
                    return 1
                return 0 if all(x < m.I for x in m.a(c)) else 2
            fns.append(f)
        elif k == "deep":
            h = m.height()
            fns.append(lambda c, h=h: -h[c])
        else:
            raise ValueError("unknown child key " + k)
    key = lambda c: tuple(f(c) for f in fns)
    return [sorted(ar, key=key) for ar in m.args]


def dfs_inputs(m, kids):
    out = []
    seen = [False] * m.N
    for r in m.outputs:
        if seen[r]:
            continue
        seen[r] = True
        if not m.gate(r):
            out.append(r)
            continue
        st = [[r, 0]]
        while st:
            top = st[-1]
            u, i = top
            ch = kids[u - m.I]
            if i == len(ch):
                st.pop()
                continue
            c = ch[i]
            top[1] = i + 1
            if seen[c]:
                continue
            seen[c] = True
            if m.gate(c):
                st.append([c, 0])
            else:
                out.append(c)
    out += [x for x in range(m.I) if not seen[x]]
    return out


def bfs_inputs(m, kids):
    out = []
    seen = [False] * m.N
    q = []
    for r in m.outputs:
        if not seen[r]:
            seen[r] = True
            q.append(r)
    h = 0
    while h < len(q):
        u = q[h]
        h += 1
        if not m.gate(u):
            out.append(u)
            continue
        for c in kids[u - m.I]:
            if not seen[c]:
                seen[c] = True
                q.append(c)
    out += [x for x in range(m.I) if not seen[x]]
    return out


def level_order(m, cfg):
    d = m.depth()
    tie = cfg["ltie"]
    if tie == "dfs":
        ord0 = dfs_inputs(m, child_lists(m, cfg["child"]))
    elif tie == "sloan":
        ord0 = sloan(m, 1, 2, "pp")
    elif tie == "shared":
        pc = m.parents()
        ord0 = sorted(range(m.I), key=lambda x: -pc[x])
    else:
        raise ValueError(tie)
    sgn = -1 if cfg["ldir"] == "deep" else 1
    return sorted(ord0, key=lambda x: sgn * d[x])


def dwa(m):
    dfs = dfs_inputs(m, m.args)
    drank = [0] * m.I
    for r, x in enumerate(dfs):
        drank[x] = r
    edges = sum(len(a) for a in m.args)
    work = m.N + edges
    rounds = max(1, 50000000 // max(work, 1))
    batch = max(1, (m.I + rounds - 1) // rounds)
    removed = [False] * m.I
    live = [True] * m.N
    nlive = [0] * m.G
    out = []
    while len(out) < m.I:
        for x in range(m.I):
            live[x] = not removed[x]
        for g in range(m.I, m.N):
            k = 0
            for c in m.a(g):
                k += live[c]
            nlive[g - m.I] = k
            live[g] = k > 0
        w = [0.0] * m.N
        for o in m.outputs:
            if live[o]:
                w[o] += 1.0
        for g in range(m.N - 1, m.I - 1, -1):
            if not live[g] or w[g] == 0.0:
                continue
            share = w[g] / nlive[g - m.I]
            for c in m.a(g):
                if live[c]:
                    w[c] += share
        cand = [x for x in range(m.I) if not removed[x]]
        take = min(batch, len(cand))
        cand.sort(key=lambda x: (-w[x], drank[x]))
        for x in cand[:take]:
            removed[x] = True
            out.append(x)
    return out


def _bfs_dist(adj, s, N):
    dist = [-1] * N
    dist[s] = 0
    q = [s]
    h = 0
    while h < len(q):
        u = q[h]
        h += 1
        du = dist[u] + 1
        for v in adj[u]:
            if dist[v] < 0:
                dist[v] = du
                q.append(v)
    return dist


def pseudo_peripheral(m, mode):
    adj = m.adjacency()
    N = m.N
    deg = [len(l) for l in adj]
    s = m.outputs[0] if m.outputs else N - 1
    ds = _bfs_dist(adj, s, N)
    e = s
    rounds = 8 if mode == "pp" else 1
    for _ in range(rounds):
        ecc = max(ds)
        far = s
        for u in range(N):
            if ds[u] == ecc and (far == s or deg[u] < deg[far]):
                far = u
        e = far
        de = _bfs_dist(adj, e, N)
        ecc_e = max(de)
        if ecc_e <= ecc or mode != "pp":
            break
        s = e
        ds = de
    return s, e


def sloan(m, W1=1, W2=2, start="pp"):
    adj = m.adjacency()
    N = m.N
    s, e = pseudo_peripheral(m, start)
    de = _bfs_dist(adj, e, N)
    INACTIVE, PRE, ACTIVE, POST = 0, 1, 2, 3
    status = [INACTIVE] * N
    prio = [W1 * (de[u] if de[u] >= 0 else 0) - W2 * (len(adj[u]) + 1) for u in range(N)]
    pq = []  # min-heap on (-prio, id) == max-heap on (prio, -id)

    def push(u):
        heapq.heappush(pq, (-prio[u], u))

    out = []
    numbered = [False] * N
    count = 0
    status[s] = PRE
    push(s)
    while True:
        if not pq:
            if count == N:
                break
            u = 0
            while numbered[u] or status[u] != INACTIVE:
                u += 1
            status[u] = PRE
            push(u)
            continue
        negp, i = heapq.heappop(pq)
        if numbered[i] or -negp != prio[i]:
            continue
        if status[i] == PRE:
            for j in adj[i]:
                if numbered[j]:
                    continue
                prio[j] += W2
                if status[j] == INACTIVE:
                    status[j] = PRE
                push(j)
        numbered[i] = True
        status[i] = POST
        count += 1
        if i < m.I:
            out.append(i)
        for j in adj[i]:
            if status[j] != PRE:
                continue
            status[j] = ACTIVE
            prio[j] += W2
            push(j)
            for mm in adj[j]:
                if numbered[mm]:
                    continue
                prio[mm] += W2
                if status[mm] == INACTIVE:
                    status[mm] = PRE
                push(mm)
    return out


def rcm(m, start="pp", rev=True):
    adj = m.adjacency()
    N = m.N
    s, e = pseudo_peripheral(m, start)
    deg = [len(set(l)) for l in adj]
    seen = [False] * N
    order = []
    for root in [s] + list(range(N)):
        if seen[root]:
            continue
        seen[root] = True
        q = [root]
        h = 0
        while h < len(q):
            u = q[h]
            h += 1
            order.append(u)
            nb = sorted({v for v in adj[u] if not seen[v]}, key=lambda v: (deg[v], v))
            for v in nb:
                seen[v] = True
                q.append(v)
    if rev:
        order.reverse()
    return [u for u in order if u < m.I]


# ---- objectives and FORCE refinement --------------------------------------------------------------
def cone_bounds(m, rank):
    lo = [0] * m.N
    hi = [0] * m.N
    for x in range(m.I):
        lo[x] = hi[x] = rank[x]
    for g in range(m.I, m.N):
        ar = m.a(g)
        if not ar:
            continue
        a = min(lo[c] for c in ar)
        b = max(hi[c] for c in ar)
        lo[g], hi[g] = a, b
    return lo, hi


def objective(m, order, kind):
    rank = [0] * m.I
    for r, x in enumerate(order):
        rank[x] = r
    lo, hi = cone_bounds(m, rank)
    if kind == "span":
        return sum(hi[g] - lo[g] for g in range(m.I, m.N))
    if kind == "wspan":  # spans near the top (small positions) weigh more (WES(1)-like)
        n = max(m.I, 1)
        return sum((hi[g] - lo[g]) * (n - lo[g]) for g in range(m.I, m.N))
    if kind == "maxcut":  # max number of open gate cones over the cuts, then total span as tie-break
        diff = [0] * (m.I + 1)
        for g in range(m.I, m.N):
            if hi[g] > lo[g]:
                diff[lo[g]] += 1
                diff[hi[g]] -= 1
        cur, best = 0, 0
        for c in range(m.I):
            cur += diff[c]
            best = max(best, cur)
        return best * (m.N * m.I + 1) + sum(hi[g] - lo[g] for g in range(m.I, m.N))
    raise ValueError(kind)


def force_refine(m, starts, max_iter_cap, fobj):
    """FORCE (Aloul et al. 2003) on the gate hypergraph from each start; kept: the iterate (or start) with the best
    objective, or for fobj=last the last iterate of the first start. Same arithmetic as VibeFTA's force_span."""
    I, N = m.I, m.N
    deg = [0.0] * N
    for g in range(I, N):
        deg[g] += 1
        for c in m.a(g):
            deg[c] += 1
    edges = sum(len(a) for a in m.args)
    work = N * 20 + edges
    max_iter = min(max(50000000 // max(work, 1) // len(starts), 2), 50)
    max_iter = min(max_iter, max_iter_cap)
    best, best_val = None, None
    kind = "span" if fobj == "last" else fobj
    last = None

    def consider(o):
        nonlocal best, best_val
        v = objective(m, o, kind)
        if best_val is None or v < best_val:
            best_val, best = v, list(o)
        return v

    for start in starts:
        cur = consider(start)
        x = [0.0] * N
        for r, u in enumerate(start):
            x[u] = float(r)
        for g in range(I, N):
            ar = m.a(g)
            s = 0.0
            for c in ar:
                s += x[c]
            x[g] = s / len(ar) if ar else 0.0
        verts = sorted(range(N), key=lambda u: x[u])
        for r, u in enumerate(verts):
            x[u] = float(r)
        stall = 0
        it = 0
        while it < max_iter and stall < 3:
            it += 1
            acc = [0.0] * N
            for g in range(I, N):
                ar = m.a(g)
                s = x[g]
                for c in ar:
                    s += x[c]
                c0 = s / (1 + len(ar))
                acc[g] += c0
                for c in ar:
                    acc[c] += c0
            # VibeFTA computes all centres first, then accumulates; same values (x is not changed in between)
            for u in range(N):
                if deg[u] > 0:
                    x[u] = acc[u] / deg[u]
            verts.sort(key=lambda u: x[u])
            for r, u in enumerate(verts):
                x[u] = float(r)
            o = [u for u in verts if u < I]
            last = o
            v = consider(o)
            if fobj != "last":
                if v < cur:
                    cur, stall = v, 0
                else:
                    stall += 1
        if fobj == "last":
            return last if last is not None else list(start)
    return best


# ---- group constraints ------------------------------------------------------------------------------
def gather(order, groups):
    """Each group (list of inputs) becomes contiguous at the position of its first member in `order`; members keep
    their relative order; an input in several groups stays with the first group that claims it (by position)."""
    pos = {x: r for r, x in enumerate(order)}
    owner = {}
    gl = []
    for gr in sorted((sorted(g, key=lambda x: pos[x]) for g in groups if len(g) > 1), key=lambda g: pos[g[0]]):
        mem = [x for x in gr if x not in owner]
        if len(mem) < 2:
            continue
        gid = len(gl)
        for x in mem:
            owner[x] = gid
        gl.append(mem)
    out, emitted = [], set()
    for x in order:
        if x in owner:
            gid = owner[x]
            if gid not in emitted:
                emitted.add(gid)
                out.extend(gl[gid])
        else:
            out.append(x)
    return out


def sym_groups(m):
    occ = [[] for _ in range(m.I)]
    for gi, lits in enumerate(m.lits):
        for l in lits:
            if (l >> 1) < m.I:
                occ[l >> 1].append((gi, l & 1))
    for o in m.outputs:
        if o < m.I:
            occ[o].append((-1, 0))
    by = {}
    for x in range(m.I):
        by.setdefault(tuple(sorted(occ[x])), []).append(x)
    return [g for g in by.values() if len(g) > 1]


def kofn_groups(m, mode):
    groups = []
    for gi in range(m.G):
        if m.ops[gi] != "atleast":
            continue
        g = m.I + gi
        if mode == "args":
            groups.append([c for c in dict.fromkeys(m.a(g)) if c < m.I])
        else:  # cone: all inputs below
            seen, st, cone = {g}, [g], []
            while st:
                u = st.pop()
                for c in m.a(u):
                    if c not in seen:
                        seen.add(c)
                        if c < m.I:
                            cone.append(c)
                        else:
                            st.append(c)
            groups.append(cone)
    return groups


def b5b_order(m, name):
    """Order of B5b's generator `name` (b5b/candidates.py GENERATORS: rev-sloan = D1, rev-sloan-swap = D2,
    rsloan-span2 = D3, rsloan-span6 = D4, sloan-span6 = D5, dcsh-wes4 = D6) on the same record."""
    import os
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "b5b")
    if here not in sys.path:
        sys.path.insert(0, here)
    import candidates
    import records
    if "_b5b" not in m._cache:
        m._cache["_b5b"] = records.Mod(m.text)
    return list(candidates.GENERATORS[name](m._cache["_b5b"]))


# ---- driver -----------------------------------------------------------------------------------------
def parse(spec):
    t = spec.split(":")
    cfg = dict(DEFAULTS)
    cfg["base"] = t[0]
    for kv in t[1:]:
        k, v = kv.split("=", 1)
        if k not in DEFAULTS:
            raise ValueError("unknown switch " + k)
        cfg[k] = v
    return cfg


def generate(m, spec):
    cfg = parse(spec) if isinstance(spec, str) else spec
    if m.I <= 1 or m.G == 0:
        return list(range(m.I))
    b = cfg["base"]
    if b == "dfs":
        order = dfs_inputs(m, child_lists(m, cfg["child"]))
    elif b == "bfs":
        order = bfs_inputs(m, child_lists(m, cfg["child"]))
    elif b == "level":
        order = level_order(m, cfg)
    elif b == "dwa":
        order = dwa(m)
    elif b == "sloan":
        order = sloan(m, int(cfg["w1"]), int(cfg["w2"]), cfg["sstart"])
    elif b == "rcm":
        order = rcm(m, cfg["sstart"], cfg["rev"] == "1")
    elif b.startswith("b5b."):  # a generator of step B5b, unchanged copy in b5b/ (commit c3d841b), e.g. D4
        order = b5b_order(m, b[4:])
    else:
        raise ValueError("unknown base " + b)
    fit = int(cfg["fit"])
    if fit > 0:
        if cfg["fstarts"] == "base":
            starts = [order]
        else:
            starts = [dfs_inputs(m, m.args), dfs_inputs(m, child_lists(m, "shared")),
                      dfs_inputs(m, child_lists(m, "heavy")), dfs_inputs(m, child_lists(m, "light"))]
            if cfg["fstarts"] == "base+4dfs":
                starts = [order] + starts
        order = force_refine(m, starts, fit, cfg["fobj"])
    if cfg["rep"] != "none":
        pc = m.parents()
        rep = [x for x in order if pc[x] > 1]
        rest = [x for x in order if pc[x] <= 1]
        order = rep + rest if cfg["rep"] == "first" else rest + rep
    if cfg["sub"] != "none":
        sm = [x for x in order if m.kind[x] != "e"]
        ev = [x for x in order if m.kind[x] == "e"]
        if cfg["sub"] == "first":
            order = sm + ev
        elif cfg["sub"] == "last":
            order = ev + sm
        else:
            order = gather(order, [sm])
    if cfg["kofn"] != "none":
        order = gather(order, kofn_groups(m, cfg["kofn"]))
    if cfg["sym"] == "1":
        order = gather(order, sym_groups(m))
    assert sorted(order) == list(range(m.I)), spec
    return order


def read_records(path):
    import gzip
    op = gzip.open if path.endswith(".gz") else open
    cur = []
    with op(path, "rt") as f:
        for line in f:
            cur.append(line)
            if line == "end\n":
                yield "".join(cur)
                cur = []


if __name__ == "__main__":
    # gen.py RECORDS SPEC [SPEC...]: prints "key spec perm" lines
    for rec in read_records(sys.argv[1]):
        m = Module(rec)
        for s in sys.argv[2:]:
            print(m.key, s, " ".join(map(str, generate(m, s))))
