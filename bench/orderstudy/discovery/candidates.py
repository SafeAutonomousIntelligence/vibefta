"""Candidate order generators of step B5b. Each takes a records.Mod and returns a permutation of 0..n-1
(top variable first). Every generator evaluated with ordereval is listed in CANDIDATE_LOG (order_discovery.md)
and counts in the Holm correction."""
import orders as O

HEUR = ["dfs", "dfs-shared-first", "force", "dfs-heavy", "dfs-light", "dwa", "force-span", "sloan", "level", "topo"]

GENERATORS = {}


def reg(name):
    def deco(f):
        GENERATORS[name] = f
        return f
    return deco


# --- round 1: orientation (reversed heuristic orders) ---
for _h in HEUR:
    GENERATORS["rev-" + _h] = (lambda h: (lambda m: m.horders[h][::-1]))(_h)


# --- round 2: where the Sloan wavefront starts ---
def _bfs(adj, s):
    from collections import deque
    d = [-1] * len(adj)
    d[s] = 0
    q = deque([s])
    while q:
        u = q.popleft()
        for w in adj[u]:
            if d[w] < 0:
                d[w] = d[u] + 1
                q.append(w)
    return d


def _far(adj, d):
    ecc = max(d)
    far = None
    for u in range(len(adj)):
        if d[u] == ecc and (far is None or len(adj[u]) < len(adj[far])):
            far = u
    return far


def _root(m, adj):
    return (m.outputs[0] >> 1) if m.outputs else len(adj) - 1


def _start_root(m, adj, s, e):
    """start at the module root (top gate); end = farthest node from the root (min degree, first id)."""
    r = _root(m, adj)
    return r, _far(adj, _bfs(adj, r))


GENERATORS["sloan-root"] = lambda m: O.sloan(m, start=_start_root)
GENERATORS["sloan-root-rev"] = lambda m: O.sloan(m, start=_start_root, reverse=True)


# --- round 3: swapped pseudo-diameter ends, Sloan's other weight setting ---
GENERATORS["sloan-swap"] = lambda m: O.sloan(m, start=lambda m, adj, s, e: (e, s))
GENERATORS["rev-sloan-swap"] = lambda m: O.sloan(m, start=lambda m, adj, s, e: (e, s), reverse=True)
GENERATORS["sloan-w21"] = lambda m: O.sloan(m, W1=2, W2=1)
GENERATORS["rev-sloan-w21"] = lambda m: O.sloan(m, W1=2, W2=1, reverse=True)


# --- round 4: reversed Sloan from both ends / several ends, chosen by total cone span (no BDD built) ---
def cone_span(m, order):
    """total cone span: sum over gates of (last - first) position of the inputs below the gate."""
    n = m.n
    rank = [0] * n
    for i, x in enumerate(order):
        rank[x] = i
    lo = rank[:] + [0] * m.G
    hi = rank[:] + [0] * m.G
    args, _ = O.graph(m)
    tot = 0
    for gi, a in enumerate(args):
        lo[n + gi] = min(lo[c] for c in a)
        hi[n + gi] = max(hi[c] for c in a)
        tot += hi[n + gi] - lo[n + gi]
    return tot


def _ends(m):
    got = {}

    def st(m_, adj, s, e):
        got.update(s=s, e=e, adj=adj)
        return s, e
    O.sloan(m, start=st)
    return got["s"], got["e"], got["adj"]


def rsloan_span(m, k=2, reverse=True):
    """Sloan numbered from each candidate bottom vertex b (end = farthest node from b), each numbering
    reversed (first-numbered input at the bottom of the BDD order); keep the order with the smallest total
    cone span (ties: first candidate). Candidates: the two pseudo-diameter ends s, e of VibeFTA's sloan, then
    (k > 2) further inputs farthest from the root (min degree, first id), up to k."""
    s, e, adj = _ends(m)
    cands = [s, e]
    if k > 2:
        d = _bfs(adj, _root(m, adj))
        rest = sorted((u for u in range(m.n) if u not in (s, e)), key=lambda u: (-d[u], len(adj[u]), u))
        cands += rest[:k - 2]
    best = None
    for b in cands[:k]:
        if b == s:
            o = O.sloan(m, reverse=reverse)
        elif b == e:
            o = O.sloan(m, start=lambda m_, a_, s_, e_: (e_, s_), reverse=reverse)
        else:
            o = O.sloan(m, start=lambda m_, a_, s_, e_, b=b: (b, _far(a_, _bfs(a_, b))), reverse=reverse)
        c = cone_span(m, o)
        if best is None or c < best[0]:
            best = (c, o)
    return best[1]


GENERATORS["rsloan-span2"] = lambda m: rsloan_span(m, 2)
GENERATORS["rsloan-span6"] = lambda m: rsloan_span(m, 6)

GENERATORS["sloan-span6"] = lambda m: rsloan_span(m, 6, reverse=False)
GENERATORS["rsloan-span12"] = lambda m: rsloan_span(m, 12)


# --- round 6: fitted per-variable score, leave one set out (fitted.py) ---
_SETS = None


def _set_of(key):
    global _SETS
    if _SETS is None:
        import common as C
        df = C.load_table()
        _SETS = dict(zip(df.index, df["set"]))
    return _SETS[key]


GENERATORS["dfs-score"] = lambda m: __import__("fitted").dfs_score(m, _set_of(m.key))


# --- round 7: DCSH-like reference (Lousberg et al. 2020): Sloan orders and their reverses, smallest WES(1) ---
def wes1(m, order):
    n = m.n
    args, _ = O.graph(m)
    lvl = [0] * n
    for i, x in enumerate(order):
        lvl[x] = n - i
    lo = lvl[:] + [0] * m.G
    hi = lvl[:] + [0] * m.G
    tot = 0.0
    for gi, a in enumerate(args):
        lo[n + gi] = min(lo[c] for c in a)
        hi[n + gi] = max(hi[c] for c in a)
        tot += (2 * hi[n + gi] / n) * ((hi[n + gi] - lo[n + gi] + 1) / n)
    return tot / max(1, m.G)


def dcsh_wes(m, four=True):
    os_ = [m.horders["sloan"], GENERATORS["rev-sloan"](m)]
    if four:
        os_ += [GENERATORS["sloan-swap"](m), GENERATORS["rev-sloan-swap"](m)]
    w = [wes1(m, o) for o in os_]
    return os_[w.index(min(w))]


GENERATORS["dcsh-wes2"] = lambda m: dcsh_wes(m, False)
GENERATORS["dcsh-wes4"] = lambda m: dcsh_wes(m, True)
