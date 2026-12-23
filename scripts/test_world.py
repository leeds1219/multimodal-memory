"""Check of a changed-world jar (setup/build_world_jar.py) where the agent really mines, no LLM: the same blocks, mined
with the same iron tool, under each environment state (time, weather, light: open ground vs a sealed stone room, with
or without a torch at the agent's feet). Records the item gained and, with --light, the light the loot table sees (max over the
block's 6 neighbours, read with a datapack of "light >= n" predicates as in scripts/test_darkore_light.py).
Run it on the vanilla /save-all jar too as the control: every cell must give the item there.

    python scripts/test_world.py --jar run_data/infra/mcprec-6.13-wdarkstone.jar --out <dir> --gpu 4 --port 28900

Results: <out>/world_check.json, one row per (state, block): light, gain.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paths  # noqa: E402,F401

TASK = "o1_wooden_00"  # any short task: the script never plays it
BLOCKS = [  # (block, tool, items counted as its drop)
    ("oak_log", "iron_axe", ["oak_log"]),
    ("stone", "iron_pickaxe", ["cobblestone"]),
    ("coal_ore", "iron_pickaxe", ["coal"]),
    ("iron_ore", "iron_pickaxe", ["iron_ore"]),
    ("diamond_ore", "iron_pickaxe", ["diamond"]),
    ("sand", "iron_shovel", ["sand"]),
    ("gravel", "iron_shovel", ["gravel", "flint"]),
]
STATES = [  # (name, place, day time, rain, torch)
    ("day-open", "open", 6000, False, False),
    ("night-open", "open", 18000, False, False),
    ("night-open+torch", "open", 18000, False, True),
    ("day-room", "room", 6000, False, False),
    ("day-room+torch", "room", 6000, False, True),
    ("day-open-rain", "open", 6000, True, False),
    ("day-room+torch-rain", "room", 6000, True, True),
]
Y = 100  # build height: above trees, so "open" sees the sky
SIDES = ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))


def write_datapack(ep: Path) -> None:
    for lvl in Path(ep).glob("MCP-Reborn/saves/*/level.dat"):
        dp = lvl.parent / "datapacks" / "lighttest"
        (dp / "data" / "lt" / "predicates").mkdir(parents=True, exist_ok=True)
        (dp / "pack.mcmeta").write_text(json.dumps({"pack": {"pack_format": 6, "description": "light probes"}}))
        for n in range(16):
            (dp / "data" / "lt" / "predicates" / f"ge{n}.json").write_text(json.dumps(
                {"condition": "minecraft:location_check", "predicate": {"light": {"light": {"min": n}}}}))


def scripted(cfg, env, obs, instruction, mon, ep, logger, **kw):
    """Stands in for vlm_agent.run_task inside episode.py."""
    from inventory import inv_counts

    state = {"obs": obs, "t": 0}

    def step(n, **keys):
        for _ in range(n):
            env.cache["ypos"] = {}  # no "Stuck" /kill of the released wrapper
            a = env.noop_action()
            a.update(keys)
            state["obs"], _, _, _ = env.step(a)
            state["t"] += 1
        return inv_counts(state["obs"])

    cmd = env.env.execute_cmd
    write_datapack(ep)
    cmd("/reload")
    cmd('/datapack enable "file/lighttest"')
    cmd("/gamerule doMobSpawning false")
    cmd("/gamerule doDaylightCycle false")
    cmd("/gamerule doWeatherCycle false")
    cmd("/kill @e[type=!player]")
    cmd("/gamerule sendCommandFeedback true")
    step(40)
    loc = obs["location_stats"]
    x0, z0 = math.floor(float(loc["xpos"])), math.floor(float(loc["zpos"]))
    log = Path(ep) / "MCP-Reborn" / "logs" / "latest.log"

    def light_max(x, y, z, tag) -> int:
        for i, (dx, dy, dz) in enumerate(SIDES):
            for n in range(16):
                cmd(f"/execute positioned {x + dx} {y + dy} {z + dz} if predicate lt:ge{n} run say LT {tag}-{i} {n}")
        step(10)
        text = log.read_text(errors="ignore") if log.exists() else ""
        got = [int(m.group(1)) for m in re.finditer(rf"LT {re.escape(tag)}-\d (\d+)\b", text)]
        return max(got) if got else -1

    places = {"open": (x0, z0), "room": (x0 + 20, z0)}
    for place, (x, z) in places.items():
        y = Y
        cmd(f"/fill {x - 3} {y - 1} {z - 3} {x + 3} {y + 12} {z + 3} minecraft:air")
        if place == "room":
            cmd(f"/fill {x - 2} {y - 1} {z - 2} {x + 2} {y + 3} {z + 2} minecraft:stone hollow")
        else:
            cmd(f"/fill {x - 2} {y - 1} {z - 2} {x + 2} {y - 1} {z + 2} minecraft:stone")
    step(20)
    rows = []
    for name, place, time, rain, torch in STATES:
        x, z = places[place]
        y = Y
        cmd(f"/time set {time}")
        cmd("/weather rain" if rain else "/weather clear")
        cmd(f"/tp @p {x + 0.5} {y} {z + 0.5} 0 0")
        cmd(f"/setblock {x} {y} {z} " + ("minecraft:torch" if torch else "minecraft:air"))
        step(40)
        cmd(f"/setblock {x} {y} {z + 1} minecraft:stone")  # support: sand and gravel fall otherwise
        cmd(f"/setblock {x} {y + 1} {z + 1} minecraft:stone")
        step(10)
        lt = light_max(x, y + 1, z + 1, name) if os.environ.get("TEST_WORLD_LIGHT") == "1" else None
        for block, tool, items in BLOCKS:
            cmd(f"/replaceitem entity @p weapon.mainhand minecraft:{tool}")
            cmd(f"/setblock {x} {y + 1} {z + 1} minecraft:{block}")
            inv0 = step(20, camera=[0, 0])
            step(80, attack=1)
            inv1 = step(30)
            cmd("/kill @e[type=item]")
            gain = sum(inv1.get(i, 0) - inv0.get(i, 0) for i in items)
            rows.append({"state": name, "time": time, "rain": rain, "torch": torch, "place": place, "light": lt,
                         "block": block, "gain": gain})
            logger.info(f"[world-check] {rows[-1]}")
    (Path(ep) / "world_check.json").write_text(json.dumps(rows, indent=1))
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
    ap.add_argument("--light", action="store_true", help="also read the light with predicate probes (hung MineRL once)")
    a = ap.parse_args()
    import chain
    ch = chain.Chain(argparse.Namespace(method="baseline", world="nolava", save=None, knowledge=None,
                                        order=f"test_world_{Path(a.jar).stem}", gpu=a.gpu, port=a.port, retries=0, stall_min=30.0,
                                        mock=True, seed_offset=0))
    ch.env_vars.update(OPTIMUS_ISOWORLD="1", OPTIMUS_SAVEALL_JAR=str(Path(a.jar).resolve()),
                       TEST_WORLD_LIGHT="1" if a.light else "0")
    popen = subprocess.Popen

    def swap(cmd, *args, **kw):  # chain.run_episode launches episode.py; launch it through this script instead
        cmd = [str(Path(__file__).resolve()) + " --inner" if str(c).endswith("episode.py") else c for c in cmd]
        cmd = [p for c in cmd for p in (c.split(" ") if c.endswith(" --inner") else [c])]
        return popen(cmd, *args, **kw)

    chain.subprocess.Popen = swap
    ep = Path(a.out).resolve()
    ep.mkdir(parents=True, exist_ok=True)
    res = ch.run_episode(TASK, ep)
    f = ep / "world_check.json"
    print(json.dumps({"status": res.get("status"), "rows": len(json.loads(f.read_text())) if f.exists() else None}))
    return 0 if f.exists() else 1


if __name__ == "__main__":
    raise SystemExit(main())
