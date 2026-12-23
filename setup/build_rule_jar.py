"""A copy of the /save-all client jar (setup/build_saveall_jar.py) with one hidden common-sense world rule, written as a
loot-table condition (vanilla 1.16.5 format): every pool of the rule's block tables gets a match_tool condition that
passes only with one of the rule's tools. Deterministic. Exam rules of the System 2 setups (configs/rules/<rule>.yaml).

  axe_log      logs drop only when cut with an axe          (wood is chopped with an axe)
  shovel_sand  sand drops only when dug with a shovel        (sand is dug with a shovel)
  hard_ore     iron ore drops only with an iron or better pickaxe (a hard ore needs a harder tool); circular in a
               natural world (iron needs iron), kept only as a reference
  shovel_dig   sand, gravel and clay give their item only when dug with a shovel (loose ground is dug with a
               shovel); a family: learn on sand, test on gravel, clay and a longer task (glass)
  blade_melon  a melon gives slices only when cut with a blade (a sword or an axe)

    python setup/build_rule_jar.py <rule> [--src run_data/infra/mcprec-6.13-saveall.jar]
    -> run_data/infra/mcprec-6.13-<rule>.jar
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

TIERS = ["wooden", "stone", "iron", "golden", "diamond", "netherite"]
RULES = {
    "axe_log": ([f"{w}_log" for w in ("oak", "birch", "spruce", "jungle", "acacia", "dark_oak")],
                [f"{t}_axe" for t in TIERS]),
    "shovel_sand": (["sand", "red_sand"], [f"{t}_shovel" for t in TIERS]),
    "hard_ore": (["iron_ore"], ["iron_pickaxe", "diamond_pickaxe", "netherite_pickaxe"]),
    "shovel_dig": (["sand", "red_sand", "gravel", "clay"], [f"{t}_shovel" for t in TIERS]),
    "blade_melon": (["melon"], [f"{t}_sword" for t in TIERS] + [f"{t}_axe" for t in TIERS]),
}


def tool_condition(tools: list) -> dict:
    return {"condition": "minecraft:alternative",
            "terms": [{"condition": "minecraft:match_tool", "predicate": {"item": f"minecraft:{t}"}} for t in tools]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("rule", choices=list(RULES))
    ap.add_argument("--src", default=str(ROOT / "run_data/infra/mcprec-6.13-saveall.jar"))
    a = ap.parse_args()
    blocks, tools = RULES[a.rule]
    out = ROOT / f"run_data/infra/mcprec-6.13-{a.rule.replace('_', '')}.jar"
    tmp = out.with_suffix(".part")
    tables = {f"data/minecraft/loot_tables/blocks/{b}.json" for b in blocks}
    done = set()
    with zipfile.ZipFile(a.src) as zi, zipfile.ZipFile(tmp, "w") as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if item.filename in tables:
                t = json.loads(data)
                for pool in t["pools"]:
                    pool.setdefault("conditions", []).append(tool_condition(tools))
                data = json.dumps(t, indent=2).encode()
                done.add(item.filename)
            zo.writestr(item, data, compress_type=item.compress_type)
    assert done == tables, f"loot tables not found: {tables - done}"
    shutil.move(tmp, out)
    print(out, hashlib.sha256(out.read_bytes()).hexdigest()[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
