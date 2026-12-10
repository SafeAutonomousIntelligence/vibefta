#!/usr/bin/env python3
"""Machine-time estimate of the rerun (research/rerun_plan.md), from the records of the final run 2026-11-25..27
(server, the same 8 slots, 60 s, 6 GB; parts a, b, c). There, the time span of each part was the sum of the
wall times of its jobs / 8 within 0.6 % (a 7.25 h vs 7.30 h, b 14.57 h vs 14.66 h, c 25.11 h vs 25.25 h), so
wall hours = sum of the per-job wall seconds / slots.

usage: rerun_estimate.py OLD_FINAL_SRV_DIR [--acts bench/samples/final-b-acts.json]

Per configuration of the main part, the per-tree wall time (mean over the 3 repetitions of the old run) of a
stand-in configuration:
  V (configuration U, new binary)      <- V3-U (part a)
  A-P9, A-P6, A-P7, A-P8, A-pre         <- the same switch in part b (switched off from V2 p0, not from U)
  O-<order> (6 single orders), S-topo   <- A-race (part b: --var-order force, no race)
  competitors                           <- the same configuration (part c); scram-size <- scram (repetition 1)
Ablation tree lists: the old lists (final-b-acts.json): acting trees 3 repetitions, verification trees 1.
CCF-expanded trees: VibeFTA and SCRAM/SCRAM-CPP as on the original tree; the tools that could not run the
originals (PRAXIS x2, Storm, Coyan x2, XFTA) are charged the full 60 s (upper bound).
Fresh trees: per configuration, the mean per-tree wall of the original family they are drawn from.
Check part (the 98 trees): timeouts in the old run are charged the new limit; memory kills at 6 GB are charged
(their wall) x (new memory / 6 GB), capped at the limit (memory grows about linearly with time on these trees,
a guess); solved: their wall.
"""
import argparse
import collections
import csv
import glob
import json
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ORDERS = ["rsloan-span", "dfs", "sloan", "dfs-shared-first", "force", "force-span"]
COMP = ["scram", "scram-cpp", "praxis", "praxis-best", "storm-t", "coyan", "coyan-d4", "xfta"]
NEW_APPLICABLE = ["praxis", "praxis-best", "storm-t", "coyan", "coyan-d4", "xfta"]
FRESH_FAMILY = {  # fresh family -> original family (tree id prefix)
    "fresh-ncsu": "ncsu-plain", "fresh-ncsu-ccf": "ncsu-ccf", "fresh-openpra-c1": "openpra-c1",
    "fresh-openpra-c7": "openpra-c7", "fresh-openpra-2to100k": "openpra-2to100k", "fresh-openpra-voter": "openpra-voter",
    "fresh-openpra-ccf": "openpra-ccf", "fresh-robotics-S": "robotics-S", "fresh-robotics-M": "robotics-M",
    "fresh-robotics-L": "robotics-L", "fresh-robotics-XL": "robotics-XL",
    "ccfx-fresh-ncsu-ccf": "ccfx:ncsu-ccf", "ccfx-fresh-openpra-ccf": "ccfx:openpra-ccf"}


def family(tid):
    f = tid.split("/")[0]
    if f == "ncsu":
        return "ncsu-ccf" if tid.split("/")[1].startswith("ccf") else "ncsu-plain"
    return f


