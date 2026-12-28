"""Runs the agent's commands in the game, one MineRL step at a time, and keeps the state the agent is told about.

A command is run by a tool (domains/minecraft/agent/tools/): raw keys held for N steps, a STEVE-1 instruction run for N steps, or one
of Optimus-1's own helpers (equip / craft / smelt). Every step of every tool goes through Controller.step, which records position, facing, health and
deaths. No code stop on health or falls: the VLM decides (the released wrapper's "Stuck" /kill after 8000 steps at
one height is switched off as well).

Runaway guards (a trial ends with no further VLM call): the env reports done; VLM calls reach horizon / 5; 30 turns
in a row ran at most 1 step and changed nothing.
"""
from __future__ import annotations

import json
import math
import os

import craft_helpers
import keys
import steve1_policy
from hyperparams import HP
from inventory import f, inv_counts

MIN_STEPS_PER_CALL = HP["executor"]["min_steps_per_call"]  # VLM calls <= horizon / this
STILL_TURNS = HP["executor"].get("still_turns", 60)  # this many turns in a row on one spot with nothing changed -> the trial ends (no_progress)
STOOD_FROM = HP["executor"].get("stood_from", 4)  # from this many such turns on, the state line says so
STALL_TURNS = HP["executor"]["stall_turns"]  # this many turns in a row that ran <= 1 game step and changed nothing -> "no_progress"


PLACED_FAR = 32  # blocks: a placed thing farther than this is not reported; the recorded field then holds this number
PLACED_TAKEN = 6  # blocks: within this distance an item coming back into the inventory counts as the placed one taken back


def _dist(a, b):
    return sum((float(x) - float(y)) ** 2 for x, y in zip(a, b)) ** 0.5


