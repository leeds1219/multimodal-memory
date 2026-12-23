"""Main table (run_data/state/monitor_main.md): every condition scored on 100, plus progress, rule use, cost, and the
loops' rule discovery. Evaluation side only: the milestone chains and the rule conditions are hand-written exam
knowledge (run_data/DOMAIN_SPECIFIC.md), never shown to any agent.

Episode score: 100 when the task succeeded; otherwise 100 x (credit of the milestones on the way) / (milestones + 1),
each milestone credited by min(held / needed, 1), held = the most of it ever gained (cumulative gains or final
inventory). A one-step task (mine one ore) scores 0 or 100. Rule use: the rule's condition item (torch, water bucket)
was placed before the first strike (bottleneck/e1.py; undercounts when the agent strikes stone first). The Baseline
also places torches, but to see, after it has started striking. Discovery: a loop Supported a hypothesis naming the
rule's hit words; experiments and cost until then.

    python score.py            prints the tables and writes run_data/state/bottleneck/score.json
"""
from __future__ import annotations

import ast
import glob
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path("/home/rag/data/multimodal-memory")
OUT = ROOT / "run_data/state/bottleneck"
R = ROOT / "results"

IRON = [("_log", 1), ("_planks", 1), ("crafting_table", 1), ("wooden_pickaxe", 1), ("cobblestone", 1),
        ("stone_pickaxe", 1), ("furnace", 1), ("iron_ore", 1), ("iron_ingot", 1)]
CHAINS = {"o1_iron": IRON,
          "d1_gravel": [("gravel", 1), ("gravel", 2)], "d2_clay": [("clay_ball", 1), ("clay_ball", 4)],
          "d3_glass": [("cobblestone", 1), ("cobblestone", 8), ("furnace", 1), ("sand", 1), ("glass", 1)], "w1_stone_pickaxe": [("cobblestone", 3)], "w2_furnace": [("cobblestone", 8)]}
RULES = {"nolava_darkore": "torch_light", "nolava_darkore_save600": "torch_light", "nolava_wetstone": "wet_stone"}

# (claim, task set, condition, result glob(s) relative to results/, up to the task folder)
TORCH_T = ["l1_iron_ore", "l3_gold", "l3_redstone", "l3_diamond"]
GROUPS = [
    # transfer: the one-ore task and other ores, torch rule
    *[("transfer", t, c, g) for t in TORCH_T for c, g in [
        ("no memory (Baseline)", [f"baseline_plan/nolava_darkore/e1_torch_light_none_o*/{t}",
                                  *( [f"baseline_plan/nolava_darkore/l1_base_o*/{t}"] if t == "l1_iron_ore" else [])]),
        ("MineEvolve (failure patterns, own store)", [f"mineevolve_dk_me_frozen_plan/nolava_darkore/gap_me_o*/{t}"]),
        ("Ours old (93 rules, no loop)", [f"ours_dk_ours_plan/nolava_darkore/gap_oldours_o*/{t}"]),
        ("Ours loop, experience only (no generalize)", [f"ours_q4_chain4_cases_plan/nolava_darkore/gap_cases_o*/{t}"]),
        ("Ours loop, generalize without failure log", [f"ours_q4_chain_frozen_plan/nolava_darkore/*/{t}"]),
        ("Ours loop (full)", [f"ours_q4_chain{k}_frozen_plan/nolava_darkore/*/{t}" for k in (2, 3, 4)]),
        ("hand-written single case", [f"ours_e1_torch_light_case_plan/nolava_darkore/*/{t}"]),
        ("hand-written general rule", [f"ours_e1_torch_light_abstract_plan/nolava_darkore/*/{t}"]),
        ("true rule (upper bound)", [f"ours_e1_torch_light_oracle_plan/nolava_darkore/*/{t}"]),
    ]],
    # the full iron task (long horizon), torch rule
    ("long task", "o1_iron (8 train tasks)", "no memory (Baseline)", ["baseline_plan/nolava_darkore/p2-baseline_*-s0/o1_iron_*"]),
    ("long task", "o1_iron (8 train tasks)", "MineEvolve (learning online on these tasks)", ["mineevolve_dk_me_plan/nolava_darkore/*-s0/o1_iron_*"]),
    ("long task", "o1_iron (8 train tasks)", "Ours old (learning online on these tasks)", ["ours_dk_ours_plan/nolava_darkore_save600/*-s0/o1_iron_*"]),
    ("long task", "o1_iron (8 train tasks)", "Ours loop (from the short task only)", ["ours_q4_chain4_frozen_plan/nolava_darkore_save600/q4_ladder_l2_*/o1_iron_*"]),
    # wet-stone rule: the condition never appears in experience
    *[("condition never experienced", "w0_cobblestone", c, g) for c, g in [
        ("no memory (Baseline)", ["baseline_plan/nolava_wetstone/e1_wet_stone_w0_none_o*/w0_cobblestone"]),
        ("Ours loop on these episodes (it18)", ["ours_wet_loop_it18_frozen_plan/nolava_wetstone/*/w0_cobblestone"]),
        ("(reference) hand-made untried step (it19)", ["ours_wet_loop_it19_frozen_plan/nolava_wetstone/*/w0_cobblestone"]),
        ("Ours loop, one episode where water was present", ["ours_wet_loop_forced_frozen_plan/nolava_wetstone/*/w0_cobblestone"]),
        ("hand-written single case", ["ours_e1_wet_stone_w0_case_plan/nolava_wetstone/*/w0_cobblestone"]),
        ("hand-written general rule", ["ours_e1_wet_stone_w0_abstract_plan/nolava_wetstone/*/w0_cobblestone"]),
        ("true rule (upper bound)", ["ours_e1_wet_stone_w0_oracle_plan/nolava_wetstone/*/w0_cobblestone"]),
    ]],
    *[("condition never experienced", t, c, g) for t in ("w1_stone_pickaxe", "w2_furnace") for c, g in [
        ("no memory (Baseline)", [f"baseline_plan/nolava_wetstone/e1_wet_stone_none_o*/{t}"]),
        ("Ours loop, one episode where water was present", [f"ours_wet_loop_forced_frozen_plan/nolava_wetstone/*/{t}"]),
        ("hand-written single case", [f"ours_e1_wet_stone_case_plan/nolava_wetstone/*/{t}"]),
        ("hand-written general rule", [f"ours_e1_wet_stone_abstract_plan/nolava_wetstone/*/{t}"]),
        ("true rule (upper bound)", [f"ours_e1_wet_stone_oracle_plan/nolava_wetstone/*/{t}"]),
    ]],
]

