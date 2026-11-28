"""Order generators on a module record (records.Mod). Inputs are refs 0..n-1, gates n..n+G-1 (children before
parents, as in the record). All generators return a permutation of 0..n-1, top variable first."""
import heapq
from collections import deque


def graph(m):
    """args per gate (refs, polarity dropped, as ModuleGraph), parents per node."""
    n, G = m.n, m.G
    args = [[l >> 1 for l in g[2]] for g in m.gates]
    par = [[] for _ in range(n + G)]
    for gi, a in enumerate(args):
        for c in a:
            par[c].append(n + gi)
    return args, par


def sloan(m, W1=1, W2=2, start=None, reverse=False, input_only_prio=None):
    """Port of core/src/pdag_order.cpp sloan() (Sloan 1986 on the undirected gate/argument graph)."""
    n, G = m.n, m.G
    N = n + G
    args, _ = graph(m)
    adj = [[] for _ in range(N)]
    for gi, a in enumerate(args):
        g = n + gi
        for c in a:
            adj[g].append(c)
            adj[c].append(g)
    for u in range(N):
        adj[u].sort()

    def bfs(s):
        d = [-1] * N
        d[s] = 0
        q = deque([s])
        while q:
            u = q.popleft()
            for w in adj[u]:
                if d[w] < 0:
                    d[w] = d[u] + 1
                    q.append(w)
        return d

    root = (m.outputs[0] >> 1) if m.outputs else N - 1
    s = e = root
    ds = bfs(s)
    for _ in range(8):
        ecc = max(ds)
        far = s
        for u in range(N):
            if ds[u] == ecc and (far == s or len(adj[u]) < len(adj[far])):
                far = u
        e = far
        de = bfs(e)
        if max(de) <= ecc:
            break
        s = e
        ds = de
    if start is not None:
        s, e = start(m, adj, s, e)
    de = bfs(e)
    INACT, PRE, ACT, POST = 0, 1, 2, 3
    status = [INACT] * N
    prio = [W1 * (de[u] if de[u] >= 0 else 0) - W2 * (len(adj[u]) + 1) for u in range(N)]
    if input_only_prio is not None:
        for u in range(n):
            prio[u] += input_only_prio(u)
    pq = []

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
            while numbered[u] or status[u] != INACT:
                u += 1
            status[u] = PRE
            push(u)
            continue
        p, i = heapq.heappop(pq)
        if numbered[i] or -p != prio[i]:
            continue
        if status[i] == PRE:
            for j in adj[i]:
                if numbered[j]:
                    continue
                prio[j] += W2
                if status[j] == INACT:
                    status[j] = PRE
                push(j)
        numbered[i] = True
        status[i] = POST
        count += 1
        if i < n:
            out.append(i)
        for j in adj[i]:
            if status[j] != PRE:
                continue
            status[j] = ACT
            prio[j] += W2
            push(j)
            for mm in adj[j]:
                if numbered[mm]:
                    continue
                prio[mm] += W2
                if status[mm] == INACT:
                    status[mm] = PRE
                push(mm)
    return out[::-1] if reverse else out
