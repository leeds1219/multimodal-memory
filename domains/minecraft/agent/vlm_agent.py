"""The Executor: the Baseline agent. A VLM does the whole benchmark task, pausing the game every turn.

Each turn gemini gets the overall task, the screen, the game-reported height, position relative to the start,
facing, health and inventory, and how its last 10 commands ended (domains/minecraft/agent/prompts.py). It sends one command that
runs for the number of steps it chose (domains/minecraft/agent/controller.py). No memory, no recipes, no reflection. The episode
ends when the paper's success check (domains/minecraft/world/benchmark.py EpisodeMonitor) is met or the horizon runs out; deaths
respawn the agent, as in Optimus-1.

What an experiment adds (environment variables set from the variant tokens by experiments/chain.py):
  OPTIMUS_VLM_RECIPES         the recipe graph in the prompt (GT Recipe; setup/build_craft_graphs.py)
  OPTIMUS_VLM_OREHINT=1       the hidden ore rule in the prompt (GT World Rule)
  OPTIMUS_VLM_PLAN=1          initial planning: sub-goals written before the first turn (agent/planner.py)
  OPTIMUS_VLM_ME              MineEvolve memory (memory/mineevolve_memory.py)
  OPTIMUS_VLM_W2              WALL-E 2.0 world model + code rules (memory/walle2_memory.py); _FROZEN=1: read only
  OPTIMUS_VLM_O1M             Optimus-1 memory, HDKG + AMEP (memory/optimus1_memory.py); _FROZEN=1: read only
  OPTIMUS_VLM_WK              verified World Knowledge in the prompt (executor/extras.py)
  OPTIMUS_EXPERIMENT          an experiment of experiments/ours_loop.py: the change to try (executor/extras.py)
  OPTIMUS_NOLAVA=1            lava near the agent becomes stone every NOLAVA_EVERY steps (domains/minecraft/world/nolava.py)
  OPTIMUS_NIGHT=1             midnight for the whole episode, no mob spawning (world nolava_darkore: no sky light for ore)
  OPTIMUS_START_CMDS=<file>   chat commands run after those, one per line: an evaluation start state
  OPTIMUS_FRAME_EVERY_TURN=1  vlm/frames/<step>.jpg at every turn end (frame montages), else every 10th turn
  OPTIMUS_CKPT_EVERY=N        the world is saved every N steps (domains/minecraft/world/save.py)
  OPTIMUS_MAX_STEPS=N         the episode ends N steps after its start (tests; the loop's rollouts: the window)
  OPTIMUS_STOP_FILE           the episode ends at the next turn once this file exists (a rollout whose occurrence came)
An episode started from a save (domains/minecraft/world/replay.py) gets `side`: the step count, the VLM's history and start position.

Game commands sent during the episode (nolava, the world save) ride on the chat field of the agent's own action,
one per step: an extra no-op tick would release held keys (Minecraft resets block breaking when attack is released)
and let the world run unrecorded.
"""
from __future__ import annotations

import json
import math
import os
import re
import time
from pathlib import Path

import extras
import mineevolve_memory
import optimus1_memory
import planner
import prompts as P
import save
import walle2_memory
import world_knowledge
from controller import Controller
from hyperparams import HP
from images import img, jpeg
from inventory import inv_counts
from nolava import NOLAVA_EVERY, nolava_cmds
from paths import ROOT

GRAPHS = ROOT / "configs/suites/optimus1/craft_graphs.json"
class EnvBroken(RuntimeError):
    """Minecraft stopped answering (MineRL step timeout -> random observation, then done=True on every step).
    Raised out of the episode so the chain records a crash and retries it, instead of scoring an agent failure."""


def _env_broken(e: BaseException) -> bool:
    return isinstance(e, EnvBroken) or "environment server with done" in str(e)


