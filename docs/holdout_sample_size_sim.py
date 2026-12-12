"""Sample-size simulation for docs/holdout_preregistration.md, section 8 (run from the repo root, offline, $0).

Resamples the 20 discovery papers (v0.4 runs: discovery_B1_x3_regold + discovery_B1_x3_batch2; v0.5 runs:
discovery_v05_D1D4D5_x3), all scored on gold/discovery_v05/, Methods-answerable fields of the 10 v0.4 labels.
Needs the git-ignored results/ folders.
"""
import json, sys, random, statistics as st
from pathlib import Path
from collections import defaultdict
sys.path.insert(0, "src")
from study_audit import pilot_run as P
LF = P.LABEL_FIELDS; R = Path("results")
G4 = P.load_gold(Path("gold/discovery_v04")); G5 = P.load_gold(Path("gold/discovery_v05"))
def per(dirs):
    pp = defaultdict(lambda: [0, 0])
    for d in dirs:
        for p in Path(d).glob("*_run*.json"):
            k = p.stem.rsplit("_run", 1)[0]
            if k not in G5: continue
            a = json.loads(p.read_text())["audit"]; loc = G4[k].get("label_evidence_location") or {}
            for f in LF:
                if loc.get(f, "methods") != "methods": continue
                pp[k][0] += a.get(f) == G5[k]["labels"][f]; pp[k][1] += 1
    return pp
a4 = per([R/"discovery_v04/discovery_B1_x3_regold", R/"discovery_v04/discovery_B1_x3_batch2"])
a5 = per([R/"discovery_v05/discovery_v05_D1D4D5_x3"])
keys = sorted(a5)
random.seed(1)
def sim(n, B=4000, shift=0.0):
    accs, diffs = [], []
    for _ in range(B):
        s = [random.choice(keys) for _ in range(n)]
        den = sum(a5[k][1] for k in s)
        acc = sum(a5[k][0] for k in s) / den
        d = (sum(a5[k][0] for k in s) - sum(a4[k][0] for k in s)) / den
        accs.append(acc); diffs.append(d)
    return accs, diffs
obs = (sum(a5[k][0] for k in keys) - sum(a4[k][0] for k in keys)) / sum(a5[k][1] for k in keys)
print(f"observed discovery diff v0.5-v0.4: {obs*100:+.1f} pp")
for n in (20, 30, 40):
    accs, diffs = sim(n)
    sa, sd = st.pstdev(accs) * 100, st.pstdev(diffs) * 100
    centred = [d - obs for d in diffs]     # what the estimate looks like if the true diff were 0
    p_false_fail = sum(c < -0.02 for c in centred) / len(centred)
    p_fail_at_obs = sum(d < -0.02 for d in diffs) / len(diffs)
    p_sig = sum(d - 1.96 * sd / 100 > 0 for d in diffs) / len(diffs)
    print(f"n={n}: acc CI ±{1.96*sa:.1f} pp | diff SD {sd:.1f} pp | P(rule rejects v0.5 | true diff 0)={p_false_fail:.0%} "
          f"| P(rejects | true diff {obs*100:+.1f})={p_fail_at_obs:.1%} | P(diff significant | true {obs*100:+.1f})~{p_sig:.0%}")
