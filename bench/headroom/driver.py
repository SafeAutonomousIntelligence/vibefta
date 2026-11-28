#!/usr/bin/env python3
"""Order-headroom experiment driver (runs inside the fta-headroom image, see run.sh).

Selection: per tree the largest ok module of fta's last compile attempt plus the failed modules of
the last attempt and of the full-budget attempts 2/3 (headroom --largest circuit --failed),
identical modules de-duplicated.  Each module is split into independent single-threaded steps
(headroom --phase), so a step killed by the machine (shared Docker VM, OOM) is simply retried:

  static:K   portfolio order K (only for distinct orders), reordering off
  sift:K     after all static steps: rebuild the best static order K and sift (+symm, +group)
  dyn:K      only if every static order hit a cap: dynamic-sifting build from order K, then sift
  rand:R     random order R (seeded), dynamic-sifting build, then sift   (R = 0..RESTARTS-1)

Memory safety: a step starts only while the VM's MemAvailable >= START_FREE_GB, steps run with
oom_score_adj 1000 (an OOM kill hits them first) and with headroom's --min-free-mb guard; a killed
step is re-queued (MAX_RETRIES).  Finished steps are kept in OUT/steps/, so a restarted driver
resumes.  Writes RESULTS (results.tsv), orders.tsv (best order per module) and OUT/steps/*.log.

usage: driver.py JOBS [headroom options...]
env: RESTARTS (5), START_FREE_GB (1.0), OUT (out), RESULTS (results.tsv),
     ONLY_CAPPED=<results.tsv> (only modules whose static orders all hit the caps there)
"""
import os
import subprocess
import sys
import time

os.chdir(os.path.dirname(os.path.abspath(__file__)))
SEL = ["--largest", "circuit", "--failed"]
OUT = os.environ.get("OUT", "out")
RESULTS = os.environ.get("RESULTS", "results.tsv")
RESTARTS = int(os.environ.get("RESTARTS", "5"))
START_FREE_GB = float(os.environ.get("START_FREE_GB", "1.0"))
MAX_RETRIES = int(os.environ.get("MAX_RETRIES", "10"))
HEADER = ("tree\tpass\tmodule\tinputs\tgates\tfta_status\tfta_chosen\tfta_circuit\tcudd_order0\t"
          "cudd_order1\tcudd_order2\tbest_size\tbest_method\theadroom\tseconds\tchosen_minus_fta\tnotes\n")
KINDS = ["static", "sift", "dyn", "rand"]


def mem_available_gb():
    for line in open("/proc/meminfo"):
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) / 1024 / 1024
    return 0.0


def oom_first():
    try:
        with open("/proc/self/oom_score_adj", "w") as f:
            f.write("1000\n")
    except OSError:
        pass


def phase_key(ph):
    kind, k = ph.split(":")
    return (KINDS.index(kind), int(k))


class Module:
    def __init__(self, line):
        f, p, m, n, g, status, chosen, circ, canon, dup = line.split("\t")
        self.file, self.p, self.m = f, p, m
        self.tree = os.path.basename(f)[:-4]
        self.n, self.g, self.status, self.chosen, self.circuit = int(n), int(g), status, int(chosen), int(circ)
        self.canon = [int(x) for x in canon.split(",")] if canon != "-" else []
        self.dup = dup
        self.results = {}  # phase -> (size or None, method, secs, why)
        self.pending = set()
        self.kills = 0
        self.key = (self.tree, self.p, self.m)
        self.stem = f"{OUT}/steps/{self.tree}.p{self.p}.m{self.m}"

    def statics(self):
        return [f"static:{k}" for k in sorted(set(self.canon))]

    def follow_up(self):
        """Steps that become runnable once all static steps are done."""
        ok = [(self.results[s][0], int(s.split(":")[1])) for s in self.statics() if self.results[s][0] is not None]
        if ok:
            return [f"sift:{min(ok)[1]}"]
        return [f"dyn:{k}" for k in sorted(set(self.canon))]

    def row(self):
        stat = [self.results.get(f"static:{self.canon[k]}", (None, "-", 0.0, "missing")) for k in range(len(self.canon))]
        cells = [("-" if k >= len(stat) else str(stat[k][0]) if stat[k][0] is not None else "limit") for k in range(3)]
        ok_static = [s[0] for s in stat if s[0] is not None]
        min_static = min(ok_static) if ok_static else None
        best, method = None, "-"
        for ph in sorted(self.results, key=phase_key):
            size, meth = self.results[ph][0], self.results[ph][1]
            if size is not None and (best is None or size < best):
                best, method = size, meth
        headroom = "limit" if best is None else "inf" if min_static is None else f"{min_static / best:.3f}"
        secs = sum(r[2] for r in self.results.values())
        diff = "-"
        if self.status == "ok" and self.chosen < len(stat) and stat[self.chosen][0] is not None:
            diff = str(stat[self.chosen][0] - self.circuit)
        notes = [] if self.dup == "-" else [self.dup]
        notes += [f"o{k}:{stat[k][3]}" for k in range(len(stat)) if stat[k][0] is None]
        notes += [f"{ph}:{self.results[ph][3]}" for ph in sorted(self.results, key=phase_key)
                  if not ph.startswith("static") and self.results[ph][0] is None]
        if self.kills:
            notes.append(f"oom_retries:{self.kills}")
        return "\t".join(map(str, [
            self.tree, self.p, self.m, self.n, self.g, self.status, self.chosen, self.circuit, *cells,
            best if best is not None else "limit", method, headroom, f"{secs:.1f}", diff,
            ",".join(notes) or "-"])) + "\n"