class _Env:
    """The Optimus-1 env as the agent sees it: the release's per-step ore placement; everything else passes through."""

    def __init__(self, env):
        object.__setattr__(self, "_env", env)
        object.__setattr__(self, "_ore", os.environ.get("MM_HIDDEN_ORE", "1") == "1")
        patched = False
        if os.environ.get("MM_AUTO_PICKAXE", "1") != "1":  # world `game: {auto_pickaxe: false}`: the hand stays as it is
            e = env
            while e is not None:
                if "find_best_pickaxe" in dir(type(e)):
                    e.find_best_pickaxe = lambda: None
                    patched = True
                    break
                e = getattr(e, "env", None)
        print(f"[game] in effect: hidden_ore={self._ore} auto_pickaxe={'off' if patched else 'on'} obs={os.environ.get('MM_OBS', 'short')}", flush=True)

    def __getattr__(self, k):
        return getattr(self._env, k)

    def __setattr__(self, k, v):
        setattr(self._env, k, v)

    def step(self, action, *a, **k):
        self._env._only_once = self._ore  # main.py sets this before every STEVE-1 step (world `game: {hidden_ore}`)
        return self._env.step(action)


class VLMAgent(Controller):
    def __init__(self, env, cfg, steps, log, obs, mon, task, opts):
        super().__init__(env, cfg, steps, log)
        self.mon, self.task, self.opts = mon, task, opts
        self.obs = obs
        self.prev = self.state(obs)
        self.start = list(self.prev["pos"])
        self.views, self.last_view = [], None
        self.chat = []  # game commands waiting to ride, one per step, on the chat field of the agent's own action
        self.pending_save = None  # the world save whose /save-all is in self.chat or was just sent

    def step(self, action, tag):
        if self.opts.get("nolava") and self.t % NOLAVA_EVERY == 0:
            self.chat += nolava_cmds(self.prev["pos"][1])
        sent = None
        if self.chat:
            sent = self.chat.pop(0)
            action = {**action, "chat": sent}
        obs, s, done = super().step(action, tag)
        ps = self.pending_save
        if ps:  # the server runs a chat command on the tick after it was sent: zip once level.dat is rewritten
            if sent == save.SAVE_CMD:
                ps["sent_t"] = self.t
            if "sent_t" in ps and save.saved(ps["mcdir"], ps["before"]):
                self.pending_save = None
                save.write(ps["mcdir"], ps["out"], ps["step"], ps["side"])
            elif "sent_t" in ps and self.t - ps["sent_t"] > save.SAVE_WITHIN:
                self.pending_save = None
                self.log(f"  world save at step {ps['step']}: level.dat not rewritten, skipped")
        if isinstance(self.info, dict) and "error" in self.info:  # MineRL: "Failed to take a step ... random observation"
            raise EnvBroken(f"MineRL step failed at step {self.t}: {str(self.info['error'])[:200]}")
        if self.result == "dead":  # respawn and keep going, as Optimus-1 does
            self.result = None
        return obs, s, done

    def check(self, s):
        if self.mon.success_step is not None:
            if self.success_t is None:
                self.success_t = self.t
            return "success"
        return None

    # ------------------------------------------------------------ the VLM
    def system(self):
        extras.refresh(self.opts)  # World Knowledge read live: what other loops added since shows from this turn on
        plan, reached = self.opts.get("plan"), self.opts.get("plan_reached", [])
        subgoal = planner.subgoal_text(plan, reached) if plan else P.NO_SUBGOAL
        out = P.SYSTEM.format(task=self.task, subgoal=subgoal, commands=P.command_list())
        if plan:
            out += planner.note(plan, reached)
        if self.opts.get("ore_hint"):
            out += {"1": P.ORE_HINT, "2": P.ORE_RULE_CODE}[self.opts["ore_hint"]]
        if self.opts.get("graph"):
            out += P.GRAPH_NOTE.format(graph=self.opts["graph"].strip())
        if self.opts.get("me") is not None:
            out = out.replace(mineevolve_memory.ANSWER_LINE, mineevolve_memory.SUBGOAL_FORMAT) + self.opts["me"].prompt_text()
        if self.opts.get("o1m") is not None:
            out = out.replace(optimus1_memory.ANSWER_LINE, optimus1_memory.REFLECT_FORMAT) + self.opts["o1m"].prompt_text()
        return out + extras.prompt_text(self.opts)

    def ask(self, client, history, n_turn):
        hist = P.shown_history(history)
        text = f"State now: {self.describe()}\n\n" + P.TURN.format(history=hist, n=n_turn)
        content = [{"type": "text", "text": text}]
        if self.opts.get("o1m") is not None:  # Optimus-1 memory: past cases at a periodic check
            content += self.opts["o1m"].turn_content(self.t)
        content += [{"type": "text", "text": "Current view:"}, img(jpeg(self.obs["pov"]))]
        if self.last_view is not None:
            content += [{"type": "text", "text": "View at your previous decision:"}, img(jpeg(self.last_view))]
        for label, pov in self.views:
            content += [{"type": "text", "text": f"Look-around view, {label}:"}, img(jpeg(pov))]
        self.views = []
        self.last_view = self.obs["pov"].copy()
        msgs = [{"role": "system", "content": self.system()}, {"role": "user", "content": content}]
        resp = client.chat.completions.create(model="FROM_CONFIG", messages=msgs, max_tokens=HP["executor"]["max_tokens"])
        txt = resp.choices[0].message.content or ""
        m = re.search(r"\{.*\}", txt, re.S)
        try:
            d = json.loads(m.group(0)) if m else {}
        except Exception:
            d = {}
        cmd = d.get("command") if isinstance(d.get("command"), dict) else None
        return cmd or {"type": "keys", "keys": [], "steps": 5}, d.get("thought", ""), txt


