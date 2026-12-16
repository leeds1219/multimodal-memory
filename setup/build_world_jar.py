"""Changed-world jars (run_data/state/WORLDS_1216.md): a copy of the /save-all client jar (setup/build_saveall_jar.py)
where one or more visible environment conditions decide whether a block gives its item. Each rule appends a loot-table
condition (vanilla 1.16.5 format) to every pool of the rule's block tables, as setup/build_darkore_jar.py does.
Deterministic. Written from scratch on vanilla loot conditions; nothing taken from other packs.

Rules (condition -> outcome; block family):
  dark_stone  stone and the ores give nothing unless the block or a neighbour has light >= 10   (stone, coal, iron,
              gold, redstone, diamond ore): darkore extended to stone, so it is met from the stone group on
  dark_all    the same light condition on logs as well: nothing natural drops in the dark (logs, stone, ores)
  day_log     logs give nothing at night (day time 0-12500 of 24000; sky visible as day/night)
  rain_log    logs give nothing while it rains (rain visible)
  rain_ground sand, red sand, gravel, clay give nothing while it rains (off the 67 tasks' paths; a transfer probe)
  sky_coal    coal ore gives coal only in full daylight (light 15 at the block or a neighbour: sun or lava/glowstone;
              a torch gives 14, so a torch does not suffice)
Worlds (sets of rules): the rule names above, and
  wet_dark    rain_log + dark_stone   (two conditions at once)

    python setup/build_world_jar.py <world> [--src run_data/infra/mcprec-6.13-saveall.jar]
    -> run_data/infra/mcprec-6.13-w<world without _>.jar   (never overwrites an existing jar; --force to rebuild)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import ROOT  # noqa: E402

LOGS = [f"{w}_log" for w in ("oak", "birch", "spruce", "jungle", "acacia", "dark_oak")]
ORES = ["coal_ore", "iron_ore", "gold_ore", "diamond_ore", "redstone_ore"]
OFFSETS = ((0, 0, 0), (1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))
MIN_LIGHT = 10  # as build_darkore_jar.py: above the 9 a redstone ore gives off while it is hit
DAY = (0, 12500)  # day time window (ticks of 24000): sunrise to sunset


def lit(min_light: int) -> dict:
    return {"condition": "minecraft:alternative",
            "terms": [{"condition": "minecraft:location_check", "offsetX": x, "offsetY": y, "offsetZ": z,
                       "predicate": {"light": {"light": {"min": min_light}}}} for x, y, z in OFFSETS]}


def daytime() -> dict:
    return {"condition": "minecraft:time_check", "value": {"min": DAY[0], "max": DAY[1]}, "period": 24000}


def dry() -> dict:
    return {"condition": "minecraft:weather_check", "raining": False}


RULES = {  # rule: (blocks, condition)
    "dark_stone": (["stone"] + ORES, lambda: lit(MIN_LIGHT)),
    "dark_all": (LOGS + ["stone"] + ORES, lambda: lit(MIN_LIGHT)),
    "day_log": (LOGS, daytime),
    "rain_log": (LOGS, dry),
    "rain_ground": (["sand", "red_sand", "gravel", "clay"], dry),
    "sky_coal": (["coal_ore"], lambda: lit(15)),
}
WORLDS = {**{r: [r] for r in RULES}, "wet_dark": ["rain_log", "dark_stone"]}


def jar_path(world: str) -> Path:
    return ROOT / f"run_data/infra/mcprec-6.13-w{world.replace('_', '')}.jar"


def tables(world: str) -> dict:
    """loot table path -> list of conditions to append to each pool."""
    out: dict = {}
    for r in WORLDS[world]:
        blocks, cond = RULES[r]
        for b in blocks:
            out.setdefault(f"data/minecraft/loot_tables/blocks/{b}.json", []).append(cond())
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("world", choices=list(WORLDS))
    ap.add_argument("--src", default=str(ROOT / "run_data/infra/mcprec-6.13-saveall.jar"))
    ap.add_argument("--force", action="store_true")
    a = ap.parse_args()
    out = jar_path(a.world)
    if out.exists() and not a.force:
        print(out, "exists", hashlib.sha256(out.read_bytes()).hexdigest()[:16])
        return 0
    tmp = out.with_suffix(".part")
    want = tables(a.world)
    done = set()
    with zipfile.ZipFile(a.src) as zi, zipfile.ZipFile(tmp, "w") as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if item.filename in want:
                t = json.loads(data)
                for pool in t["pools"]:
                    pool.setdefault("conditions", []).extend(want[item.filename])
                data = json.dumps(t, indent=2).encode()
                done.add(item.filename)
            zo.writestr(item, data, compress_type=item.compress_type)
    assert done == set(want), f"loot tables not found: {set(want) - done}"
    shutil.move(tmp, out)
    print(out, hashlib.sha256(out.read_bytes()).hexdigest()[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
