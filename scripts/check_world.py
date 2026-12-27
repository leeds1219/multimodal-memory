"""One command per custom world: build, reproducibility, seeded starts, and the in-game check of its rules, no LLM.

  1. build    setup/build_world.py: the world jar from configs/worlds/<name>.yaml (run_data/infra/worlds/<name>.jar)
  2. repro    the jar built twice gives the same sha256; the seeded start draws (setup/world_start.py) are identical twice
  3. in-game  the config's `checks:` run where the agent really acts (MineRL 1.0.2 / MC 1.16.5, scripted, no LLM):
     mine         a block (optionally standing on `below`, with `beside` against its east face) with a tool (optionally
                  worn: `tool_damage`; `tool_kept` checks whether it survived) in a state; compares the items gained to `expect`
     smelt        a furnace with `input` and `fuel` (coal) next to the agent (`expect: nothing` = no new item comes out); after 12 s it is broken, its contents are picked up
     block_after  place a block (at height `y`, or a torch at the agent's feet), wait `wait` ticks, is it `expect` now
     game         the game settings as the episode starts, before the script changes anything: game rules (keepInventory,
                  doDaylightCycle, doWeatherCycle, doMobSpawning, doImmediateRespawn), night_vision, hostile_near and
                  animal_near (within 128 blocks, after 200 ticks), compared to `expect`
     start        (first check, with --world-start) the day time the episode began with, read back by bisection;
                  compared after the run with the seeded start episode.py recorded in result.json (OPTIMUS_WORLD_CFG)
     helper       the agent's own command (craft, smelt with `fuel`, equip, place; `before`: [[typ, item, n], ...] run first), with this world's
                  helper recipes): clear the inventory, `give` items, run `typ item n`, compare the items gained to `expect`
     effect_in    stand in `block` (placed at the feet) for `wait` ticks: does the player have potion effect id `effect`
     script       `pre` commands (relative ~ coordinates are the agent's), wait `wait` ticks, then each [condition, bool] in
                  `expect` ("if block ~2 ~ ~ minecraft:air", "if entity @e[...]") is read back as a marker; `post` cleans up
     brightness   mean pixel value (0-255) of the ground in the agent's view (rows 40-88%: below the sky, above the hotbar) in a state, looking at `pitch`, after `wait` ticks
     daytime_rate with the daylight cycle on, how far day time advances in `ticks` ticks (in [lo, hi] of `expect`)
     States: day-open / night-open (+torch) on a bedrock floor, day-room (+torch) in a sealed bedrock room, -rain.
     Walls, floor and supports are bedrock, so the agent's extra swings cannot open the room to daylight.
     Conditions are read back through the inventory (a command gives a marker item when it holds), not the chat log.

    python scripts/check_world.py configs/worlds/<name>.yaml --gpu 4 --port 28900 [--out run_data/state/worlds_check/<name>]
Results: <out>/check.json (build, repro, start, checks with expected vs observed, pass), summary on stdout.
"""
from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paths  # noqa: E402,F401

TASK = "o1_wooden_00"  # any short task: the script never plays it
Y = 100
MARK = "minecraft:emerald"  # marker item: given when a checked condition holds
STATES = {  # name: (place, day time, rain, torch)
    "day-open": ("open", 6000, False, False), "night-open": ("open", 18000, False, False),
    "night-open+torch": ("open", 18000, False, True), "day-room": ("room", 6000, False, False),
    "day-room+torch": ("room", 6000, False, True), "day-open-rain": ("open", 6000, True, False),
    "day-room+torch-rain": ("room", 6000, True, True),
}