def mined_counts(obs) -> dict:
    """{kind of block: how many the player has broken so far}, the game's own count per kind (the observation nests
    it by name space, then by block); {} where the observation does not hold it."""
    from collections.abc import Mapping
    import numpy as np

    def kinds(x, pre=""):
        out = {}
        if isinstance(x, Mapping):
            for k, v in x.items():
                out.update(kinds(v, str(k)))
        else:
            try:
                n = float(np.asarray(x).sum())
            except (TypeError, ValueError):
                n = 0.0
            if n > 0:
                out[pre] = n
        return out
    mb = obs.get("mine_block") if isinstance(obs, Mapping) else None
    return kinds(mb) if mb is not None else {}


def subgoal_of(raw: str):
    """MineEvolve: the "subgoal" field of the VLM's JSON answer (None if missing or unparsable)."""
    m = re.search(r"\{.*\}", raw or "", re.S)
    try:
        return json.loads(m.group(0)).get("subgoal") if m else None
    except Exception:
        return None


def craft_graph(target: str | None) -> str | None:
    kind = os.environ.get("OPTIMUS_VLM_RECIPES")
    if not kind or not target:
        return None
    return json.loads(GRAPHS.read_text())[target][kind]


START_SETTLE_STEPS = 20  # no-op steps after a start state's commands, for the world to render it


def start_cmds(text: str, start) -> list:
    """The commands of a start-state file: {x}, {y+3}, {z-0.5}... are the block the agent starts in plus an offset."""
    base = dict(zip("xyz", (math.floor(v) for v in start)))

    def val(m):
        v = base[m[1]] + float(m[2] or 0)
        return str(int(v)) if v == int(v) else str(v)
    return [re.sub(r"\{([xyz])([+-][\d.]+)?\}", val, l.strip()) for l in text.splitlines()
            if l.strip() and not l.startswith("#")]


