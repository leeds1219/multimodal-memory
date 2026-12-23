# worldsim: custom-world Minecraft simulator

The simulator released with the benchmark. Each world changes the rules of Minecraft 1.16.5 (MineRL 1.0.2) so that some steps of the usual tech tree work differently. An agent has to find out how, and every one of the 67 standard tasks stays possible.

## What a world is
- `configs/worlds/<name>.yaml` holds one world.
  - `rules`: what changes. The rule kinds are loot tables, recipes, worldgen, tick functions and Java patches against MCP-Reborn.
  - `start`: the seeded start time, weather, difficulty and any start commands.
  - `checks`: scripted in-game checks of the rules, which need no LLM.
- `python setup/build_world.py configs/worlds/<name>.yaml [--repro]` builds the world's client jar deterministically. `--repro` builds it twice and compares the bytes.
- `python scripts/check_world.py configs/worlds/<name>.yaml --gpu G --port P` runs the in-game checks.
- **Release form:** `python scripts/export_world_release.py configs/worlds/<name>.yaml --check` writes the config with each Java edit stored as a hash-anchored line range plus our replacement code. No Minecraft or MCP-Reborn code ships with the benchmark; users rebuild the jar from their own MineRL install.

## Short tasks
`configs/suites/worlds_short.yaml` lists short tasks. Each one has a start state (`configs/starts/*.txt`; `{x}`, `{y+3}` are the agent's block plus an offset), a target item and count, and a step limit.

## API
```python
from worldsim import make
env = make("one_block", task="sh_ob_wooden_pickaxe", seed=0)
obs = env.reset()                                    # world start + task start applied
obs, reward, done, info = env.step(env.noop_action())
info["success"], info["steps"]
env.close()
```
- **Observation and action spaces** are MineRL HumanSurvival, as configured by the Optimus-1 fork: 640x360 POV, fov 70, inventory, location and life stats, and a chat action.
- **No wrapper:** Optimus-1's env wrapper is not used. That wrapper places ores under the agent as it descends, and that ore placement is not part of any world here.
- **Isolation:** each env gets its own Minecraft folder with the world's jar, so concurrent envs never share saves.

Smoke test, no LLM: `xvfb-run -a python -m worldsim.smoke <world> --task <task> --steps 100`. It writes the first and last frames and `smoke.json`.

## The worlds (12-18): a cause x action grid
A world fits the benchmark when (1) all 67 tasks stay doable, (2) it differs from vanilla, (3) the affected tasks cannot be done without knowing the rule, and (4) the rule is a hidden condition that an agent has to find by testing: one success record is not enough, because sibling worlds show the same symptom for another cause.

| action | world | an ordinary action works only if | fix |
|---|---|---|---|
| mining stone and ores | `dark_stone` | the block is lit | a torch |
| mining stone and ores | `blunt_pick` | the pickaxe has not used up a third of its durability (a blunt one looks rusty) | a new pickaxe |
| mining stone, coal, iron | `deep_tier` | above height 40, or the pickaxe is iron or better | mine higher up / an iron pickaxe |
| mining ores | `prop_mine` | a log stands within 2 blocks of the ore | place a log |
| smelting | `vent_furnace` | open sky is above the furnace | smelt on the surface |
| smelting | `spark_furnace` | a flame block touches the furnace | a torch beside it |
| crafting on a table | `craft_light` | it is bright at the table | a torch beside it, or daylight |
| torches (on dark_stone) | `dark_burnout` | torches burn out once a minute | place them again |

- **Siblings** (same action, another cause): the four mining worlds; the two smelting worlds.
- **Cousins** (same cause, another action): light in `dark_stone` and `craft_light`.
- **Families and paired tasks:** `configs/families/{mining_nothing,smelt_nothing,craft_nothing}.yaml`. Each family has one start scene for all its worlds (`sh_pair_*` tasks) and fix scripts. `xvfb-run -a python scripts/check_family.py configs/families/<family>.yaml --world <world>` plays every fix script in that world without an LLM and compares with the expected outcome: a fix that works in one sibling fails in the others.
- **Checked with the LLM (12-17, 12-18):** in every world of the table, on one short task and one seed, the agent without the rule fails and the agent given the rule succeeds. Details: `run_data/state/WORLDS_1216.md`.
- **Smelting and crafting rules with the released helpers:** the smelt and craft helpers set the furnace or table in the block the agent stands in, so the agent chooses the place by where it stands.

Earlier worlds that only show rule discovery (`flint_axe`, `sieve_ores`, `campfire_iron`, `animal_iron`) or need no hypothesis (`one_block`, `sky_gen`, `cave_world`, `dark_night`) are kept as configs but are not part of this set; the review is in `run_data/state/WORLDS_1216.md`. Excluded: `zombie_iron` (STEVE-1 cannot fight hostile mobs), `animal_ores` (arbitrary mapping), `dark_stone_rain` (rain does not reach the underground torches), `rain_furnace` (rain reaches only the surface, and in the 12-18 check the agent without the rule solved its task by retrying a few blocks away, under the roof; its config stays as the mirror of `vent_furnace` in the smelting family's scripted check).

The other configs are variants and controls. Their table and the reasons are in `run_data/state/WORLDS_1216.md`.