def scripted(cfg, env, obs, instruction, mon, ep, logger, **kw):
    """Stands in for vlm_agent.run_task inside episode.py."""
    from inventory import inv_counts

    wcfg = yaml.safe_load(open(os.environ["CHECK_WORLD_CFG"]))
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

    def marker(cond: str) -> bool:  # cond: the part after "execute ", e.g. "if block 1 2 3 minecraft:air"
        inv0 = step(2).get("emerald", 0)
        cmd(f"/execute {cond} run give @p {MARK} 1")
        inv1 = step(5).get("emerald", 0)
        return inv1 > inv0

    start_time = daylight_seen = None
    if wcfg.get("checks") and wcfg["checks"][0]["kind"] == "start" and os.environ.get("OPTIMUS_WORLD_CFG"):
        cmd("/scoreboard objectives add w_chk dummy")
        cmd("/execute store result score #t w_chk run time query daytime")  # the time is stored first: reading the rule takes ticks
        cmd("/execute store result score #g w_chk run gamerule doDaylightCycle")
        daylight_seen = marker("if score #g w_chk matches 1")  # read before the next line switches the cycle off
        cmd("/gamerule doDaylightCycle false")
        lo, hi = 0, 23999
        while lo < hi:
            mid = (lo + hi) // 2
            lo, hi = (lo, mid) if marker(f"if score #t w_chk matches {lo}..{mid}") else (mid + 1, hi)
        start_time = lo
    game_seen = None
    if any(c["kind"] == "game" for c in wcfg.get("checks", [])):
        # The game settings as the episode starts (setup/world_start.py reset_commands), read before the lines below
        # change them: each game rule as 0/1, night vision on the player, hostile creatures within 128 blocks.
        cmd("/scoreboard objectives add w_chk dummy")
        game_seen = {}
        for rule in ("keepInventory", "doDaylightCycle", "doWeatherCycle", "doMobSpawning", "doImmediateRespawn"):
            cmd(f"/execute store result score #g w_chk run gamerule {rule}")
            game_seen[rule] = marker("if score #g w_chk matches 1")
        if daylight_seen is not None:  # the start check above already switched the cycle off
            game_seen["doDaylightCycle"] = daylight_seen
        game_seen["night_vision"] = marker("if entity @p[nbt={ActiveEffects:[{Id:16b}]}]")
        step(200)  # creatures that spawned before the reset commands ran would still be here
        game_seen["hostile_near"] = any(marker(f"if entity @e[type=minecraft:{m},distance=..128]")
                                        for m in ("zombie", "skeleton", "creeper", "spider"))
        game_seen["animal_near"] = any(marker(f"if entity @e[type=minecraft:{m},distance=..128]")
                                       for m in ("cow", "pig", "sheep", "chicken"))
    for c in ("/gamerule doMobSpawning false", "/gamerule doDaylightCycle false", "/gamerule doWeatherCycle false",
              "/kill @e[type=!player]", "/gamerule doTileDrops true"):
        cmd(c)
    step(40)
    loc = obs["location_stats"]
    x0, z0 = math.floor(float(loc["xpos"])), math.floor(float(loc["zpos"]))
    places = {"open": (x0, z0), "room": (x0 + 20, z0)}
    for place, (x, z) in places.items():
        cmd(f"/fill {x - 3} {Y - 1} {z - 3} {x + 3} {Y + 12} {z + 3} minecraft:air")
        if place == "room":
            cmd(f"/fill {x - 2} {Y - 1} {z - 2} {x + 2} {Y + 3} {z + 2} minecraft:bedrock hollow")
        else:
            cmd(f"/fill {x - 2} {Y - 1} {z - 2} {x + 2} {Y - 1} {z + 2} minecraft:bedrock")
    step(20)

    def enter(name: str):
        if name in STATES:
            place, time, rain, torch = STATES[name]
        else:  # "<open|room>@<day time>[+rain][+torch]": any day time, for probing a light rule over the day
            import re
            m = re.fullmatch(r"(open|room)@(\d+)(\+rain)?(\+torch)?", name)
            place, time, rain, torch = m.group(1), int(m.group(2)), bool(m.group(3)), bool(m.group(4))
        x, z = places[place]
        cmd(f"/time set {time}")
        cmd("/weather rain 1000000" if rain else "/weather clear 1000000")
        cmd(f"/tp @p {x + 0.5} {Y} {z + 0.5} 0 0")
        cmd(f"/setblock {x} {Y} {z} " + ("minecraft:torch" if torch else "minecraft:air"))
        step(30)
        return x, z

    rows = []
    for i, ch in enumerate(wcfg.get("checks", [])):
        kind, row = ch["kind"], {"check": ch}
        if kind == "start":
            row |= {"observed": start_time, "pass": None}  # judged in main() against result.json
        elif kind == "game":  # expect: {name: bool, ...} over the names read above; names left out are only reported
            row |= {"observed": game_seen, "pass": all(game_seen.get(k) == v for k, v in ch["expect"].items())}
        elif kind == "mine":
            x, z = enter(ch["state"])
            step(int(ch.get("settle", 0)))  # steps waited in the state before mining (rain fades in; does time pass?)
            if "y" in ch:  # a sealed bedrock pocket at depth `y`, lit by a torch so light rules stay out of it
                yd = int(ch["y"])
                cmd(f"/fill {x - 2} {yd - 1} {z - 2} {x + 2} {yd + 3} {z + 2} minecraft:bedrock hollow")
                cmd(f"/tp @p {x + 0.5} {yd} {z + 0.5} 0 0")
                cmd(f"/setblock {x} {yd} {z} minecraft:torch")
                step(20)
            yb = int(ch.get("y", Y))
            tool = ch.get("tool", "air")
            dmg = f"{{Damage:{int(ch['tool_damage'])}}}" if "tool_damage" in ch else ""
            cmd(f"/replaceitem entity @p weapon.mainhand minecraft:{tool}{dmg}")
            cmd(f"/setblock {x} {yb} {z + 1} minecraft:{ch.get('below', 'bedrock')}")
            cmd(f"/setblock {x} {yb + 1} {z + 1} minecraft:{ch['block']}")
            cmd(f"/setblock {x + 1} {yb + 1} {z + 1} minecraft:{ch.get('beside', 'air')}")
            inv0 = step(20, camera=[0, 0])
            step(100, attack=1)
            inv1 = step(30)
            cmd(f"/setblock {x + 1} {yb + 1} {z + 1} minecraft:air")
            cmd("/kill @e[type=item]")
            got = {k: inv1.get(k, 0) - inv0.get(k, 0) for k in ch["expect"]}
            if "light_at_most" in ch or "light_at_least" in ch:  # the light level the agent is shown in this state
                import numpy as np
                lv = float(np.asarray(state["obs"]["location_stats"]["light_level"]).reshape(-1)[0])
                ok_ = lv <= ch.get("light_at_most", 99) and lv >= ch.get("light_at_least", -1)
                row |= {"observed": {**got, "light_level": lv}, "pass": got == ch["expect"] and ok_}
            elif "tool_kept" in ch:  # after mining: does the player still hold the tool (or did it break)?
                got["tool_kept"] = marker(f'if entity @p[nbt={{SelectedItem:{{id:"minecraft:{tool}"}}}}]')
                row |= {"observed": got, "pass": got == {**ch["expect"], "tool_kept": bool(ch["tool_kept"])}}
            else:
                row |= {"observed": got, "pass": got == ch["expect"]}
        elif kind == "smelt":  # furnace next to the agent; after the wait it is broken so its contents drop and are picked up
            x, z = enter(ch.get("state", "day-open"))  # in a `+torch` state the torch stands next to the furnace
            fx, fz = x + 1, z
            if "torch" not in ch.get("state", ""):  # torches an earlier check left near the spot (12-24 tool_wear_flame: a flame rule's "no flame" check found one)
                for t in ("torch", "wall_torch"):
                    cmd(f"/fill {x - 4} {Y - 1} {z - 4} {x + 5} {Y + 3} {z + 4} minecraft:air replace minecraft:{t}")
            inv0 = step(5)
            cmd(f'/setblock {fx} {Y} {fz} minecraft:furnace{{Items:[{{Slot:0b,id:"minecraft:{ch["input"]}",Count:1b}},'
                f'{{Slot:1b,id:"minecraft:{ch.get("fuel", "coal")}",Count:1b}}],CookTimeTotal:{int(ch.get("cook", 200))}s}}')  # NBT-made furnaces start at 0
            if ch.get("above"):  # a block right on top of the furnace (a rule on the space above it)
                cmd(f"/setblock {fx} {Y + 1} {fz} minecraft:{ch['above']}")
            step(int(ch.get("wait", 240)))
            cmd(f"/setblock {fx} {Y + 1} {fz} minecraft:air")
            cmd(f"/setblock {fx} {Y} {fz} minecraft:air destroy")
            inv1 = step(40)
            cmd("/kill @e[type=item]")
            got = {k: v - inv0.get(k, 0) for k, v in inv1.items() if v - inv0.get(k, 0) > 0}
            row |= {"observed": got, "pass": (got.get(ch["expect"], 0) >= 1) if ch["expect"] != "nothing"
                    else not any(k for k in got if k not in (ch["input"], ch.get("fuel", "coal"), "furnace"))}  # the broken furnace drops itself too
        elif kind == "block_after":
            x, z = enter("day-open")
            if ch.get("rel") == "torch":
                bx, by, bz = x + 1, Y, z - 1
            else:
                bx, by, bz = x + 2, int(ch["y"]), z + 2
            cmd(f"/setblock {bx} {by} {bz} minecraft:{ch['place']}")
            step(int(ch["wait"]))
            ok = marker(f"if block {bx} {by} {bz} minecraft:{ch['expect']}")
            row |= {"observed": ch["expect"] if ok else f"not {ch['expect']}", "pass": ok}
        elif kind == "count":  # how many `block` lie in y [lo, hi] within `r` blocks of the agent (fill-swap, then back)
            enter("day-open")
            lo, hi, rad = int(ch["y"][0]), int(ch["y"][1]), int(ch.get("r", 32))
            cmd("/scoreboard objectives add w_chk dummy")
            cmd("/scoreboard players set #n w_chk 0")
            for qx in (-rad, 0):
                for qz in (-rad, 0):
                    for y0 in range(lo, hi + 1, 24):
                        y1 = min(y0 + 23, hi)
                        box = f"{x0 + qx} {y0} {z0 + qz} {x0 + qx + rad - 1} {y1} {z0 + qz + rad - 1}"
                        cmd(f"/execute store result score #q w_chk run fill {box} minecraft:emerald_ore replace minecraft:{ch['block']}")
                        cmd(f"/fill {box} minecraft:{ch['block']} replace minecraft:emerald_ore")
                        cmd("/scoreboard players operation #n w_chk += #q w_chk")
                        if ch.get("pace"):  # let the server catch up between boxes (thousands of fluid blocks stall it)
                            step(int(ch["pace"]))
            step(5)
            bins = [(0, 0), (1, 9), (10, 99), (100, 999), (1000, 100000)]
            got = next((f"{a}..{b}" for a, b in bins if marker(f"if score #n w_chk matches {a}..{b}")), "?")
            want = ch["expect"]
            ok = got in want if isinstance(want, list) else (got == "0..0") if want == "none" else (got not in ("0..0", "?"))
            row |= {"observed": got, "pass": ok}
        elif kind == "helper":
            import craft_helpers
            from controller import Controller
            hx, hz = enter(ch.get("state", "day-open"))
            if STATES.get(ch.get("state", "day-open"), ("open",))[0] == "open":  # blocks an earlier check left around the agent
                cmd(f"/fill {hx - 2} {Y} {hz - 2} {hx + 2} {Y + 3} {hz + 2} minecraft:air")
                step(5)
            if ch.get("arena") == "tunnel":  # 1 wide, 2 high, 3 long; the agent at its end, a wall right in front
                cmd(f"/fill {hx - 1} {Y} {hz - 3} {hx + 1} {Y + 2} {hz + 1} minecraft:bedrock")
                cmd(f"/fill {hx} {Y} {hz - 2} {hx} {Y + 1} {hz} minecraft:air")
                step(5)
            if ch.get("arena") == "stairs":  # a 1-wide staircase going down in front (+z): the step ahead is one lower, the step behind one higher
                cmd(f"/fill {hx - 1} {Y - 2} {hz - 2} {hx + 1} {Y + 3} {hz + 2} minecraft:bedrock")
                cmd(f"/fill {hx} {Y} {hz} {hx} {Y + 1} {hz} minecraft:air")
                cmd(f"/fill {hx} {Y - 1} {hz + 1} {hx} {Y + 1} {hz + 1} minecraft:air")
                cmd(f"/fill {hx} {Y + 1} {hz - 1} {hx} {Y + 2} {hz - 1} minecraft:air")
                step(5)
            if ch.get("arena") == "shaft":  # a closed cell 2 high in stone, 4 blocks of stone above the head, then open air
                cmd(f"/fill {hx - 1} {Y} {hz - 1} {hx + 1} {Y + 5} {hz + 1} minecraft:stone")
                cmd(f"/fill {hx} {Y} {hz} {hx} {Y + 1} {hz} minecraft:air")
                step(5)
            if ch.get("torch_beside"):  # smelt puts the furnace one block in front (+z): the torch stands beside that block
                cmd(f"/setblock {hx + 1} {Y} {hz + 1} minecraft:torch")
            cmd("/clear @p")
            for it, n in (ch.get("give") or {}).items():
                cmd(f"/give @p minecraft:{it} {n}")
            for g in ch.get("give_nbt") or []:  # an item with data, e.g. "wooden_pickaxe{Damage:25} 1" (a worn tool)
                cmd(f"/give @p minecraft:{g}")
            inv0 = step(20)
            ctl = Controller(env, cfg, 10 ** 6, logger.info)
            ctl.step(env.noop_action(), "check")  # the controller's own view of the state (pitch for place)
            pre = [craft_helpers.run(ctl, t, it, int(k), "check") for t, it, k in ch.get("before") or []]  # the agent's commands first
            y_before = float(ctl.info["location_stats"]["ypos"])
            if ch["typ"] == "up":
                out = craft_helpers.climb(ctl, int(ch.get("n", 1)), "check")
            else:
                out = craft_helpers.run(ctl, ch["typ"], ch["item"], int(ch.get("n", 1)), "check", fuel=ch.get("fuel", ""))
            rose = round(float(ctl.info["location_stats"]["ypos"]) - y_before)
            row["before"] = pre
            inv1 = step(20)
            cmd("/kill @e[type=item]")
            if ch.get("torch_beside"):
                cmd(f"/setblock {hx + 1} {Y} {hz + 1} minecraft:air")
            got = {k: inv1.get(k, 0) - inv0.get(k, 0) for k in ch["expect"]}
            around = {f"{dx},{dy},{dz}": b for dx, dy, dz in ((0, 0, 1), (0, 0, 0), (0, -1, 0), (1, 0, 0), (0, 1, 1), (0, 0, -1), (0, 0, -2), (0, 0, -3), (0, 1, 0), (0, 1, -1), (0, 1, -2), (0, 0, 2), (1, 0, 1))
                      for b in ("torch", "wall_torch", "furnace", "oak_log", "crafting_table") if marker(f"if block {hx + dx} {Y + dy} {hz + dz} minecraft:{b}")}
            row |= {"observed": got, "helper": out, "rose": rose, "pass": got == ch["expect"] and rose >= int(ch.get("rise", 0)), "blocks_after": around}  # blocks_after: what stands around the start spot
            if "hand_damage_at_most" in ch:  # which copy the command left in hand
                mh = ((ctl.obs or {}).get("equipped_items") or {}).get("mainhand") or {}
                dm = mh.get("damage", -1)
                dm = int(dm.item() if hasattr(dm, "item") else dm)
                row["observed"] = {**got, "hand": str(mh.get("type")), "hand_damage": dm}
                row["pass"] = bool(row["pass"] and 0 <= dm <= int(ch["hand_damage_at_most"]))
            if ch.get("arena") == "shaft" or ch["typ"] == "up":
                cmd(f"/fill {hx - 1} {Y} {hz - 1} {hx + 1} {Y + 8} {hz + 1} minecraft:air")
            if ch.get("arena") == "tunnel":
                cmd(f"/fill {hx - 1} {Y} {hz - 3} {hx + 1} {Y + 2} {hz + 1} minecraft:air")
            if ch.get("arena") == "stairs":
                cmd(f"/fill {hx - 1} {Y} {hz - 2} {hx + 1} {Y + 3} {hz + 2} minecraft:air")
                cmd(f"/fill {hx - 1} {Y - 1} {hz - 2} {hx + 1} {Y - 1} {hz + 2} minecraft:bedrock")
        elif kind == "effect_in":
            x, z = enter("day-open")
            cmd("/effect clear @p")
            cmd(f"/setblock {x} {Y} {z} minecraft:{ch['block']}")
            step(int(ch.get("wait", 40)))
            ok = marker(f"if entity @p[nbt={{ActiveEffects:[{{Id:{int(ch['effect'])}b}}]}}]")
            cmd(f"/setblock {x} {Y} {z} minecraft:air")
            cmd("/effect clear @p")
            step(5)
            row |= {"observed": ok, "pass": ok == bool(ch["expect"])}
        elif kind == "script":
            if ch.get("state") != "here":  # "here": stay where the world's start put the agent (e.g. a void world's ledge)
                enter(ch.get("state", "day-open"))
            step(int(ch.get("settle", 0)))  # e.g. let rain fade out after a weather change (rain strength drops 0.01 per tick)
            for c in ch.get("pre", []):
                cmd(c)
            step(int(ch.get("wait", 40)))
            for c in ch.get("after", []):  # e.g. store a value read after the wait, before the conditions are tested
                cmd(c)
            step(2)
            got = [marker(cond) for cond, _ in ch["expect"]]
            for c in ch.get("post", []):
                cmd(c)
            step(5)
            row |= {"observed": got, "pass": got == [bool(v) for _, v in ch["expect"]]}
        elif kind == "brightness":
            x, z = enter(ch["state"])
            pitch = float(ch.get("pitch", 0))  # /tp rotation does not reach the MineRL camera: turn with the camera action
            step(1, camera=[pitch, 0])
            step(int(ch.get("wait", 60)))
            import numpy as np
            pov = np.asarray(state["obs"]["pov"])
            h = pov.shape[0]  # rows 40-88% of the frame: the ground ahead, below the night sky and above the hotbar
            v = round(float(pov[int(h * 0.4):int(h * 0.88)].mean()), 1)
            try:  # keep the frame for a look (the view is what the rule changes)
                from PIL import Image
                Image.fromarray(pov.astype("uint8")).save(Path(ep) / f"brightness_{i}_{ch['state']}.png")
            except Exception as e:  # noqa: BLE001
                logger.info(f"[check-world] frame not saved: {e}")
            step(1, camera=[-pitch, 0])
            lo, hi = ch["expect"]
            row |= {"observed": v, "pass": lo <= v <= hi}
        elif kind == "daytime_rate":
            enter("day-open")
            cmd("/scoreboard objectives add w_chk dummy")
            cmd("/time set 1000")
            cmd("/gamerule doDaylightCycle true")
            cmd("/execute store result score #a w_chk run time query daytime")
            step(int(ch["ticks"]))
            cmd("/execute store result score #b w_chk run time query daytime")
            cmd("/gamerule doDaylightCycle false")
            cmd("/scoreboard players operation #b w_chk -= #a w_chk")
            lo, hi = ch["expect"]
            ok = marker(f"if score #b w_chk matches {lo}..{hi}")
            band = next((f"{a}..{b}" for a, b in ((0, lo - 1), (hi + 1, 100000)) if marker(f"if score #b w_chk matches {a}..{b}")), None)
            row |= {"observed": f"{lo}..{hi}" if ok else band, "pass": ok}
        elif kind == "datapack":  # copy a data pack folder (repo-relative `dir`) into the running world's datapacks/, then /reload
            import shutil
            import save as save_mod
            wd = save_mod.world_dir(kw.get("mcdir"))
            src = paths.ROOT / ch["dir"]
            dst = wd / "datapacks" / src.name
            if not ch.get("inspect"):
                dst.parent.mkdir(exist_ok=True)
                shutil.copytree(src, dst, dirs_exist_ok=True)
                cmd("/reload")
                step(int(ch.get("wait", 100)))
            lvl = (wd / "level.dat").read_bytes() if (wd / "level.dat").exists() else b""
            import gzip
            try:
                lvl = gzip.decompress(lvl)
            except OSError:
                pass
            for lg in list(Path(kw["mcdir"]).rglob("latest.log"))[:1] if kw.get("mcdir") else []:  # the game's own log (the private game dir is removed after the run)
                shutil.copyfile(lg, Path(ep) / f"mc_latest_{i}.log")
            got = {"world_dir": str(wd), "in_world_folder": dst.exists(), "named_in_level_dat": f"file/{src.name}".encode() in lvl}
            row |= {"observed": got, "pass": got["in_world_folder"]}
        else:
            row |= {"observed": None, "pass": False, "error": f"unknown kind {kind}"}
        rows.append(row)
        logger.info(f"[check-world] {i} {row}")
    (Path(ep) / "checks.json").write_text(json.dumps(rows, indent=1))
    return {"success": False, "steps": state["t"]}


