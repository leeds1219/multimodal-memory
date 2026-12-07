"""The Minecraft domain (Optimus-1 benchmark on MineRL) as the method sees it (domains/base.py).

Episodes are the folders experiments/chain.py writes: result.json, vlm/turns.jsonl, trajectory.jsonl.gz and the
world saves ckpt/s<step>.zip (world/save.py). The log the Designer reads is episode_log.py; nothing from client.log (the
ore placements) reaches it.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

import episode_log
import prompts as P
from domains.base import Domain, Vocabulary


def _api_items():
    """The item ids MineRL's inventory observation reports, or None where MineRL is not installed."""
    try:
        from minerl.herobraine.hero import mc
    except ImportError:
        return None
    return set(mc.ALL_ITEMS)


class Minecraft(Domain):
    name = "minecraft"
    vocabulary = Vocabulary(name="Minecraft")
    env_label = "O"

    def result(self, ep):
        return json.loads((Path(ep) / "result.json").read_text())

    def turns(self, ep, until=None):
        return episode_log.turns_of(Path(ep), until)

    def commands(self):
        return "\n".join([P.CMD_KEYS, P.CMD_STEVE, P.CMD_HELPERS])

    def log(self, parts, milestones=None, markers=None):
        return episode_log.render(parts, milestones, markers)

    def milestones_reached(self, parts, milestones):
        return episode_log.milestones_reached(parts, milestones)

    def milestone_held(self, ep, from_turn, milestone):
        return episode_log.milestone_held(Path(ep), from_turn, milestone)

    def progress(self, parts, milestones):
        return episode_log.progress(parts, milestones)

    def gains(self, ep, item, until=None, before=1):
        return episode_log.gains(Path(ep), item, until, before)

    def count_at(self, ep, clock, item):
        return episode_log.count_at(Path(ep), clock, item)

    def checkpoints(self, ep):
        return episode_log.checkpoints(Path(ep))

    def save_before(self, ep, turn):
        """Saves are taken at turn ends, so the last one at or before the turn's first step."""
        ep = Path(ep)
        rows = {t["turn"]: t for t in self.turns(ep)}
        if turn not in rows:
            return None
        ok = [s for s in episode_log.checkpoints(ep) if s <= rows[turn]["t0"]]
        return (ep / "ckpt" / f"s{max(ok):06d}.zip", max(ok)) if ok else ("", 0)

    def state_line(self, ep, clock, window):
        return episode_log.state_line(Path(ep), clock, window)

    def plan(self, ep):
        f = Path(ep) / "vlm" / "plan.json"
        plan = json.loads(f.read_text()).get("plan") if f.exists() else None
        return "\n".join(f"{i}. have {s['count']} {s['item']}" for i, s in enumerate(plan, 1)) if plan else None

    def settle(self, ep):
        import staging
        staging.finish(Path(ep))

    def item_vocabulary(self):
        """The environment API's item ids (MineRL's inventory observation) and the log's generic names (log, planks:
        any kind of them, episode_log.FAMILIES)."""
        api = _api_items()
        return None if api is None else api | set(episode_log.FAMILIES)

    def turn_frames(self, ep):
        """Frames vlm/frames/<step>.jpg at turn ends (OPTIMUS_FRAME_EVERY_TURN=1): a turn starts where the previous
        one (or the start setup) ended."""
        f = Path(ep) / "vlm" / "frames"
        out = {}
        for t in self.turns(Path(ep)):
            a, b = f / f"{t['t0']:06d}.jpg", f / f"{t['t1']:06d}.jpg"
            if a.exists() and b.exists():
                out[t["turn"]] = (a, b)
        return out

    def action_rows(self, ep):
        ts = self.turns(Path(ep))
        return {t["turn"]: episode_log._line(d[:-1]) for t, d in episode_log._rows(Path(ep), ts, with_seen=False)}

    def use_seen(self, version):
        episode_log.SEEN = ("seen_mock_" if os.environ.get("LLM_MOCK") == "1" else "seen_") + version + ".json"

    def save_seen(self, ep, seen):
        f = Path(ep) / "vlm" / episode_log.SEEN
        old = episode_log.seen_of(Path(ep))
        f.write_text(json.dumps({**{str(k): v for k, v in old.items()}, **{str(k): v for k, v in seen.items()}}, indent=1))

    def seen(self, ep):
        return episode_log.seen_of(Path(ep))

    def task_target(self, task):
        """The task spec's target (world/benchmark.py TARGETS): its first accepted item and the count."""
        from benchmark import TARGETS
        t = TARGETS.get(task)
        return (t["any_of"][0], int(t["count"])) if t else None

    def llm_config(self, opts):
        from conditions import Condition
        from paths import ROOT, RUN_DATA
        return Condition("baseline", opts["world"], opts["save_every"]).env_vars(RUN_DATA, ROOT)["LLM_CONFIG"]

    def run_episode(self, task, seed, ep, start_save, extras_file, opts):
        """The Baseline agent (agent/vlm_agent.py) in world opts["world"], saving every opts["save_every"] steps,
        ending opts["max_steps"] steps after its start when set, planning first when opts["plan"] (an episode from a
        save keeps its plan); opts also holds name (the chain's order is loop_<name>), gpu, port, mock."""
        from benchmark import SEEDS
        from chain import Chain
        ns = argparse.Namespace(method="baseline", world=opts["world"], save=opts["save_every"], knowledge=None,
                                order=f"loop_{opts['name']}", gpu=opts["gpu"], port=opts["port"], retries=2,
                                stall_min=60.0, mock=opts["mock"], seed_offset=seed - SEEDS[task],
                                plan=bool(opts.get("plan")))
        ch = Chain(ns)
        ch.env_vars.update(OPTIMUS_EXPERIMENT=str(extras_file))
        if start_save:
            ch.env_vars.update(OPTIMUS_LOAD_CKPT=str(Path(start_save).resolve()))
        if opts.get("max_steps"):  # a rollout: the episode ends this many steps after its start
            ch.env_vars.update(OPTIMUS_MAX_STEPS=str(opts["max_steps"]))
        ch.env_vars.update(opts.get("env") or {})  # e.g. a read-only MineEvolve store (method mineevolve_ours)
        if opts.get("stop_file"):  # a rollout: the episode ends once the loop writes this file
            ch.env_vars.update(OPTIMUS_STOP_FILE=str(opts["stop_file"]))
        return ch.run_episode(task, Path(ep))


DOMAIN = Minecraft()
