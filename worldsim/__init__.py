"""worldsim: the custom-world simulator released with the benchmark (12-17).

A gym environment on MineRL 1.0.2 (Minecraft 1.16.5, the Optimus-1 fork's env spec: 640x360, fov 70, chat action)
in which each world is one config file (configs/worlds/<name>.yaml), built deterministically into a client jar
(setup/build_world.py), and each short task is one entry of configs/suites/worlds_short.yaml (start state + limit).
No LLM, no Optimus-1 agent code, and none of Optimus-1's env wrapper (its hidden ore placement is not part of any
world here).

    from worldsim import make
    env = make("dark_stone", task="sh_ds_gold_ore", seed=0)
    obs = env.reset()
    obs, reward, done, info = env.step(env.noop_action())   # info["success"], info["world"], info["task"]
"""
from .env import WorldEnv, make  # noqa: F401
