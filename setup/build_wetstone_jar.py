"""A copy of the /save-all client jar (setup/build_saveall_jar.py) with one hidden world rule: stone mined with no
water within RADIUS blocks drops nothing (no cobblestone).

The rule is in the stone loot table (data/minecraft/loot_tables/blocks/stone.json, vanilla 1.16.5 format): every pool
gets a location_check condition that passes when any block in the cube of RADIUS around the stone holds water.
Deterministic. Second exam rule of the bottleneck experiments (configs/rules/wet_stone.yaml).

    python setup/build_wetstone_jar.py [--src run_data/infra/mcprec-6.13-saveall.jar] [--out run_data/infra/mcprec-6.13-wetstone.jar]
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

TABLES = ("stone",)
RADIUS = 2


def wet_condition() -> dict:
    r = range(-RADIUS, RADIUS + 1)
    return {"condition": "minecraft:alternative",
            "terms": [{"condition": "minecraft:location_check", "offsetX": x, "offsetY": y, "offsetZ": z,
                       "predicate": {"fluid": {"fluid": "minecraft:water"}}}
                      for x in r for y in r for z in r if (x, y, z) != (0, 0, 0)]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(ROOT / "run_data/infra/mcprec-6.13-saveall.jar"))
    ap.add_argument("--out", default=str(ROOT / "run_data/infra/mcprec-6.13-wetstone.jar"))
    a = ap.parse_args()
    out = Path(a.out)
    tmp = out.with_suffix(".part")
    tables = {f"data/minecraft/loot_tables/blocks/{t}.json" for t in TABLES}
    done = set()
    with zipfile.ZipFile(a.src) as zi, zipfile.ZipFile(tmp, "w") as zo:
        for item in zi.infolist():
            data = zi.read(item.filename)
            if item.filename in tables:
                t = json.loads(data)
                for pool in t["pools"]:
                    pool.setdefault("conditions", []).append(wet_condition())
                data = json.dumps(t, indent=2).encode()
                done.add(item.filename)
            zo.writestr(item, data, compress_type=item.compress_type)
    assert done == tables, f"loot tables not found: {tables - done}"
    shutil.move(tmp, out)
    print(out, hashlib.sha256(out.read_bytes()).hexdigest()[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