def read_step(path):
    try:
        for line in open(path):
            c = line.rstrip("\n").split("\t")
            if c[0] == "PHASE":
                return (None if c[5] == "limit" else int(c[5]), c[6], float(c[7]), c[8])
    except OSError:
        pass
    return None


def main():
    jobs_max = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    extra = sys.argv[2:]
    os.makedirs(f"{OUT}/steps", exist_ok=True)
    with open(f"{OUT}/max_jobs", "w") as f:
        f.write(f"{jobs_max}\n")
    files = sorted("dumps/" + x for x in os.listdir("dumps") if x.endswith(".txt"))
    out = subprocess.run(["bin/headroom", "--list", *SEL, *files], capture_output=True, text=True, check=True)
    mods = [Module(l) for l in out.stdout.splitlines()]
    if os.environ.get("ONLY_CAPPED"):  # re-run only modules whose static orders all hit the caps
        capped = set()
        for line in open(os.environ["ONLY_CAPPED"]):
            c = line.rstrip("\n").split("\t")
            if c[0] != "tree" and all(x in ("limit", "-") for x in c[8:11]):
                capped.add((c[0], c[1], c[2]))
        mods = [md for md in mods if md.key in capped]
    running, retries, last_start, written = {}, {}, 0.0, set()
    t0 = time.time()

    def add(md, ph):
        r = read_step(f"{md.stem}.{ph}.txt")  # resume: reuse finished steps
        if r is not None:
            md.results[ph] = r
        else:
            md.pending.add(ph)

    def advance(md):
        if all(s in md.results for s in md.statics()):
            for ph in md.follow_up():
                if ph not in md.results and ph not in md.pending and (md.key, ph) not in running:
                    add(md, ph)
        busy = any(k[0] == md.key for k in running)
        if not md.pending and not busy and md.key not in written:
            with open(f"{OUT}/{md.tree}.p{md.p}.m{md.m}.tsv", "w") as f:
                f.write(md.row())
            written.add(md.key)

    for md in mods:
        for ph in md.statics() + [f"rand:{r}" for r in range(RESTARTS)]:
            add(md, ph)
        advance(md)
    print(f"driver: {len(mods)} modules, {sum(len(m.pending) for m in mods)} steps queued, "
          f"options {extra}, restarts {RESTARTS}", flush=True)
    while True:
        try:
            jobs_max = int(open(f"{OUT}/max_jobs").read().strip())
        except (OSError, ValueError):
            pass
        for (key, ph), (proc, fh, md) in list(running.items()):
            if proc.poll() is None:
                continue
            fh.close()
            del running[(key, ph)]
            r = read_step(f"{md.stem}.{ph}.txt")
            if r is None or (r[0] is None and r[3] == "vmmem"):
                retries[(key, ph)] = retries.get((key, ph), 0) + 1
                md.kills += 1
                why = "killed" if r is None else "memory guard"
                if retries[(key, ph)] <= MAX_RETRIES:
                    md.pending.add(ph)
                    last_start = time.time() + 45  # let the VM recover
                    print(f"driver: {time.time() - t0:7.0f}s retry {key} {ph} ({why}, rc={proc.returncode})", flush=True)
                    continue
                r = (None, "-", 0.0, "killed")
            md.results[ph] = r
            print(f"driver: {time.time() - t0:7.0f}s done {key} {ph} -> "
                  f"{r[0] if r[0] is not None else 'limit(' + r[3] + ')'} {r[1]} {r[2]:.0f}s", flush=True)
            advance(md)
        while len(running) < jobs_max and time.time() - last_start > 5 and mem_available_gb() >= START_FREE_GB:
            # largest modules first; static steps before the others
            items = sorted(((-md.g, phase_key(ph), md.key, ph, md) for md in mods for ph in md.pending),
                           key=lambda x: x[:4])
            if not items:
                break
            ph, md = items[0][3], items[0][4]
            md.pending.discard(ph)
            last_start = time.time()
            cmd = ["bin/headroom", "--no-header", *SEL, "--pass", md.p, "--module", md.m, "--phase", ph,
                   "--orders", f"{md.stem}.{ph}.orders", *extra, md.file]
            if os.path.exists(f"{md.stem}.{ph}.orders"):
                os.remove(f"{md.stem}.{ph}.orders")
            fh = open(f"{md.stem}.{ph}.txt", "w")
            proc = subprocess.Popen(cmd, preexec_fn=oom_first, stdout=fh, stderr=open(f"{md.stem}.{ph}.log", "w"))
            running[(md.key, ph)] = (proc, fh, md)
        if not running and not any(md.pending for md in mods):
            break
        time.sleep(1)
    rows = sorted(md.row() for md in mods)
    with open(RESULTS, "w") as f:
        f.write(HEADER)
        f.writelines(rows)
    best_orders = []
    for md in mods:
        best = None
        for ph in md.results:
            try:
                for line in open(f"{md.stem}.{ph}.orders"):
                    c = line.rstrip("\n").split("\t")
                    if best is None or int(c[3]) < int(best[3]):
                        best = c
            except OSError:
                pass
        if best:
            best_orders.append("\t".join(best) + "\n")
    with open(RESULTS.replace("results", "orders"), "w") as f:
        f.write("tree\tpass\tmodule\tbest_size\tbest_method\torder_top_first\n")
        f.writelines(sorted(best_orders))
    print(f"driver: wrote {RESULTS} ({len(rows)} rows) after {time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
