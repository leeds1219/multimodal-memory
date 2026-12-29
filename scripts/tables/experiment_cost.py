"""What one experiment of the loop costs, from the stored loops: per verdict, the number of rollouts it stood on and
the steps each rollout played after the restart point (the rollout's steps minus the step it started from), against
the steps of a whole episode of the task. Usage: experiment_cost.py <glob of loop.json> [<glob> ...]"""
import glob
import json
import statistics as st
import sys
from pathlib import Path


def steps(ep: str):
    f = Path(ep) / "result.json"
    try:
        r = json.loads(f.read_text())
        return r.get("steps")
    except Exception:
        return None


rows, per_v = [], {}
for pat in sys.argv[1:]:
    for f in glob.glob(pat):
        try:
            d = json.loads(Path(f).read_text())
        except Exception:
            continue
        for e in d.get("experiments") or []:
            v = e.get("verdict")
            if v not in ("Supported", "Unclear", "Refuted"):
                continue
            ro = [r for r in (e.get("rollouts") or []) + (e.get("other_side_rollouts") or []) if isinstance(r, dict) and r.get("episode")]
            s0 = e.get("start_step") if e.get("start_step") is not None else (e.get("failure_point") or {}).get("checkpoint_step")
            s0 = int(s0) if isinstance(s0, (int, float, str)) and str(s0).isdigit() else s0
            played = [s - s0 for s in (steps(r["episode"]) for r in ro) if s is not None and isinstance(s0, (int, float)) and s >= s0]
            if not ro or not played:
                continue
            rows.append((v, len(ro), played, s0))
            per_v.setdefault(v, []).append((len(ro), sum(played)))
if not rows:
    sys.exit("no experiments read")
allp = [p for _, _, pl, _ in rows for p in pl]
print(f"experiments with a verdict: {len(rows)}; rollouts: {sum(n for _, n, _, _ in rows)}")
print(f"steps one rollout played after the restart point: median {st.median(allp):.0f}, quartiles {st.quantiles(allp, n=4)[0]:.0f} to {st.quantiles(allp, n=4)[2]:.0f}")
print(f"steps before the restart point (what a retry from the start would replay each time): median {st.median(s for _, _, _, s in rows):.0f}")
print("| verdict | experiments | rollouts per experiment (median) | steps per experiment, all rollouts (median) |\n|---|---|---|---|")
for v, xs in sorted(per_v.items()):
    print(f"| {v} | {len(xs)} | {st.median(n for n, _ in xs):g} | {st.median(s for _, s in xs):.0f} |")