def run_task(cfg, env, obs, instruction, mon, ep: Path, logger, target: str | None = None,
             task_id: str | None = None, mcdir: Path | None = None, side: dict | None = None) -> dict:
    from client import LLMClient
    remaining = max(1, int(env.timeout) - int(env.num_steps))
    if os.environ.get("OPTIMUS_MAX_STEPS"):  # tests; the loop's rollouts (the window)
        remaining = min(remaining, int(os.environ["OPTIMUS_MAX_STEPS"]))
    opts = {"graph": craft_graph(target), "me": None, "o1m": None, "plan": None, "plan_reached": [],
            "ore_hint": os.environ.get("OPTIMUS_VLM_OREHINT"), "nolava": os.environ.get("OPTIMUS_NOLAVA") == "1",
            **extras.load()}  # World Knowledge, the experiment's change (executor/extras.py)
    save_every = int(os.environ.get("OPTIMUS_CKPT_EVERY") or 0)
    out = ep / "vlm"
    (out / "frames").mkdir(parents=True, exist_ok=True)
    lines = []
    agent = VLMAgent(_Env(env), cfg, remaining, lambda m: lines.append(m), obs, mon, instruction, opts)
    if os.environ.get("OPTIMUS_NIGHT") == "1":  # after the release's reset commands (/time set 0)
        agent.chat += ["/time set 18000", "/gamerule doMobSpawning false", "/kill @e[type=!player]"]
    if os.environ.get("OPTIMUS_START_CMDS"):  # an evaluation start state (e.g. configs/starts/l0_dark_corridor.txt)
        agent.chat += start_cmds(open(os.environ["OPTIMUS_START_CMDS"]).read(), agent.start)
        for _ in range(len(agent.chat) + START_SETTLE_STEPS):  # set up before the first turn: no turn sees the old state
            agent.step(agent.noop(), "start")
        agent.deaths = 0  # the start state's teleport is not a death
        if os.environ.get("OPTIMUS_FRAME_EVERY_TURN") == "1":  # the start state as the first turn sees it
            (out / "frames" / f"{agent.t:06d}.jpg").write_bytes(jpeg(agent.obs["pov"], (256, 144), 70))
    me = None
    if os.environ.get("OPTIMUS_VLM_ME"):
        from client import context
        ctx = context()
        me = opts["me"] = mineevolve_memory.MineEvolve(os.environ["OPTIMUS_VLM_ME"], instruction, task_id, ctx.get("seed"),
                                                       ctx.get("order_id", ""))
        me.start(agent.prev, inv_counts(agent.obs))
    o1m = None
    if os.environ.get("OPTIMUS_VLM_O1M"):
        from client import context
        ctx = context()
        o1m = opts["o1m"] = optimus1_memory.Optimus1Memory(os.environ["OPTIMUS_VLM_O1M"], instruction, task_id, target,
                                                           ctx.get("seed"), ctx.get("order_id", ""))
    w2 = None
    if os.environ.get("OPTIMUS_VLM_W2"):  # WALL-E 2.0: its rules as of now; the store is written at the episode's end only
        from client import context
        ctx = context()
        w2 = walle2_memory.WallE2(os.environ["OPTIMUS_VLM_W2"], instruction, task_id, ctx.get("seed"), ctx.get("order_id", ""))
    client = LLMClient()
    history, n, t0 = [], 0, time.time()
    step0 = int(side["step"]) if side else 0  # episode step of the save this episode starts from
    if side:
        history, n = list(side["history"]), int(side["turn"])
        agent.start = list(side["start"])
    if side and side.get("plan"):  # from a save: the plan of the episode the save is from, as far as it was reached
        opts["plan"], opts["plan_reached"] = side["plan"], list(side.get("plan_reached", []))
    elif not side and os.environ.get("OPTIMUS_VLM_PLAN") == "1":
        extra = (P.GRAPH_NOTE.format(graph=opts["graph"].strip()) if opts.get("graph") else "") + \
            world_knowledge.prompt_text(opts.get("knowledge")) + \
            (me.prompt_text() if me else "") + (o1m.prompt_text() if o1m else "")  # each memory feeds the plan too
        opts["plan"] = planner.make(client, instruction, extra)
        if opts["plan"]:
            opts["plan_reached"] = planner.update(opts["plan"], [], inv_counts(agent.obs))
        (out / "plan.json").write_text(json.dumps({"plan": opts["plan"]}, indent=1))
    next_save = (step0 // save_every + 1) * save_every if save_every else None
    stop_f = os.environ.get("OPTIMUS_STOP_FILE")
    try:
        with open(out / "turns.jsonl", "a") as tf:
            while not agent.over():
                if stop_f and Path(stop_f).exists():  # the loop saw this rollout's occurrence: nothing more to show
                    agent.stop = "occurrence_seen"
                    break
                n += 1
                s0, t_start, inv0 = dict(agent.prev), agent.t, inv_counts(agent.obs)
                mined0 = mined_counts(agent.obs)
                w2_views = (list(agent.views), agent.last_view) if w2 is not None else None  # what this turn's ask shows
                cmd, thought, raw = agent.ask(client, history, n)
                if w2 is not None:  # predict before running; on a predicted failure ask again with the feedback
                    def w2_reask(note):
                        agent.views, agent.last_view = list(w2_views[0]), w2_views[1]
                        return agent.ask(client, history + [note], n)
                    cmd, thought, raw = w2.decide(cmd, thought, raw, walle2_memory.state_of(agent.prev, agent.obs, inv0),
                                                  n, w2_reask)
                if me is not None:
                    frame = jpeg(agent.obs["pov"], (448, 252), 70)
                    me.before_turn(subgoal_of(raw), n, agent.prev, inv0, agent.t)
                if o1m is not None:
                    o1m.after_answer(raw, optimus1_memory.frame_bytes(agent.obs["pov"]), agent.prev, inv0, agent.t)
                try:
                    outcome = agent.execute(cmd, f"t{n}")
                except Exception as e:  # malformed command fields, helper errors
                    if _env_broken(e):
                        raise EnvBroken(f"env broke at turn {n}, step {agent.t}: {e!r}"[:300]) from e
                    outcome = f"invalid command: {repr(e)[:80]}"
                    try:  # 12-29: where it was raised, beside the episode (two episodes ended on a TypeError with no trace kept)
                        import traceback
                        with open(out / "invalid_command.log", "a") as xf:
                            xf.write(f"turn {n} step {agent.t} {json.dumps(cmd)[:200]}\n{traceback.format_exc()}\n")
                    except OSError:
                        pass
                    if "Timeout!" in repr(e):  # the release's helpers raise this when the horizon runs out
                        agent.stop = agent.stop or "env_ended"
                inv1 = inv_counts(agent.obs)
                if opts["plan"]:
                    opts["plan_reached"] = planner.update(opts["plan"], opts["plan_reached"], inv1)
                eff = agent.effect(s0, agent.prev, inv0, inv1, agent.rows[t_start:agent.t])
                if HP["executor"].get("show_broken"):
                    # 12-29: asked about a stored scene where six ore blocks had broken and left nothing, the agent's
                    # model did not see it in 10 of 10 answers ("we walked past the ore"); with the game's own count
                    # of what the turn broke on the line it saw it in 10 of 10. What a turn broke is an observation
                    # of the agent's own action, like the inventory change.
                    m1 = mined_counts(agent.obs)
                    dm = {k: int(v - mined0.get(k, 0)) for k, v in m1.items() if v - mined0.get(k, 0) > 0}
                    eff += f", blocks broken {json.dumps(dm, sort_keys=True) if dm else 'none'}"
                history.append(f"{n}. {json.dumps(cmd)} -> {outcome}, {agent.t - t_start} steps; {eff}")
                tf.write(json.dumps({"turn": n, "t0": step0 + t_start, "t1": step0 + agent.t, "cmd": cmd, "thought": thought,
                                     "outcome": outcome, "effect": eff, "raw": raw[:600],
                                     **({"subgoal": planner.current(opts["plan"], opts["plan_reached"])} if opts["plan"] else {}),
                                     **({"walle2": w2.turn_note()} if w2 is not None else {})})
                         + "\n")
                tf.flush()
                if me is not None:
                    typ = cmd.get("type") if isinstance(cmd, dict) else None
                    failed = f"{typ} {outcome}" if typ in ("craft", "smelt", "equip", "place") and str(outcome).startswith("failed") else None
                    seg = agent.rows[t_start:agent.t]
                    me.after_turn({"turn": n, "cmd": json.dumps(cmd), "outcome": outcome, "effect": eff}, frame, seg,
                                  agent.prev, inv1, agent.t, any(r.get("died") for r in seg), failed)
                if o1m is not None:
                    o1m.after_turn(cmd, outcome, inv0, inv1)
                if w2 is not None:  # the real result against the prediction
                    w2.after_turn(n, cmd, outcome, inv0, inv1, step0 + t_start, step0 + agent.t)
                agent.guard_turn(t_start, s0, inv0, inv1)
                # 12-27 (user: "횃불이 근처에 있었거나 그런걸 기억해야 … 월드 세이브를 좀 더 자주해야하나 … 가장 현실적으로"): a
                # save every N steps leaves the agent up to N steps away from the place where a result came in. The
                # world is also saved at the end of a turn whose result is in: something came into the inventory, or
                # a craft / smelt / place command ended (done or failed). There the agent still stands at the place of
                # the work, and what the turn's row does not hold can be looked at again (designer/lookback.py).
                typ_ = cmd.get("type") if isinstance(cmd, dict) else None
                result_in = save_every and os.environ.get("MM_SAVE_RESULTS", "1") == "1" and agent.pending_save is None and (
                    typ_ in ("smelt", "place") or (typ_ == "craft" and str(outcome).startswith("failed"))
                    or (isinstance(inv0, dict) and isinstance(inv1, dict) and any(v > inv0.get(k_, 0) for k_, v in inv1.items())))
                if next_save is not None and (step0 + agent.t >= next_save or result_in) and not agent.over():
                    sv = {"turn": n, "history": history, "start": agent.start, "pos": agent.prev["pos"],
                          "ore_map": save.ore_map_to_json(env.ORE_MAP), "spawn": mon.first_pos,
                          "deaths": agent.deaths, "inventory": inv1,
                          "plan": opts["plan"], "plan_reached": opts["plan_reached"]}
                    agent.pending_save = dict(mcdir=mcdir, out=ep / "ckpt", step=step0 + agent.t, side=sv,
                                              before=save.level_mtime(mcdir))
                    agent.chat.append(save.SAVE_CMD)
                    next_save = ((step0 + agent.t) // save_every + 1) * save_every
                if n % 10 == 0 or agent.over() or os.environ.get("OPTIMUS_FRAME_EVERY_TURN") == "1":  # analysis
                    (out / "frames" / f"{agent.t:06d}.jpg").write_bytes(jpeg(agent.obs["pov"], (256, 144), 70))
    except BaseException as e:
        if me is not None and "Timeout!" not in repr(e):  # a crashed attempt is retried, so undo its store writes
            me.abort()
        raise
    if me is not None:
        me.finish(agent.prev, inv_counts(agent.obs), agent.t)
        with open(out / "mineevolve.jsonl", "w") as f:
            for e in me.events:
                f.write(json.dumps(e) + "\n")
    if w2 is not None:  # learning + pruning (not when frozen); a crashed attempt never gets here, so it writes nothing
        w2.finish()
        with open(out / "walle2.jsonl", "w") as f:
            for e in w2.events:
                f.write(json.dumps(e) + "\n")
    if o1m is not None:  # written after the episode; a crashed attempt never gets here, so it writes nothing
        o1m.finish(agent.result == "success", agent.prev, inv_counts(agent.obs), agent.t)
        with open(out / "optimus1_memory.jsonl", "w") as f:
            for e in o1m.events:
                f.write(json.dumps(e) + "\n")
    summ = {"success": agent.result == "success", "success_t": agent.success_t, "stop": agent.stop,
            "steps": agent.t, "turns": n, "vlm_calls": agent.calls, "deaths": agent.deaths,
            "recipes": os.environ.get("OPTIMUS_VLM_RECIPES"),
            "ore_hint": opts["ore_hint"], "wall_s": round(time.time() - t0, 1), "log": lines[-5:],
            "start_step": step0, "nolava": opts["nolava"], "knowledge": len(opts["knowledge"] or []),
            "experiment": opts["experiment"],
            "plan": len(opts["plan"]) if opts["plan"] else None, "plan_reached": len(opts["plan_reached"])}
    if me is not None:
        ev = me.events
        summ["mineevolve"] = {"executions": sum(e["ev"] == "feedback" for e in ev),
                              "succeeded": sum(e["ev"] == "feedback" and e["y"] == 1 for e in ev),
                              "repairs": sum(e["ev"] == "repair" for e in ev),
                              "accepted": sum(r["accepted"] for e in ev if e["ev"] == "ingest" for r in e["report"]),
                              "rejected": sum(not r["accepted"] for e in ev if e["ev"] == "ingest" for r in e["report"]),
                              "frozen": me.frozen}
    if w2 is not None:
        summ["walle2"] = w2.summary()
    if o1m is not None:
        ev = o1m.events
        summ["optimus1_memory"] = {"experiences": sum(e["ev"] == "experience" for e in ev),
                                   "graph_events": sum(e["ev"] in ("made", "missing", "gathered") for e in ev),  # _learn logs the event's own name
                                   "case_retrievals": sum(e["ev"] == "reflect_retrieval" and bool(e["ids"]) for e in ev),
                                   "target_known": ev[0]["target_known"], "frozen": o1m.frozen}
    (out / "summary.json").write_text(json.dumps(summ, indent=1))
    logger.info(f"[vlmtask] {instruction!r}: {summ}")
    return summ
