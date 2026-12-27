"""Tool: Optimus-1's own scripted helpers, equip / craft / smelt (the "equip", "craft", "smelt" commands).
Kept as released for the old worlds: their quirks (e.g. equipping with a full hotbar drops a stack) are part of what an
agent meets there. MM_TOOLS=ours (environments with a game: block): see ours().
OPTIMUS_EQUIPFIX=1 (world variant): equip does not drop anything; see equip_nodrop."""
from __future__ import annotations

import json
import os


def equip_nodrop(h, target_item: str):
    """Optimus-1's equip_item without its drop. Released: the item goes to an empty hotbar slot, or to a random one
    when the hotbar is full, where the item there is swapped onto the cursor and dropped when the inventory closes.
    Here: an item already in the hotbar is selected where it is; otherwise it is swapped with the item in the chosen
    hotbar slot, which goes back to where the item came from."""
    from optimus1.helper.slot import SLOT_POS_MAPPING
    import random
    try:
        if not h.info["isGuiOpen"]:
            h.open_inventory_wo_recipe()
        pos_id = h.find_in_inventory(h.get_labels(), target_item)
        h._assert(pos_id, f'missing material: {{"{target_item}": 1}}')
        k = int(pos_id.split("_")[-1])
        if pos_id.startswith("inventory_") and k < 9:  # already in the hotbar
            bar = k
        else:
            # (the craft and smelt helpers have no find_empty_box: 12-24 s29a, AttributeError when put_front equipped a pickaxe)
            empty_bar = [k_ for k_, v in h.info["plain_inventory"].items() if v["type"] == "none" and int(k_) < 9]
            bar = random.choice(empty_bar) if empty_bar else random.choice(range(9))
            slot_pos = SLOT_POS_MAPPING[h.current_gui_type]
            if empty_bar:
                h.pull_item_all(slot_pos, pos_id, f"inventory_{bar}")
            else:
                h.swap_item(slot_pos, pos_id, f"inventory_{bar}")
        h._call_func("inventory")  # close inventory
        h._call_func(f"hotbar.{bar + 1}")
        # 12-27 (dark_wear): with a worn wooden_pickaxe and a newly crafted one in the inventory, "equip
        # wooden_pickaxe" took the first copy found, the worn one; every experiment on "a new tool" was run with the
        # old tool in hand (tool wear found in 0 of 10 attempts). A player who made a new tool takes the new one: of
        # several copies in the hotbar, the least worn is taken. The inventory observation has no damage, so each
        # copy is held once and its damage read from the item in hand (as worldsim/play.py hotbar_slot does).
        def worn():
            mh = ((h.obs or {}).get("equipped_items") or {}).get("mainhand") or {}
            try:
                v = mh.get("damage", 0)
                return int(v.item() if hasattr(v, "item") else v)
            except (ValueError, TypeError, AttributeError):
                return 0
        copies = [int(k_) for k_, v in h.info["plain_inventory"].items()
                  if int(k_) < 9 and v["type"] == target_item and int(v.get("quantity", 0)) > 0]
        if len(copies) > 1:
            seen = {}
            for k_ in copies:
                h._call_func(f"hotbar.{k_ + 1}")
                seen[k_] = worn()
            h._call_func(f"hotbar.{min(seen, key=seen.get) + 1}")
        h._attack_continue()
    except AssertionError as e:
        return False, str(e)
    return True, None


PICKAXES = ("diamond_pickaxe", "iron_pickaxe", "stone_pickaxe", "golden_pickaxe", "wooden_pickaxe")


def ours() -> bool:
    """MM_TOOLS=ours (12-23, environments with a game: block): the commands are ours where the released helpers kept the
    agent from acting on a condition. equip drops nothing (equip_nodrop); smelt burns the fuel the agent names and
    makes nothing by itself (smelt_ours); place puts a block down (place)."""
    return os.environ.get("MM_TOOLS") == "ours"