class Controller:
    def __init__(self, env, cfg, steps: int, log):
        self.env, self.cfg, self.steps, self.log = env, cfg, steps, log
        self.t, self.rows, self.deaths, self.prev = 0, [], 0, None
        self.result = None  # "success" / "dead" / None
        self.stop = None  # guard that ended the trial: "env_ended" / "call_cap" / "no_progress" / None
        self.calls, self.stall = 0, 0
        self.success_t = None
        self.obs, self.info = None, {}
        self._helper = None
        self.placed = []  # [item, x, y, z] of each thing the agent put down with the place command (see note_placed)

    # ------------------------------------------------------------ things the agent placed
    def note_placed(self, cmd, outcome, inv0, inv1):
        """12-28 (user: a condition can be a relation, "near(furnace, torch) <= N"): keep where the agent put things
        down, so that the distance to them is a reported field like light or height. A place command that ended
        "done" adds the item at the agent's position (the block is one block away: the distance is right to about a
        block). A turn that was no craft/smelt and brought one of these items back into the inventory within
        PLACED_TAKEN blocks of one takes the nearest one off the list (the agent mined it back)."""
        typ = cmd.get("type") if isinstance(cmd, dict) else None
        pos = (self.prev or {}).get("pos")
        if not pos:
            return
        if typ == "place" and str(outcome).startswith("done"):
            self.placed.append([str(cmd.get("item", "")).strip(), *pos])
        elif typ not in ("craft", "smelt", "place") and isinstance(inv0, dict) and isinstance(inv1, dict):
            for item in {q[0] for q in self.placed}:
                if inv1.get(item, 0) > inv0.get(item, 0):
                    near = min((q for q in self.placed if q[0] == item), key=lambda q: _dist(q[1:], pos))
                    if _dist(near[1:], pos) <= PLACED_TAKEN:
                        self.placed.remove(near)

    def placed_near(self):
        """{item: blocks to the nearest one the agent placed}, capped at PLACED_FAR (farther ones are not reported)."""
        pos, out = (self.prev or {}).get("pos"), {}
        for q in self.placed if pos else []:
            d = round(_dist(q[1:], pos))
            if d < PLACED_FAR and d < out.get(q[0], PLACED_FAR):
                out[q[0]] = d
        return out

    def placed_text(self):
        """Part of the state line (MM_OBS=full, every row): only kinds the agent itself placed are named."""
        if os.environ.get("MM_OBS") != "full" or not self.placed:
            return ""
        near, kinds = self.placed_near(), list(dict.fromkeys(q[0] for q in self.placed))
        parts = [f"{k} {near[k]} blocks away" if k in near else f"{k} more than {PLACED_FAR} blocks away" for k in kinds]
        return " Things you placed (nearest of each kind, distance from you): " + ", ".join(parts) + "."

    # ------------------------------------------------------------ state
    def state(self, obs):
        loc, life = obs["location_stats"], obs.get("life_stats") or {}
        return {"pos": [round(f(loc["xpos"]), 2), round(f(loc["ypos"]), 2), round(f(loc["zpos"]), 2)],
                "yaw": round(f(loc.get("yaw", 0)), 1), "pitch": round(f(loc.get("pitch", 0)), 1),
                "hp": round(f(life.get("life", 20)), 1)}

    def check(self, s):
        """Task success; overridden by the agent."""
        return None

    def step(self, action, tag):
        import numpy as np
        self.env.cache["ypos"] = {}  # no "Stuck" /kill of the released wrapper (8000 steps at one height)
        obs, _, done, info = self.env.step(action)
        if done and self.stop is None:  # the env's own episode end (wrapper timeout, server gone): nothing after it is real
            self.stop = "env_ended"
            self.log(f"  env returned done at step {self.t}: trial ends (env_ended)")
        s = self.state(obs)
        died = self.prev is not None and ((self.prev["hp"] > 0 and s["hp"] <= 0) or
                                          sum((a - b) ** 2 for a, b in zip(s["pos"], self.prev["pos"])) > 100)
        self.deaths += died
        a = {k: (v if isinstance(v, (int, float)) else np.asarray(v).tolist()) for k, v in action.items()
             if k in ("attack", "forward", "back", "left", "right", "jump", "sneak", "sprint", "camera", "use")}
        row = {"t": self.t, "c": tag, **s, "a": a}
        if died:
            row["died"] = True
        self.rows.append(row)
        self.prev = s
        self.t += 1
        if died and self.result is None:
            self.result = "dead"
        elif self.result is None:
            self.result = self.check(s)
        self.obs, self.info = obs, info
        return obs, s, done or self.t >= self.steps

    def over(self):
        return self.result is not None or self.stop is not None or self.t >= self.steps

    def guard_turn(self, t_start, s0, inv0=None, inv1=None):
        """After each VLM turn: count the call, stop on the call cap or on a run of turns that did nothing."""
        self.calls += 1
        cap = math.ceil(self.steps / MIN_STEPS_PER_CALL)
        same = (self.prev["pos"] == s0["pos"] and self.prev["hp"] == s0["hp"] and inv0 == inv1)
        self.stall = self.stall + 1 if (self.t - t_start <= 1 and same) else 0
        # a run of turns that only look around: the agent stands on one block with the same inventory (12-24 s13: 130
        # turns of "turn 180 degrees" in a row, 5 steps each, which the rule above does not count)
        self.still = getattr(self, "still", 0) + 1 if same else 0
        if self.stop is None and self.calls >= cap:
            self.stop = "call_cap"
        elif self.stop is None and (self.stall >= STALL_TURNS or self.still >= STILL_TURNS):
            self.stop = "no_progress"
        if self.stop in ("call_cap", "no_progress"):
            self.log(f"  {self.stop} after {self.calls} VLM calls at step {self.t}: trial ends")

    # ------------------------------------------------------------ commands
    def noop(self):
        return self.env.noop_action()

    def execute(self, cmd, tag):
        """Run one command with its tool (domains/minecraft/agent/tools/)."""
        typ = cmd.get("type")
        if typ == "steve" and os.environ.get("MM_NO_STEVE") == "1":
            return "unknown command steve"
        if typ == "steve":
            return steve1_policy.run(self, cmd.get("prompt"), cmd.get("steps"), tag)
        if typ in ("equip", "craft", "smelt") or (typ == "place" and craft_helpers.ours()):
            return craft_helpers.run(self, typ, str(cmd.get("item", "")).strip(), int(cmd.get("n", 1) or 1), tag,
                                     fuel=str(cmd.get("fuel", "") or "").strip())
        if typ == "up" and craft_helpers.ours():
            return craft_helpers.climb(self, cmd.get("n", 1), tag)
        if typ == "keys":
            return keys.run(self, cmd, tag)
        return f"unknown command {typ!r}"

    # ------------------------------------------------------------ what the agent is told
    def describe(self):
        s, (x0, y0, z0) = self.prev, self.start
        inv = inv_counts(self.obs)
        return (f"Height y={s['pos'][1]:.0f} (sea level is y=63). Position relative to start: dx={s['pos'][0] - x0:+.1f} (east), "
                f"dy={s['pos'][1] - y0:+.1f} (up), dz={s['pos'][2] - z0:+.1f} (south). Facing yaw {s['yaw']:.0f} "
                f"(0 = south, 90 = west, -90 = east, 180 = north), pitch {s['pitch']:.0f}. Health {s['hp']}/20. "
                + self.light() + self.sky() + self.hand() + f"Inventory: {json.dumps(inv)}." + self.placed_text() + self.stood())

    def stood(self):
        """How long the agent has been on one spot with nothing changed: the count the no_progress guard keeps, told
        to the agent as a fact (12-28: episodes ended after 60 turns that only turned the view, 925 and 1,595 steps
        into 36,000, with trees in view; ten history rows do not show how long the run is). Equal for all rows."""
        n = getattr(self, "still", 0)
        if n < STOOD_FROM:
            return ""
        return (f" You have stood on this spot for {n} turns in a row: position, health and inventory did not change"
                f" (after {STILL_TURNS} such turns the episode ends).")

    def sky(self):
        """MM_OBS=full (environments with a game: block, 12-23): the other properties the game reports with every
        observation, as reported and not chosen by rule: sky light, whether the sky is visible, rain, sun brightness,
        food and air. Equal for all rows of an environment."""
        if os.environ.get("MM_OBS") != "full":
            return ""
        loc = (self.obs or {}).get("location_stats") or {}
        life = (self.obs or {}).get("life_stats") or {}
        out = []
        for name, src, key, fmt in (("Sky light", loc, "sky_light_level", "{:.2f} (0 to 1)"), ("Sky visible", loc, "can_see_sky", "b"),
                                    ("Raining", loc, "is_raining", "b"), ("Sun brightness", loc, "sun_brightness", "{:.2f}"),
                                    ("Food", life, "food", "{:.0f}/20"), ("Air", life, "air", "{:.0f}/300")):
            if key not in src:
                continue
            v = f(src[key])
            out.append(f"{name} {('yes' if v else 'no') if fmt == 'b' else fmt.format(v)}")
        return (", ".join(out) + ". ") if out else ""

    def light(self):
        """OPTIMUS_VLM_LIGHT=1: the light level the game reports where the agent stands, as the turn rows of the log
        have it; off by default, so that episodes without it stay comparable."""
        loc = (self.obs or {}).get("location_stats") or {}
        if (os.environ.get("OPTIMUS_VLM_LIGHT") != "1" and os.environ.get("MM_OBS") != "full") or "light_level" not in loc:
            return ""
        return f"Light level where you stand {f(loc['light_level']):.0f} (0 = dark, 15 = full daylight). "

    def hand(self):
        """OPTIMUS_VLM_HAND=1 (12-22, user decision: a condition must at least be observable, as the inventory is):
        what the game reports about the item in the main hand, as the step log has it (hand, hand_damage,
        hand_maxDamage): its type and every number reported with it. Off by default, so that episodes without it
        stay comparable."""
        if os.environ.get("OPTIMUS_VLM_HAND") != "1" and os.environ.get("MM_OBS") != "full":
            return ""
        mh = ((self.obs or {}).get("equipped_items") or {}).get("mainhand")
        if not hasattr(mh, "items"):
            return ""
        def one(v):
            try:
                return v.item() if hasattr(v, "item") else v
            except (ValueError, TypeError):
                return v
        nums = []
        for k, v in mh.items():
            if k == "type":
                continue
            try:
                nums.append(f"{k} {float(one(v)):.0f}")
            except (TypeError, ValueError):
                continue
        return f"In hand: {one(mh.get('type'))}" + (f" ({', '.join(nums)})" if nums else "") + ". "

    def effect(self, s0, s1, inv0, inv1, seg):
        def _on(v):
            while isinstance(v, list):
                v = v[0] if v else 0
            return bool(v)
        att = sum(_on(r["a"].get("attack")) for r in seg) / max(1, len(seg))
        turned = (s1["yaw"] - s0["yaw"] + 180) % 360 - 180
        dinv = {k: inv1.get(k, 0) - inv0.get(k, 0) for k in set(inv0) | set(inv1) if inv1.get(k, 0) != inv0.get(k, 0)}
        return (f"moved dx={s1['pos'][0] - s0['pos'][0]:+.1f} dy={s1['pos'][1] - s0['pos'][1]:+.1f} "
                f"dz={s1['pos'][2] - s0['pos'][2]:+.1f}, turned {turned:+.0f} deg, pitch {s0['pitch']:.0f}->{s1['pitch']:.0f}, "
                f"health {s0['hp']}->{s1['hp']}, inventory change {json.dumps(dinv) if dinv else 'none'}, "
                f"attack held {att:.0%} of the time")
