"""Chooses the tuned configuration per library from the grid run on the training trees
(docs/BDD_TRACES.md): the grid point with the smallest sum of build times over the training trees,
a failed run (timeout, memory, wrong, error) counting 120 s.
    tune.py <tuning-grid.jsonl>            -> prints the chosen runs, comma-separated
    tune.py <tuning-grid.jsonl> --table    -> markdown table of all grid points
"""
import collections
import json
import sys

PENALTY_MS = 120000.0

recs = [json.loads(l) for l in open(sys.argv[1])]
trees = sorted({r["tree"] for r in recs})
score = collections.defaultdict(float)
fails = collections.Counter()
for r in recs:
    if r["status"] == "ok":
        score[r["run"]] += r["build_ms"]
    else:
        score[r["run"]] += PENALTY_MS
        fails[r["run"]] += 1
best = {}
for run, s in score.items():
    lib = run.split(":")[0]
    if lib not in best or s < score[best[lib]]:
        best[lib] = run
if "--table" in sys.argv:
    print("| library | grid point | build sum over %d training trees | failed |" % len(trees))
    print("|---|---|---|---|")
    for run in sorted(score, key=lambda r: (r.split(":")[0], score[r])):
        print("| %s | %s%s | %.2f s | %d |" % (run.split(":")[0], run.split(":", 2)[2] if run.count(":") > 1 else "",
                                             " **(chosen)**" if best[run.split(":")[0]] == run else "",
                                             score[run] / 1000, fails[run]))
else:
    print(",".join(best[lib] for lib in sorted(best)))