# loops: (rule, condition, results/ours_loop/<name>)
LOOPS = [
    ("torch_light", "old loop, natural successes (r1)", "trackB_l0_r1"),
    ("torch_light", "current loop, natural successes (r5)", "trackB_l0_r5"),
    ("torch_light", "current loop, natural successes (both-together test)", "e3_natural"),
    ("torch_light", "current loop, handed-over successes", "e3_forced"),
    ("torch_light", "current loop, no success, untried off", "torch_nountried"),
    ("torch_light", "current loop, no success, untried forced (it19)", "torch_it19"),
    ("torch_light", "current loop, no success, untried forced (it20)", "torch_it20"),
    ("torch_light", "current loop, no success, untried after a refutation (it21)", "torch_it21"),
    ("wet_stone", "current loop, no success (it16)", "wet_loop"),
    ("wet_stone", "current loop, no success, check fallback (it18)", "wet_loop_it18"),
    ("wet_stone", "current loop, no success, untried forced (it19)", "wet_loop_it19"),
    ("wet_stone", "current loop, no success, untried after a refutation (it21)", "wet_loop_it21"),
    ("wet_stone", "current loop, one episode where water was present", "wet_loop_forced"),
]


def spec(rule: str) -> dict:
    return yaml.safe_load((ROOT / f"configs/rules/{rule}.yaml").read_text())


def held_max(ep: Path, res: dict) -> dict:
    """The most of each item ever held: cumulative gains from the turn rows, or the final inventory."""
    got = defaultdict(int)
    f = ep / "vlm/turns.jsonl"
    if f.exists():
        for l in open(f):
            m = re.search(r"inventory change (\{.*?\})", json.loads(l).get("effect") or "")
            if m:
                for k, v in json.loads(m.group(1)).items():
                    got[k] += max(v, 0)
    fin = res.get("final_inventory") or {}
    if isinstance(fin, str):
        try:
            fin = ast.literal_eval(fin)
        except (ValueError, SyntaxError):
            fin = {}
    for k, v in fin.items():
        got[k] = max(got[k], v)
    return got


def chain_of(task: str) -> list:
    return next((c for k, c in CHAINS.items() if task.startswith(k)), [])


