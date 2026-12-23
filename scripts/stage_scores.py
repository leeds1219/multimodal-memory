"""Stage-wise score of episodes on the 67 tasks, and whether a mining condition came up (12-19, WORLDS_1216.md run 3).

Stages: the items of the task's fixed chain (configs/suites/optimus1/craft_graphs.json, "fixed"), in order. A stage
counts when the episode ever held the item (the chain's needed numbers are upper bounds: a stone shovel is made
from 3 logs where the chain says 5), the last one when the task succeeded. Score = stages reached / stages x 100.
Mining turns without a gain: turns with a pickaxe in hand that held attack for at least half of 20 or more steps and
changed nothing in the inventory; the longest run of them in a row is the sign that mining gave nothing.

    python scripts/stage_scores.py <label>=<episode dir or glob> ... [--json out.json]
"""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "domains" / "minecraft"))
import episode_log as EL  # noqa: E402

GRAPHS = json.loads((ROOT / "configs/suites/optimus1/craft_graphs.json").read_text())


def stages(target: str) -> list:
    """[(item, needed)] of the fixed chain."""
    return [({"logs": "log", "coals": "coal"}.get(m.group(1), m.group(1)), int(m.group(2)))
            for m in re.finditer(r"^\d+\. (\w+): need (\d+)", GRAPHS[target]["fixed"], re.M)]


def episode(ep: Path) -> dict:
    res = json.loads((ep / "result.json").read_text())
    target = max(GRAPHS, key=lambda k: (k.replace("_", " ") in res.get("instruction", "").lower(), len(k)))
    st = stages(target)
    ts = EL.turns_of(ep)
    held = EL._held(ep, ts)
    ever = {i for inv in held for i, n in inv.items() if n}
    got = [any(EL._is(i, s) or (s == "coal" and i == "charcoal") for i in ever) for s, _ in st[:-1]] + [bool(res.get("success"))]
    hs = EL._hands(ep)
    run = best = total = 0
    for t, inv, prev in zip(ts, held, [{}] + held[:-1]):
        eff = t.get("effect", "")
        m = re.search(r"attack held (\d+)%", eff)
        mining = "pickaxe" in EL._hand(hs, t["t0"], t["t1"]) and m and int(m.group(1)) >= 50 and t["t1"] - t["t0"] >= 20
        if mining and "inventory change none" in eff:
            run += 1
            total += 1
            best = max(best, run)
        elif mining:
            run = 0
    return {"task": res["task"], "target": target, "success": bool(res.get("success")), "steps": res.get("steps"),
            "cost": res.get("cost_usd"), "stages": len(st), "reached": sum(got), "score": round(100 * sum(got) / len(st)),
            "first_missing": next((s for (s, _), g in zip(st, got) if not g), ""), "mining_no_gain": total, "longest_run": best}


def main() -> int:
    args = [a for a in sys.argv[1:] if "=" in a]
    out = {}
    for a in args:
        label, pat = a.split("=", 1)
        eps = sorted(Path(p).parent for p in glob.glob(pat + "/result.json")) or sorted(Path(p).parent for p in glob.glob(pat + "/*/*/result.json"))
        rows = [episode(e) for e in eps if "crash" not in e.name]
        out[label] = rows
        print(f"== {label}: {len(rows)} episodes, mean score {sum(r['score'] for r in rows) / max(1, len(rows)):.0f}/100, "
              f"success {sum(r['success'] for r in rows)}/{len(rows)}, ${sum(r['cost'] or 0 for r in rows):.2f}")
        for r in rows:
            print(f"  {r['task']:12s} {r['target']:16s} {r['reached']}/{r['stages']} = {r['score']:3d}  success {int(r['success'])}  steps {r['steps']:5d}  "
                  f"stops at {r['first_missing'] or '-':15s} mining turns without a gain {r['mining_no_gain']:3d} (longest run {r['longest_run']})")
    if "--json" in sys.argv:
        Path(sys.argv[sys.argv.index("--json") + 1]).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
