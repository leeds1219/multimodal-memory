"""Water check of the wet-stone rule (setup/build_wetstone_jar.py) where the agent really mines, no LLM: stone mined
with no water, and with water 1, 2 or 3 blocks away, in a sealed stone room high in the air; records the cobblestone
gain. Based on scripts/test_darkore_light.py.

    python scripts/test_wetstone.py --jar run_data/infra/mcprec-6.13-wetstone.jar --out <dir> --gpu 7 --port 28800

Old docstring of the light test it was copied from: Light check of the dark-ore rule (setup/build_darkore_jar.py) where the agent really mines, no LLM: at
night (the darkore world), torch vs none, in three places built high in the air: a sealed stone room, a 1x1 shaft open to the sky (the agent digs
straight down), and open ground. For each case it reads the light the loot table sees at the ore and its 6 neighbours
(a datapack of predicates "light >= N", the same location_check the jar's loot tables use) and mines the ore with an
iron pickaxe, recording the drop. Mobs are off, as in the night world.

    python scripts/test_darkore_light.py --jar run_data/infra/mcprec-6.13-darkore.jar --out <dir> --gpu 4 --port 28700

Results: <out>/darkore_light.json, one row per (place, time, torch, ore): light at the 7 positions, the drop's gain.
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
DROP = {"coal_ore": "coal", "iron_ore": "iron_ore", "gold_ore": "gold_ore", "diamond_ore": "diamond",
        "redstone_ore": "redstone"}
TIMES = {"night": 18000}  # the darkore world is always midnight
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
    # agent feet at (x, y, z) facing +z; the stone at (x, y + 1, z + 1); water at (x - d, y, z + 1), d blocks west
    cmd(f"/fill {x - 5} {y - 1} {z - 3} {x + 3} {y + 3} {z + 4} minecraft:stone")
    cmd(f"/fill {x - 4} {y} {z} {x} {y + 1} {z} minecraft:air")
    cmd(f"/tp @p {x + 0.5} {y} {z + 0.5} 0 0")
    cmd("/replaceitem entity @p weapon.mainhand minecraft:iron_pickaxe")
    step(20)
    for d in (0, 1, 2, 3):
        cmd(f"/fill {x - 4} {y} {z + 1} {x - 1} {y} {z + 1} minecraft:stone")
        if d:
            cmd(f"/setblock {x - d} {y} {z + 1} minecraft:water")
        cmd(f"/setblock {x} {y + 1} {z + 1} minecraft:stone")
        cmd(f"/setblock {x} {y} {z + 1} minecraft:stone")
        inv0 = step(20, camera=[0, 0])
        step(80, attack=1)
        inv1 = step(30)
        cmd("/kill @e[type=item]")
        rows.append({"water_at": d, "gain": inv1.get("cobblestone", 0) - inv0.get("cobblestone", 0)})
        logger.info(f"[wetstone] {rows[-1]}")
    (Path(ep) / "wetstone.json").write_text(json.dumps(rows, indent=1))
    return {"success": False, "steps": state["t"]}


def inner() -> int:
    """Run episode.py's main with the scripted agent in place of the Baseline agent."""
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
    ap.add_argument("--jar", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args()
    import chain
    ch = chain.Chain(argparse.Namespace(method="baseline", world="nolava", save=None, knowledge=None,
                                        order="test_wetstone", gpu=a.gpu, port=a.port, retries=0, stall_min=30.0,
                                        mock=True, seed_offset=0))
    ch.env_vars.update(OPTIMUS_ISOWORLD="1", OPTIMUS_SAVEALL_JAR=str(Path(a.jar).resolve()))
    popen = subprocess.Popen

    def swap(cmd, *args, **kw):  # chain.run_episode launches episode.py; launch it through this script instead
        cmd = [str(Path(__file__).resolve()) + " --inner" if str(c).endswith("episode.py") else c for c in cmd]
        cmd = [p for c in cmd for p in (c.split(" ") if c.endswith(" --inner") else [c])]
        return popen(cmd, *args, **kw)

    chain.subprocess.Popen = swap
    ep = Path(a.out).resolve()
    ep.mkdir(parents=True, exist_ok=True)
    res = ch.run_episode(TASK, ep)
    f = ep / "wetstone.json"
    print(json.dumps({"status": res.get("status"), "rows": json.loads(f.read_text()) if f.exists() else None}, indent=1))
    return 0 if f.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