def inner() -> int:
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
    ap.add_argument("config")
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--out")
    ap.add_argument("--no-game", action="store_true", help="build, repro and start checks only")
    ap.add_argument("--world-start", action="store_true", help="apply the seeded start through episode.py (OPTIMUS_WORLD_CFG)")
    a = ap.parse_args()
    cfg_path = Path(a.config).resolve()
    wcfg = yaml.safe_load(open(cfg_path))
    name = wcfg["name"]
    out = Path(a.out or paths.ROOT / "run_data/state/worlds_check" / name).resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    b = subprocess.run([py, str(paths.ROOT / "setup/build_world.py"), str(cfg_path)], capture_output=True, text=True, check=True)
    r = subprocess.run([py, str(paths.ROOT / "setup/build_world.py"), str(cfg_path), "--repro"], capture_output=True, text=True)
    s = subprocess.run([py, str(paths.ROOT / "setup/world_start.py"), str(cfg_path)], capture_output=True, text=True)
    report = {"world": name, "build": json.loads(b.stdout.strip().splitlines()[-1]),
              "repro": json.loads(r.stdout.strip().splitlines()[-1]), "start": json.loads(s.stdout.strip().splitlines()[-1])}
    report["repro_pass"] = report["repro"]["repro"] and report["repro"]["sha256"] == report["build"]["sha256"] \
        and report["start"]["deterministic"]
    checks = None
    if not a.no_game:
        import chain
        jar = paths.ROOT / report["build"]["jar"]
        ch = chain.Chain(argparse.Namespace(method="baseline", world="nolava", save=None, knowledge=None,
                                            order=f"check_world_{name}", gpu=a.gpu, port=a.port, retries=0,
                                            stall_min=30.0, mock=True, seed_offset=0))
        ch.env_vars.update(OPTIMUS_ISOWORLD="1", OPTIMUS_SAVEALL_JAR=str(jar), CHECK_WORLD_CFG=str(cfg_path),
                           CHECK_MAX_MINUTES="30")  # 36,000 ticks for the scripted checks (the task's own limit is 3 minutes)
        if a.world_start or "game" in wcfg or (wcfg.get("checks") or [{}])[0].get("kind") == "start":
            ch.env_vars.update(OPTIMUS_WORLD_CFG=str(cfg_path),
                               OPTIMUS_HELPER_RECIPES=str(paths.ROOT / "run_data/infra/worlds" / f"{name}.helper"))
        popen = subprocess.Popen

        def swap(cmd, *args, **kw):  # chain.run_episode launches episode.py; launch it through this script instead
            cmd = [str(Path(__file__).resolve()) + " --inner" if str(c).endswith("episode.py") else c for c in cmd]
            cmd = [p for c in cmd for p in (c.split(" ") if c.endswith(" --inner") else [c])]
            return popen(cmd, *args, **kw)

        chain.subprocess.Popen = swap
        ep = out / "game"
        ep.mkdir(parents=True, exist_ok=True)
        res = ch.run_episode(TASK, ep)
        f = ep / "checks.json"
        checks = json.loads(f.read_text()) if f.exists() else None
        report["game_status"] = res.get("status")
        try:
            rj = json.loads((ep / "result.json").read_text())
            report["llm_calls"], report["cost_usd"] = rj.get("llm_calls"), rj.get("cost_usd")
            report["world_start"] = rj.get("world")
            for c in checks or []:  # the start check: day time read in game (before the agent acts) vs the seeded draw
                if c["check"]["kind"] == "start" and rj.get("world"):
                    want = rj["world"]["start"]["time"]
                    c |= {"expected": want, "pass": c["observed"] is not None and 0 <= c["observed"] - want <= 100}
        except FileNotFoundError:
            pass
    report["checks"] = checks
    report["checks_pass"] = None if checks is None else f"{sum(bool(c['pass']) for c in checks)}/{len(checks)}"
    (out / "check.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({k: report.get(k) for k in ("world", "repro_pass", "game_status", "checks_pass", "llm_calls")}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
