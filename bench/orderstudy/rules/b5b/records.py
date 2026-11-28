"""Module records (FTA_DUMP_STUDY format, bench/orderstudy/README.md) of the order-study dataset: reading,
parsing into a small graph structure, writing with extra 'order' lines for ordereval."""
import gzip
import os

HERE = os.path.dirname(os.path.abspath(__file__))
MODULES = os.path.join(HERE, "data", "modules.txt.gz")


def read_records(keys=None, path=MODULES):
    """{key: record text} for the given keys (all if None)."""
    out, cur, key = {}, [], None
    with gzip.open(path, "rt") as f:
        for line in f:
            if line.startswith("key "):
                key = line.split()[1]
                cur = [line]
                continue
            cur.append(line)
            if line == "end\n":
                if keys is None or key in keys:
                    out[key] = "".join(cur)
                cur = []
    return out


class Mod:
    """n inputs (refs 0..n-1), gates (op, k, lits) with refs n.., outputs; heuristic orders."""

    def __init__(self, rec):
        self.horders = {}
        self.gates = []
        self.outputs = []
        self.inkind = []
        for line in rec.splitlines():
            t = line.split()
            if not t:
                continue
            if t[0] == "key":
                self.key = t[1]
            elif t[0] == "module":
                self.n = int(t[4])
            elif t[0] == "inkind":
                self.inkind = t[1:]
            elif t[0] == "horder":
                self.horders[t[1]] = [int(x) for x in t[2:]]
            elif t[0] == "gate":
                op, k, cnt = t[1], int(t[2]), int(t[3])
                self.gates.append((op, k, [int(x) for x in t[4:4 + cnt]]))
            elif t[0] == "output":
                self.outputs.append(int(t[1]))
        self.G = len(self.gates)


def with_orders(rec, orders, keep_horders=True):
    """Record text with 'order <label> <perm>' lines inserted before 'end' (horder lines optionally dropped)."""
    lines = rec.rstrip("\n").split("\n")
    assert lines[-1] == "end"
    body = [l for l in lines[:-1] if keep_horders or not l.startswith("horder ")]
    body += [f"order {lab} " + " ".join(map(str, p)) for lab, p in orders.items()]
    return "\n".join(body + ["end"]) + "\n"
