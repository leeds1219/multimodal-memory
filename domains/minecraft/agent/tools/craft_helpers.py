"""Tool: Optimus-1's own scripted helpers, equip / craft / smelt (the "equip", "craft", "smelt" commands).
Kept as released for the old worlds: their quirks (e.g. equipping with a full hotbar drops a stack) are part of what an
agent meets there. MM_TOOLS=ours (environments with a game: block): see ours().
OPTIMUS_EQUIPFIX=1 (world variant): equip does not drop anything; see equip_nodrop."""
from __future__ import annotations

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
            _, empty_bar = h.find_empty_box(h.info["plain_inventory"])
            bar = random.choice(empty_bar) if empty_bar else random.choice(range(9))
            slot_pos = SLOT_POS_MAPPING[h.current_gui_type]
            if empty_bar:
                h.pull_item_all(slot_pos, pos_id, f"inventory_{bar}")
            else:
                h.swap_item(slot_pos, pos_id, f"inventory_{bar}")
        h._call_func("inventory")  # close inventory
        h._call_func(f"hotbar.{bar + 1}")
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
    where it is and the outcome says so. As released: the furnace is put on the block the agent stands on."""
    import json
    try:
        h._null_action(1)
        if h.info["isGuiOpen"]:
            h._call_func("inventory")
        h._assert(fuel, 'name the fuel: {"type": "smelt", "item": ..., "n": ..., "fuel": "<item id>"}')
        with open(os.path.join(h.recipe_path, target + ".json")) as file:
            recipe = json.load(file)
        labels = h.get_labels()
        h._assert(h.find_in_inventory(labels, "^" + fuel + "$") or h.find_in_inventory(labels, fuel),
                  f'missing material: {{"{fuel}": 1}}')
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
            return True, "the furnace stays on the block where you stood: no pickaxe to take it back"
        h.return_furnace()
    except AssertionError as e:
        return False, str(e)
    return True, None


def take_back(h) -> str:
    """After a smelt that gave nothing: put a pickaxe in the first hotbar slot through the inventory screen and break
    the furnace under the agent. Says what happened to the furnace."""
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
            return "the furnace, with what you put in, stays on the block where you stood: no pickaxe to take it back"
        inv = h.find_in_inventory(labels, pick)
        if inv != "inventory_0":
            slot_pos = SLOT_POS_MAPPING[h.current_gui_type]
            if labels["inventory_0"]["type"] != "none":
                h.swap_item(slot_pos, inv, "inventory_0")
            else:
                h.pull_item_all(slot_pos, inv, "inventory_0")
        h._call_func("inventory")
        h.current_gui_type, h.crafting_slotpos = None, "none"
        h.return_furnace()
    except AssertionError:
        return "the furnace, with what you put in, stays on the block where you stood"
    return "the furnace and what was in it are back in your inventory"


def place(ctl, item: str, tag: str) -> str:
    """Our command: put one `item` on the ground one block in front of the agent, at foot level. The item goes to the
    hand (equip), the view turns down to the ground in front (pitch 60), "use" is pressed once. Placed or not is read
    from the inventory count."""
    import numpy as np
    from inventory import inv_counts
    out = run(ctl, "equip", item, 1, tag)
    if out != "done":
        return out
    before = inv_counts(ctl.obs).get(item, 0)
    ctl.env.can_change_hotbar = True  # the released wrapper drops "use" while this is off (env/wrapper.py)
    try:
        a = ctl.noop()
        a["camera"] = np.asarray([60.0 - float(ctl.prev["pitch"]), 0.0], dtype=np.float32)
        ctl.step(a, tag)
        for _ in range(2):
            a = ctl.noop()
            a["use"] = np.array(1)
            ctl.step(a, tag)
            for _ in range(4):
                ctl.step(ctl.noop(), tag)
            if inv_counts(ctl.obs).get(item, 0) < before:
                return "done"
    finally:
        ctl.env.can_change_hotbar = False
    return "failed: not placed (nothing to place it on, or no room, in front of you)"


def run(ctl, typ: str, item: str, n: int, tag: str, fuel: str = "") -> str:
    if typ == "place":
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
        if os.environ.get("OPTIMUS_EQUIPFIX") == "1" or ours():
            eh = ctl._helper.equip_helper
            eh.equip_item = lambda target: equip_nodrop(eh, target)
    ctl.env.can_change_hotbar = ctl.env.can_open_inventory = True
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
        ctl.env.can_change_hotbar = ctl.env.can_open_inventory = False
    return ("done" + (f" ({info})" if info else "")) if done else f"failed: {info}"
