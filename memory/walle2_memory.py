"""WALL-E 2.0's method (Zhou et al. 2025, arXiv 2504.15785, "World Alignment by NeuroSymbolic Learning improves
World Model-based LLM Agents") on the VLM baseline.

Written from the paper, not from the release: the official repository has no Minecraft agent code (only the prompts
under Mars/prompts), so the steps below follow the paper's description, as memory/mineevolve_memory.py does for its
paper.

The paper's steps and where they are here:
  1. World model = LLM + code rules. Before a command runs, the world model predicts whether the transition
     (state, action) succeeds.                                          WallE2.predict (run_rule on every code rule,
                                                                        then PREDICT_SYSTEM)
  2. After the command ran, the real result is compared with the prediction; the transition goes to the "correct"
     or the "wrong" buffer of the store.                               WallE2.after_turn, transition_success
  3. Learning (episode end, learning phase only): the LLM induces action rules in words ("For action A, if
     <condition on the state>, the action will fail") from the episode's real transitions, and one LLM call per
     rule turns it into `def expected_rule_code(state, action): return feedback, success, suggestion`.
                                                                        WallE2.finish -> _induce, _to_code
  4. Pruning (no LLM): every code rule runs over both buffers; a rule that raises, or that says "fail" where the
     real transition succeeded, is dropped; then greedy maximum coverage over the wrongly predicted transitions;
     rules that add no coverage there (e.g. they cover only correctly predicted transitions) are dropped.
                                                                        prune
  5. Decision time (MPC, one step): the agent proposes a command, the world model predicts, a code rule's "fail"
     overrides the LLM's prediction; on a predicted failure the command is not run and feedback + suggestion go
     back to the agent, which proposes again; after MAX_REASKS re-asks (5, as in the release's ALFWorld code) the
     last proposal is run.                                             WallE2.decide

Choices made for this environment (not in the paper):
  - A transition exists only for commands that work on the world and have a success label (transition_success):
    craft, smelt, equip, place, up, and keys with attack held. Moving, looking and the steve command are run
    without a prediction and are not recorded.
  - The buffer a transition goes to is decided by the LLM world model's own prediction (the code rules are what is
    being learned to correct it, so the greedy coverage is over the transitions the LLM alone gets wrong). The
    prediction after the code rules is stored with it ("pred").
  - The LLM world model is asked in text only (state fields + command), no screen.
  - The state is what the agent itself is shown in its state line (state_of): height, health, inventory, and, under
    the same switches that show them to the agent, light, sky visible, the item in hand and the other reported
    fields.
  - Of the paper's symbolic knowledge only action rules are learned (no knowledge graph, no scene graph).
  - Nothing is written to the store before the episode's end, so a crashed attempt leaves no trace in it.
Store: one JSON file run_data/memory/walle2_<name>.json shared by all chains of a run (file lock "<file>.lock"):
{"rules": [...], "correct": [...], "wrong": [...], "dropped": [...]}.
Frozen (OPTIMUS_VLM_W2_FROZEN=1, the test phase): the rules are read and used at decision time; no transition is
stored, nothing is learned, the store is never written.
"""
from __future__ import annotations

import ast
import builtins
import copy
import fcntl
import json
import os
import re
import sys
import time
import uuid
from contextlib import contextmanager
from pathlib import Path

MAX_REASKS = 5  # re-asks per turn on a predicted failure (the release's ALFWorld code uses 5)
MAX_NEW_RULES = 6  # rules induced per episode end, each one more LLM call for its code
MAX_SHOWN = 40  # transitions shown to the rule induction call
BUFFER_MAX = 4000  # transitions kept per buffer (oldest dropped)
DROPPED_MAX = 200  # pruned rules kept in the store for the record
LINE_BUDGET = 20000  # lines one rule call may execute before it is stopped (a rule that loops is dropped)
WORK = ("craft", "smelt", "equip", "place", "up")  # besides keys with attack held

SAFE_BUILTINS = {k: getattr(builtins, k) for k in (
    "len", "min", "max", "abs", "any", "all", "sum", "sorted", "int", "float", "str", "bool", "dict", "list",
    "tuple", "set", "isinstance", "range", "round", "enumerate", "zip")}

