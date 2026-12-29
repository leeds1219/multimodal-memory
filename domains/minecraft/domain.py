"""The Minecraft domain (Optimus-1 benchmark on MineRL) as the method sees it (domains/base.py).

Episodes are the folders experiments/chain.py writes: result.json, vlm/turns.jsonl, trajectory.jsonl.gz and the
world saves ckpt/s<step>.zip (world/save.py). The log the Designer reads is episode_log.py; nothing from client.log (the
ore placements) reaches it.
"""
from __future__ import annotations

import argparse
import json
import os
import re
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
        ts = episode_log.turns_of(Path(ep), until)
        # 12-28 s119: a broken block's item lies on the ground until the agent touches it, mostly one turn later
        # ("stone broke in T52, nothing; cobblestone in T53"). Read per turn, the break counted as work that gave
        # nothing and the gain as a turn that broke nothing: a clean experiment (light 10 to 15: the item in 2 of 3
        # rollouts; 0 to 5: in none) was read "the same work first gave nothing with the set-up holding" and stayed
        # Unclear. Where the game counts the broken blocks, the items of a turn of hand work that broke nothing belong
        # to the earliest turn of hand work up to three turns before it that broke something and got nothing (turn_gains).
        try:
            env = episode_log._env(Path(ep))
        except Exception:
            env = {}
        if "blocks_mined" in env:
            hand = lambda t: (t.get("cmd") or {}).get("type") in ("keys", "steve")  # noqa: E731
            brk = {t["turn"]: episode_log._mined(env, t["t0"], t["t1"]) for t in ts}
            for i, g in enumerate(ts):
                if not hand(g) or brk.get(g["turn"], 0) > 0 or not episode_log._gains(g):
                    continue
                for b in ts[max(0, i - 3):i]:  # the earliest such turn: the item that lay longest is met first
                    if hand(b) and brk.get(b["turn"], 0) > 0 and not episode_log._gains(b) and "gains_late" not in b:
                        b["gains_late"], g["gains_moved"] = episode_log._gains(g), b["turn"]
                        break
        return ts

    def commands(self):
        return P.command_list()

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
        """{turn: (frame at its start, frame at its end)}: vlm/frames/<step>.jpg where both were saved
        (OPTIMUS_FRAME_EVERY_TURN=1), else the images the agent itself was sent (llm/calls.jsonl, llm/images): the
        image of a turn's call is its start, the image of the next turn's call its end. A turn starts where the
        previous one (or the start setup) ended."""
        ep = Path(ep)
        f, ts = ep / "vlm" / "frames", self.turns(ep)
        sent = {}  # turn -> the image its call was sent (12-19: learning episodes save vlm/frames every 10th turn only)
        calls = ep / "llm" / "calls.jsonl"
        if calls.exists():
            by = {}
            for line in calls.read_text().splitlines():
                try:
                    c = json.loads(line)
                except ValueError:
                    continue
                if "vlm_agent" not in str(c.get("caller")) or not isinstance(c.get("response"), str):
                    continue
                im = [x.get("file") for m in c.get("messages", []) if isinstance(m.get("content"), list)
                      for x in m["content"] if isinstance(x, dict) and x.get("type") == "image" and x.get("file")]
                if im:
                    by[c["response"].strip()] = ep / "llm" / "images" / im[0]
            sent = {t["turn"]: by[t.get("raw", "").strip()] for t in ts if t.get("raw", "").strip() in by}
        out = {}
        for i, t in enumerate(ts):
            a, b = f / f"{t['t0']:06d}.jpg", f / f"{t['t1']:06d}.jpg"
            a = a if a.exists() else sent.get(t["turn"])
            b = b if b.exists() else (sent.get(ts[i + 1]["turn"]) if i + 1 < len(ts) else None)
            if a is not None and b is not None and a.exists() and b.exists():
                out[t["turn"]] = (a, b)
        return out

    def action_rows(self, ep):
        ts = self.turns(Path(ep))
        return {t["turn"]: episode_log._line(d[:-1]) for t, d in episode_log._rows(Path(ep), ts, with_seen=False)}

    def broke(self, ep):
        """{turn: blocks the agent broke in it}, as the game counts them; None for an episode without the count."""
        env = episode_log._env(Path(ep))
        if "blocks_mined" not in env:
            return None
        return {t["turn"]: episode_log._mined(env, t["t0"], t["t1"]) for t in self.turns(Path(ep))}

    def broke_kinds(self, ep):
        """{turn: {kind of block: count}} the agent broke, as the game counts them per kind; None without the count."""
        return episode_log.mined_kinds(Path(ep))

    def asks_for(self, turn):
        c = turn["cmd"]
        return c.get("item") if c.get("type") in ("smelt", "craft") else None

    def explained(self, turn):
        """The command failed and its own message names the cause (what is missing, no room to put the block down):
        such a failure needs no experiment. "nothing came out of the furnace" names no cause."""
        o = str(turn.get("outcome", ""))
        return o.startswith("failed: missing material") or o.startswith("failed: no room")

    def works_on(self, turn):
        return {"smelt": "the furnace that the smelt command puts down in front of the agent",
                "craft": "the crafting table that the craft command puts down in front of the agent"}.get(turn["cmd"].get("type"), "")

    def turn_gains(self, turn):
        """Items the turn's work brought in: {item: n}. The items a broken block left, taken up a turn later, count
        for the turn that broke it (see turns)."""
        if "gains_late" in turn:
            return dict(turn["gains_late"])
        if "gains_moved" in turn:
            return {}
        return episode_log._gains(turn)

    # 12-28 (s113, dark_wear): "with more light, attacking coal ore makes the block give way" was Refuted 0 of 18
    # turns, and the proposals after it read light as settled for the whole work, though whether a broken block leaves
    # its item in that light was never seen: no block broke. Work the hand does has three stages the records already
    # show per turn: attack was held (worked), the game counted a broken block (broke), the item came in (turn_gains).
    # A helper command (craft, smelt) has two: it ran, the item came in.
    WORK_DONE, GIVES_WAY = "the work is done on the thing", "the thing worked on gives way"

    def work_stages(self, item, turn=None):
        hand = turn is None or turn["cmd"].get("type") in ("keys", "steve")
        return [self.WORK_DONE] + ([self.GIVES_WAY] if hand else []) + [f"gain {item}"]

    def turn_stages(self, ep, item):
        """{turn: stages reached}. A turn in which the item came in counts as one in which the block gave way: the
        item is picked up a moment after the break, now and then in the turn after it. None for an episode without
        the game's count of broken blocks (whether a block broke is then not in the records)."""
        brk = self.broke(ep)
        if brk is None:
            return None
        out = {}
        for t in self.turns(Path(ep)):
            if not self.worked(t):
                continue
            names = self.work_stages(item, t)
            got = item in self.turn_gains(t)
            out[t["turn"]] = [s for s in names if s == self.WORK_DONE or (s == self.GIVES_WAY and (got or brk.get(t["turn"], 0) > 0))
                              or (s == names[-1] and got)]
        return out

    def describes_held(self, field):
        return field == "hand_maxDamage"  # the durability a new piece of the held kind has: 59 for every wooden pickaxe

    def worked(self, turn):
        """The turn worked on the world, not only moved or looked: a helper command (craft, smelt, ...), or a keys or
        STEVE-1 turn that held attack at least half of the time."""
        if turn["cmd"].get("type") not in ("keys", "steve"):
            return True
        m = re.search(r"attack held (\d+)%", turn.get("effect") or "")
        return bool(m) and int(m.group(1)) >= 50

    def kind(self, turn):
        """The kind of work of a turn: "attack" for a keys or STEVE-1 turn that held attack at least half of the
        time (two ways of doing the same thing), else the command type."""
        ty = turn["cmd"].get("type")
        return "attack" if ty in ("keys", "steve") and self.worked(turn) else ty

    def row_values(self, ep):
        """{turn: {field: value}} of the agent's state in the turn, for designer/contrast.py row_lines: the height,
        what the agent held (text) and every other field the game reports where the agent stands (light, ...). A
        turn that gained something is read at the step its first item came in; another turn at the median over the
        steps it held attack (at its last step when it held none)."""
        import bisect
        import statistics
        ep = Path(ep)
        ts, ps, _ = episode_log._positions(ep)
        hs, env = episode_log._hands(ep), episode_log._env(ep)
        ups, hits, inv = [], [], {}  # steps where an inventory count rose; steps with attack held
        brk = []  # steps where the game's count of broken blocks changed
        for d in episode_log._trajectory(ep):
            if "mined" in d:
                brk.append(d["t"])
            if "inv" in d:
                if any(n > inv.get(k, 0) for k, n in d["inv"].items()):
                    ups.append(d["t"])
                inv = d["inv"]
            if (d.get("a") or {}).get("attack"):
                hits.append(d["t"])
        names = {"light_level": "light"}
        out = {}
        for t in self.turns(ep):
            t0, t1 = t["t0"], t["t1"]
            i = bisect.bisect_right(ups, t0)
            b_ = brk[bisect.bisect_right(brk, t0):bisect.bisect_right(brk, t1)]
            if b_:
                # 12-29: a turn that broke a block is read at the step the block broke (the last one of the turn, or
                # the last one before its item came in). Read at the step the item came in, a gain stood "at light 0":
                # the agent had stepped on to take the item up, and the bound of the light rule came out as 0.
                g_ = [x for x in b_ if i < len(ups) and x <= ups[i]] if episode_log._gains(t) and i < len(ups) and ups[i] <= t1 else []
                at = [(g_ or b_)[-1]]
            elif episode_log._gains(t) and i < len(ups) and ups[i] <= t1:
                at = [ups[i]]
            else:
                at = hits[bisect.bisect_right(hits, t0):bisect.bisect_right(hits, t1)] or [t1]
            v = {}
            if ps:
                v["height"] = statistics.median(episode_log._pos_at(ts, ps, x)[1] for x in at)
            for k, series in env.items():
                if k == "blocks_mined":  # a running count, not a state of where the agent stands (12-28: it headed the differences as "31 to 33 at the gains, 0 to 7 at the failed turns")
                    continue
                v[names.get(k, k)] = statistics.median(episode_log._env_at(series, x) for x in at)
            h = episode_log._hand(hs, t0, t1)
            if h:
                v["held"] = h.split("->")[-1].replace("hand ", "")
            out[t["turn"]] = v
        return out

    def use_seen(self, version):
        episode_log.SEEN = ("seen_mock_" if os.environ.get("LLM_MOCK") == "1" else "seen_") + version + ".json"

    def save_seen(self, ep, seen):
        f = Path(ep) / "vlm" / episode_log.SEEN
        old = episode_log.seen_of(Path(ep))
        try:
            f.write_text(json.dumps({**{str(k): v for k, v in old.items()}, **{str(k): v for k, v in seen.items()}}, indent=1))
        except FileNotFoundError:  # 12-28: another loop on the same store was starting this episode again; it is read again later
            pass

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
            # 12-27: a rollout of an experiment plays its whole window also when it starts near the end of the task's
            # time (world/episode.py reads CHECK_MAX_MINUTES as the episode's minutes); 120 minutes covers any start
            ch.env_vars.update(CHECK_MAX_MINUTES="120")
        ch.env_vars.update(opts.get("env") or {})  # e.g. a read-only MineEvolve store (method mineevolve_ours)
        if opts.get("stop_file"):  # a rollout: the episode ends once the loop writes this file
            ch.env_vars.update(OPTIMUS_STOP_FILE=str(opts["stop_file"]))
        return ch.run_episode(task, Path(ep))


DOMAIN = Minecraft()
