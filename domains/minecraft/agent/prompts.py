"""Every text the Baseline agent's VLM gets, in one place.

The system prompt is SYSTEM with the command list (CMD_KEYS, CMD_STEVE, CMD_HELPERS), plus the additions of the
experiment: GRAPH_NOTE (GT Recipe), ORE_HINT / ORE_RULE_CODE (GT World Rule v1 / v2), MineEvolve's and Optimus-1
memory's own text (memory/mineevolve_memory.py, memory/optimus1_memory.py), and what the method adds to any agent (executor/extras.py: World Knowledge and an
experiment of Ours).
"""
from hyperparams import HP


SYSTEM = """You control a player in Minecraft. The game is paused while you decide; after each command
it runs (20 game steps per second) and pauses again.
Overall task: {task}
Current sub-goal: {subgoal}

Send one command per turn. Commands:
{commands}

Answer with JSON only: {{"thought": "<what you see and what you expect this command to do>", "command": {{...}}}}"""
NO_SUBGOAL = "none given; decide the steps yourself"

CMD_KEYS = """  {"type": "keys", "keys": [<any of: forward, back, left, right, jump, sneak, sprint, attack, use,
                                 hotbar.1 ... hotbar.9>], "camera": [<pitch deg>, <yaw deg>], "steps": <1-100>}
      hold these keys for that many steps; camera turns once at the first step (pitch > 0 = look down,
      yaw > 0 = turn right); "use" places the held block or uses the held item; hotbar.N selects slot N"""
CMD_STEVE = """  {"type": "steve", "prompt": "<short English instruction>", "steps": <1-200>}
      STEVE-1, a learned policy, turns the instruction into actions (e.g. "chop a tree", "dig down")"""
CMD_HELPERS = """  {"type": "equip", "item": "<item id>"}   puts the item in hand
  {"type": "craft", "item": "<item id>", "n": <count>}         crafts it if the materials are there
  {"type": "smelt", "item": "<item id>", "n": <count>}         smelts it in a furnace if the materials are there"""

# MM_TOOLS=ours (environments with a game: block; tools/craft_helpers.py)
CMD_HELPERS_OURS = """  {"type": "equip", "item": "<item id>"}   puts the item in hand
  {"type": "place", "item": "<item id>"}   puts one of the item on the ground one block in front of you, at foot level
      (when a wall is right in front: after two steps back, or else on the ground behind you)
  {"type": "craft", "item": "<item id>", "n": <count>}         crafts it if the materials are there; when the recipe
      needs a crafting table, puts yours on the ground in front of you and takes it back afterwards
  {"type": "smelt", "item": "<item id>", "n": <count>, "fuel": "<item id>"}
      item is what should come out (iron_ingot, charcoal). Puts your furnace on the ground in front of you, smelts
      with the fuel you name (one piece for each item), and takes the furnace back with your pickaxe
  {"type": "up", "n": <blocks, at most 16>}   goes straight up n blocks, to climb out of a mine: mines the block above
      your head with your pickaxe and puts a block from your inventory (cobblestone, dirt, ...) under your feet,
      one for each level"""

def command_list() -> str:
    """The commands shown to the agent. MM_TOOLS=ours: our helpers. MM_NO_STEVE=1 (12-24 check: is STEVE-1 needed?):
    the steve command is left out and refused."""
    import os
    parts = [CMD_KEYS] + ([] if os.environ.get("MM_NO_STEVE") == "1" else [CMD_STEVE])
    return "\n".join(parts + [CMD_HELPERS_OURS if os.environ.get("MM_TOOLS") == "ours" else CMD_HELPERS])


N_HISTORY = HP["executor"]["history_turns"]  # earlier commands shown each turn
TURN = "Your previous commands and how they ended (most recent last):\n{history}\n\nTurn {n}. Next command?"


def shown_history(history: list) -> str:
    """The earlier turns the agent is shown. A run of turns that only turned the view (no movement, no inventory
    change, attack not held) is one line with its turn numbers and count, its last two turns in full; then the last
    N_HISTORY lines. 12-28: with the plain last ten rows the agent could not see that it had turned on one spot for
    60 turns (episodes ended at 925 and 1,595 steps of 36,000)."""
    def idle(r):
        return ("moved dx=+0.0 dy=+0.0 dz=+0.0" in r and "inventory change none" in r
                and "attack held 0%" in r and '"type": "keys"' in r)
    out, run = [], []
    def close():
        if len(run) > 4:
            a, b = run[0].split(".", 1)[0], run[-3].split(".", 1)[0]
            out.append(f"{a}-{b}. {len(run) - 2} turns in a row that only turned the view: "
                       "position, health and inventory did not change")
            out.extend(run[-2:])
        else:
            out.extend(run)
        run.clear()
    for r in history:
        if idle(r):
            run.append(r)
        else:
            close()
            out.append(r)
    close()
    return "\n".join(out[-N_HISTORY:]) or "(none yet)"



GRAPH_NOTE = ("\n<craft graph>: a top-down list of all the tools and materials needed to complete the task, "
              "counted from an empty inventory.\n{graph}")
# GT World Rule, version 1: the rule in short.
ORE_HINT = ("\n\nHow ores appear in this world: at each step there is a 10% chance that one ore block is placed "
            "3 to 5 blocks directly below you (same x and z). Which ore depends on your height y: y 45-50 coal, "
            "y 26-43 iron, y 15-26 gold or redstone, y 14 and below diamond. Each height level is used at most once "
            "per episode (both your level and the level the ore is placed at), so standing on a level you already "
            "used, or walking sideways on it, gives no new ore; descending to new levels does. Ore generated with the world also exists, but you have to find it.")
# GT World Rule, version 2: what the placing code (Optimus-1 env/wrapper.py random_ore) does, step by step.
ORE_RULE_CODE = (
    "\n\nHow ores appear in this world (exactly what the game code does):\n"
    "1. After every game step the game draws a random number. With 90% probability nothing happens.\n"
    "2. With 10% probability it picks a depth d of 3, 4 or 5 (equally likely) and tries to place one ore block d "
    "blocks directly below you (same x and z), at height L = your height y minus d, rounded down. The ore replaces "
    "whatever block is there, even air. Placing it takes one extra game step in which no key is held, so a block "
    "you are breaking at that moment starts breaking again from zero.\n"
    "3. It places the ore only if neither your height y nor L has been used before in this episode, and only if y "
    "and L fit the table below. When it places an ore, both y and L become used.\n"
    "4. A draw that places nothing uses nothing. So on an unused height every step is a new 10% chance (about 10 "
    "steps on average); once an ore has been placed from that height, waiting there gives nothing more.\n"
    "5. Heights are compared as exact numbers: y is your exact height, e.g. 22.0 when standing on a block and a "
    "different number such as 22.42 while jumping or falling.\n"
    "Which ore, by your height y and the landing height L:\n"
    "- y 45 to 50: coal, only if L is 45 or higher\n"
    "- y 26 to 43: iron, only if L is 26 or higher\n"
    "- y above 14 and below 26: gold if L is 17 or higher, otherwise redstone\n"
    "- y 14 or lower: diamond, only if L is 1 or higher\n"
    "- any other y: nothing\n"
    "Ore generated with the world also exists, but you have to find it.")
