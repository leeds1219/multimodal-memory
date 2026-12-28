"""Shared episode plumbing for the Optimus-1 reproduction.

* paths (data volume, the authors' clone, runs root) and configs (tasks,
  targets, seeds, orders) loaded once; the group's benchmark env (horizon);
* ``TargetChecker``: the paper success criterion (target items in inventory);
* ``EpisodeMonitor``: wraps an env's ``step`` to count env steps, record a
  compact trajectory, check success every step, and flag the end of the
  episode (MineRL ``done`` = horizon or death);
* ``GameTime``: stands in for the ``time`` module where a method measures
  timeouts in seconds, so that 1 s = 20 env ticks (1200 steps = 1 minute);
* episode context file for the shared LLM layer;
* disk guard.
"""

from __future__ import annotations

import gzip
import json
import os
import shutil
import time as _time
from pathlib import Path
from typing import Any, Dict, Mapping, Optional

import numpy as np
import yaml

# Data volume: the authors' clone (official/) and the conda env. Results and run data live in this repository
# (both git-ignored): results/<agent>/<world>/... and run_data/ (memory stores, chain state, logs, LLM ledger).
from paths import DATA, RESULTS, RUN_DATA, ROOT as REPRO  # noqa: E402,F401
OPTIMUS1_DIR = DATA / "official" / "NeurIPS24-Optimus-1"
# The Optimus-1 paper's own tasks (configs/suites/optimus1/).
SUITE = os.environ.get("REPRO_SUITE", "optimus1")
CONFIGS = REPRO / "configs" / "suites" / SUITE
MIN_FREE_GB = 5.0


def load_yaml(name: str) -> dict:
    return yaml.safe_load(open(CONFIGS / name))


TASKS = {t["uid"]: t for t in load_yaml("tasks.yaml")["tasks"]}
TARGETS = load_yaml("task_targets.yaml")["targets"]
SEEDS = load_yaml("seeds.yaml")["seeds"]
ORDERS = load_yaml("task_orders.yaml")["orders"]
# The darkore ladder's short tasks (L0 ...), outside the paper's 67: configs/suites/ladder.yaml, each with its target
# and seed; a task with "start" begins from that start-state file (configs/starts/).
LADDER = yaml.safe_load(open(REPRO / "configs" / "suites" / "ladder.yaml"))["tasks"]
# Short-horizon tasks of the custom worlds (configs/suites/worlds_short.yaml, 12-17), same fields.
LADDER += yaml.safe_load(open(REPRO / "configs" / "suites" / "worlds_short.yaml"))["tasks"]
for _t in LADDER:
    TASKS[_t["uid"]] = _t
    TARGETS[_t["uid"]] = _t["target"]
    SEEDS[_t["uid"]] = _t["seed"]


class EnvDead(BaseException):
    """The Minecraft instance died (socket timeout / stepping a closed env).
    BaseException so a method's ``except Exception`` cannot treat it as an
    ordinary subgoal failure; the episode is recorded as an infra crash."""


class EpisodeEnd(BaseException):
    """Raised to leave a method's loop once the env reported done.

    Derives from BaseException so the methods' own ``except Exception``
    handlers do not swallow it."""


def disk_free_gb(path: str | os.PathLike = DATA) -> float:
    return shutil.disk_usage(path).free / 1e9


# ----------------------------------------------------------------------------
# Env O group settings (the released benchmark yaml of the task's group)
# ----------------------------------------------------------------------------

O_GROUP = {"wooden": "wooden", "stone": "stone", "iron": "iron", "gold": "golden",
           "redstone": "redstone", "diamond": "diamond", "armor": "armor"}


def env_o_group(group: str) -> dict:
    """The group's released ``env`` block, horizon pinned to the paper (tasks.yaml, Table 5)."""
    env = dict(yaml.safe_load(open(OPTIMUS1_DIR / "src/optimus1/conf/benchmark" / f"{O_GROUP[group]}.yaml"))["env"])
    hz = (load_yaml("tasks.yaml").get("horizon_minutes") or {}).get(group)
    if hz is not None:
        env["max_minutes"] = int(hz)
    # MM_TIME_SCALE (12-23): the paper's minutes were set for Optimus-1's game (ore placed under the agent); in the real
    # game with hidden rules the row that is told the rules ran out of time on the last steps of the iron tasks.
    env["max_minutes"] = int(round(env["max_minutes"] * float(os.environ.get("MM_TIME_SCALE", "1"))))
    return env


