"""System 2 setups (12-15): where each condition stops, per rule. Evaluation-only (run_data/DOMAIN_SPECIFIC.md).

Columns, % of episodes: struck the rule's block and got nothing (a turn whose command strikes while its thought names
the block, before the first gain of the block's item), made the rule's tool, gained the first item, reached the
task's middle milestone, task done; and the score /100 (100 if done, else the milestone credit as in score.py).

    python s2_table.py      prints the tables, writes run_data/state/bottleneck/s2_table.json
"""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score import OUT, R, held_max  # noqa: E402

# rule: world, task, words naming the block, item(s) gained from it, tool items, milestones [(item suffix, n)]
RULES = {
    "sb_shovel_sand": ("nolava_shovelsand", "sb_sandstone", r"\bsand\b", "sand", ("_shovel",),
                       [("sand", 1), ("sand", 4), ("sandstone", 1)]),
    "mb_blade_melon": ("nolava_blademelon", "mb_melon", r"melon", "melon_slice", ("_sword", "_axe"),
                       [("melon_slice", 1), ("melon_slice", 3)]),
    "axe_log": ("nolava_axelog", "a1_chest", r"\blogs?\b|trunk|tree|wood", "_log", ("_axe",),
                [("_log", 1), ("_log", 2), ("chest", 1)]),
    "shovel_sand": ("nolava_shovelsand", "s1_sandstone", r"\bsand\b", "sand", ("_shovel",),
                    [("sand", 1), ("sand", 4), ("sandstone", 1)]),
    "blade_melon": ("nolava_blademelon", "m1_melon", r"melon", "melon_slice", ("_sword", "_axe"),
                    [("melon_slice", 1), ("melon_slice", 3)]),
    "hard_ore": ("nolava_hardore", "h1_iron_ore", r"iron ore|\bore\b", "iron_ore", ("iron_pickaxe",),
                 [("iron_ore", 1)]),
}
PREFIX = {"shovel_sand": "s3", "blade_melon": "s3"}  # run name prefix (12-15 rerun of the crafted-tool setups)
CONDS = [  # (label, results glob under results/, with {w} world and {t} task)
    ("no memory (Baseline)", "baseline_plan/{w}/s2_base_o*/{t}"),
    ("MineEvolve, learning online", "mineevolve_s2_{r}_plan/{w}/s2_me_o*/{t}"),
    ("Optimus-1 memory, learning online", "optimus1_memory_s2_{r}_plan/{w}/s2_o1m_o*/{t}"),
    ("Ours: System 2 loop, store frozen", "ours_s2_{r}_frozen_plan/{w}/s2_ours_o*/{t}"),
    ("Ours (rerun, loop decides milestones)", "ours_s3b_{r}_frozen_plan/{w}/s3b_ours_o*/{t}"),
    ("Ours + common-sense option", "ours_cs_{r}_frozen_plan/{w}/cs_{r}_o*/{t}"),
    ("true rule in the prompt (upper bound)", "ours_oracle_{r}_plan/{w}/s2_oracle_o*/{t}"),
]


def count(held: dict, item: str) -> int:
    return sum(v for k, v in held.items() if (k.endswith(item) if item.startswith("_") else k == item))


def episode(ep: Path, rule: str) -> dict | None:
    _, _, words, item, tools, chain = RULES[rule]
    try:
        res = json.loads((ep / "result.json").read_text())
    except FileNotFoundError:
        return None
    if res.get("success") is None and res.get("status") not in ("finished", "anomaly"):
        return None
    held = held_max(ep, res)
    struck_nothing = False
    f = ep / "vlm/turns.jsonl"
    if f.exists():
        for l in open(f):
            r = json.loads(l)
            ch = re.search(r"inventory change (\{.*?\})", r.get("effect") or "")
            gained = ch and any((k.endswith(item) if item.startswith("_") else k == item) and v > 0
                                for k, v in json.loads(ch.group(1)).items())
            cmd, th = str(r.get("cmd") or "").lower(), (r.get("thought") or "").lower()
            if gained:
                break
            if ("attack" in cmd or ("steve" in cmd and re.search(r"mine|dig|chop|cut|break", cmd))) and re.search(words, th):
                struck_nothing = True
    done = bool(res.get("success"))
    credit = [min(count(held, i) / n, 1) for i, n in chain]
    hands = set()
    tr = ep / "trajectory.jsonl.gz"
    if tr.exists():
        import gzip
        for l in gzip.open(tr, "rt"):
            h = json.loads(l).get("hand")
            if h:
                hands.add(str(h))
    tool = any(count(held, t) > 0 for t in tools) or any(h.endswith(t) for h in hands for t in tools)
    return {"struck_nothing": struck_nothing, "tool": tool,
            "first": count(held, item) > 0, "mid": credit[-2] >= 1 if len(chain) > 1 else None, "done": done,
            "score": 100.0 if done else 100.0 * sum(credit) / (len(chain) + 1), "cost": res.get("cost_usd") or 0}


def main() -> None:
    out = {}
    for rule, (w, t, *_rest) in RULES.items():
        x = PREFIX.get(rule, "s2")
        mid = {"axe_log": "2 logs", "shovel_sand": "4 sand", "blade_melon": "-", "hard_ore": "-", "sb_shovel_sand": "4 sand",
               "mb_blade_melon": "-"}[rule]
        print(f"\n### {rule} ({t})\n| condition | n | struck it, got nothing | made or held the tool | first item | {mid} | task done | score /100 |")
        print("|---|---|---|---|---|---|---|---|")
        out[rule] = []
        for label, g in CONDS:
            eps = [e for d in sorted(glob.glob(str(R / (g if ("s3b_" in g or "cs_" in g) else g.replace("s2_", x + "_")).format(w=w, t=t, r=rule) / "*"))) if "." not in Path(d).name
                   for e in [episode(Path(d), rule)] if e]
            if not eps:
                print(f"| {label} | 0 | | | | | | |")
                continue
            n = len(eps)
            pct = lambda k: round(100 * sum(bool(e[k]) for e in eps) / n)  # noqa: E731
            row = {"condition": label, "n": n, **{k: pct(k) for k in ("struck_nothing", "tool", "first", "done")},
                   "mid": pct("mid") if eps[0]["mid"] is not None else None,
                   "score": round(sum(e["score"] for e in eps) / n, 1), "cost": round(sum(e["cost"] for e in eps) / n, 3)}
            out[rule].append(row)
            print(f"| {label} | {n} | {row['struck_nothing']} | {row['tool']} | {row['first']} | "
                  f"{row['mid'] if row['mid'] is not None else '-'} | {row['done']} | {row['score']} |")
    (OUT / "s2_table.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
