"""Sample-size simulation for docs/holdout2_preregistration.md, section 8 (run from the repo root, offline, $0).

Resamples the 20 holdout-1 papers (v0.5 run holdout_v05_main, v0.4 run holdout_v04_main), scored on
gold/holdout_v05/, Methods-answerable fields of the 10 labels. Needs the git-ignored results/ folders.
"""
import json, sys, random, statistics as st
from pathlib import Path
from collections import defaultdict
sys.path.insert(0, "src")
from study_audit import pilot_run as P
LF = P.LABEL_FIELDS; R = Path("results")
G5 = P.load_gold(Path("gold/holdout_v05"))
def per(d):
    pp = defaultdict(lambda: [0, 0])
    for p in Path(d).rglob("*_run*.json"):
        k = p.stem.rsplit("_run", 1)[0]
        if k not in G5: continue
        a = json.loads(p.read_text())["audit"]; loc = G5[k].get("label_evidence_location") or {}
        for f in LF:
            if loc.get(f, "methods") != "methods": continue
            pp[k][0] += a.get(f) == G5[k]["labels"][f]; pp[k][1] += 1
    return pp
a5 = per(R/"holdout_v05/holdout_v05_main"); a4 = per(R/"holdout_v04/holdout_v04_main")
keys = sorted(a5); print(len(keys), sum(v[1] for v in a5.values()), sum(v[0] for v in a5.values()))
random.seed(1)
obs = (sum(a5[k][0] for k in keys)-sum(a4[k][0] for k in keys))/sum(a5[k][1] for k in keys)
for n in (20, 60, 100):
    accs, diffs = [], []
    for _ in range(4000):
        s=[random.choice(keys) for _ in range(n)]; den=sum(a5[k][1] for k in s)
        accs.append(sum(a5[k][0] for k in s)/den); diffs.append((sum(a5[k][0] for k in s)-sum(a4[k][0] for k in s))/den)
    sa, sd = st.pstdev(accs)*100, st.pstdev(diffs)*100
    for shift in (0.0, 0.04):
        c=[d-obs+shift for d in diffs]
        print(f"n={n} acc ±{1.96*sa:.1f} diffSD {sd:.1f} true{shift*100:+.0f}: P(d<-2pp)={sum(x<-0.02 for x in c)/len(c):.1%} P(sig>0)={sum(x-1.96*sd/100>0 for x in c)/len(c):.0%}")