def smelt_ours(h, target: str, n: int, fuel: str):
    """The released smelt, changed in three ways. (1) The fuel is the item the agent names: one piece per item
    smelted; the released helper chose it (coal, else charcoal it first made itself from a log on planks, else planks
    or logs). (2) The furnace is taken back with whatever pickaxe the agent has; the released helper needed a wooden
    pickaxe and, with it in the first hotbar slot, left the furnace screen open. (3) No pickaxe: the furnace stays
    where it is and the outcome says so. The furnace goes on the ground in front (in_front)."""
    import json
    try:
        h._null_action(1)
        if h.info["isGuiOpen"]:
            h._call_func("inventory")
        h._assert(fuel, 'name the fuel: {"type": "smelt", "item": ..., "n": ..., "fuel": "<item id>"}')
        rp = os.path.join(h.recipe_path, target + ".json")
        h._assert(os.path.exists(rp), f"nothing smelts into {target}: name the item you want out of the furnace "
                                      f"(for example charcoal, iron_ingot), not what goes in")
        with open(rp) as file:
            recipe = json.load(file)
        labels = h.get_labels()
        h._assert(h.find_in_inventory(labels, "^" + fuel + "$") or h.find_in_inventory(labels, fuel),
                  f'missing material: {{"{fuel}": 1}}')
        # 12-27: with nothing to smelt in the inventory the helper put the furnace down, failed inside smelting_once
        # ("not enough iron_ore") and the agent was told "nothing came out of the furnace" — the words of a furnace
        # that did not work. An agent without ore smelted 20 times in one episode (smelter_b o1_iron_00; no rule fired).
        # A player sees that there is nothing to put in: say so, before the furnace is placed.
        ing = recipe.get("ingredient") or {}
        ing = ing[0] if isinstance(ing, list) and ing else ing
        ing_item, ing_type = ((ing.get("item") or "")[10:], "item") if ing.get("item") else ((ing.get("tag") or "")[10:], "tag")
        if ing_item:
            h._assert(h.find_in_inventory(labels, ing_item, ing_type),
                      f'missing material: {{"{ing_item}": 1}} (what goes into the furnace to make {target})')
        h.open_furnace_wo_recipe()
        find = h.find_in_inventory

        def find_fuel(labels, item, item_type="item", path=None):  # smelting_once asks for its fuel as a tag
            if item == "__fuel__":
                return find(labels, fuel)
            return find(labels, item, item_type, path)
        h.find_in_inventory = find_fuel
        try:
            h.smelting_once(target, recipe, target_num=n, fuels="__fuel__")
        except AssertionError:
            # Nothing came out. As a player would, take the furnace back (breaking it drops what is inside), so the
            # agent can try again; the released helper left the furnace and its contents behind.
            h.find_in_inventory = find
            return False, "nothing came out of the furnace; " + take_back(h)
        finally:
            h.find_in_inventory = find
        labels = h.get_labels()
        pick = next((p for p in PICKAXES if h.find_in_inventory(labels, p)), None)
        if pick:
            inv = h.find_in_inventory(labels, pick)
            if inv != "inventory_0":
                if labels["inventory_0"]["type"] != "none":
                    for i in range(2):
                        del labels["resource_" + str(i)]
                    h.pull_item_all(h.crafting_slotpos, "inventory_0", h.find_in_inventory(labels, "none"))
                h.pull_item(h.crafting_slotpos, inv, "inventory_0", 1)
        h._call_func("inventory")
        h.current_gui_type, h.crafting_slotpos = None, "none"
        h.resource_record = {f"resource_{x}": {"type": "none", "quantity": 0} for x in range(2)}
        if not pick:
            return True, "the furnace stays in front of you: no pickaxe to take it back"
        if not break_furnace(h):
            return True, "the furnace stays in front of you: it did not break in time (mine it to take it back)"
    except AssertionError as e:
        return False, str(e)
    return True, None


