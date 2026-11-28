"""Dominator tree of a module graph (single root = first output; extra outputs hang from a virtual root)."""
import orders as O


def dominators(m):
    """idom[v] for every node (gates and inputs); the root's idom is -1. Nodes: inputs 0..n-1, gates n..N-1.
    Gates are listed children before parents, so N-1 .. n is a topological order from the top."""
    n, G = m.n, m.G
    N = n + G
    args, par = O.graph(m)
    outs = [o >> 1 for o in m.outputs]
    VR = N  # virtual root above all outputs
    idom = [None] * (N + 1)
    depth = [0] * (N + 1)
    idom[VR] = -1
    preds = [list(p) for p in par] + [[]]
    for o in outs:
        preds[o].append(VR)
    # topological order from the top: virtual root, gates from last to first, then inputs
    topo = [VR] + list(range(N - 1, n - 1, -1)) + list(range(n))

    def inter(a, b):
        while a != b:
            if depth[a] > depth[b]:
                a = idom[a]
            elif depth[b] > depth[a]:
                b = idom[b]
            else:
                a, b = idom[a], idom[b]
        return a

    for v in topo[1:]:
        ps = [p for p in preds[v] if idom[p] is not None]
        if not ps:
            idom[v] = VR
            depth[v] = 1
            continue
        d = ps[0]
        for p in ps[1:]:
            d = inter(d, p)
        idom[v] = d
        depth[v] = depth[d] + 1
    return idom, depth, VR


def cones(m):
    n = m.n
    args, _ = O.graph(m)
    cone = [frozenset([i]) for i in range(n)]
    for a in args:
        s = set()
        for c in a:
            s |= cone[c]
        cone.append(frozenset(s))
    return cone
