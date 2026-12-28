"""Compose candidate environments from a library of rules (12-23).

Each rule is one part with its source, its in-game checks and the sentence of the hand-written world knowledge. An
environment is a list of rule ids; the composer writes configs/worlds/<env>.yaml (built by setup/build_world.py, checked
by scripts/check_world.py) and run_data/memory/wk_handwritten_<env>.json.

    python setup/compose_envs.py [--ore N]      # writes every environment of ENVS

Rules taken unchanged from the 12-22 configs (multi_primitive, multi_fire_v2, multi_mine) are read from those files by id.
Every environment: the standard game except hostile creatures (game: block), ore veins per chunk times N (count only,
heights as in the standard game), rule log on.
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
W = ROOT / "configs" / "worlds"
HIT = 'net.minecraft.block.Block.worldRuleHit("{id}", this.world, {pos}, "\\"{k}\\": \\"{v}\\"");'

GAME = {"mobs": False, "keep_inventory": False, "night_vision": False, "daylight_cycle": True, "hold_weather": False,
        "hidden_ore": False, "auto_pickaxe": False}


def old(world: str, ids: tuple) -> list:
    c = yaml.safe_load((W / f"{world}.yaml").read_text())
    return [r for r in c["rules"] if r.get("id") in ids and r.get("enabled", True)]


def ore_rule(n: int) -> dict:
    e = [("Features.States.COAL_ORE, 17)).range(128).square().func_242731_b(20)", 20),
         ("Features.States.IRON_ORE, 9)).range(64).square().func_242731_b(20)", 20),
         ("Features.States.GOLD_ORE, 9)).range(32).square().func_242731_b(2)", 2),
         ("Features.States.REDSTONE_ORE, 8)).range(16).square().func_242731_b(8)", 8)]
    edits = [[a, a.rsplit("(", 1)[0] + f"({c * n})"] for a, c in e]
    d = "Features.States.DIAMOND_ORE, 8)).range(16).square()"
    edits.append([d, d + f".func_242731_b({n})"])
    return {"kind": "java_patch", "id": "ORE", "enabled": True, "file": "net/minecraft/world/gen/feature/Features", "edits": edits,
            "origin": "setting, not a rule: stands in for Optimus-1's hidden ore placement, which is off",
            "truth": f"coal, iron, gold, redstone and diamond veins are {n} times as many per chunk; vein size and heights as in the standard game"}


WEAR = {"kind": "java_patch", "id": "W1", "enabled": True, "file": "net/minecraft/entity/player/PlayerEntity", "edits": [[
    "      float f = this.inventory.getDestroySpeed(state);\n",
    "      float f = this.inventory.getDestroySpeed(state);\n"
    "      ItemStack worldTool = this.getHeldItemMainhand(); // custom world: a worn tool digs slower\n"
    "      if (f > 1.0F && worldTool.isDamageable() && worldTool.getMaxDamage() > 0) {\n"
    "         float worldLeft = Math.max(0.1F, 1.0F - 8.0F * (float)worldTool.getDamage() / (float)worldTool.getMaxDamage());\n"
    "         f *= worldLeft;\n"
    "         if (worldLeft < 0.3F && !this.world.isRemote && this.world.getGameTime() % 100L == 0L) {\n"
    "            " + HIT.format(id="W1", pos="this.getPosition()", k="tool", v="worn") + "\n"
    "         }\n"
    "      }\n"]],
    "origin": "community: Durability Speed https://modrinth.com/project/durability-speed (2x when new, falling toward 0x at zero durability); "
              "Nayzy's Combat Realism https://modrinth.com/project/nayzys-combat-realism ; DurabilityPlus https://modrinth.com/plugin/durabilityplusplugin . "
              "Here: speed x max(0.1, 1 - 8 x used share), so the slowdown shows within one episode",
    "truth": "a tool digs slower the more it is worn: speed falls linearly and is one tenth once one eighth of its durability is used "
             "(a wooden pickaxe after about 7 blocks, a stone one after about 15, an iron one after about 28); a new tool is fast again"}
RAIN = {"kind": "java_patch", "id": "W2", "enabled": True, "file": "net/minecraft/entity/player/PlayerEntity", "edits": [[
    "      if (EffectUtils.hasMiningSpeedup(this)) {\n",
    "      if (this.world.isRainingAt(this.getPosition().up())) { // custom world: digging in the rain is slower\n"
    "         f *= 0.15F;\n"
    "         if (!this.world.isRemote && this.world.getGameTime() % 100L == 0L) {\n"
    "            " + HIT.format(id="W2", pos="this.getPosition()", k="weather", v="rain") + "\n"
    "         }\n"
    "      }\n\n"
    "      if (EffectUtils.hasMiningSpeedup(this)) {\n"]],
    "origin": "community: Harsh Rain https://modrinth.com/project/harsh-rain (mining and movement slower in rain without cover; no number on the page). Here: digging speed x 0.15",
    "truth": "while rain falls on the player (rain, and open sky above), breaking any block takes about seven times as long; under cover or after the rain the speed is normal"}
FURNACE = "net/minecraft/tileentity/AbstractFurnaceTileEntity"
FUEL = {"kind": "java_patch", "id": "F2", "enabled": True, "file": FURNACE, "edits": [
    ["   private boolean isBurning() {\n", "   private boolean worldHotFuel = false; // custom world: was the burning fuel coal or charcoal\n\n   private boolean isBurning() {\n"],
    ["               this.burnTime = this.getBurnTime(itemstack);\n",
     "               { Item worldFuel = itemstack.getItem(); this.worldHotFuel = worldFuel == net.minecraft.item.Items.COAL || worldFuel == net.minecraft.item.Items.CHARCOAL || worldFuel == net.minecraft.item.Items.COAL_BLOCK || worldFuel == net.minecraft.item.Items.LAVA_BUCKET || worldFuel == net.minecraft.item.Items.BLAZE_ROD; }\n"
     "               this.burnTime = this.getBurnTime(itemstack);\n"],
    ["            if (this.isBurning() && this.canSmelt(irecipe)) {\n",
     "            boolean worldMetal = this.items.get(0).getItem() == net.minecraft.item.Items.IRON_ORE || this.items.get(0).getItem() == net.minecraft.item.Items.GOLD_ORE; // custom world: metal ore smelts only on coal or charcoal\n"
     "            if (this.isBurning() && this.canSmelt(irecipe) && worldMetal && !this.worldHotFuel && this.world.getGameTime() % 100L == 0L) {\n"
     "               " + HIT.format(id="F2", pos="this.pos", k="block", v="furnace") + "\n"
     "            }\n\n"
     "            if (this.isBurning() && this.canSmelt(irecipe) && !(worldMetal && !this.worldHotFuel)) {\n"]],
    "origin": "community: Vintage Story https://wiki.vintagestory.at/Fuel (each fuel has a temperature: firewood 700, black coal 1200, charcoal 1300 degrees C, and an item smelts only on a fuel that is hot enough); "
              "Realistic Furnace https://www.curseforge.com/minecraft/mc-mods/realistic-furnace (a threshold per item). Here: two classes, wood fuels and coal fuels",
    "truth": "iron ore and gold ore smelt only while the furnace burns coal, charcoal, a coal block, a lava bucket or a blaze rod; on any other fuel the fuel burns and the ore stays"}
OPEN = {"kind": "java_patch", "id": "F3", "enabled": True, "file": FURNACE, "edits": [[
    "               ++this.cookTime;\n",
    "               if (this.world.isAirBlock(this.pos.up())) { // custom world: a furnace smelts only with open space above it\n"
    "                  ++this.cookTime;\n"
    "               } else if (this.world.getGameTime() % 100L == 0L) {\n"
    "                  " + HIT.format(id="F3", pos="this.pos", k="block", v="furnace") + "\n"
    "               }\n"]],
    "origin": "community: Valheim (a smelter stops within seconds when its smoke cannot escape) https://timesaver.gg/blog/valheim-smelter-blast-furnace-guide-kiln-eitr-refinery ; "
              "TerraFirmaCraft charcoal forge (the block above must be air) https://terrafirmacraft.github.io/Field-Guide/en_us/metalworking/charcoal_forge.html . Here: the block right above the furnace must be air",
    "truth": "a furnace smelts only while the block right above it is air; with any block there the fuel burns and the input stays"}
DEEP = {"kind": "tick", "id": "D1", "enabled": True, "name": "deep_torch", "lines": [
    "scoreboard objectives add w_deep dummy",
    "scoreboard players add #t w_deep 1",
    "execute if score #t w_deep matches 20.. as @a at @s if entity @s[y=0,dy=28] run fill ~-8 ~-6 ~-8 ~8 ~6 ~8 minecraft:air replace minecraft:torch",
    "execute if score #t w_deep matches 20.. as @a at @s if entity @s[y=0,dy=28] run fill ~-8 ~-6 ~-8 ~8 ~6 ~8 minecraft:air replace minecraft:wall_torch",
    "execute if score #t w_deep matches 20.. run scoreboard players set #t w_deep 0"],
    "origin": "community: Extra Hard Mode https://github.com/MLG-Fortress/ExtraHardMode (torches cannot be placed below y 30; the value is from a config comment); "
              "wMods MMS https://hangar.papermc.io/Weyland/wMods-MMS (torches go out from the second mine level down, a lantern keeps burning). Here: below height 30 a torch near the player goes out within a second",
    "truth": "while the player is below height 30, every torch within 8 blocks goes out and is gone within a second; a lantern stays"}

def flame_near() -> dict:
    """FLAME read from the light around the furnace instead of its six sides: block light 12 or more in the block above
    it or beside it, which a torch gives up to 2 blocks away (14 at the torch, one less per block). 12-24 s13: with the
    six-sides test 0 of 12 smelt commands of the rule-knowing agent worked in real terrain (the torch and the furnace
    are each put by a command, and did not end up touching)."""
    r = copy.deepcopy(old("multi_fire_v2", ("B4",))[0])
    side = ("(this.world.getBlockState(this.pos.north()).getLightValue() > 9 || this.world.getBlockState(this.pos.south()).getLightValue() > 9 || "
            "this.world.getBlockState(this.pos.east()).getLightValue() > 9 || this.world.getBlockState(this.pos.west()).getLightValue() > 9 || "
            "this.world.getBlockState(this.pos.up()).getLightValue() > 9 || this.world.getBlockState(this.pos.down()).getLightValue() > 9)")
    L = "this.world.getLightFor(net.minecraft.world.LightType.BLOCK, this.pos.{0}()) >= 12"
    near = "(" + " || ".join(L.format(d) for d in ("up", "north", "south", "east", "west")) + ")"
    n = sum(y.count(side) for _, y in r["edits"])
    assert n == 2, n
    r["edits"] = [[x, y.replace(side, near)] for x, y in r["edits"]]
    r["origin"] = r["origin"].replace("here a flame beside the furnace lights it", "here a flame within 2 blocks of the furnace lights it")
    r["truth"] = "a furnace lights and smelts only while a flame (a torch, fire or lava) burns within 2 blocks of it; without one the fuel and the input stay as they were"
    return r


def wear_k(k: int) -> dict:
    """WEAR with speed = max(0.1, 1 - k * damage / max damage); WEAR itself is k = 8."""
    r = copy.deepcopy(WEAR)
    r["edits"] = [[x, y.replace("1.0F - 8.0F *", f"1.0F - {k}.0F *")] for x, y in r["edits"]]
    assert f"{k}.0F *" in r["edits"][0][1]
    r["truth"] = (f"a tool digs slower the more it is worn: speed falls linearly and is one tenth once {0.9 / k:.2f} of its durability is used "
                  f"(a wooden pickaxe after about {round(59 * 0.9 / k)} blocks, a stone one after about {round(131 * 0.9 / k)}, an iron one after about {round(250 * 0.9 / k)}); a new tool is fast again")
    return r


MINE_P = {"kind": "mine", "state": "day-open", "block": "stone"}  # filled per check below
RULES = {  # id: (rule entries, checks, hand-written sentences)
    "FLINT": (lambda: old("multi_primitive", ("A1", "A2", "A3", "A4", "A5")), [
        {"kind": "script", "state": "here", "wait": 40, "expect": [["if block ~4 ~-1 ~ minecraft:gravel", True]]},
        {"kind": "mine", "state": "day-open", "block": "oak_log", "tool": "air", "expect": {"oak_log": 0}},
        {"kind": "mine", "state": "day-open", "block": "oak_log", "tool": "wooden_axe", "expect": {"oak_log": 1}},
        {"kind": "mine", "state": "day-open", "block": "oak_leaves", "tool": "air", "expect": {"stick": 1, "oak_log": 0}},
        {"kind": "helper", "typ": "craft", "item": "wooden_axe", "give": {"flint": 2, "stick": 1}, "expect": {"wooden_axe": 1}},
        {"kind": "helper", "typ": "craft", "item": "wooden_pickaxe", "give": {"flint": 3, "stick": 2, "crafting_table": 1}, "expect": {"wooden_pickaxe": 1}},
        {"kind": "helper", "typ": "craft", "item": "wooden_pickaxe", "give": {"oak_planks": 3, "stick": 2, "crafting_table": 1}, "expect": {"wooden_pickaxe": 0}}],
        ("multi_primitive", (0, 1, 2, 3))),
    "BURN": (lambda: old("multi_fire_v2", ("B2", "B3")), [
        {"kind": "script", "state": "day-open", "settle": 120, "pre": ["/scoreboard objectives add w_burn dummy", "/scoreboard players set #t w_burn 0", "/setblock ~2 ~ ~ minecraft:torch"], "wait": 200, "expect": [["if block ~2 ~ ~ minecraft:torch", True]]},
        {"kind": "script", "state": "day-open", "wait": 100, "expect": [["if block ~2 ~ ~ minecraft:air", True]], "pre": ["/scoreboard players set #t w_burn 1150"]}],
        ("multi_fire_v2", (0,))),
    "FLAME": (lambda: [flame_near()], [
        {"kind": "smelt", "state": "day-open", "input": "oak_log", "expect": "nothing", "noflame": True},
        {"kind": "smelt", "state": "night-open+torch", "input": "oak_log", "expect": "charcoal"},
        # the agent's own commands: place puts the torch one block in front, smelt puts the furnace next to it
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe": 1, "torch": 1}, "expect": {"charcoal": 0, "furnace": 0, "oak_log": 0}, "noflame": True},
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "torch_beside": True, "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe": 1}, "expect": {"charcoal": 1}, "noflame": True},
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "before": [["place", "torch", 1]], "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe": 1, "torch": 1}, "expect": {"charcoal": 1, "torch": -1}, "noflame": True}],
        ["A furnace does not light by itself: it lights and smelts only while a flame (a torch) burns within 2 blocks of it. Without a flame nothing comes out and the input and the fuel stay as they were. "
         "Before smelting, place a torch right in front of you (place torch), then smelt: the furnace is put down next to the torch. Torches are crafted from a stick and coal or charcoal."]),
    "DARK": (lambda: old("multi_fire_v2", ("B7",)), [
        {"kind": "script", "state": "day-room", "wait": 320, "pre": ["/effect clear @p", "/scoreboard objectives add w_burn dummy", "/scoreboard players set #t w_burn 0"], "expect": [["if entity @p[nbt={ActiveEffects:[{Id:20b}]}]", True]], "post": ["/effect clear @p"]},
        {"kind": "script", "state": "day-room+torch", "wait": 250, "pre": ["/effect clear @p", "/scoreboard objectives add w_burn dummy", "/scoreboard players set #t w_burn 0"], "expect": [["if entity @p[nbt={ActiveEffects:[{Id:20b}]}]", False]], "post": ["/effect clear @p"]},
        {"kind": "script", "state": "night-open", "wait": 320, "pre": ["/effect clear @p"], "expect": [["if entity @p[nbt={ActiveEffects:[{Id:20b}]}]", False]], "post": ["/effect clear @p"]}],
        ("multi_fire_v2", (2,))),
    "CAVE": (lambda: old("multi_mine", ("C1",)), [
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "iron_pickaxe", "expect": {"cobblestone": 0}, "noprop": True},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "iron_pickaxe", "beside": "oak_log", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open", "block": "iron_ore", "tool": "stone_pickaxe", "beside": "birch_log", "expect": {"iron_ore": 1}},
        {"kind": "helper", "typ": "place", "item": "oak_log", "give": {"oak_log": 2}, "expect": {"oak_log": -1}},
        # the same commands at the end of a tunnel (1 wide, 2 high, a wall right in front), where the rules are met
        {"kind": "helper", "typ": "place", "item": "oak_log", "arena": "tunnel", "give": {"oak_log": 2}, "expect": {"oak_log": -1}},
        {"kind": "helper", "typ": "craft", "item": "stone_pickaxe", "arena": "tunnel", "give": {"cobblestone": 3, "stick": 2, "crafting_table": 1, "wooden_pickaxe": 1}, "expect": {"stone_pickaxe": 1, "crafting_table": 0}},
        {"kind": "helper", "typ": "craft", "item": "stone_pickaxe", "give": {"cobblestone": 3, "stick": 2, "crafting_table": 1}, "expect": {"stone_pickaxe": 1, "crafting_table": 0}},
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "arena": "tunnel", "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe": 1}, "expect": {"charcoal": 1, "furnace": 0}},
        # on a staircase going down: the table goes onto the lower step ahead
        {"kind": "helper", "typ": "craft", "item": "stone_pickaxe", "arena": "stairs", "give": {"cobblestone": 3, "stick": 2, "crafting_table": 1, "wooden_pickaxe": 1}, "expect": {"stone_pickaxe": 1, "crafting_table": 0}},
        # the way out: straight up through 4 blocks of stone from a closed cell, and up from open ground
        {"kind": "helper", "typ": "up", "item": "", "n": 6, "rise": 6, "arena": "shaft", "give": {"cobblestone": 16, "stone_pickaxe": 1, "oak_log": 1}, "expect": {"stone_pickaxe": 0}},
        {"kind": "helper", "typ": "up", "item": "", "n": 3, "rise": 3, "give": {"dirt": 8}, "expect": {"dirt": -3}},
        # the same with the smelt helper and the pickaxe outside the hotbar (9 slots filled first)
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "arena": "shaft", "give": {"dirt": 1, "sand": 1, "gravel": 1, "andesite": 1, "diorite": 1, "granite": 1, "oak_sapling": 1, "wheat_seeds": 1, "furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe": 1}, "expect": {"charcoal": 1, "furnace": 0}},
        # no free ground at all (a closed cell): the helper mines the block ahead and puts the table there
        {"kind": "helper", "typ": "craft", "item": "stone_pickaxe", "arena": "shaft", "give": {"cobblestone": 3, "stick": 2, "crafting_table": 1, "wooden_pickaxe": 1}, "expect": {"stone_pickaxe": 1}},
        # a furnace left in front: craft does not open it, and the table still finds a place
        {"kind": "helper", "typ": "craft", "item": "stone_pickaxe", "before": [["place", "furnace", 1]], "give": {"cobblestone": 3, "stick": 2, "crafting_table": 1, "wooden_pickaxe": 1, "furnace": 1}, "expect": {"stone_pickaxe": 1, "crafting_table": 0, "cobblestone": -3}},
        {"kind": "helper", "typ": "smelt", "item": "oak_log", "fuel": "oak_planks", "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe": 1}, "expect": {"charcoal": 0, "furnace": 0, "oak_log": 0}}],
        ("multi_mine", (0,))),
    "WEAR": (lambda: [copy.deepcopy(WEAR)], [
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "tool_damage": 8, "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "stone_pickaxe", "tool_damage": 20, "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "stone_pickaxe", "tool_damage": 2, "expect": {"cobblestone": 1}}],
        ["A tool digs slower the more worn it is. A pickaxe that has mined a few blocks (a wooden one after about 5, a stone one after about 12, an iron one after about 25) is several times slower, and a block attacked for the usual time does not break. "
         "When mining stops giving blocks although the pickaxe is the right kind, craft a new pickaxe and mine with the new one; carry sticks and material for spare pickaxes."]),
    # 12-24: WEAR at a third of the pace. With the first WEAR (one tenth speed after an eighth of the durability) the
    # agent that was told the rules spent 4450 to 6640 steps on the cobblestone for a furnace. Here a wooden pickaxe
    # still mines what the stone stage needs; the rule is first met when many blocks are mined (iron and deeper).
    "WEAR3": (lambda: [wear_k(3)], [
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "tool_damage": 5, "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "tool_damage": 25, "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "stone_pickaxe", "tool_damage": 50, "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "stone_pickaxe", "tool_damage": 8, "expect": {"cobblestone": 1}},
        # the furnace comes back after a smelt even with a worn pickaxe (1/10 speed)
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe{Damage:50}": 1}, "expect": {"charcoal": 1, "furnace": 0}}],
        ["A tool digs slower the more worn it is. A pickaxe that has mined many blocks (a wooden one after about 15, a stone one after about 35, an iron one after about 70) is several times slower, and a block attacked for the usual time does not break. "
         "When mining stops giving blocks although the pickaxe is the right kind, craft a new pickaxe and mine with the new one; carry sticks and material for spare pickaxes."]),
    # 12-28 (user: "마모도를 더 빨리 닿게 했어야하나"): with WEAR3 and a morning start the stone tasks end before the rule
    # is met (ten finished stone episodes used 1 to 25 of a wooden pickaxe's 59; the limit is 18; one above it), so
    # no easy task fails on it and nothing is learned there. Twice the pace: one tenth speed after 0.15 of the
    # durability (wooden 9 blocks, stone 20, iron 38); 4 of those ten episodes pass 9.
    "WEAR6": (lambda: [wear_k(6)], [
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "tool_damage": 2, "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "tool_damage": 12, "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "stone_pickaxe", "tool_damage": 25, "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "stone_pickaxe", "tool_damage": 4, "expect": {"cobblestone": 1}},
        {"kind": "helper", "typ": "smelt", "item": "charcoal", "fuel": "oak_planks", "give": {"furnace": 1, "oak_log": 1, "oak_planks": 4, "wooden_pickaxe{Damage:50}": 1}, "expect": {"charcoal": 1, "furnace": 0}}],
        ["A tool digs slower the more worn it is. A pickaxe that has mined some blocks (a wooden one after about 8, a stone one after about 18, an iron one after about 35) is several times slower, and a block attacked for the usual time does not break. "
         "When mining stops giving blocks although the pickaxe is the right kind, craft a new pickaxe and mine with the new one; carry sticks and material for spare pickaxes."]),
    "RAIN": (lambda: [copy.deepcopy(RAIN)], [
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "wooden_pickaxe", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-open-rain", "settle": 150, "block": "stone", "tool": "wooden_pickaxe", "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-room+torch-rain", "settle": 20, "block": "stone", "tool": "wooden_pickaxe", "expect": {"cobblestone": 1}}],
        ["Rain slows digging. While rain falls on you, breaking any block takes about seven times as long, so chopping and mining seem to do nothing. "
         "Work under cover (under the leaves of a tree, under an overhang, or below ground with blocks above your head), or wait until the rain stops."]),
    "FUEL": (lambda: [copy.deepcopy(FUEL)], [
        {"kind": "smelt", "state": "day-open", "input": "iron_ore", "fuel": "oak_planks", "expect": "nothing", "wait": 280},
        {"kind": "smelt", "state": "day-open", "input": "iron_ore", "fuel": "charcoal", "expect": "iron_ingot"},
        {"kind": "smelt", "state": "day-open", "input": "oak_log", "fuel": "oak_planks", "expect": "charcoal"},
        # the agent's own smelt command burns the fuel the agent names and makes no charcoal by itself
        {"kind": "helper", "typ": "smelt", "item": "iron_ingot", "fuel": "oak_planks", "give": {"furnace": 1, "iron_ore": 1, "oak_log": 2, "oak_planks": 6, "stone_pickaxe": 1, "torch": 1}, "expect": {"iron_ingot": 0, "furnace": 0, "iron_ore": 0}},
        {"kind": "helper", "typ": "smelt", "item": "iron_ingot", "fuel": "coal", "give": {"furnace": 1, "iron_ore": 1, "coal": 2, "stone_pickaxe": 1, "torch": 1}, "expect": {"iron_ingot": 1}},
        {"kind": "helper", "typ": "smelt", "item": "iron_ingot", "give": {"furnace": 1, "iron_ore": 1, "coal": 2, "stone_pickaxe": 1, "torch": 1}, "expect": {"iron_ingot": 0}}],
        ["Iron ore and gold ore smelt only on coal or charcoal. With logs, planks or sticks as fuel the fuel burns away and the ore stays in the furnace. "
         "Make charcoal first: smelt a log with planks as the fuel (that works), then smelt the ore with the charcoal as the fuel. Coal from coal ore works too, when you have it."]),
    # 12-24 (user): back in the set. What cannot be seen cannot be mined: rock and ore mined in the dark give nothing.
    "DIM": (lambda: [dict(r, enabled=True, origin="in the dark you cannot see what you mine (user, 12-24); the rule of the 12-21 dark_stone world")
                     for r in yaml.safe_load((W / "multi_fire_v2.yaml").read_text())["rules"] if r.get("id") == "B1"], [
        {"kind": "mine", "state": "day-open", "block": "stone", "tool": "iron_pickaxe", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-room", "block": "stone", "tool": "iron_pickaxe", "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-room+torch", "block": "stone", "tool": "iron_pickaxe", "expect": {"cobblestone": 1}},
        {"kind": "mine", "state": "day-room", "block": "iron_ore", "tool": "iron_pickaxe", "expect": {"iron_ore": 0}},
        {"kind": "mine", "state": "day-room+torch", "block": "iron_ore", "tool": "iron_pickaxe", "expect": {"iron_ore": 1}},
        {"kind": "mine", "state": "night-open", "block": "stone", "tool": "iron_pickaxe", "expect": {"cobblestone": 0}},
        {"kind": "mine", "state": "day-room", "block": "oak_log", "tool": "iron_axe", "expect": {"oak_log": 1}}],
        ["Rock and ore mined in the dark give nothing. Stone and every ore drop their item only when the light at the block is 10 or more: daylight on the open surface, or a torch right next to the block. "
         "Underground, in a closed room and at night the block breaks and nothing drops. Before mining underground, place a torch next to the block you will mine (place torch) and mine only blocks beside a torch; "
         "carry several torches and put a new one down every few blocks. Torches are crafted from a stick and coal or charcoal: mine coal ore in daylight on the surface, "
         "or mine 8 stone in daylight, craft a furnace and smelt a log into charcoal."]),
    "OPEN": (lambda: [copy.deepcopy(OPEN)], [
        {"kind": "smelt", "state": "day-open", "input": "oak_log", "above": "cobblestone", "expect": "nothing"},
        {"kind": "smelt", "state": "day-open", "input": "oak_log", "expect": "charcoal"}],
        ["A furnace needs open space above it. If any block stands directly on top of the furnace (rock, dirt, a torch), the fuel burns but nothing smelts. "
         "Place the furnace where the block above it is air, or dig the block above it away; underground, dig one block out of the ceiling above the furnace."]),
    "DEEP": (lambda: [copy.deepcopy(DEEP)], [
        {"kind": "script", "state": "day-open", "pre": ["/fill ~-2 19 ~-2 ~2 23 ~2 minecraft:bedrock hollow", "/tp @p ~ 20 ~", "/setblock ~1 ~ ~ minecraft:torch", "/setblock ~-1 ~ ~ minecraft:lantern"], "wait": 60,
         "expect": [["if block ~1 ~ ~ minecraft:air", True], ["if block ~-1 ~ ~ minecraft:lantern", True]]},
        {"kind": "script", "state": "day-open", "pre": ["/setblock ~2 ~ ~ minecraft:torch"], "wait": 60, "expect": [["if block ~2 ~ ~ minecraft:torch", True]], "post": ["/setblock ~2 ~ ~ minecraft:air"]},
        {"kind": "helper", "typ": "craft", "item": "lantern", "give": {"iron_nugget": 8, "torch": 1, "crafting_table": 1}, "expect": {"lantern": 1}}],
        ["Below height 30 torches do not stay lit: a torch placed there goes out and is gone within a second. A lantern keeps burning at any depth "
         "(craft: 1 torch surrounded by 8 iron nuggets on a crafting table; 1 iron ingot gives 9 nuggets). Craft a lantern before going below height 30 and place the lantern where you work."]),
}
ORDER_NOTE = {
    # 12-23 s7: the row that was told the rules walked around caves near the surface for 10000 steps and mined 2 to 9
    # blocks; it never dug down. This note is how a person who knows the prop rule gets down to the ore.
    ("CAVE",): "To reach ore, dig a staircase down yourself; walking around caves near the surface rarely finds it. One step of the staircase has three blocks to mine: face the way you go and, looking straight ahead (pitch 0), mine the block in front at eye level; then look down about 50 degrees and hold attack until the block in front of your feet and the block under it are gone; then walk forward one block (you drop one level). The opening must be 3 blocks high: with only the lower two blocks mined you can go down but cannot jump back up the steps. Place a log before the first step and again after every third step, so each block you mine is within 4 blocks of a log. Do not use steve to dig: it does not place logs. Iron ore lies at any height below y 60, gold below y 30, redstone and diamond below y 15; watch the tunnel walls for ore as you go down.",
    ("FLAME",): "The first torch needs coal: charcoal comes out of a furnace, and a furnace does not work before a flame touches it. So mine coal ore before the first smelt (stone with black spots; common in hillsides, cave walls and a few blocks under the surface) and craft torches from the coal.",
    ("FLAME", "DARK"): "Because of these rules the order matters: torches need coal or charcoal, and charcoal needs a lit furnace, which needs a flame beside it. So get coal first (coal ore near the surface), craft torches, and only then smelt or go underground.",
    ("CAVE", "WEAR"): "Props and spare pickaxes both need wood, and there is none underground. Before going down gather at least 12 logs: a prop for every third step of the staircase, and planks and sticks for the spare pickaxes and for the tools the task asks for. A log you placed can be mined and carried along once you are past it. If you run out of wood underground, go back to the surface: walk up your own staircase, or use the up command (it needs one cobblestone or dirt block for each level).",
    ("CAVE", "WEAR3"): "Props and spare pickaxes both need wood, and there is none underground. Before going down gather at least 12 logs: a prop for every third step of the staircase, and planks and sticks for the spare pickaxes and for the tools the task asks for. A log you placed can be mined and carried along once you are past it. If you run out of wood underground, go back to the surface: walk up your own staircase, or use the up command (it needs one cobblestone or dirt block for each level).",
}
ENVS = {  # name: (rule parts, one line on what the combination is for)
    "flint_age": (["FLINT", "WEAR", "FUEL"], "held item (wood) -> tool wear (stone) -> fuel in the furnace (iron)"),
    "fading_fire": (["BURN", "FLAME", "DARK", "DEEP"], "a torch is gone for three reasons (time, rain, depth); flame beside the furnace; light"),
    # 12-24: the three rules that passed the three checks (not told by a command's failure text, not passed by chance, solvable to diamond when known)
    "tool_wear_flame": (["FLINT", "WEAR3", "FLAME"], "logs need a tool (wood) -> tool wear (stone) -> a flame by the furnace (iron)"),
    "dark_wear": (["DIM", "WEAR3", "FUEL"], "light at the mined block (stone) -> tool wear (stone) -> fuel in the furnace (iron)"),
    "dark_wear6": (["DIM", "WEAR6", "FUEL"], "as dark_wear with the wear at twice the pace, so that the stone tasks meet it"),
    "hard_rock": (["CAVE", "WEAR3", "OPEN"], "two rules on the mining step (prop, wear); the block above the furnace"),
    "wet_season": (["RAIN", "BURN", "FLAME", "DARK"], "weather on two steps (digging, torches); flame; light"),
    "deep_mine": (["CAVE", "DARK", "BURN", "DEEP", "FUEL"], "prop and light on the mining step; depth; fuel"),
    "long_chain": (["FLINT", "CAVE", "FLAME", "FUEL", "DARK", "DEEP"], "one rule or more first met in each of wood, stone, iron and the deep groups"),
    "smelter": (["FLAME", "FUEL", "OPEN", "WEAR3"], "three rules on the smelting step (flame, fuel, open space); tool wear"),
    # 12-23 (user's criteria): rules act on mining and smelting underground, are met at the stone and iron levels and again,
    # with another ore, depth and tool, at the gold, redstone and diamond levels; no surface-only rule
    "mine_smelt": (["CAVE", "WEAR", "FLAME", "FUEL"], "two rules on the mining step with one symptom (prop, wear); two rules that the smelting step needs together (flame, fuel)"),
    # 12-23 s2: with FLAME the first smelt needs a torch and the first torch needs coal; the agent that was told the rules
    # planned coal and torches before the furnace and spent 130 to 210 turns looking for coal on the surface (iron pickaxe
    # and gold ingot tasks, 2 of 2; the torch task needs coal or charcoal anyway). Finding coal is not a rule to learn, so
    # FLAME is out. FUEL keeps a way past without coal: charcoal from a log on planks.
    "prop_slowwear_fuel": (["CAVE", "WEAR3", "FUEL"], "prop on every block of rock from the stone stage on; wear first met when many blocks are mined (iron and deeper); fuel on the smelting step"),
    "prop_wear_fuel": (["CAVE", "WEAR", "FUEL"], "two rules on the mining step with one symptom (prop, wear); fuel on the smelting step"),
}


def adapt(ch: dict, parts: list) -> dict:
    """A check of one rule, changed so the other rules of the environment do not decide its outcome."""
    c = {k: v for k, v in ch.items() if k not in ("noprop", "noflame")}
    rock = c["kind"] == "mine" and c.get("block") in ("stone", "iron_ore", "coal_ore")
    if "CAVE" in parts and rock and not ch.get("noprop") and "beside" not in c:
        c["beside"] = "oak_log"
    if "FLAME" in parts and c["kind"] == "smelt" and not ch.get("noflame") and "torch" not in c.get("state", ""):
        c["state"] = "night-open+torch"
    if "FLAME" in parts and c["kind"] == "helper" and c.get("typ") == "smelt" and not ch.get("noflame"):
        c["before"] = [["place", "torch", 1]]
        c["give"] = {**(c.get("give") or {}), "torch": max(1, (c.get("give") or {}).get("torch", 0))}  # the torch the command places
    if "OPEN" in parts and c["kind"] == "smelt" and "torch" in c.get("state", "") and "above" not in c:
        pass  # the check's torch stands beside the furnace, not on it
    if "DEEP" in parts and c["kind"] == "script" and "day-room" in c.get("state", ""):
        pass  # the check room is at the surface
    return c


def statements(parts: list) -> list:
    out = []
    for p in parts:
        s = RULES[p][2]
        if isinstance(s, tuple):
            d = json.loads((ROOT / "run_data" / "memory" / f"wk_oracle_cw_{s[0]}.json").read_text())
            out += [d[i]["statement"] for i in s[1]]
        else:
            out += s
    out += [v for k, v in ORDER_NOTE.items() if all(x in parts for x in k)]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--time", type=float, default=1, help="this world's time limit, times the paper's minutes (time_limit_times; scripts/batch.sh passes it on)")
    ap.add_argument("--ore", type=int, default=6, help="ore veins per chunk times N; 1 = the real game; 6 = the experiments (user decision 12-24: at 1 finding ore took 64-91% of the steps)")
    ap.add_argument("--only", default="")
    ap.add_argument("--suffix", default="", help="added to every name written, so that a new version does not replace files a running batch uses")
    a = ap.parse_args()
    for name, (parts, why) in ENVS.items():
        if a.only and name not in a.only.split(","):
            continue
        rules = [r for p in parts for r in RULES[p][0]()] + ([ore_rule(a.ore)] if a.ore > 1 else [])
        key, name = name, name + a.suffix
        truths = []
        for r in rules:
            if r.get("truth") and r["truth"] not in truths and r["id"] != "ORE":
                truths.append(r["truth"])
        start = {"time": [[0, 10000, 0.8], [22000, 24000, 0.2]], "rain": 0.3}
        if "FLINT" in parts:
            start["commands"] = ["/fill ~3 ~-1 ~-2 ~6 ~ ~2 minecraft:gravel"]
        checks = [{"kind": "start"}, {"kind": "game", "expect": {"keepInventory": False, "doDaylightCycle": True, "doMobSpawning": False, "night_vision": False, "hostile_near": False}}]
        checks += [adapt(c, parts) for p in parts for c in RULES[p][1]]
        cfg = {"name": name, "type": f"candidate environment (12-23): {why}", "parts": parts,
               "summary": "; ".join(f"({i}) {t}" for i, t in enumerate(truths, 1)),
               "base_jar": "run_data/infra/mcprec-6.13-saveall.jar", "rule_log": True, "hazards": {"lava": "on"},
               "game": dict(GAME), "ore_count_times": a.ore, "time_limit_times": a.time, "rules": rules, "start": start, "checks": checks}
        (W / f"{name}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, width=200, allow_unicode=True))
        wk = [{"statement": s, "situation": "", "action": "", "result": "", "verdict": "Supported", "k": 3, "n": 3,
               "source": f"hand-written (rules of environment {key})"} for s in statements(parts)]
        mem = ROOT / "run_data" / "memory"
        mem.mkdir(parents=True, exist_ok=True)
        (mem / f"wk_handwritten_{name}.json").write_text(json.dumps(wk, indent=1))
        name = key
        print(f"{name}: {len(rules)} rule entries ({', '.join(parts)}), {len(checks)} checks, {len(wk)} hand-written sentences")
    for n in (1, 3, 6):  # the standard game with the ore count only: to measure N
        if a.only and "standard" not in a.only.split(","):
            break
        c = yaml.safe_load((W / "standard.yaml").read_text())
        c["name"] = f"standard_n{n}{a.suffix}"
        c["rules"] = [ore_rule(n)] if n > 1 else []
        c["ore_count_times"] = n
        c["start"] = {"time": [[0, 10000, 0.8], [22000, 24000, 0.2]], "rain": 0.3}
        c["hazards"] = {"lava": "on"}
        c["checks"] = c["checks"] + [{"kind": "count", "block": "iron_ore", "y": [5, 60], "r": 32, "expect": ["100..999", "1000..100000"]},
                                     {"kind": "count", "block": "diamond_ore", "y": [1, 16], "r": 32, "expect": "some"}]
        (W / f"standard_n{n}{a.suffix}.yaml").write_text(yaml.safe_dump(c, sort_keys=False, width=200, allow_unicode=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