def break_furnace(h, tries: int = 3) -> bool:
    """Mine the furnace in front back into the inventory, holding attack without a pause: the released return_furnace
    attacks 8 steps at a time with an inventory read in between, which restarts the block at a slow (worn) pickaxe
    (12-24 s9: two smelts left the furnace after 960 steps each). Up to `tries` x 600 steps."""
    before = _count(h, "furnace")
    h._call_func("hotbar.1")
    for _ in range(tries):
        a = h.env.noop_action()
        a["attack"] = 1
        for _ in range(600):
            h.obs, _, _, h.info = h._step(a)
            if _count(h, "furnace") > before:
                return True
        a = h.env.noop_action()  # the block may be gone and the furnace lying out of reach: step toward it
        a["forward"] = 1
        for _ in range(4):
            h.obs, _, _, h.info = h._step(a)
            if _count(h, "furnace") > before:
                return True
    return False


def take_back(h) -> str:
    """After a smelt that gave nothing: put a pickaxe in the first hotbar slot through the inventory screen and break
    the furnace in front of the agent. Says what happened to the furnace."""
    from optimus1.helper.slot import SLOT_POS_MAPPING
    try:
        h._null_action(1)
        if h.info["isGuiOpen"]:
            h._call_func("inventory")
        h.current_gui_type, h.crafting_slotpos = None, "none"
        h.resource_record = {f"resource_{x}": {"type": "none", "quantity": 0} for x in range(2)}
        h.open_inventory_wo_recipe()
        labels = h.get_labels()
        pick = next((p for p in PICKAXES if h.find_in_inventory(labels, p)), None)
        if not pick:
            h._call_func("inventory")
            return "the furnace, with what you put in, stays where you put it: no pickaxe to take it back"
        inv = h.find_in_inventory(labels, pick)
        if inv != "inventory_0":
            slot_pos = SLOT_POS_MAPPING[h.current_gui_type]
            if labels["inventory_0"]["type"] != "none":
                h.swap_item(slot_pos, inv, "inventory_0")
            else:
                h.pull_item_all(slot_pos, inv, "inventory_0")
        h._call_func("inventory")
        h.current_gui_type, h.crafting_slotpos = None, "none"
        if not break_furnace(h):
            return "the furnace, with what you put in, stays in front of you (mine it to take it back)"
        # what was in the furnace drops where it stood: step onto that block and back, so nothing is left lying
        # (12-24 long_chain check: the furnace came back and the iron ore did not)
        for key in ("forward", "back"):
            a = h.env.noop_action()
            a[key] = 1
            for _ in range(8):
                h.obs, _, _, h.info = h._step(a)
        h._null_action(5)
    except AssertionError:
        return "the furnace, with what you put in, stays where you put it"
    return "the furnace and what was in it are back in your inventory"


def _count(h, item: str) -> int:
    return sum(int(v["quantity"]) for v in h.info["plain_inventory"].values() if v["type"] == item)


def _pitch_to(h, deg: float):
    import numpy as np
    a = h.env.noop_action()
    a["camera"] = np.array([deg - float(h.info["location_stats"]["pitch"]), 0.0])
    h.obs, _, _, h.info = h._step(a)


