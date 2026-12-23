"""Check of the common-sense tool rules (setup/build_rule_jar.py) where the agent really mines, no LLM: the rule's
block in front of the agent in a sealed room high in the air, mined with each of the rule's test tools; records the
item gained. Based on scripts/test_wetstone.py.

    python scripts/test_rule.py <rule> --out <dir> --gpu 7 --port 28800
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paths  # noqa: E402,F401

TASK = "o1_wooden_00"  # any short task: the script never plays it
# rule: (block, item it drops, tools to try: the first ones must give nothing, the last ones must give the item)
CASES = {"axe_log": ("oak_log", "oak_log", ["air", "wooden_pickaxe", "wooden_axe", "stone_axe"]),
         "shovel_sand": ("sand", "sand", ["air", "wooden_pickaxe", "wooden_shovel", "stone_shovel"]),
         "shovel_dig": ("clay", "clay_ball", ["air", "wooden_pickaxe", "wooden_shovel", "stone_shovel"]),
         "blade_melon": ("melon", "melon_slice", ["air", "wooden_pickaxe", "wooden_sword", "wooden_axe"]),
         "hard_ore": ("iron_ore", "iron_ore", ["stone_pickaxe", "golden_pickaxe", "iron_pickaxe", "diamond_pickaxe"])}
RULE = None
Y = 100  # build height: above trees, so "open" really sees the sky


def scripted(cfg, env, obs, instruction, mon, ep, logger, **kw):
    """Stands in for vlm_agent.run_task inside episode.py."""
    from inventory import inv_counts

    state = {"obs": obs, "t": 0}

    def step(n, **keys):
        for _ in range(n):
            env.cache["ypos"] = {}
            a = env.noop_action()
            a.update(keys)
            state["obs"], _, _, _ = env.step(a)
            state["t"] += 1
        return inv_counts(state["obs"])

    cmd = env.env.execute_cmd
    cmd("/gamerule doMobSpawning false")
    cmd("/kill @e[type=!player]")
    step(40)
    loc = obs["location_stats"]
    x, z, y = math.floor(float(loc["xpos"])), math.floor(float(loc["zpos"])), Y
    rows = []
    block, item, tools = CASES[RULE]
    cmd(f"/fill {x - 2} {y - 1} {z - 2} {x + 2} {y + 3} {z + 3} minecraft:stone")
    cmd(f"/fill {x} {y} {z} {x} {y + 1} {z} minecraft:air")
    cmd(f"/tp @p {x + 0.5} {y} {z + 0.5} 0 0")
    step(20)
    for tool in tools:
        cmd(f"/replaceitem entity @p weapon.mainhand minecraft:{tool}")
        cmd(f"/setblock {x} {y} {z + 1} minecraft:{block}")
        cmd(f"/setblock {x} {y + 1} {z + 1} minecraft:{block}")
        inv0 = step(20, camera=[0, 0])
        step(200, attack=1)
        inv1 = step(30)
        cmd("/kill @e[type=item]")
        rows.append({"tool": tool, "gain": inv1.get(item, 0) - inv0.get(item, 0)})
        logger.info(f"[rule {RULE}] {rows[-1]}")
    (Path(ep) / "rule.json").write_text(json.dumps(rows, indent=1))
    return {"success": False, "steps": state["t"]}


def inner() -> int:
    """Run episode.py's main with the scripted agent in place of the Baseline agent."""
    import os
    global RULE
    RULE = os.environ["TEST_RULE"]
    sys.path.insert(0, str(paths.ROOT / "domains" / "minecraft" / "world"))
    sys.path.insert(0, str(paths.ROOT / "domains" / "minecraft" / "agent"))
    import vlm_agent
    vlm_agent.run_task = scripted
    import episode
    sys.argv = [sys.argv[0]] + sys.argv[2:]
    return episode.main()


def main() -> int:
    if len(sys.argv) > 1 and sys.argv[1] == "--inner":
        return inner()
    ap = argparse.ArgumentParser()
    ap.add_argument("rule", choices=list(CASES))
    ap.add_argument("--out", required=True)
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args()
    import chain
    ch = chain.Chain(argparse.Namespace(method="baseline", world="nolava", save=None, knowledge=None,
                                        order=f"test_{a.rule}", gpu=a.gpu, port=a.port, retries=0, stall_min=30.0,
                                        mock=True, seed_offset=0))
    ch.env_vars.update(OPTIMUS_ISOWORLD="1", OPTIMUS_SAVEALL_JAR=str(paths.ROOT / f"run_data/infra/mcprec-6.13-{a.rule.replace('_', '')}.jar"),
                       TEST_RULE=a.rule)
    popen = subprocess.Popen

    def swap(cmd, *args, **kw):  # chain.run_episode launches episode.py; launch it through this script instead
        cmd = [str(Path(__file__).resolve()) + " --inner" if str(c).endswith("episode.py") else c for c in cmd]
        cmd = [p for c in cmd for p in (c.split(" ") if c.endswith(" --inner") else [c])]
        return popen(cmd, *args, **kw)

    chain.subprocess.Popen = swap
    ep = Path(a.out).resolve()
    ep.mkdir(parents=True, exist_ok=True)
    res = ch.run_episode(TASK, ep)
    f = ep / "rule.json"
    print(json.dumps({"status": res.get("status"), "rows": json.loads(f.read_text()) if f.exists() else None}, indent=1))
    return 0 if f.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
