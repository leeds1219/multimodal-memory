"""The simulator's env (see worldsim/__init__.py).

make(world, task, seed): builds the world's jar if missing, points MineRL at a private Minecraft folder whose client
jar is that world's (so concurrent envs never share saves), registers a MineRL env spec, and wraps it:
  reset(): seeds the world, resets, applies the world's seeded start (time, weather, difficulty;
           setup/world_start.py) and the task's start-state commands; returns the first observation.
  step(a): MineRL's step; info gains success (the task's target item count reached in the inventory), world, task,
           and the episode ends at the task's step limit.
"""
from __future__ import annotations

import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
WORLDS = ROOT / "configs" / "worlds"
SHORT = ROOT / "configs" / "suites" / "worlds_short.yaml"
JARS = ROOT / "run_data" / "infra" / "worlds"
OPTIMUS1 = Path(os.environ.get("OPTIMUS1_DIR", "/home/rag/data/official/NeurIPS24-Optimus-1"))
STEPS_PER_MINUTE = 1200


def world_cfg(name: str) -> dict:
    return yaml.safe_load((WORLDS / f"{name}.yaml").read_text())


def task_spec(task: str | None) -> dict | None:
    if task is None:
        return None
    for t in yaml.safe_load(SHORT.read_text())["tasks"]:
        if t["uid"] == task:
            return t
    raise KeyError(f"unknown short task {task} (configs/suites/worlds_short.yaml)")


def ensure_jar(name: str) -> Path:
    jar = JARS / f"{name}.jar"
    if not jar.exists():
        subprocess.run([sys.executable, str(ROOT / "setup" / "build_world.py"), str(WORLDS / f"{name}.yaml")], check=True)
    return jar


def private_mcdir(jar: Path, root: Path) -> Path:
    """A per-env copy of MineRL's MCP-Reborn folder (symlinks) whose client jar is `jar`; saves/logs are private."""
    from minerl.env.malmo import InstanceManager
    src = Path(InstanceManager.MINECRAFT_DIR).resolve()
    dst = root / "MCP-Reborn"
    if dst.exists():
        shutil.rmtree(dst)
    dst.mkdir(parents=True)
    for e in src.iterdir():
        if e.name == "build":
            (dst / "build").mkdir()
            for b in e.iterdir():
                if b.name != "libs":
                    os.symlink(b, dst / "build" / b.name)
            (dst / "build" / "libs").mkdir()
            os.symlink(jar.resolve(), dst / "build" / "libs" / "mcprec-6.13.jar")
        elif e.name in ("saves", "logs"):
            (dst / e.name).mkdir()
        elif e.name in ("options.txt", "usercache.json"):
            shutil.copy2(e, dst / e.name)
        else:
            os.symlink(e, dst / e.name)
    InstanceManager.MINECRAFT_DIR = str(dst)
    return dst


def start_commands(text: str, pos) -> list:
    """Commands of a start-state file; {x}, {y+3}, {z-0.5} are the agent's block plus an offset."""
    base = dict(zip("xyz", (math.floor(float(v)) for v in pos)))

    def val(m):
        v = base[m[1]] + float(m[2] or 0)
        return str(int(v)) if v == int(v) else str(v)
    return [re.sub(r"\{([xyz])([+-][\d.]+)?\}", val, l.strip()) for l in text.splitlines()
            if l.strip() and not l.startswith("#")]


class WorldEnv:
    """A MineRL env in one custom world, optionally on one short task."""

    def __init__(self, world: str, task: str | None = None, seed: int = 0, workdir: str | None = None,
                 minutes: float = 30.0):
        sys.path.insert(0, str(OPTIMUS1))
        sys.path.insert(0, str(ROOT / "setup"))
        import gym
        from src.optimus1.env.custom_env import CustomEnvSpec  # the released env spec (resolution, fov, chat action)
        from src.optimus1.env.custom_env import CustomBaseEnvSpec as Spec_
        sys.path.insert(0, str(ROOT / "domains" / "minecraft" / "world"))
        import replay as replay_
        replay_.add_mined_observation(Spec_)
        self.world, self.task, self.seed = world, task, seed
        self.cfg, self.spec = world_cfg(world), task_spec(task)
        self.workdir = Path(workdir or tempfile.mkdtemp(prefix=f"worldsim_{world}_")).resolve()
        private_mcdir(ensure_jar(world), self.workdir)
        self.limit = int((self.spec or {}).get("env", {}).get("OPTIMUS_MAX_STEPS") or minutes * STEPS_PER_MINUTE)
        name = f"WorldSim-{world}-{os.getpid()}-v0"
        CustomEnvSpec(env_name=name, max_mintues=-1, prefer_biome="forest", initial_inventory=[]).register()
        self.env = gym.make(name)
        self.t, self.obs = 0, None

    # gym-like API -------------------------------------------------------------------------------------------
    def noop_action(self):
        return self.env.noop_action()

    def cmd(self, command: str):
        a = self.env.noop_action()
        a["chat"] = command
        self.obs, _, _, _ = self.env.step(a)
        return self.obs

    def reset(self):
        import world_start
        self.env.seed(self.seed)
        self.obs = self.env.reset()
        self.t = 0
        for c in world_start.commands(world_start.draw(self.cfg, self.seed, self.task or "free")):
            self.cmd(c)
        if self.spec and self.spec.get("start"):
            loc = self.obs["location_stats"]
            for c in start_commands((ROOT / self.spec["start"]).read_text(), (loc["xpos"], loc["ypos"], loc["zpos"])):
                self.cmd(c)
            for _ in range(20):  # let the start state settle before the first observation the agent acts on
                self.obs, _, _, _ = self.env.step(self.env.noop_action())
        return self.obs

    def step(self, action):
        self.obs, reward, done, info = self.env.step(action)
        self.t += 1
        info = dict(info or {}, world=self.world, task=self.task, success=self.success(), steps=self.t)
        return self.obs, reward, done or info["success"] or self.t >= self.limit, info

    def success(self) -> bool:
        if not self.spec:
            return False
        tgt = self.spec["target"]
        inv = self.obs.get("inventory") or {}
        return sum(int(inv.get(i, 0)) for i in tgt["any_of"]) >= int(tgt.get("count", 1))

    def close(self):
        self.env.close()


def make(world: str, task: str | None = None, seed: int = 0, **kw) -> WorldEnv:
    return WorldEnv(world, task, seed, **kw)
