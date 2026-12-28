"""Check of loop.object_frames_max 0 (12-28): on a finished episode, every turn of work is read from its frames
(judge.acted_on_frames, calls a vision model), and the first turn that worked on a source of the item without getting it
and the last save before it are printed, next to what the latest 80 turns alone gave. Writes nothing.

    MM_HYPERPARAMS=configs/hyperparams_q25.yaml python scripts/dev/check_first_failed_turn.py <episode dir> <item>
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("MM_HYPERPARAMS", "configs/hyperparams_q25.yaml")
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402
import judge  # noqa: E402

ep, item = Path(sys.argv[1]), sys.argv[2]
dom = domains.load(None)
fr, rows, turns = dom.turn_frames(ep), dom.action_rows(ep), dom.turns(ep)
work = [t["turn"] for t in turns if dom.worked(t) and t["turn"] in fr and t["cmd"].get("type") in ("keys", "steve")]
t0 = {t["turn"]: t["t0"] for t in turns}
gain = {t["turn"] for t in turns if dom.turn_gains(t)}
saves = [x for x in dom.checkpoints(ep) if (ep / "ckpt" / f"s{x:06d}.zip").stat().st_size]
ev, a = [], time.time()
ok, thing, _ = judge.acted_on_frames(item, [(n, rows.get(n, ""), *fr[n]) for n in work], ev)
print(f"turns of work {len(work)}; on a source of {item} ({thing}): {len(ok)}; {time.time() - a:.0f} s; "
      f"calls failed {sum(e['ev'].endswith('error') for e in ev)}")
for name, seen in (("every turn", work), ("latest 80", work[-80:])):
    named = [n for n in seen if n in ok and n not in gain]
    if named:
        s = [x for x in saves if x <= t0[named[0]]]
        print(f"{name}: first failed turn T{named[0]} at step {t0[named[0]]}; last save before it {max(s) if s else None}")
print("steps of the first 12 failed turns on the thing:", [t0[n] for n in work if n in ok and n not in gain][:12])