def put_front(h, item: str) -> bool:
    """Put the held `item` on the ground one block away, as a player does in a tunnel. Three tries, each: look down at
    the ground ahead (pitch 60) and press "use". (1) where the agent stands; (2) after two steps back, when a wall is
    right in front; (3) after turning around, onto the ground behind. Placed or not is read from the inventory count.
    The agent ends looking at the block it put down."""
    import numpy as np
    before = _count(h, item)

    def try_use() -> bool:
        # pitch 60: the ground one block ahead; pitch 78: the lower step ahead, on a staircase going down
        for pitch in (60.0, 78.0):
            _pitch_to(h, pitch)
            for _ in range(2):
                h._call_func("use")
                if _count(h, item) < before:
                    return True
                if h.info["isGuiOpen"]:  # "use" opened a block that already stands there (a furnace left in front):
                    h._call_func("inventory")  # close it; the item is not placed (12-24 s9: a craft put an ingot into it)
                    h._null_action(2)
                    break
        return False
    if try_use():
        return True
    for ticks in (6, 5):  # a second time further back: the block the first step back looks at can be taken (a torch on the wall in front)
        a = h.env.noop_action()
        a["back"] = 1
        for _ in range(ticks):
            h.obs, _, _, h.info = h._step(a)
        h._null_action(2)
        if try_use():
            return True
    for _ in range(4):
        a = h.env.noop_action()
        a["camera"] = np.array([0.0, 45.0])
        h.obs, _, _, h.info = h._step(a)
    if try_use():
        return True
    # 12-24: no free ground on either side (a cell or a tunnel end; 4 of 12 smelt failures in the smelter learning
    # pilot were "no room", and the hypotheses then went to the place). Make room as a player does: mine the block
    # ahead at foot level with the best pickaxe, then put the item into the hole.
    pick = next((k for k in ("diamond_pickaxe", "iron_pickaxe", "stone_pickaxe", "wooden_pickaxe") if _count(h, k) > 0), None)
    if pick:
        equip_nodrop(h, pick)
    for pitch in (45.0, 20.0):  # foot level, then eye level, so the placed block can be reached and seen
        _pitch_to(h, pitch)
        a = h.env.noop_action()
        a["attack"] = 1
        for _ in range(50 if pick else 170):
            h.obs, _, _, h.info = h._step(a)
    h._null_action(5)
    equip_nodrop(h, item)
    return try_use()


NO_ROOM = "no room to put the {0} down: the ground one block in front of you and behind you is taken or missing"


def in_front(h, item: str):
    """MM_TOOLS=ours: the crafting table / furnace of this helper goes on the ground in front of the agent (put_front)
    and is broken from there. Released: the agent jumped and put it under its feet, after digging the ceiling open with
    its pickaxe when it could not jump; in a tunnel that is 600 steps of digging upward and, with a worn pickaxe or a
    low ceiling, no table, and the helper went on clicking in a screen that was not open ("fail for unkown reason")."""
    if getattr(h, "_ours_front", False):
        return
    h._ours_front = True
    h.pre_open_tabel = lambda attack_num=20: None

    def place_down():
        h._assert(put_front(h, item), NO_ROOM.format(item))
    h._place_down = place_down
    h._look_down = lambda: _pitch_to(h, 60.0)
    name = "open_crating_table_wo_recipe" if item == "crafting_table" else "open_furnace_wo_recipe"
    opened = getattr(h, name)

    def open_checked():
        opened()
        for pitch in (78.0, 45.0, 60.0):  # the block can sit nearer or further than pitch 60 looks (put after stepping back)
            if h.info["isGuiOpen"]:
                break
            _pitch_to(h, pitch)
            h._call_func("use")
        h._assert(h.info["isGuiOpen"], f"the {item} is in front of you but its screen did not open")
    setattr(h, name, open_checked)


def place(ctl, item: str, tag: str) -> str:
    """Our command: put one `item` on the ground one block away (put_front: in front; after stepping back when a wall
    is right in front; else behind). The item goes to the hand first (equip)."""
    out = run(ctl, "equip", item, 1, tag)
    if out != "done":
        return out
    h = ctl._helper.equip_helper
    ctl.env.can_change_hotbar = True  # the released wrapper drops "use" while this is off (env/wrapper.py)
    try:
        h._null_action(1)
        ok = put_front(h, item)
    except Exception as e:  # time limit
        return f"failed: {repr(e)[:120]}"
    finally:
        ctl.env.can_change_hotbar = False
    return "done" if ok else "failed: " + NO_ROOM.format(item)


