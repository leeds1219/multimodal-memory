"""Where do the episodes that did not finish stop? Evaluation-only labels from each turn's thought and command:
  never saw : no thought names the target ore
  saw, no strike : the ore is named, but no turn struck it while the thought says it is in front / aimed at
  struck, nothing : at least one such strike turn (attack key or a steve 'mine' command), and the ore never gained
Strike turns are counted per episode. Groups: the transfer conditions of score.py.
Output: run_data/state/bottleneck/strikes.json and a markdown table."""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score import GROUPS, R, OUT  # noqa: E402

ORE = {"l1_iron_ore": "iron", "l3_gold": "gold", "l3_redstone": "redstone", "l3_diamond": "diamond"}
FRONT = r"(crosshair|aim|facing|in front|directly|right at|targeted|centered|on the (?:wall|ceiling|floor))"


def label(ep: Path, ore: str) -> tuple:
    seen = strikes = 0
    for l in open(ep / "vlm/turns.jsonl"):
        r = json.loads(l)
        th, cmd = (r.get("thought") or "").lower(), str(r.get("cmd") or "").lower()
        if re.search(rf"\b{ore}\b ?(ore)?", th) and "ore" in th:
            seen = 1
            if ("attack" in cmd or ("steve" in cmd and "mine" in cmd)) and re.search(FRONT, th):
                strikes += 1
    return ("struck, nothing" if strikes else "saw, no strike" if seen else "never saw"), strikes


def main() -> None:
    rows = []
    for claim, task, cond, globs in GROUPS:
        if claim != "transfer":
            continue
        eps = {Path(d) for g in globs for d in glob.glob(str(R / g / "*")) if "." not in Path(d).name}
        lab = []
        for ep in eps:
            try:
                res = json.loads((ep / "result.json").read_text())
            except FileNotFoundError:
                continue
            if res.get("success") is None and res.get("status") not in ("finished", "anomaly"):
                continue
            if not res.get("success") and (ep / "vlm/turns.jsonl").exists():
                lab.append(label(ep, ORE[task]))
        rows.append({"task": task, "condition": cond, "not_done": len(lab),
                     **{k: sum(1 for x in lab if x[0] == k) for k in ("never saw", "saw, no strike", "struck, nothing")},
                     "strikes": sorted(x[1] for x in lab)})
    (OUT / "strikes.json").write_text(json.dumps(rows, indent=1))
    print("| task | condition | episodes not done | never saw the ore | saw, no strike | struck it, got nothing | strike turns (median) |")
    print("|---|---|---|---|---|---|---|")
    for r in rows:
        if r["not_done"]:
            s = r["strikes"]
            print(f"| {r['task']} | {r['condition']} | {r['not_done']} | {r['never saw']} | {r['saw, no strike']} | "
                  f"{r['struck, nothing']} | {s[len(s) // 2]} |")


if __name__ == "__main__":
    main()
