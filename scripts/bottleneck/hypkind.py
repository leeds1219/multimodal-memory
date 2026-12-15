"""What do the loop's hypotheses change? Each tested hypothesis's situation is labelled, evaluation-only, by whether
it names the rule's world condition (the rule spec's hit_words plus a few synonyms) or only the agent's own action,
tool, position or target. Output: run_data/state/bottleneck/hypkind.json and a markdown table."""
from __future__ import annotations

import glob
import json
import re
from pathlib import Path

import yaml

ROOT = Path("/home/rag/data/multimodal-memory")
EXTRA = {"torch_light": ["dark", "bright", "illumin"], "wet_stone": ["liquid", "moist", "fluid"]}
LOOPS = [
    ("torch_light", "old loop: revise the plan after a failure", "trackB_l0_r1"),
    ("torch_light", "current loop: hypothesis from all information, then test", "torch_nountried"),
    ("torch_light", "(reference) current loop + hand-made 'try unused items' step (it19)", "torch_it19"),
    ("torch_light", "(reference) same step only after a refutation (it21)", "torch_it21"),
    ("wet_stone", "current loop: water never in the episodes (it18)", "wet_loop_it18"),
    ("wet_stone", "current loop: one episode where water was present", "wet_loop_forced"),
    ("wet_stone", "(reference) current loop + hand-made 'try unused items' step (it19)", "wet_loop_it19"),
    ("wet_stone", "(reference) same step only after a refutation (it21)", "wet_loop_it21"),
]


def words(rule: str) -> list:
    return yaml.safe_load((ROOT / f"configs/rules/{rule}.yaml").read_text())["use"]["hit_words"] + EXTRA[rule]


def main() -> None:
    rows = []
    for rule, label, name in LOOPS:
        w = words(rule)
        n = cond = sup = 0
        for f in glob.glob(str(ROOT / f"results/ours_loop/{name}/*/loop.json")):
            for e in json.load(open(f)).get("experiments", []):
                h = e.get("hypothesis") or {}
                text = (h.get("situation", "") if isinstance(h, dict) else str(h)).lower()
                hit = any(re.search(rf"\b{x}", text) for x in w)
                n += 1
                cond += hit
                sup += hit and e.get("verdict") == "Supported"
        rows.append({"rule": rule, "loop": label, "dir": name, "hypotheses": n, "names_condition": cond,
                     "condition_supported": sup})
    (ROOT / "run_data/state/bottleneck/hypkind.json").write_text(json.dumps(rows, indent=1))
    print("| rule | loop | hypotheses tested | change a world condition | only action / tool / position | world condition Supported |")
    print("|---|---|---|---|---|---|")
    for r in rows:
        print(f"| {r['rule']} | {r['loop']} | {r['hypotheses']} | {r['names_condition']} | "
              f"{r['hypotheses'] - r['names_condition']} | {r['condition_supported']} |")


if __name__ == "__main__":
    main()
