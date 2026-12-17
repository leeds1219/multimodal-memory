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

## Worlds that meet the benchmark criteria (12-17)
The criteria:
1. All 67 tasks stay doable.
2. The world differs from vanilla.
3. Without knowing the rule, the affected tasks cannot be done.

The worlds:
- `dark_stone` and `dark_burnout`: validated with Ground Truth vs no memory.
- `cave_world`
- `dark_night`
- `flint_axe`
- `sieve_ores`
- `animal_iron`
- `campfire_iron`
- `one_block`
- `sky_gen`

Excluded: `zombie_iron` (iron only from zombie kills; STEVE-1, the agent's low-level policy, never learned to fight hostile mobs, so the task is not doable for the agent even with the rule known). `animal_iron` replaces it with farm animals, which STEVE-1 can kill. `animal_ores` (one ore per animal) is excluded: its animal-to-ore mapping is arbitrary, so it cannot be predicted from a hypothesis, and a plain record of 'animals give ores' already transfers.

## Families: same symptom, different hidden cause
A one-rule world shows that a rule must be found, but once one record holds the trick, a plain record memory carries it to later tasks. A family is a set of sibling worlds with the same symptom and the same start scene, whose hidden cause and fix differ. What worked in one sibling fails in the other, so remembered knowledge has to be tested, not replayed.
- `configs/families/mining_nothing.yaml`: underground, a stone or ore block breaks and nothing drops.
  - `dark_stone`: the block is not lit. Fix: a torch.
  - `blunt_pick`: the pickaxe has used up more than a third of its durability. Fix: a new pickaxe; a blunt pickaxe is drawn rusty (the cue).
- Paired tasks `sh_pair_iron_ore`, `sh_pair_gold_ore`, `sh_pair_diamond` start from one scene in every sibling (a dark corridor, a worn pickaxe, torches, materials for a new pickaxe).
- `xvfb-run -a python scripts/check_family.py configs/families/mining_nothing.yaml --world <sibling>` plays every fix script in that sibling without an LLM and expects success only for the sibling's own fix.

The other configs are variants and controls. Their table and the reasons are in `run_data/state/WORLDS_1216.md`.