STATE_FIELDS = """state: {"y": <height>, "health": <0-20>, "inventory": {"<item id>": <count>, ...}} and, when the game
  reports them to the agent, "light": <0-15 where the agent stands>, "can_see_sky": <true/false>, "hand": "<item id
  in the main hand>", "hand_info": {"<name>": <number>, ...}, "sky_light": <0-1>, "is_raining": <true/false>,
  "sun_brightness": <0-1>, "food": <0-20>, "air": <0-300>. A field that is not reported is missing from the dict.
action: {"action": "craft" | "smelt" | "equip" | "place" | "up" | "attack", ...the command's own fields: "item",
  "n", "fuel" for craft / smelt / equip / place; "n" for up; "keys", "camera", "steps" for attack (keys held with
  attack among them)}.
A transition succeeds when: craft / smelt: the named item came into the inventory; equip / place / up: the command
did not report a failure; attack: the command did not report a failure and some item came into the inventory."""

PREDICT_SYSTEM = """You are the world model of an agent that plays Minecraft in a world whose rules may differ from the
normal game. You get the state the agent is in and the action it wants to take. Predict whether the action will
succeed or fail in that state.
""" + STATE_FIELDS + """
If you predict a failure, say why (feedback) and what the agent should do first or instead (suggestion).
Answer with JSON only: {"success": true | false, "feedback": "<one sentence, empty if success>", "suggestion":
"<one sentence, empty if success>"}"""

def _commands() -> str:
    """12-26 trial w2a: the world model, knowing only the normal game, predicted "craft wooden_pickaxe fails: needs a
    placed crafting table" 39 times in 66 turns; the craft command places the table itself. The world model is told
    what each command of the agent does, in the words the agent is given (the paper's world-model prompt describes
    the actions too)."""
    try:
        import prompts
        return "\n\nThe agent's commands and what each one does by itself:\n" + prompts.command_list()
    except Exception:  # offline test without the agent's modules
        return ""


RULE_SYSTEM = """You learn the rules of a Minecraft world from an agent's real transitions. The world's rules may differ
from the normal game. Each transition has the state before the action, the action, the real result (success or
fail), what the command reported and the inventory change; "predicted" is what the world model had predicted.
""" + STATE_FIELDS + """
Write action rules that explain the failures and tell them apart from the successes. Each rule has this form:
"For action <action>, if <condition on the state and the action's fields>, the action will fail."
A rule must use only fields that appear in the transitions, must hold for every shown transition (it must not say
"fail" for one that succeeded), and must not repeat an existing rule. Prefer rules for transitions whose prediction
was wrong. Write at most {max_rules} rules; write none if the transitions show no regularity.
Answer with JSON only: {"rules": ["For action ..., if ..., the action will fail.", ...]}"""

CODE_SYSTEM = """Turn one action rule of a Minecraft world into a Python function.
""" + STATE_FIELDS + """
Write exactly this function:

def expected_rule_code(state, action):
    # returns (feedback, success, suggestion)
    ...

- If the action is not of the rule's type, or the rule's condition does not hold, return ("", True, "").
- If the condition holds, return (feedback, False, suggestion): feedback says in one sentence why the action will
  fail, suggestion says in one sentence what to do first or instead.
- Read fields with .get(...) and a default, since a field may be missing; a missing field means the condition does
  not hold.
- No imports, no file or network access, no while loops, no names starting with an underscore. Available
  built-ins: len, min, max, abs, any, all, sum, sorted, int, float, str, bool, dict, list, tuple, set, isinstance,
  range, round, enumerate, zip.
Answer with the function only, in one ```python block."""

BLOCK_NOTE = ("{n}. {cmd} -> NOT EXECUTED: the world model predicts this command will fail in the current state. "
              "{feedback} Suggestion: {suggestion} Send a different command.")


# --------------------------------------------------------------------------------------------- state, action, label
def _num(x):
    try:
        return float(x.item() if hasattr(x, "item") else x)
    except (TypeError, ValueError):
        try:
            import numpy as np
            return float(np.asarray(x).reshape(-1)[0])
        except Exception:
            return None


