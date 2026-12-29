"""Judge a finished experiment again from its stored rollouts, with the code as it is now; no game is played and
nothing is written (12-29: to test a change of the reading without running the experiment again).

    MM_HYPERPARAMS=<config> python scripts/dev/rejudge.py <loop name> <episode dir the loop started from> <store> [experiment number]
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402
import ours_loop  # noqa: E402

name, ep, store = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
a = argparse.Namespace(name=name, episodes=None, domain=None, world="nolava", store=store, gpu=0, port=0, plan=True,
                       hard_won=True, success_pool=None, milestones="decide", mock=False, env=[])
dom = domains.load(None)
os.environ.setdefault("LLM_CONFIG", dom.llm_config({"world": a.world, "save_every": ours_loop.L["save_every"]}))
loop = ours_loop.Loop(a, dom, ep)
save, loop.save = loop.save, (lambda *x, **k: None)  # nothing is written
ex = loop.st["experiments"]
e = ex[int(sys.argv[4]) - 1] if len(sys.argv) > 4 else ex[-1]
fp = loop.st["failure_points"][e.get("failure_point", 0)] if isinstance(e.get("failure_point"), int) else loop.st["failure_points"][-1]
p = loop.st["timeline"][fp["part"]]
item = e["milestone"][0]
print("stored:", e.get("verdict"), "|", str(e.get("observed"))[:300])
ov = loop.outcome_verdict(item, e["rollouts"], e.get("other_side_rollouts") or [], e, (Path(fp["episode"]), p["until"]))
print("now:   ", ov["verdict"], "|", ov["observed"][:500])
for side in ("first", "other"):
    for x in ov[side]:
        print(" ", side, {k: v for k, v in x.items() if k in ("gain_turns", "work_turns_without", "gain_turns_same_command")})