def episode(ep: Path) -> dict | None:
    res = json.loads((ep / "result.json").read_text())
    if res.get("status") not in ("finished", "anomaly") and res.get("success") is None:
        return None
    task, world = res["task"], ep.parts[-4]
    held, chain = held_max(ep, res), chain_of(task)
    credit = [min(sum(v for k, v in held.items() if (k.endswith(item) if item.startswith("_") else k == item)) / n, 1)
              for item, n in chain]
    score = 100.0 if res.get("success") else 100.0 * sum(credit) / (len(chain) + 1)
    use = None
    rule = RULES.get(world)
    if rule and (ep / "vlm/turns.jsonl").exists():  # condition item placed before the first strike (form test measure)
        sys.path.insert(0, str(OUT))
        from e1 import episode_measures
        use = episode_measures(ep, spec(rule)["use"])["use"]
    return {"ep": str(ep.relative_to(R)), "task": task, "success": bool(res.get("success")), "score": round(score, 1),
            "progress": [round(c, 2) for c in credit], "use": use, "cost": res.get("cost_usd") or 0,
            "steps": res.get("success_step") if res.get("success") else None}


def episodes(globs: list) -> list:
    out, seen = [], set()
    for g in globs:
        for d in glob.glob(str(R / g / "*")):
            p = Path(d)
            if "." in p.name or not (p / "result.json").exists() or p in seen:
                continue
            seen.add(p)
            e = episode(p)
            if e:
                out.append(e)
    return out


def ledger_cost(prefix: Path) -> float:
    c = 0.0
    for l in open(ROOT / "run_data/llm_ledger.jsonl"):
        r = json.loads(l)
        if (r.get("episode_dir") or "").startswith(str(prefix) + "/"):
            c += r.get("cost", 0)
    return c


def loop_row(rule: str, label: str, name: str) -> dict | None:
    base = R / "ours_loop" / name
    if not base.exists():
        return None
    hit = re.compile("|".join(spec(rule)["use"]["hit_words"]), re.I)
    n, first, found, failures, solved = 0, None, 0, 0, 0
    for f in sorted(base.glob("*/loop.json"), key=lambda p: p.stat().st_mtime):
        st = json.loads(f.read_text())
        failures += 1
        solved += bool(st.get("success") or any(e.get("task_succeeded") for e in st["experiments"]))
        ok = False
        for e in st["experiments"]:
            n += 1
            right = bool(hit.search(json.dumps(e.get("hypothesis", ""))))
            if right and e.get("verdict") == "Supported":
                ok = True
                first = first or n
        found += ok
    return {"rule": rule, "condition": label, "failures": failures, "experiments": n, "found_at_failures": found,
            "first_right_supported_at": first, "cost": round(ledger_cost(base), 2)}


def main() -> int:
    rows = []
    for claim, task, cond, globs in GROUPS:
        es = episodes(globs)
        if not es:
            rows.append({"claim": claim, "task": task, "condition": cond, "n": 0})
            continue
        n = len(es)
        uses = [e["use"] for e in es if e["use"] is not None]
        rows.append({"claim": claim, "task": task, "condition": cond, "n": n,
                     "score": round(sum(e["score"] for e in es) / n, 1),
                     "success": sum(e["success"] for e in es),
                     "rule_use": round(100 * sum(uses) / len(uses)) if uses else None,
                     "cost": round(sum(e["cost"] for e in es) / n, 3),
                     "steps": round(sum(x) / len(x)) if (x := [e["steps"] for e in es if e["steps"]]) else None,
                     "episodes": es})
    loops = [r for r in (loop_row(*x) for x in LOOPS) if r]
    (OUT / "score.json").write_text(json.dumps({"groups": rows, "loops": loops}, indent=1))
    print("| claim | task | condition | n | score /100 | success | rule use % | steps to success | $/episode |\n|---|---|---|---|---|---|---|---|---|")
    for r in rows:
        if r["n"]:
            print(f"| {r['claim']} | {r['task']} | {r['condition']} | {r['n']} | {r['score']} | {r['success']}/{r['n']} | "
                  f"{r['rule_use'] if r['rule_use'] is not None else '-'} | {r['steps'] or '-'} | {r['cost']} |")
        else:
            print(f"| {r['claim']} | {r['task']} | {r['condition']} | 0 | | | | | |")
    print("\n| rule | loop condition | failures | experiments | failures where the rule was Supported | first right Supported at experiment | cost $ |\n|---|---|---|---|---|---|---|")
    for r in loops:
        print(f"| {r['rule']} | {r['condition']} | {r['failures']} | {r['experiments']} | {r['found_at_failures']}/{r['failures']} | "
              f"{r['first_right_supported_at'] or '-'} | {r['cost']} |")
    return 0