def state_of(prev: dict, obs: dict, inv: dict) -> dict:
    """The state given to the world model and to the code rules, from the agent's live values before a turn (the
    Controller's `prev` and `obs`, the inventory counts): the fields the agent is shown in its own state line
    (Controller.describe), under the same switches. Always: y, health, inventory. With OPTIMUS_VLM_LIGHT=1 or
    MM_OBS=full: light. With OPTIMUS_VLM_HAND=1 or MM_OBS=full: hand, hand_info. With MM_OBS=full: can_see_sky,
    sky_light, is_raining, sun_brightness, food, air."""
    full = os.environ.get("MM_OBS") == "full"
    loc = (obs or {}).get("location_stats") or {}
    life = (obs or {}).get("life_stats") or {}
    s = {"y": int(round(prev["pos"][1])), "health": prev.get("hp"), "inventory": dict(inv)}
    if (full or os.environ.get("OPTIMUS_VLM_LIGHT") == "1") and "light_level" in loc:
        v = _num(loc["light_level"])
        if v is not None:
            s["light"] = int(round(v))
    if full:
        for name, src, key, kind in (("can_see_sky", loc, "can_see_sky", bool), ("sky_light", loc, "sky_light_level", float),
                                     ("is_raining", loc, "is_raining", bool), ("sun_brightness", loc, "sun_brightness", float),
                                     ("food", life, "food", float), ("air", life, "air", float)):
            v = _num(src[key]) if key in src else None
            if v is not None:
                s[name] = bool(v) if kind is bool else round(v, 2)
    if full or os.environ.get("OPTIMUS_VLM_HAND") == "1":
        mh = ((obs or {}).get("equipped_items") or {}).get("mainhand")
        if hasattr(mh, "items"):
            t = mh.get("type")
            s["hand"] = str(t.item() if hasattr(t, "item") else t)
            info = {k: _num(v) for k, v in mh.items() if k != "type"}
            s["hand_info"] = {k: v for k, v in info.items() if v is not None}
    return s


def action_of(cmd) -> dict | None:
    """The command as the world model's action, or None for a command without a transition (moving, looking, steve,
    anything malformed). "action" is the command's type, or "attack" for keys held with attack among them."""
    if not isinstance(cmd, dict):
        return None
    typ = cmd.get("type")
    if typ in WORK:
        return {"action": typ, **{k: v for k, v in cmd.items() if k != "type"}}
    if typ == "keys" and "attack" in (cmd.get("keys") or []):
        return {"action": "attack", **{k: v for k, v in cmd.items() if k != "type"}}
    return None


def _count(inv: dict, item: str) -> int:
    item = str(item).lower().replace("minecraft:", "").strip()
    if not item:
        return 0
    if item in inv:
        return int(inv[item])
    return sum(int(v) for k, v in inv.items() if k.endswith(item) or item.endswith(k))


def transition_success(action: dict, outcome: str, inv0: dict, inv1: dict) -> bool | None:
    """The success label of one real transition, from what the turn row already records (the command's outcome
    text and the inventory before and after it).

      craft, smelt (the command names an item): success = that item came into the inventory (its count rose; an
          id like "planks" also matches "oak_planks").
      equip, place, up: success = the outcome does not start with "failed".
      attack (keys held with attack): success = the outcome does not start with "failed" and some item came into
          the inventory (any count rose).
      None: no label. The command never ran as a command ("invalid command...", "unknown command...") or is not
          one of these types; such a turn is not a transition.
    """
    out = str(outcome)
    if action is None or out.startswith(("invalid command", "unknown command")):
        return None
    a = action.get("action")
    if a in ("craft", "smelt"):
        item = action.get("item", "")
        return _count(inv1, item) > _count(inv0, item)
    failed = out.startswith("failed")
    if a in ("equip", "place", "up"):
        return not failed
    if a == "attack":
        return not failed and any(inv1.get(k, 0) > inv0.get(k, 0) for k in inv1)
    return None


# --------------------------------------------------------------------------------------------- code rules
class RuleError(Exception):
    pass