def item_tags() -> Dict[str, list]:
    """minecraft tag -> item ids, from the authors' tag_items.json (nested tags expanded once)."""
    strip = lambda n: str(n).replace("minecraft:", "")
    raw = {strip(k): [strip(v) for v in vs] for k, vs in
           json.loads((OPTIMUS1_DIR / "src/optimus1/helper/tag_items.json").read_text()).items()}
    return {k: [i for m in vs for i in (raw.get(m, [m]) if m in raw else [m])] for k, vs in raw.items()}


from llm_context import write_ctx  # noqa: E402,F401  (the LLM call context; llm/llm_context.py)


# ----------------------------------------------------------------------------
# Success criterion
# ----------------------------------------------------------------------------

class TargetChecker:
    def __init__(self, task_uid: str) -> None:
        spec = TARGETS[task_uid]
        self.count = int(spec["count"])
        self.items: list[str] = []
        self.suffixes: list[str] = []
        tags = item_tags()
        for it in spec["any_of"]:
            if it == "#saplings":
                self.suffixes.append("_sapling")
            elif it.startswith("#"):
                self.items += tags.get(it[1:], [])
            else:
                self.items.append(it)

    def amount(self, inventory: Mapping[str, Any]) -> int:
        n = 0
        for k, v in (inventory or {}).items():
            k = str(k).replace("minecraft:", "")
            if k in self.items or any(k.endswith(s) for s in self.suffixes):
                n += int(v)
        return n

    def satisfied(self, inventory: Mapping[str, Any]) -> bool:
        return self.amount(inventory) >= self.count


# ----------------------------------------------------------------------------
# Per-step monitor
# ----------------------------------------------------------------------------

def _inventory_of(obs: Mapping[str, Any]) -> Dict[str, int]:
    inv = obs.get("inventory") if isinstance(obs, Mapping) else None
    if not isinstance(inv, Mapping):
        return {}
    out = {}
    for k, v in inv.items():
        try:
            n = int(np.asarray(v).sum())
        except (TypeError, ValueError):
            continue
        if n > 0:
            out[str(k)] = n
    return out


def _hand_of(obs: Mapping[str, Any]) -> Optional[str]:
    eq = obs.get("equipped_items") if isinstance(obs, Mapping) else None
    mh = eq.get("mainhand") if isinstance(eq, Mapping) else None
    t = mh.get("type") if isinstance(mh, Mapping) else None
    return None if t is None else str(np.asarray(t).item() if hasattr(t, "shape") else t)