def run(ctl, typ: str, item: str, n: int, tag: str, fuel: str = "") -> str:
    if typ == "place":
        close_gui(ctl, tag)
        return place(ctl, item, tag)
    from optimus1.helper import Helper

    class Proxy:  # helper steps go through Controller.step (logged, timed, checked)
        def __getattr__(self, k):
            return getattr(ctl.env, k)

        def step(self, action, *a, **k):
            obs, s, done = ctl.step(action, tag)
            return obs, 0.0, done, ctl.info

    if ctl._helper is None:
        ctl._helper = Helper(Proxy())
        rp = os.environ.get("OPTIMUS_HELPER_RECIPES")  # custom world: run_data/infra/worlds/<name>.helper (setup/build_world.py)
        if rp:
            for hh, sub in ((ctl._helper.craft_helper, "craft"), (ctl._helper.equip_helper, "craft"),
                            (ctl._helper.smelt_helper, "smelt")):
                hh.recipe_path = os.path.join(rp, sub)
                hh.all_recipes = [f[:-5] for f in os.listdir(hh.recipe_path)]
        if ours():
            in_front(ctl._helper.craft_helper, "crafting_table")
            in_front(ctl._helper.smelt_helper, "furnace")
        if os.environ.get("OPTIMUS_EQUIPFIX") == "1" or ours():
            eh = ctl._helper.equip_helper
            eh.equip_item = lambda target: equip_nodrop(eh, target)
    if typ == "craft" and ours():
        miss = missing_for_craft(ctl, item, n)
        if miss:  # 12-24 s22: 29 "craft stick" without planks took 361 steps each (10469 steps) before the helper said so
            return f"failed: missing material: {json.dumps(miss)}"
    ctl.env.can_change_hotbar = ctl.env.can_open_inventory = True
    close_gui(ctl, tag)  # a screen an earlier command left open makes this one click in the wrong screen
    try:
        task = f"{typ} {item}"
        ctl._helper.reset(task, None, None, None)
        if typ == "smelt" and ours():
            done, info = smelt_ours(ctl._helper.smelt_helper, item, n, fuel)
        else:
            done, info = ctl._helper.step(task, (item, n))
    except Exception as e:  # time limit or script error
        done, info = False, repr(e)[:120]
    finally:
        close_gui(ctl, tag)
        ctl.env.can_change_hotbar = ctl.env.can_open_inventory = False
    return ("done" + (f" ({info})" if info else "")) if done else f"failed: {info}"


def close_gui(ctl, tag: str):
    """Close an open inventory / table / furnace screen (the inventory key closes any of them). 12-24 s13 deep_mine:
    after a command that failed with its screen open, eight crafts in a row failed "for unkown reason"."""
    import numpy as np
    was = getattr(ctl.env, "can_open_inventory", False)
    try:
        ctl.env.can_open_inventory = True
        for _ in range(3):
            if not (ctl.info or {}).get("isGuiOpen"):
                break
            a = ctl.noop()
            a["inventory"] = np.array(1)
            ctl.step(a, tag)
            ctl.step(ctl.noop(), tag)
    except Exception:
        pass
    finally:
        ctl.env.can_open_inventory = was


FILL = ("cobblestone", "dirt", "stone", "andesite", "diorite", "granite", "netherrack", "gravel", "sand")
PICKS = ("diamond_pickaxe", "iron_pickaxe", "stone_pickaxe", "wooden_pickaxe")