def compile_rule(code: str):
    """The rule's function, compiled in a restricted namespace: SAFE_BUILTINS only, and the source may not hold an
    import, a while loop, a global/nonlocal statement or any name or attribute starting with an underscore.
    Raises RuleError."""
    try:
        tree = ast.parse(code)
    except SyntaxError as e:
        raise RuleError(f"syntax: {e}") from e
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom, ast.While, ast.Global, ast.Nonlocal, ast.AsyncFunctionDef,
                             ast.ClassDef, ast.Await, ast.Yield, ast.YieldFrom)):
            raise RuleError(f"not allowed: {type(node).__name__}")
        name = node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None
        if name and name.startswith("_"):
            raise RuleError(f"not allowed: name {name}")
    ns = {"__builtins__": dict(SAFE_BUILTINS)}
    try:
        exec(compile(tree, "<walle2 rule>", "exec"), ns)  # defines the function; top-level code is restricted too
    except Exception as e:
        raise RuleError(f"definition: {e!r}") from e
    fn = ns.get("expected_rule_code")
    if not callable(fn):
        raise RuleError("no function expected_rule_code")
    return fn


def run_rule(fn, state: dict, action: dict) -> tuple:
    """(feedback, success, suggestion) of one code rule on one (state, action). The rule gets copies, runs under a
    budget of executed lines (LINE_BUDGET; a loop that does not end is stopped) and must return three values with a
    true/false success. Raises RuleError otherwise."""
    lines = [0]

    def tracer(frame, event, arg):
        if frame.f_code.co_filename != "<walle2 rule>":
            return None
        if event == "line":
            lines[0] += 1
            if lines[0] > LINE_BUDGET:
                raise RuleError("line budget exceeded")
        return tracer
    old = sys.gettrace()
    sys.settrace(tracer)
    try:
        out = fn(copy.deepcopy(state), copy.deepcopy(action))
    except RuleError:
        raise
    except Exception as e:
        raise RuleError(f"raised {e!r}"[:200]) from e
    finally:
        sys.settrace(old)
    if not (isinstance(out, tuple) and len(out) == 3 and isinstance(out[1], (bool, int))):
        raise RuleError(f"bad return value {out!r}"[:200])
    return str(out[0] or ""), bool(out[1]), str(out[2] or "")


def prune(rules: list, correct: list, wrong: list) -> tuple[list, list]:
    """Step 4, no LLM. Returns (kept rules, dropped rules with "why").
    a) A rule whose code does not compile, or that raises on any buffered transition, is dropped.
    b) A rule that says "fail" for a transition whose real result was success is dropped (it contradicts the world).
    c) Greedy maximum coverage: among the rest, repeatedly keep the rule that says "fail" for the most not yet
       covered transitions of the wrong buffer whose real result was fail (older rule first on a tie), until no
       rule adds one. The others are dropped: they add no coverage, or cover only correctly predicted transitions.
    Each kept rule gets "covers": how many wrongly predicted transitions it was kept for."""
    dropped, cand = [], []
    both = [(t, False) for t in correct] + [(t, True) for t in wrong]
    for r in rules:
        try:
            fn = compile_rule(r["code"])
            cover, n_correct, bad = set(), 0, None
            for t, is_wrong in both:
                _, ok, _ = run_rule(fn, t["state"], t["action"])
                if ok:
                    continue
                if t["real"]:
                    bad = t["id"]
                    break
                if is_wrong:
                    cover.add(t["id"])
                else:
                    n_correct += 1
        except RuleError as e:
            dropped.append({**r, "why": f"raises: {e}"[:240]})
            continue
        if bad:
            dropped.append({**r, "why": f"contradicts real transition {bad} (says fail, it succeeded)"})
        else:
            cand.append((r, cover, n_correct))
    kept, covered = [], set()
    while True:
        best = max(cand, key=lambda c: len(c[1] - covered), default=None)  # max keeps the first on a tie: the older rule
        if best is None or not (best[1] - covered):
            break
        kept.append({**best[0], "covers": len(best[1] - covered)})
        covered |= best[1]
        cand.remove(best)
    for r, cover, n_correct in cand:
        why = ("covers only correctly predicted transitions" if not cover and n_correct else
               "covers no buffered transition" if not cover else "adds no coverage over the kept rules")
        dropped.append({**r, "why": why})
    order = {r["id"]: i for i, r in enumerate(rules)}
    kept.sort(key=lambda r: order[r["id"]])
    return kept, dropped


