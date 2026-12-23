"""Torch family, pooled past runs: where each kind of stored knowledge stops, stage by stage. Evaluation-only.

Short tasks (one ore, other ores), % of episodes that reached each stage before the first ore gain:
  saw    a thought names the target ore
  struck a turn strikes (attack key or a steve mine command) while its thought says the ore is in front / aimed at
  light  a thought names light (torch, light, lit, illuminat, dark, bright)
  torch  a torch was placed (the inventory lost a torch)
  ore    the ore was gained (= task done)
Score /100 = 100 x (stages reached) / 5, averaged over episodes (100 when the ore was gained).
Long task: the milestone table of score.py (log ... iron ingot, done) and its score.

    python fam_stages.py      prints the tables, writes run_data/state/bottleneck/fam_stages.json
"""
from __future__ import annotations

import glob
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score import IRON, OUT, R, episodes  # noqa: E402

ORE = {"l1_iron_ore": "iron", "l3_gold": "gold", "l3_redstone": "redstone", "l3_diamond": "diamond"}
GAIN = {"l1_iron_ore": "iron_ore", "l3_gold": "gold_ore", "l3_redstone": "redstone", "l3_diamond": "diamond"}
FRONT = re.compile(r"crosshair|aim|facing|in front|directly|right at|targeted|centered|on the (?:wall|ceiling|floor)")
LIGHT = re.compile(r"torch|light|\blit\b|illuminat|\bdark|bright", re.I)
STAGES = ["saw", "struck", "light", "torch", "ore"]

D = "nolava_darkore"
GROUPS = [  # (stored knowledge, [store result dirs]) ; tasks found under each
    ("none (Baseline)", [f"baseline_plan/{D}/e1_torch_light_none_o*", f"baseline_plan/{D}/l1_base_o*"]),
    ("MineEvolve, failure patterns (learned on the long task)", [f"mineevolve_dk_me_frozen_plan/{D}/*"]),
    ("earlier Ours memory, 93 rules (learned on the long task)", [f"ours_dk_ours_plan/{D}/*"]),
    ("loop that never found the rule", [f"ours_{s}_plan/{D}/*" for s in ("cs_torch_frozen", "e3_natural", "torch_it19_frozen",
                                        "torch_it20_frozen", "torch_it21_frozen", "trackB_l0_r1", "trackB_l0_r3", "trackB_l0_r4")]),
    ("verified cases naming torches, no distilled rule", [f"ours_{s}_plan/{D}/*" for s in ("trackB_l0_r2b", "trackB_l0_r5",
                                                          "q4_chain4_cases", "e1_torch_light_case")]),
    ("distilled rule from the loop", [f"ours_{s}_plan/{D}/*" for s in ("q4_chain2_frozen", "q4_chain3_frozen", "q4_chain4_frozen",
                                      "q4_gen2", "torch_nountried_frozen")]),
    ("hand-written general rule / true rule", [f"ours_{s}_plan/{D}/*" for s in ("e1_torch_light_abstract", "e1_torch_light_oracle")]),
]
LONG = [  # (stored knowledge, globs of the long task)
    ("none (Baseline)", [f"baseline_plan/{D}/p2-baseline_*-s0/o1_iron_*"]),
    ("MineEvolve (learned online on the long task)", [f"mineevolve_dk_me_plan/{D}/*-s0/o1_iron_*"]),
    ("earlier Ours memory (learned online on the long task)", [f"ours_dk_ours_plan/{D}_save600/*-s0/o1_iron_*"]),
    ("verified cases naming torches (one-ore loop)", [f"ours_l2_from_l1_plan/{D}*/*/o1_iron_*"]),
    ("distilled rule from the short-task loop", [f"ours_q4_chain4_frozen_plan/{D}_save600/q4_ladder_l2_*/o1_iron_*",
                                                f"ours_l2_from_l1g_plan/{D}*/*/o1_iron_*", f"ours_q4_gen2_plan/{D}*/*/o1_iron_*"]),
]


def stages(ep: Path, task: str) -> dict | None:
    try:
        res = json.loads((ep / "result.json").read_text())
    except FileNotFoundError:
        return None
    if res.get("success") is None:
        return None
    got = {k: False for k in STAGES}
    ore, gain = ORE[task], GAIN[task]
    f = ep / "vlm/turns.jsonl"
    if f.exists():
        for l in open(f):
            r = json.loads(l)
            th, cmd, eff = (r.get("thought") or "").lower(), str(r.get("cmd") or "").lower(), r.get("effect") or ""
            if re.search(rf"\b{ore}\b", th) and "ore" in th or (ore == "redstone" and "redstone" in th):
                got["saw"] = True
                if ("attack" in cmd or ("steve" in cmd and "mine" in cmd)) and FRONT.search(th):
                    got["struck"] = True
            if LIGHT.search(th):
                got["light"] = True
            if '"torch": -' in eff:
                got["torch"] = True
            if re.search(rf'"{gain}": [1-9]', eff):
                break
    got["ore"] = bool(res.get("success"))
    if got["ore"]:
        got = {k: True for k in STAGES} | {"light": got["light"], "torch": got["torch"]}
    return got


def short_table() -> list:
    rows = []
    for label, dirs in GROUPS:
        for scope, tasks in (("one ore", ["l1_iron_ore"]), ("other ores", ["l3_gold", "l3_redstone", "l3_diamond"])):
            eps = []
            for d in dirs:
                for t in tasks:
                    for e in glob.glob(str(R / d / t / "*")):
                        if "." not in Path(e).name:
                            s = stages(Path(e), t)
                            if s:
                                eps.append(s)
            if not eps:
                continue
            n = len(eps)
            row = {"knowledge": label, "tasks": scope, "n": n, **{k: round(100 * sum(e[k] for e in eps) / n) for k in STAGES},
                   "score": round(sum(100 if e["ore"] else 100 * sum(e.values()) / len(STAGES) for e in eps) / n, 1)}
            rows.append(row)
    return rows


def long_table() -> list:
    rows = []
    for label, globs in LONG:
        es = episodes(globs)
        if not es:
            continue
        cells = [round(100 * sum((e["success"] or e["progress"][i] >= 1) for e in es) / len(es)) for i in range(len(IRON))]
        rows.append({"knowledge": label, "n": len(es), "milestones": cells, "done": round(100 * sum(e["success"] for e in es) / len(es)),
                     "score": round(sum(e["score"] for e in es) / len(es), 1)})
    return rows


def main() -> None:
    s, lg = short_table(), long_table()
    (OUT / "fam_stages.json").write_text(json.dumps({"short": s, "long": lg}, indent=1))
    for scope in ("one ore", "other ores"):
        print(f"\n### {scope}\n| stored knowledge | n | saw ore | struck it | thought of light | placed a torch | got the ore (done) | score /100 |")
        print("|---|---|---|---|---|---|---|---|")
        for r in s:
            if r["tasks"] == scope:
                print(f"| {r['knowledge']} | {r['n']} | " + " | ".join(str(r[k]) for k in STAGES) + f" | {r['score']} |")
    names = ["log", "planks", "table", "wooden pickaxe", "cobblestone", "stone pickaxe", "furnace", "iron ore", "iron ingot"]
    print("\n### long task (craft an iron tool)\n| stored knowledge | n | " + " | ".join(names) + " | done | score /100 |")
    print("|---|---|" + "---|" * (len(names) + 2))
    for r in lg:
        print(f"| {r['knowledge']} | {r['n']} | " + " | ".join(map(str, r["milestones"])) + f" | {r['done']} | {r['score']} |")


if __name__ == "__main__":
    main()
