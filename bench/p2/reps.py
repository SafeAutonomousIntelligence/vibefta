import json, subprocess, sys
trees = sys.argv[1].split(",")
bins = ["p2a", "c2only", "d2only", "p2acd"]
rows = {l.split("\t")[0]: l.rstrip("\n").split("\t")[-1] for l in open("bench/samples/phase2-dev.tsv") if not l.startswith("#")}
out = open(f"bench/results/p2-runs/reps-{sys.argv[2]}.jsonl", "a")
for rep in range(int(sys.argv[3])):
    for t in trees:
        for j in range(len(bins)):
            b = bins[(rep + j) % len(bins)]
            p = subprocess.run([f"bench/p2/bin/{b}", "analyze", "/work/" + rows[t], "--mission", "1"], capture_output=True, text=True, timeout=120)
            i = p.stdout.find("{")
            d = json.loads(p.stdout[i:]) if i >= 0 else {}
            tm = d.get("timingMs", {}); st = d.get("stats", {})
            out.write(json.dumps({"tree": t, "bin": b, "rep": rep, "ms": tm.get("analysis"), "peak": st.get("bddPeakNodes"), "nodes": st.get("bddNodesCreated")}) + "\n"); out.flush()