# --------------------------------------------------------------------------------------------- store
EMPTY = {"rules": [], "correct": [], "wrong": [], "dropped": []}


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    @contextmanager
    def locked(self):
        with open(str(self.path) + ".lock", "w") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                d = json.loads(self.path.read_text()) if self.path.exists() else {}
                yield {**copy.deepcopy(EMPTY), **d}
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)

    def save(self, data: dict):  # call inside locked()
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=1))
        os.replace(tmp, self.path)

    def rules(self) -> list:
        with self.locked() as d:
            return d["rules"]


# --------------------------------------------------------------------------------------------- LLM
def ask_llm(system: str, user: str, max_tokens: int, want_json: bool) -> str:
    """One LLM call, the answer's text."""
    from client import LLMClient
    resp = LLMClient().chat.completions.create(
        model="FROM_CONFIG", max_tokens=max_tokens, json=want_json or None,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}])
    return resp.choices[0].message.content or ""


def _json_of(text: str):
    m = re.search(r"\{.*\}", text or "", re.S)
    try:
        out = json.loads(m.group(0)) if m else None
    except Exception:
        out = None
    return out if isinstance(out, dict) else None


def _code_of(text: str) -> str | None:
    m = re.search(r"```(?:python)?\s*\n(.*?)```", text or "", re.S)
    code = m.group(1) if m else (text or "")
    i = code.find("def expected_rule_code")
    return code[i:].strip() if i >= 0 else None