def climb(ctl, n: int, tag: str) -> str:
    """Our command "up": go straight up n blocks the way a player pillars out of a mine. Per level: look down, jump and
    press "use" with a block in hand (it lands under the feet); when the head hits a block instead, look up, mine it
    with the best pickaxe, and try again. 12-24: two agents (s13 prop world, s17 no-rule world) knew they had to go up
    for wood and spent 130 and 600 turns looking around instead; with keys alone a level takes several turns."""
    import numpy as np
    n = max(1, min(int(n or 1), 16))

    def count(item):
        return sum(int(v["quantity"]) for v in ctl.info["plain_inventory"].values() if v["type"] == item)

    def y():
        return float(ctl.info["location_stats"]["ypos"])

    def press(keys, steps):
        for _ in range(steps):
            a = ctl.noop()
            for k in keys:
                a[k] = np.array(1)
            ctl.step(a, tag)

    def pitch_to(deg):
        a = ctl.noop()
        a["camera"] = np.array([deg - float(ctl.info["location_stats"]["pitch"]), 0.0])
        ctl.step(a, tag)

    close_gui(ctl, tag)
    ctl.step(ctl.noop(), tag)
    start = y()
    why = ""
    try:
        for _ in range(n):
            y0 = y()
            for attempt in range(4):
                fill = next((b for b in FILL if count(b) > 0), None)
                if fill is None:
                    why = "no block left to put under your feet (cobblestone, dirt, stone ...)"
                    break
                out = run(ctl, "equip", fill, 1, tag)
                if out != "done":
                    why = f"equip {fill}: {out}"
                    break
                ctl.env.can_change_hotbar = True  # the released wrapper drops "use" while this is off
                pitch_to(90.0)
                press(("jump", "use"), 14)
                press((), 8)
                ctl.env.can_change_hotbar = False
                if y() >= y0 + 0.9:
                    break
                pick = next((k for k in PICKS if count(k) > 0), None)  # the head hit a block: mine it
                if pick:
                    run(ctl, "equip", pick, 1, tag)
                pitch_to(-90.0)
                press(("attack",), 60 if pick else 170)
                press((), 10)  # gravel or sand above comes down
            else:
                why = "the block above your head did not break"
            if why:
                break
    except Exception as e:  # time limit
        why = repr(e)[:120]
    finally:
        ctl.env.can_change_hotbar = False
    rose = round(y() - start)
    return f"done (up {rose} blocks, now y={y():.0f})" if not why and rose >= n else f"failed: went up {rose} of {n} blocks: {why or 'stopped'}"


def missing_for_craft(ctl, item: str, n: int) -> dict:
    """What the inventory lacks for `craft item n`, read from the recipe file the helper uses, before any game step:
    {} when nothing is known to be missing (also when the recipe cannot be read: the helper then decides as before)."""
    import math
    try:
        ch = ctl._helper.craft_helper
        with open(os.path.join(ch.recipe_path, item + ".json")) as f:
            rec = json.load(f)
        need = {}  # (kind, name) -> count for one craft

        def add(ing, k=1):
            if isinstance(ing, list):  # alternatives: take the first, as the helper's example does
                ing = ing[0]
            key = ("item", ing["item"][10:]) if ing.get("item") else ("tag", ing["tag"][10:])
            need[key] = need.get(key, 0) + k
        if rec.get("pattern"):
            for row in rec["pattern"]:
                for c in row:
                    if c != " ":
                        add(rec["key"][c])
        elif rec.get("ingredients"):
            for ing in rec["ingredients"]:
                add(ing)
        else:
            return {}
        times = math.ceil(n / int((rec.get("result") or {}).get("count") or 1))
        inv = {}
        for v in ctl.info["plain_inventory"].values():
            inv[v["type"]] = inv.get(v["type"], 0) + int(v["quantity"])
        miss = {}
        for (kind, name), k in need.items():
            names = [name] if kind == "item" else [x[10:] for x in ch.tag_info.get("minecraft:" + name, [])]
            if kind == "tag" and not names:
                return {}
            have = sum(inv.get(x, 0) for x in names)
            if have < k * times:
                miss[name] = k * times - have
        if "crafting_table" not in inv and ch.crafting_type(rec):
            miss["crafting_table"] = 1
        return miss
    except Exception:
        return {}
