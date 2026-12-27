"""Run ONE episode in Optimus-1's Minecraft env (the "real world"), with the Baseline agent (executor/) or, for the
Optimus-1 reproduction, the released Optimus-1 planner.

The Optimus-1 server (app.py: STEVE-1, and for the reproduction the Gemini planner/reflector) is started by
experiments/chain.py with the same per-chain working directory, because Optimus-1 resolves memory, recipes,
checkpoints and step images relative to the cwd.

    python domains/minecraft/world/episode.py --task o1_gold_00 --seed S --episode-dir D --port P --workdir WD   (via experiments/chain.py)

Glue applied here:
  * one task per process, task text injected through Hydra (``all_task`` /
    ``evaluate``), the group's own benchmark yaml for horizon / biome;
  * config composed from the absolute conf dir and ``main.__wrapped__(cfg)``
    called directly (Hydra cannot import ``optimus1.conf`` from the editable
    install; no chdir, so the relative paths keep resolving);
  * world seeded with ``env.seed(seed)`` before reset;
  * per-step monitor on the raw MineRL step (paper success criterion);
    Optimus-1's own verdict (all plan steps done) kept as ``native_success``;
  * video / action pickles off (optional recordings);
  * a janitor keeps, per subtask name, only the image Optimus-1 can read back
    (the lowest step, see app.py ``_filter_task_obs``) plus recent files.
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import os
import re
import sys
import threading
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import paths  # noqa: E402,F401

from benchmark import EpisodeMonitor, SEEDS, TASKS, disk_free_gb, env_o_group, is_method_exception, llm_summary, write_result  # noqa: E402

MINUTE = 1200
O_GROUP = {"wooden": "wooden", "stone": "stone", "iron": "iron", "gold": "golden",
           "redstone": "redstone", "diamond": "diamond", "armor": "armor"}
_IMG = re.compile(r"^(?P<uuid>[^_]+)_(?P<task>.+)_(?P<step>\d+)\.jpg$")


def janitor(img_dir: Path, stop: threading.Event, keep_recent_s: float = 60.0) -> None:
    """Delete step images Optimus-1 can never read again (infra only)."""
    while not stop.wait(30.0):
        try:
            best: dict[str, tuple[int, Path]] = {}
            files = []
            now = time.time()
            for f in img_dir.iterdir():
                m = _IMG.match(f.name)
                if not m:
                    continue
                task, step = m["task"], int(m["step"])
                files.append((f, task, step))
                if task not in best or step < best[task][0]:
                    best[task] = (step, f)
            keep = {v[1] for v in best.values()}
            for f, _, _ in files:
                if f not in keep and now - f.stat().st_mtime > keep_recent_s:
                    f.unlink(missing_ok=True)
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--env", default="O", choices=["O"])
    ap.add_argument("--task", required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--order-id", default="order0")
    ap.add_argument("--episode-dir", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--workdir", required=True)
    args = ap.parse_args()

    task = TASKS[args.task]
    seed = int(args.seed if args.seed is not None else SEEDS[args.task])
    ep = Path(args.episode_dir)
    ep.mkdir(parents=True, exist_ok=True)
    os.chdir(args.workdir)

    import random
    import numpy as np
    import torch
    random.seed(seed); np.random.seed(seed % 2**32); torch.manual_seed(seed)

    # Optimus-1 registers its envs as ``src.optimus1.env...`` (it is run from
    # its repo root); make that importable while cwd is the chain workdir.
    sys.path.append(str(paths.OPTIMUS1))
    import optimus1.main as om

    genv = dict(env_o_group(task["group"]))
    if os.environ.get("CHECK_MAX_MINUTES"):  # scripts/check_world.py: the scripted checks need more than the task's minutes
        genv["max_minutes"] = int(os.environ["CHECK_MAX_MINUTES"])
    horizon = int(genv["max_minutes"]) * MINUTE
    mon = EpisodeMonitor(ep, args.task, horizon)

    # ---- seed + per-step monitor on Optimus-1's own env ------------
    orig_make = om.env_make

    def env_make(env_id, cfg, logger):
        env = orig_make(env_id, cfg, logger)
        raw = env.env
        inner_step = raw.step

        def monitored_step(action):
            obs, reward, done, info = inner_step(action)
            mon.on_step(action, obs, done, info)
            return obs, reward, done, info

        raw.step = monitored_step
        env.seed(seed)
        return env

    om.env_make = env_make

    # Evaluation only (never read by the agent or a method): a world built with rule_log appends one line here each
    # time one of its rules keeps an action from giving its result (setup/build_world.py, RULE_LOG_PATCH).
    os.environ["OPTIMUS_RULE_LOG"] = str(Path(ep).resolve() / "rule_hits.jsonl")
    mcdir = None
    if os.environ.get("OPTIMUS_ISOWORLD") == "1":  # token isoworld: a private Minecraft folder for this episode
        from private_world import make_private_mcdir
        mcdir = make_private_mcdir(ep)

    import optimus1_agent  # Optimus-1 reproduction: labelled fixes, each off unless its token is set
    optimus1_agent.apply(om, mon)

    native = {}
    world_info = {}  # custom world name and its seeded start (OPTIMUS_WORLD_CFG), recorded in result.json
    orig_do = om.agent_do

    def agent_do(*a, **k):
        status, steps, plan = orig_do(*a, **k)
        native.update(status=status, steps=steps)
        return status, steps, plan

    om.agent_do = agent_do

    if os.environ.get("OPTIMUS_VLMTASK") == "1":
        # Token vlmtask: the Baseline agent (domains/minecraft/agent/vlm_agent.py) does the whole task; the released Optimus-1
        # planner and memory are not run. Same env, world seed, success monitor and horizon; the Optimus-1 server
        # is used only for STEVE-1 actions.
        import types
        from vlm_agent import run_task

        def _vlm_main(cfg_):
            side = None
            if os.environ.get("OPTIMUS_LOAD_CKPT"):  # replay world: start from a save of an earlier episode
                import replay
                zf, side = replay.prepare_load(Path(os.environ["OPTIMUS_LOAD_CKPT"]), ep)
                replay.patch_env_spec(str(zf))
            wcfg = game = None
            if os.environ.get("OPTIMUS_WORLD_CFG"):
                # Custom world (configs/worlds/<name>.yaml): its game settings (`game:`, setup/world_start.py) replace
                # the released reset commands, on a replay too (a reset runs them again).
                sys.path.insert(0, str(paths.ROOT / "setup"))
                import world_start
                import yaml
                wcfg = yaml.safe_load(open(os.environ["OPTIMUS_WORLD_CFG"]))
                game = world_start.game(wcfg)
                if "game" in wcfg:
                    from omegaconf import OmegaConf, open_dict
                    with open_dict(cfg_):
                        cfg_["commands"] = OmegaConf.create(world_start.reset_commands(game, replay=bool(side)))
                    os.environ["MM_HIDDEN_ORE"] = "1" if game["hidden_ore"] else "0"
                    if os.environ.get("MM_STEVE") != "1":  # 12-24 (user: pick what is reasonable): no STEVE-1 command. One steve call mines many
                        os.environ["MM_NO_STEVE"] = "1"    # blocks with mixed outcomes, and its failures were read as a refuted hypothesis
                    os.environ["MM_TOOLS"] = "ours"  # equip without the drop, smelt with a named fuel, place (tools/craft_helpers.py)
                    os.environ["MM_OBS"] = "full"  # the state line shows every property the game reports (controller.describe)
                    os.environ["MM_AUTO_PICKAXE"] = "1" if game["auto_pickaxe"] else "0"
                    world_info.update(game=game)
            import replay as replay_
            from optimus1.env.custom_env import CustomBaseEnvSpec as Spec_
            replay_.add_mined_observation(Spec_)
            om.register_custom_env(cfg_)
            logger = om.get_logger("vlmtask")
            env = om.env_make(cfg_["env"]["name"], cfg_, logger)
            t = om.ServerAPI.reset(cfg_["server"])
            obs = env.reset()
            t.join()
            if side:
                # The reset ran the released /spawnpoint at the loaded position: put spawn back where it was.
                # Steps go on from the save's (same horizon, trajectory step numbers as in the earlier episode).
                sx, sy, sz = side["spawn"]
                env.env.execute_cmd(f"/spawnpoint @p {math.floor(sx)} {math.floor(sy)} {math.floor(sz)}")
                env.ORE_MAP = replay.ore_map_from_json(side["ore_map"])
                replay.timeout_wrapper(env).num_steps = int(side["step"])
                mon.steps, mon.first_pos = int(side["step"]), list(side["spawn"])
                logger.info(f"[ckpt] loaded step {side['step']} pos {obs['location_stats']['ypos']} (saved {side['pos']})")
            if wcfg and not side:
                # Its seeded start time and weather. No world config (the default) leaves the env's own start.
                world_info.update(name=wcfg["name"], start=world_start.draw(wcfg, seed, args.task))
                for c in world_start.commands(world_info["start"], hold_weather=game["hold_weather"]):
                    env.env.execute_cmd(c)
                logger.info(f"[world] {world_info}")
            from benchmark import TARGETS  # the paper's tasks and the ladder's (configs/suites/ladder.yaml)
            target = TARGETS[args.task]["any_of"][0]
            summ = run_task(cfg_, env, obs, task["instruction"], mon, ep, logger, target=target, task_id=args.task,
                            mcdir=mcdir, side=side)
            native.update(status="success" if summ["success"] else "failed", steps=summ["steps"])
            if side:
                replay.cleanup_loaded()

        om.main = types.SimpleNamespace(__wrapped__=_vlm_main)

    stop = threading.Event()
    img_dir = Path("imgs"); img_dir.mkdir(exist_ok=True)
    threading.Thread(target=janitor, args=(img_dir, stop), daemon=True).start()

    instr = task["instruction"].replace('"', "'")
    overrides = [
        f"benchmark={O_GROUP[task['group']]}",
        f'all_task=[{{id:0,type:{task["type"]},instruction:"{instr}"}}]',
        "evaluate=[0]", "env.times=1", f"server.port={args.port}",
        "record.video.save=false", "record.action.save=false",
    ]
    overrides.append(f"env.max_minutes={int(genv['max_minutes'])}")  # the paper's horizon (configs/suites/optimus1/tasks.yaml)
    log_file = open(ep / "client.log", "a")
    sys.stdout = sys.stderr = log_file
    from hydra import compose, initialize_config_dir

    from hydra.core.hydra_config import HydraConfig
    from omegaconf import open_dict

    with initialize_config_dir(config_dir=str(Path(om.__file__).parent / "conf"), version_base=None):
        cfg = compose(config_name="evaluate", overrides=overrides, return_hydra_config=True)
    (ep / "hydra").mkdir(exist_ok=True)
    with open_dict(cfg):
        cfg.hydra.runtime.output_dir = str(ep / "hydra")
    HydraConfig.instance().set_config(cfg)  # Optimus-1's logger reads output_dir from it
    status, err = "finished", None
    t0 = time.time()
    try:
        om.main.__wrapped__(cfg)
    except SystemExit:
        pass
    except BaseException as e:
        err = traceback.format_exc()
        print(err)
        # The JARVIS helpers raise RuntimeError("Timeout!") when the horizon
        # runs out mid-GUI-action (uncaught in optimus1.main as released):
        # that is the episode's normal end, not a crash.
        if mon.steps >= horizon or mon.over or "Timeout!" in str(e):
            mon.end_reason = mon.end_reason or "horizon"
            native.setdefault("status", "failed")
        elif is_method_exception(e):  # released code failed: episode over
            mon.end_reason = "method_exception"
            native.setdefault("status", "failed")
        else:
            status = "crashed"
    finally:
        mon.close()
        stop.set()
        sys.stdout, sys.stderr = sys.__stdout__, sys.__stderr__

    if not native:
        status = "crashed" if status == "finished" else status
        err = err or "agent_do did not return (see client.log)"
    llm = llm_summary(ep)
    # Optimus-1 silently falls back to its built-in example plan when the
    # planning request is never made (e.g. retrieve_graph KeyError on the
    # inferred goal): record where the executed plan came from.
    plan_source = "llm" if llm["llm_calls_by_caller"].get("planning") else "example_fallback"
    anomaly = (ep / "ANOMALY").exists()
    result = {
        "env": args.env, "method": os.environ.get("METHOD", "optimus1"), "task": args.task,
        "group": task["group"], "instruction": task["instruction"], "seed": seed, "order_id": args.order_id,
        "status": "budget_stopped" if (ep / "BUDGET_STOP").exists() else ("anomaly" if anomaly else status),
        "end_reason": mon.end_reason or ("plan_finished" if native.get("status") == "success" else "plan_failed_or_timeout"),
        "success": mon.success_step is not None, "success_step": mon.success_step,
        "native_success": (native.get("status") == "success") if native else None,
        "steps": mon.steps, "horizon_steps": horizon, "wall_time_s": round(time.time() - t0, 1),
        "final_inventory": mon.last_inventory, "plan_source": plan_source, **llm, "error": err,
        "disk_free_gb": round(disk_free_gb(), 1),
    }
    if world_info:
        result["world"] = world_info
    if mcdir is not None:  # the seed the world was actually generated with
        from private_world import cleanup, world_seeds
        ws = world_seeds(mcdir)
        result["world_seeds"] = ws
        result["world_seed_ok"] = bool(ws) and all(v == seed for v in ws.values())
        cleanup(mcdir)
    write_result(ep, result)
    print(json.dumps({k: result[k] for k in ("task", "status", "success", "steps", "llm_calls", "cost_usd")}))
    return 0 if status != "crashed" else 3


if __name__ == "__main__":
    sys.exit(main())