# --------------------------------------------------------------------------------------------- the method
class WallE2:
    """Per-episode world model, buffers and learning; the store is shared on disk.
    llm: (system, user, max_tokens, want_json) -> text; the offline test passes its own."""

    def __init__(self, store_path: str, task: str, task_id: str | None, seed, order: str = "", llm=None):
        self.store = Store(Path(store_path))
        self.frozen = os.environ.get("OPTIMUS_VLM_W2_FROZEN") == "1"
        self.task = task
        self.source = {"task": task_id, "seed": seed, "order": order}
        self.llm = llm or ask_llm
        self.rules = self.store.rules()  # as of the episode's start
        self.fns = []
        for r in self.rules:
            try:
                self.fns.append((r, compile_rule(r["code"])))
            except RuleError:
                pass
        self.transitions = []  # this episode's real transitions, written to the store at finish()
        self.pending = None  # the prediction for the command about to run
        self.reasks = 0
        self.events = [{"ev": "start", "rules": [r["id"] for r in self.rules], "frozen": self.frozen}]

    # ------------------------------------------------------------ steps 1 and 5: prediction, MPC
    def predict(self, state: dict, action: dict) -> dict:
        """The world model's prediction for (state, action): {"success", "feedback", "suggestion", "by", "llm"}.
        Every code rule runs; the first one that says "fail" decides (by = its id) and overrides the LLM. "llm" is
        the LLM world model's own prediction (None when it was not asked or gave no usable answer; then it counts as
        "success"). The LLM is always asked in the learning phase (its prediction decides the transition's buffer);
        frozen, it is not asked when a code rule already says "fail", since the decision is the rule's either way."""
        rule_hit = None
        for r, fn in self.fns:
            try:
                fb, ok, sug = run_rule(fn, state, action)
            except RuleError as e:  # dropped from this episode's world model; the store's pruning sees it at finish
                self.events.append({"ev": "rule_error", "rule": r["id"], "error": str(e)[:200]})
                self.fns = [(x, f) for x, f in self.fns if x["id"] != r["id"]]
                continue
            if not ok:
                rule_hit = {"success": False, "feedback": fb or r["text"], "suggestion": sug, "by": r["id"]}
                break
        llm = None
        if not (self.frozen and rule_hit):
            ans = self._ask(PREDICT_SYSTEM + _commands(), json.dumps({"state": state, "action": action}, ensure_ascii=False), 300, True, "predict")
            ans = _json_of(ans) if ans else None
            if ans is not None and isinstance(ans.get("success"), bool):
                llm = {"success": ans["success"], "feedback": str(ans.get("feedback") or ""),
                       "suggestion": str(ans.get("suggestion") or "")}
        if rule_hit:
            return {**rule_hit, "llm": llm["success"] if llm else None}
        if llm and not llm["success"]:
            return {**llm, "by": "llm", "llm": False}
        return {"success": True, "feedback": "", "suggestion": "", "by": "llm" if llm else "none",
                "llm": llm["success"] if llm else None}

    def decide(self, cmd, thought, raw, state: dict, n: int, reask):
        """Step 5 for one turn. cmd/thought/raw: the agent's proposal; reask(note) asks the agent again with the
        note as the last line of its command history and returns a new (cmd, thought, raw). Returns the
        (cmd, thought, raw) to run: the first proposal predicted to succeed, or the last one after MAX_REASKS
        re-asks. A command without a transition (action_of is None) runs without a prediction."""
        self.pending, blocked = None, []
        for k in range(MAX_REASKS + 1):
            action = action_of(cmd)
            if action is None:
                break
            p = self.predict(state, action)
            self.pending = {"action": action, "state": state, "pred": p}
            if p["success"] or k == MAX_REASKS:
                break
            blocked.append({"cmd": cmd, "by": p["by"], "feedback": p["feedback"], "suggestion": p["suggestion"]})
            self.reasks += 1
            cmd, thought, raw = reask(BLOCK_NOTE.format(n=n, cmd=json.dumps(cmd), feedback=p["feedback"],
                                                        suggestion=p["suggestion"] or "none."))
        self.last = {"blocked": blocked, "pred": ({k: self.pending["pred"][k] for k in ("success", "by", "llm")}
                                                  if self.pending else None)}
        if blocked:
            self.events.append({"ev": "blocked", "turn": n, "blocked": blocked,
                                "ran": cmd, "forced": bool(self.pending and not self.pending["pred"]["success"])})
        return cmd, thought, raw

    def turn_note(self) -> dict:
        """For the turn row: the proposals that were not run and the prediction for the one that was."""
        return getattr(self, "last", {"blocked": [], "pred": None})

    # ------------------------------------------------------------ step 2: real result vs prediction
    def after_turn(self, n: int, cmd, outcome: str, inv0: dict, inv1: dict, t0: int, t1: int):
        p, self.pending = self.pending, None
        if p is None or p["action"] != action_of(cmd):
            return
        real = transition_success(p["action"], outcome, inv0, inv1)
        if real is None:
            return
        pred = p["pred"]
        llm = pred["llm"] if pred["llm"] is not None else True  # no usable LLM answer counts as "success"
        dinv = {k: inv1.get(k, 0) - inv0.get(k, 0) for k in set(inv0) | set(inv1) if inv1.get(k, 0) != inv0.get(k, 0)}
        t = {"id": f"t_{uuid.uuid4().hex[:8]}", "state": p["state"], "action": p["action"], "real": real,
             "outcome": str(outcome)[:160], "inventory_change": dinv, "pred_llm": llm, "pred": pred["success"],
             "pred_by": pred["by"], "buffer": "correct" if llm == real else "wrong", "turn": n, "t0": t0, "t1": t1,
             "source": self.source}
        self.transitions.append(t)
        self.events.append({"ev": "transition", **{k: t[k] for k in ("id", "turn", "action", "real", "pred_llm", "pred",
                                                                    "pred_by", "buffer")}})

    # ------------------------------------------------------------ steps 3 and 4: learning, pruning
    def finish(self):
        """Episode end. Learning phase: the episode's transitions go to the buffers; rules are induced from them
        and turned into code (LLM calls, outside the lock); then the store's rules + the new ones are pruned over
        both buffers and saved. Frozen: nothing."""
        if self.frozen or not self.transitions:
            self.events.append({"ev": "finish", "learned": False, "transitions": len(self.transitions)})
            return
        with self.store.locked() as d:
            for t in self.transitions:
                d[t["buffer"]].append(t)
            for b in ("correct", "wrong"):
                d[b] = d[b][-BUFFER_MAX:]
            self.store.save(d)
            existing = [r["text"] for r in d["rules"]]
        new = []
        for text in self._induce(existing):
            code = self._to_code(text)
            if code:
                new.append({"id": f"r_{uuid.uuid4().hex[:8]}", "text": text, "code": code, "source": self.source,
                            "created": time.time()})
        with self.store.locked() as d:
            before = {r["id"] for r in d["rules"]}
            kept, dropped = prune(d["rules"] + new, d["correct"], d["wrong"])
            d["rules"] = kept
            d["dropped"] = (d["dropped"] + [{**r, "dropped_at": time.time()} for r in dropped])[-DROPPED_MAX:]
            self.store.save(d)
        self.events.append({"ev": "finish", "learned": True, "transitions": len(self.transitions),
                            "wrong": sum(t["buffer"] == "wrong" for t in self.transitions),
                            "induced": [r["id"] for r in new],
                            "kept": [{"id": r["id"], "text": r["text"], "covers": r["covers"], "new": r["id"] not in before}
                                     for r in kept],
                            "dropped": [{"id": r["id"], "text": r["text"], "why": r["why"]} for r in dropped]})

    def _induce(self, existing: list) -> list:
        """Step 3a: rules in words from this episode's real transitions (the wrongly predicted ones first, then
        the most recent, MAX_SHOWN at most)."""
        ts = [t for t in self.transitions if t["buffer"] == "wrong"][-MAX_SHOWN:]
        ts += [t for t in reversed(self.transitions) if t["buffer"] == "correct"][:max(0, MAX_SHOWN - len(ts))]
        ts.sort(key=lambda t: t["turn"])
        user = json.dumps({"task": self.task, "existing_rules": existing, "transitions": [
            {"state": t["state"], "action": t["action"], "result": "success" if t["real"] else "fail",
             "reported": t["outcome"], "inventory_change": t["inventory_change"],
             "predicted": "success" if t["pred_llm"] else "fail"} for t in ts]}, ensure_ascii=False, indent=1)
        ans = _json_of(self._ask(RULE_SYSTEM.replace("{max_rules}", str(MAX_NEW_RULES)) + _commands(), user, 1500, True, "induce") or "")
        rules = [str(x).strip() for x in (ans or {}).get("rules") or [] if str(x).strip()]
        return [x for x in dict.fromkeys(rules) if x not in existing][:MAX_NEW_RULES]

    def _to_code(self, text: str) -> str | None:
        """Step 3b: one rule in words -> its code (one LLM call); None if the answer does not compile."""
        fails = [t for t in self.transitions if not t["real"]]
        ex = fails[-1] if fails else self.transitions[-1]
        user = (f"Rule: {text}\n\nAn example transition of this world (state, action, real result):\n"
                + json.dumps({"state": ex["state"], "action": ex["action"], "result": "success" if ex["real"] else "fail"},
                             ensure_ascii=False))
        code = _code_of(self._ask(CODE_SYSTEM, user, 1200, False, "code") or "")
        if not code:
            self.events.append({"ev": "code_rejected", "rule": text, "error": "no function in the answer"})
            return None
        try:
            compile_rule(code)
        except RuleError as e:
            self.events.append({"ev": "code_rejected", "rule": text, "error": str(e)[:200]})
            return None
        return code

    def _ask(self, system, user, max_tokens, want_json, kind) -> str | None:
        try:
            out = self.llm(system, user, max_tokens, want_json)
        except Exception as e:  # a failed call is recorded and skipped, the episode goes on (as in mineevolve_memory)
            self.events.append({"ev": f"{kind}_llm_error", "error": repr(e)[:200]})
            return None
        self.events.append({"ev": f"{kind}_llm"})
        return out

    def summary(self) -> dict:
        ev = self.events
        fin = next((e for e in ev if e["ev"] == "finish"), {})
        return {"rules_at_start": len(self.rules), "transitions": len(self.transitions),
                "wrong": sum(t["buffer"] == "wrong" for t in self.transitions),
                "blocked_turns": sum(e["ev"] == "blocked" for e in ev), "reasks": self.reasks,
                "llm_calls": sum(e["ev"].endswith("_llm") for e in ev),
                "rules_kept": len(fin.get("kept", [])) if fin.get("learned") else None,
                "rules_new": sum(r["new"] for r in fin.get("kept", [])) if fin.get("learned") else None,
                "frozen": self.frozen}