def load(d):
    W = collections.defaultdict(lambda: collections.defaultdict(list))  # config -> tree -> walls
    S = collections.defaultdict(dict)  # config -> tree -> [statuses]
    for part in ("a", "b", "c"):
        for f in glob.glob(os.path.join(d, part, "*.jsonl")):
            n = os.path.basename(f)[:-6]
            if n in ("warmup", "filler", "startup", "invocations", "infra", "adaptive-skipped"):
                continue
            key = n if not (part == "b" and n == "V2") else "V2b"
            for l in open(f):
                try:
                    r = json.loads(l)
                except ValueError:
                    continue
                W[key][r["tree"]].append(r["wall_s"])
                S[key].setdefault(r["tree"], []).append(r["status"])
    M = {c: {t: sum(v) / len(v) for t, v in tv.items()} for c, tv in W.items()}
    return M, S


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("old")
    ap.add_argument("--acts", default=os.path.join(ROOT, "bench/samples/final-b-acts.json"))
    ap.add_argument("--slots", type=int, default=8)
    ap.add_argument("--reps", type=int, default=3)
    ap.add_argument("--only98", default="")
    a = ap.parse_args()
    M, S = load(a.old)
    acts = json.load(open(a.acts))
    orig = []
    for c in ("core", "wang200", "ncsu", "openpra", "robotics"):
        rows = list(csv.reader((l for l in open(os.path.join(ROOT, "bench/samples/final-%s.tsv" % c))
                                if not l.startswith("#")), delimiter="\t"))
        orig += [r[0] for r in rows[1:]]
    proxy = {"V": "V3-U", "A-P9": "A-P9", "A-P6": "A-P6", "A-P7": "A-P7", "A-P8": "A-P8", "A-pre": "A-pre",
             "S-topo": "A-race"}
    proxy.update({"O-" + o: "A-race" for o in ORDERS})
    proxy.update({c: c for c in COMP})
    proxy["scram-size"] = "scram"
    cfgs = list(proxy)

    def reps_of(cfg, tid):
        if cfg == "scram-size":
            return 1
        if cfg in acts["acts"]:
            universe = set(acts.get("universe", []))
            base = tid if tid in universe or not tid.startswith("ccfx-") else tid[5:]
            if base in acts["acts"][cfg]:
                return a.reps
            return 1 if base in acts["verify"][cfg] else 0
        return a.reps

    def cost(cfg, tid):
        """mean wall (s) of one job, or None if not applicable"""
        p = proxy[cfg]
        if tid.startswith("ccfx-") and not tid.startswith("ccfx-fresh"):
            base = tid[5:]
            if cfg in NEW_APPLICABLE:
                return 60.0
            return M[p].get(base)
        return M[p].get(tid)

    tot = collections.Counter()
    jobs = collections.Counter()
    per_set = collections.defaultdict(float)
    fam_mean = collections.defaultdict(dict)  # (cfg, family) -> mean cost per tree incl. reps
    ccfx_ids = [r["id"] for r in json.load(open(os.path.join(ROOT, "bench/samples/rerun-ccfx.instances.json")))]
    for tid in orig + ccfx_ids:
        for cfg in cfgs:
            c = cost(cfg, tid)
            if c is None:
                continue
            k = reps_of(cfg, tid)
            tot[cfg] += c * k
            jobs[cfg] += k
            per_set["ccfx" if tid.startswith("ccfx-") else "original"] += c * k
            fam = ("ccfx:" + family(tid[5:])) if tid.startswith("ccfx-") else family(tid)
            fam_mean[(cfg, fam)].setdefault(tid, c * k)
    fresh_path = os.path.join(ROOT, "bench/samples/rerun-fresh.instances.json")
    nfresh = 0
    if os.path.exists(fresh_path):
        for i in json.load(open(fresh_path)):
            nfresh += 1
            fam = FRESH_FAMILY[i["family"]]
            for cfg in cfgs:
                v = fam_mean.get((cfg, fam))
                if not v:
                    continue
                # ablations: every fresh tree runs every switch in all repetitions (no act lists)
                m = sum(v.values()) / len(v)
                if cfg in acts["acts"]:
                    m = sum(M[proxy[cfg]].get(t[5:] if t.startswith("ccfx-") else t, 60.0) for t in v) / len(v) * a.reps
                tot[cfg] += m
                jobs[cfg] += 1 if cfg == "scram-size" else a.reps
                per_set["fresh"] += m
    allh = sum(tot.values()) / 3600 / a.slots
    print("main part: %d original + %d ccfx + %d fresh trees, %d configurations, %d jobs" % (
        len(orig), len(ccfx_ids), nfresh, len(cfgs), sum(jobs.values())))
    for cfg in cfgs:
        print("  %-20s jobs %6d  slot-h %7.1f  wall-h %5.2f" % (cfg, jobs[cfg], tot[cfg] / 3600, tot[cfg] / 3600 / a.slots))
    for k, v in per_set.items():
        print("  set %-10s wall-h %.1f" % (k, v / 3600 / a.slots))
    print("main part total: %.1f wall hours (%.2f days) at %d slots" % (allh, allh / 24, a.slots))
    if a.only98:
        ids = [l.strip() for l in open(a.only98) if l.strip() and not l.startswith("#")]
        ccf_orig = {t[5:] for t in ids if t.startswith("ccfx-")}
        print("\ncheck part (%d trees, 1 repetition):" % len(ids))
        for lim in (900, 1200, 1800):
            for mem in (32,):
                line = []
                totc = 0
                for c in ("scram", "scram-cpp", "praxis-best", "xfta", "storm-t", "coyan-d4"):
                    s = 0
                    for t in ids:
                        scr = c in ("scram", "scram-cpp")
                        if t.startswith("ccfx-"):  # expanded model: only the tools without CCF support, charged the limit
                            s += 0 if scr else lim
                            continue
                        if t in ccf_orig and not scr:
                            continue  # n/a on the CCF original
                        st = S[c].get(t)
                        if st is None or not M[c].get(t):
                            s += lim
                            continue
                        w = M[c][t]
                        if all(x == "timeout" for x in st):
                            s += lim
                        elif "memory" in st:
                            s += min(lim, w * mem / 6.0)
                        else:
                            s += min(lim, w * 3)
                    line.append("%s %.1f h" % (c, s / 3600))
                    totc += s
                print("  limit %d s, %d GB: slot hours per tool: %s" % (lim, mem, "; ".join(line)))


if __name__ == "__main__":
    main()