def _compact_action(action: Mapping[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for k, v in (action or {}).items():
        if k == "camera":
            cam = np.asarray(v, dtype=float).reshape(-1).tolist()
            if any(abs(c) > 1e-6 for c in cam):
                out[k] = [round(c, 2) for c in cam]
        elif k == "chat":
            if v:
                out[k] = str(v)
        else:
            try:
                if int(np.asarray(v).sum()) != 0:
                    out[k] = 1
            except (TypeError, ValueError):
                pass
    return out


class EpisodeMonitor:
    """Counts steps, records a gzip JSONL trajectory, checks success."""

    KEYFRAME_EVERY = 100

    def __init__(self, episode_dir: Path, task_uid: str, horizon_steps: int) -> None:
        self.dir = Path(episode_dir)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.checker = TargetChecker(task_uid)
        self.horizon = int(horizon_steps)
        self.steps = 0
        self.success_step: Optional[int] = None
        self.over = False
        self.end_reason: Optional[str] = None
        self.last_inventory: Dict[str, int] = {}
        self.last_pos: Optional[list] = None
        self.last_hand: Optional[str] = None
        self.last_env: Dict[str, float] = {}
        self.first_pos: Optional[list] = None  # spawn point (escapefix go_to_land)
        self.last_obs: Any = None
        self.deaths = 0
        self._traj = gzip.open(self.dir / "trajectory.jsonl.gz", "wt")
        self._t0 = _time.time()

    def on_step(self, action: Mapping[str, Any], obs: Mapping[str, Any], done: bool, info: Mapping[str, Any] | None = None) -> None:
        self.steps += 1
        self.last_obs = obs
        if isinstance(obs, Mapping) and "pov" in obs and (self.steps == 1 or self.steps % self.KEYFRAME_EVERY == 0 or done):
            try:
                from PIL import Image
                img = Image.fromarray(np.asarray(obs["pov"], dtype=np.uint8))
                if self.steps == 1:  # full-res first frame, for the same-seed fairness check
                    img.save(self.dir / "first_frame.png")
                kf = self.dir / "keyframes"
                kf.mkdir(exist_ok=True)  # low-res keyframes for visual failure analysis
                img.resize((320, 180)).save(kf / f"{self.steps:06d}.jpg", quality=70)
            except Exception:
                pass
        inv = _inventory_of(obs)
        rec: Dict[str, Any] = {"t": self.steps}
        a = _compact_action(action)
        if a:
            rec["a"] = a
        if inv != self.last_inventory:
            rec["inv"] = inv
            self.last_inventory = inv
        loc = obs.get("location_stats") if isinstance(obs, Mapping) else None
        if isinstance(loc, Mapping):
            pos = [round(float(np.asarray(loc.get(k, 0))), 1) for k in ("xpos", "ypos", "zpos")]
            if self.first_pos is None:
                self.first_pos = pos
            if pos != self.last_pos:
                rec["pos"] = pos
                self.last_pos = pos
            env = {}  # the other fields the game reports where the agent stands (light_level, ...), on change
            for k, v in loc.items():
                if k not in ("xpos", "ypos", "zpos", "yaw", "pitch"):
                    try:
                        env[str(k)] = round(float(np.asarray(v)), 2)
                    except (TypeError, ValueError):
                        continue
            # 12-22: the numbers the game reports about the item in the main hand besides its type (damage, maxDamage)
            # are recorded like the fields above, as hand_<name>. blunt_pick_fast: two wooden pickaxes, one worn,
            # were the same "hand wooden_pickaxe" in every turn row, so no experiment could tell which was held.
            eq_ = obs.get("equipped_items") if isinstance(obs, Mapping) else None
            mh_ = eq_.get("mainhand") if isinstance(eq_, Mapping) else None
            for k, v in (mh_.items() if isinstance(mh_, Mapping) else []):
                if k != "type":
                    try:
                        env[f"hand_{k}"] = round(float(np.asarray(v)), 2)
                    except (TypeError, ValueError):
                        continue
            # 12-27: how many blocks the agent has broken so far, as the game counts them (its statistics, the
            # mine_block observation), recorded like the fields above. A block that breaks and leaves nothing changes
            # nothing in the inventory, so the rows could not tell "the block did not break" from "it broke and
            # gave nothing"; reading it from the frames was wrong in about one turn of six (s94).
            mb_ = obs.get("mine_block") if isinstance(obs, Mapping) else None

            def total_(x):  # the observation nests the counts (by name space, then by block)
                if isinstance(x, Mapping):
                    return sum(total_(v) for v in x.values())
                try:
                    return float(np.asarray(x).sum())
                except (TypeError, ValueError):
                    return 0.0
            if mb_ is not None:
                env["blocks_mined"] = total_(mb_)
                # 12-28: which kind of block broke (the game's own count per kind), at each change: {kind: count so far}.
                # Kept beside the fields of where the agent stands, not among them (it is no state of the place).
                def kinds_(x, pre=""):
                    out = {}
                    if isinstance(x, Mapping):
                        for k_, v_ in x.items():
                            out.update(kinds_(v_, str(k_)))
                    else:
                        try:
                            n_ = float(np.asarray(x).sum())
                        except (TypeError, ValueError):
                            n_ = 0.0
                        if n_ > 0:
                            out[pre] = n_
                    return out
                mk_ = kinds_(mb_)
                if mk_ != getattr(self, "last_mined", {}):
                    rec["mined"] = {k_: v_ for k_, v_ in mk_.items() if getattr(self, "last_mined", {}).get(k_) != v_}
                    self.last_mined = mk_
            if self.steps <= 1 and isinstance(obs, Mapping):  # once: what the observation holds (for checking the field above)
                try:
                    (self.dir / "obs_keys.txt").write_text(", ".join(sorted(map(str, obs.keys()))) + "\nmine_block: " + repr(mb_)[:600])
                except OSError:
                    pass
            new_env = {k: v for k, v in env.items() if self.last_env.get(k) != v}
            if new_env:
                rec["env"] = new_env
                self.last_env.update(new_env)
        hand = _hand_of(obs)  # the item in the main hand, on change ("none" for an empty hand)
        if hand is not None and hand != self.last_hand:
            rec["hand"] = hand
            self.last_hand = hand
        life = obs.get("life_stats") if isinstance(obs, Mapping) else None
        if isinstance(life, Mapping) and self.steps % 20 == 0:
            rec["hp"] = round(float(np.asarray(life.get("life", 0))), 1)
        if self.success_step is None and self.checker.satisfied(inv):
            self.success_step = self.steps
            rec["success"] = True
        if done:
            self.over = True
            self.end_reason = "horizon" if self.steps >= self.horizon else "death_or_done"
            rec["done"] = self.end_reason
        self._traj.write(json.dumps(rec) + "\n")
        if self.steps % 100 == 0 or done:
            self._traj.flush()  # so a reader mid-episode (the loop's log) sees the records so far
            (self.dir / "heartbeat").write_text(f"{self.steps} {_time.time():.0f}\n")

    def close(self) -> None:
        try:
            self._traj.close()
        except Exception:
            pass

    @property
    def wall_time(self) -> float:
        return _time.time() - self._t0


class GameTime:
    """``time``-module stand-in: monotonic()/time() advance with env steps."""

    TICKS_PER_S = 20.0

    def __init__(self, monitor: EpisodeMonitor) -> None:
        self._m = monitor

    def monotonic(self) -> float:
        return self._m.steps / self.TICKS_PER_S

    def __getattr__(self, name: str):
        return getattr(_time, name)


# ----------------------------------------------------------------------------
# LLM usage summary for an episode
# ----------------------------------------------------------------------------

def llm_summary(episode_dir: Path) -> Dict[str, Any]:
    f = Path(episode_dir) / "llm" / "calls.jsonl"
    s = {"llm_calls": 0, "tokens_in": 0, "tokens_out_billed": 0, "cost_usd": 0.0, "llm_errors": 0,
         "llm_truncated": 0, "llm_latency_s": 0.0, "llm_calls_by_caller": {}}
    if not f.exists():
        return s
    for line in open(f):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        s["llm_calls"] += 1
        s["tokens_in"] += r.get("tokens_in") or 0
        s["tokens_out_billed"] += r.get("tokens_out_billed") or 0
        s["cost_usd"] += r.get("cost_usd") or 0.0
        s["llm_latency_s"] += r.get("latency_s") or 0.0
        s["llm_errors"] += 1 if r.get("error") else 0
        s["llm_truncated"] += 1 if r.get("finish_reason") == "length" else 0
        fn = str(r.get("caller") or "?").split(":")[-1]
        s["llm_calls_by_caller"][fn] = s["llm_calls_by_caller"].get(fn, 0) + 1
    s["cost_usd"] = round(s["cost_usd"], 5)
    s["llm_latency_s"] = round(s["llm_latency_s"], 1)
    return s


def write_result(episode_dir: Path, result: Mapping[str, Any]) -> None:
    tmp = Path(episode_dir) / "result.json.tmp"
    tmp.write_text(json.dumps(dict(result), indent=2))
    os.replace(tmp, Path(episode_dir) / "result.json")


METHOD_CODE_DIRS = (str(OPTIMUS1_DIR / "src" / "optimus1") + "/",)


def is_method_exception(exc: BaseException) -> bool:
    """True if the innermost frame of the traceback is in the method's own code
    (the released algorithm failed), False for env / server / glue errors."""
    import traceback as _tb
    frames = _tb.extract_tb(exc.__traceback__)
    return bool(frames) and frames[-1].filename.startswith(METHOD_CODE_DIRS)