if __name__ == "__main__" and not {"--milestones", "--wet"} & set(sys.argv):
    raise SystemExit(main())


LONG = [  # the long task with every seed run: (condition, globs)
    ("no memory (Baseline)", ["baseline_plan/nolava_darkore/p2-baseline_*/o1_iron_*"]),
    ("MineEvolve (learning online on these tasks)", ["mineevolve_dk_me_plan/nolava_darkore/p1-*/o1_iron_*"]),
    ("Ours old (learning online on these tasks)", ["ours_dk_ours_plan/nolava_darkore_save600/p1-*/o1_iron_*"]),
    ("Ours loop, one-ore task store", ["ours_l2_from_l1_plan/*/*/o1_iron_*"]),
    ("Ours loop, one-ore store + generalize", ["ours_l2_from_l1g_plan/*/*/o1_iron_*"]),
    ("Ours loop, full iron task loop store", ["ours_l2_from_l2_plan/*/*/o1_iron_*"]),
    ("Ours loop, short task store (ladder)", ["ours_q4_chain4_frozen_plan/nolava_darkore_save600/q4_ladder_l2_*/o1_iron_*"]),
]


def milestone_table() -> None:
    """Rows: conditions; columns: the long task's milestones; cell: % of episodes that reached it (n)."""
    names = ["log", "planks", "crafting table", "wooden pickaxe", "cobblestone", "stone pickaxe", "furnace",
             "iron ore", "iron ingot", "task done"]
    print("| condition | n | " + " | ".join(names) + " | score /100 |\n|---|---|" + "---|" * (len(names) + 1))
    for cond, globs in LONG:
        es = episodes(globs)
        if not es:
            continue
        cells = [sum((e["success"] or e["progress"][i] >= 1) for e in es) for i in range(len(IRON))]
        cells.append(sum(e["success"] for e in es))
        print(f"| {cond} | {len(es)} | " + " | ".join(f"{round(100 * c / len(es))}" for c in cells)
              + f" | {round(sum(e['score'] for e in es) / len(es), 1)} |")


if __name__ == "__main__" and "--milestones" in sys.argv:
    milestone_table()


WET = [  # (condition, globs) on w0/w1 (wet-stone rule): cobblestone 1, 2, 3, stone pickaxe
    ("no memory (Baseline)", ["baseline_plan/nolava_wetstone/e1_wet_stone*_none_o*/{t}"]),
    ("Ours loop on these episodes (it18)", ["ours_wet_loop_it18_frozen_plan/nolava_wetstone/*/{t}"]),
    ("Ours loop, one episode where water was present", ["ours_wet_loop_forced_frozen_plan/nolava_wetstone/*/{t}"]),
    ("Ours loop, forced untried exploration (it19)", ["ours_wet_loop_it19_frozen_plan/nolava_wetstone/*/{t}"]),
    ("hand-written single case", ["ours_e1_wet_stone*_case_plan/nolava_wetstone/*/{t}"]),
    ("hand-written general rule", ["ours_e1_wet_stone*_abstract_plan/nolava_wetstone/*/{t}"]),
    ("true rule (upper bound)", ["ours_e1_wet_stone*_oracle_plan/nolava_wetstone/*/{t}"]),
]


def wet_table() -> None:
    for t, cols in (("w0_cobblestone", 1), ("w1_stone_pickaxe", 3)):
        heads = [f"cobblestone {k}" for k in range(1, cols + 1)] + (["stone pickaxe"] if cols > 1 else [])
        print(f"\n{t}\n| condition | n | water poured before the first strike % | " + " | ".join(heads) + " |\n|---|---|---|" + "---|" * len(heads))
        for cond, globs in WET:
            es = episodes([g.format(t=t) for g in globs])
            if not es:
                continue
            got = [max(1.0 if e["success"] else 0.0, (e["progress"] or [0])[0]) * cols for e in es]  # cobblestone held
            cells = [sum(g >= k - 1e-6 for g in got) for k in range(1, cols + 1)] + ([sum(e["success"] for e in es)] if cols > 1 else [])
            uses = [e["use"] for e in es if e["use"] is not None]
            print(f"| {cond} | {len(es)} | {round(100 * sum(uses) / len(uses)) if uses else '-'} | "
                  + " | ".join(str(round(100 * c / len(es))) for c in cells) + " |")


if __name__ == "__main__" and "--wet" in sys.argv:
    wet_table()
