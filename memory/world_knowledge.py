"""World Knowledge (designer/terms.py "World Knowledge"): hypotheses the Designer's experiments judged Supported or
Refuted, as summaries only, kept for later episodes and attempts.

Store: <runs>/memory/wk_<name>.json, a list of {"statement", "situation", "action", "result", "verdict", "k", "n",
"source", "sources"} (verdict Supported or Refuted; the result followed in k of n rollouts; "statement" is the
hypothesis sentence, shown to the Designer as "hypothesis"). It is one pool shared by every
attempt and task of the store, read and written without waiting for each other: add() takes a file lock, merges and
replaces the file in one rename, so readers never see a half-written file. The same rule tested again (same
situation, action and result) is merged into its item: k and n add up, the verdict follows the summed frequency
(Supported if the result ever followed), and the experiment joins "sources". The Designer gets every item (lines()); the agent
gets the Supported ones in its system prompt (prompt_text(); items written before verdicts were stored count as
Supported).

12-28, three additions (all inert for a store whose items carry none of the new keys):
- "rule": the item as the program measured it, not as a sentence (make_rule): {"action", "object", "held",
  "effect", "conditions": [{"field", "op", "value", "with": [lo, hi], "without": [lo, hi]}], "other", "evidence":
  {"with": [k, n], "without": [k, n], "unit"}}, where known "command" and "thing", and after a generalization test
  "not_on", "untested" and "effects". An item with
  a rule is shown as one line "IF <conditions>: <action> <object> -> <effect> (measured: ...)" (rule_line), and two
  items with the same signature() are one item: add() merges them (ranges widen, counts and sources add up).
- <store stem>.experiments.json, beside the store: every experiment of every loop on this store, from its start
  (verdict "in test") to its verdict, also Refuted and Unclear ones, which the store itself never held
  (experiment_started, experiment_finished, tested_lines, blocking).
- a generalization (designer/abstract.py) is kept on the item it was drawn from, under "generalization", and is not
  shown to the agent; what its tests confirmed goes into the item's rule (generalization_result).
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import time
from pathlib import Path

NOTE = ("\n\nWhat earlier attempts found out about this world. Each item was tested: a prediction was written "
        "first and then observed in the game. Each says: in this situation, this action leads to this result. When "
        "you want that result, first bring about the situation, then do the action: the action alone, without the "
        "situation, did not give the result.\n{items}")


def load(path: str | Path | None) -> list | None:
    return json.loads(Path(path).read_text()) if path and Path(path).exists() else ([] if path else None)


def _key(k: dict) -> tuple:
    return tuple(" ".join(str(k.get(f, "")).lower().split()) for f in ("situation", "action", "result"))


def add(path: Path, item: dict) -> dict:
    """Add a judged hypothesis, or merge it into the item of the same rule; returns the item as stored. The same
    rule: the same situation, action and result as text, or, for items that carry a measured rule, the same verdict
    and the same signature (same_rule)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # loops of other tasks may write the same pool at the same time
        items = load(path) or []
        old = next((k for k in items if _key(k) == _key(item)), None)
        if old is None and item.get("rule"):
            old = next((k for k in items if k.get("verdict") == item.get("verdict") and same_rule(k, item)), None)
        if old:
            old["k"], old["n"] = old.get("k", 0) + item.get("k", 0), old.get("n", 0) + item.get("n", 0)
            old["verdict"] = "Supported" if old["k"] > 0 else "Refuted"
            old["sources"] = old.get("sources", [old.get("source")]) + [item.get("source")]
            if item.get("rule"):
                old["rule"] = merge_rules(old["rule"], item["rule"]) if old.get("rule") else item["rule"]
            out = old
        else:
            out = {**item, "sources": [item.get("source")]}
            items.append(out)
        _replace(path, items)
    return out


def _replace(path: Path, items) -> None:
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(items, indent=1, ensure_ascii=False))
    os.replace(tmp, path)


# ---------------------------------------------------------------- the rule as the program measured it
def make_rule(action: str = "", objects=(), held=(), effect: str = "", conditions=(), other: str = "",
              evidence: dict | None = None, command: str = "", thing: str = "") -> dict:
    """The rule of one experiment from what was measured; a part that was not measured stays empty. conditions:
    dicts {"field", "op" (">=" or "<="), "value", "with": [lo, hi] or None, "without": [lo, hi] or None}: the field
    as the turn rows report it, the bound, and the field's range at the turns of work on each side. objects: the
    kinds the game counted as worked on; thing: what the work was done on in the words of the reading of the frames,
    kept beside them (shown where no kind was counted; no part of the signature, its wording changes per reading).
    command: what a helper command was given, for work done by one."""
    conds = []
    for c in conditions or []:
        if not c.get("field") or c.get("op") not in (">=", "<=") or not _num(c.get("value")):
            continue
        conds.append({"field": str(c["field"]), "op": c["op"], "value": float(c["value"]),
                      "with": _pair(c.get("with")), "without": _pair(c.get("without"))})
    rule = {"action": str(action or ""), "object": sorted({str(o) for o in objects or [] if o}),
            "held": sorted({str(h) for h in held or [] if h}), "effect": " ".join(str(effect or "").split()),
            "conditions": sorted(conds, key=lambda c: (c["field"], c["op"])), "other": str(other or "").strip(),
            "evidence": evidence or {}}
    if command:
        rule["command"] = command
    if thing:
        rule["thing"] = str(thing).strip()
    return rule


def _num(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _pair(x):
    return [float(x[0]), float(x[1])] if x and len(x) == 2 and _num(x[0]) and _num(x[1]) else None


def _widen(a, b):
    return [min(a[0], b[0]), max(a[1], b[1])] if a and b else (a or b)


def signature(item: dict) -> tuple | None:
    """What makes two items the same rule: (action, the objects sorted, effect, the (field, op) pairs sorted). `item`
    is a store item or a rule itself. None when the item carries no rule, or its rule names no action, no effect or
    no condition on a reported field: a condition that is only text cannot be compared by the program."""
    r = item.get("rule") if "rule" in item else (item if "conditions" in item else None)
    if not r or not r.get("action") or not r.get("effect") or not r.get("conditions"):
        return None
    return (r["action"].lower(), tuple(sorted(o.lower() for o in r.get("object") or [])), r["effect"].lower(),
            tuple(sorted((c["field"], c["op"]) for c in r["conditions"])))


def same_rule(a: dict, b: dict) -> bool:
    """Equal signatures; or equal but for the objects, where one item's objects are all among the other's (an item
    whose rule was confirmed on more objects by a generalization test still takes the rule in on its first one)."""
    x, y = signature(a), signature(b)
    if not x or not y:
        return False
    if x == y:
        return True
    return x[0] == y[0] and x[2:] == y[2:] and bool(x[1]) and bool(y[1]) and (set(x[1]) <= set(y[1]) or set(y[1]) <= set(x[1]))


def same_test(a, b) -> bool:
    """Two experiments test the same thing: signatures (signature(), or its list form read back from a file) with
    the same action, effect and (field, op) pairs, on objects that overlap (or one side names none: episodes of one
    world do not always break the same kinds on the way)."""
    if not a or not b:
        return False
    a, b = _sig(a), _sig(b)
    return a[0] == b[0] and a[2:] == b[2:] and (not a[1] or not b[1] or bool(set(a[1]) & set(b[1])))


def _sig(s) -> tuple:
    return (s[0], tuple(s[1]), s[2], tuple(tuple(x) for x in s[3]))


def merge_rules(old: dict, new: dict) -> dict:
    """One rule from two measurements of it: the ranges at the turns of work widen, the evidence counts add up, what
    was held and worked on is joined. The bound of a condition stays the one nearer to the turns without the result
    as long as it still lies beyond every such turn measured (">=": the lower bound, if above the widened "without"
    range; else the higher)."""
    out = json.loads(json.dumps(old))
    by = {(c["field"], c["op"]): c for c in new.get("conditions") or []}
    for c in out.get("conditions") or []:
        d = by.get((c["field"], c["op"]))
        if not d:
            continue
        c["with"], c["without"] = _widen(c.get("with"), d.get("with")), _widen(c.get("without"), d.get("without"))
        lo, hi = min(c["value"], d["value"]), max(c["value"], d["value"])
        wo = c["without"]
        if c["op"] == ">=":
            c["value"] = lo if (not wo or lo > wo[1]) else hi
        else:
            c["value"] = hi if (not wo or hi < wo[0]) else lo
    for f in ("object", "held", "not_on", "untested"):
        if old.get(f) or new.get(f):
            out[f] = sorted(set(old.get(f) or []) | set(new.get(f) or []))
    if old.get("effects") or new.get("effects"):
        out["effects"] = {**(new.get("effects") or {}), **(old.get("effects") or {})}
    ev, ev2 = out.get("evidence") or {}, new.get("evidence") or {}
    if ev2 and (not ev or ev.get("unit") == ev2.get("unit")):
        for side in ("with", "without"):
            if ev.get(side) or ev2.get(side):
                a, b = ev.get(side) or [0, 0], ev2.get(side) or [0, 0]
                ev[side] = [a[0] + b[0], a[1] + b[1]]
        ev.setdefault("unit", ev2.get("unit"))
        out["evidence"] = ev
    if new.get("other") and new["other"] != out.get("other") and not out.get("other"):
        out["other"] = new["other"]
    return out


def rule_line(rule: dict) -> str:
    """One line: IF <field op value> AND held = <item>: <action> <objects> -> <effect> (measured: k of n turns of work
    with, k of n without; <field> lo to hi with, lo to hi without); not on: <objects>."""
    conds = [f"{c['field']} {c['op']} {c['value']:g}" for c in rule.get("conditions") or []]
    if rule.get("held"):
        conds.append("held = " + " or ".join(rule["held"]))
    eff = rule.get("effects") or {}  # an object a generalization test confirmed, where the work on it gives something else
    objs = ", ".join(o + (f" (-> {eff[o]})" if o in eff else "") for o in rule.get("object") or [])
    work = " ".join(x for x in (rule.get("action") or "the work", rule.get("command", ""), objs or rule.get("thing", "")) if x)
    ev, unit = rule.get("evidence") or {}, (rule.get("evidence") or {}).get("unit") or "turns of work"
    m = []
    if ev.get("with"):
        m.append(f"{ev['with'][0]} of {ev['with'][1]} {unit} with")
    if ev.get("without"):
        m.append(f"{ev['without'][0]} of {ev['without'][1]} without")
    rng = lambda p: f"{p[0]:g}" + (f" to {p[1]:g}" if p[1] != p[0] else "")  # noqa: E731
    for c in rule.get("conditions") or []:
        parts = [f"{rng(c[s])} {s}" for s in ("with", "without") if c.get(s)]
        if parts:
            m.append(f"{c['field']} {', '.join(parts)}")
    return ((f"IF {' AND '.join(conds)}: " if conds else "") + f"{work} -> {rule.get('effect') or 'the result'}"
            + (f" (measured: {'; '.join(m)})" if m else "")
            + (f"; not on: {', '.join(rule['not_on'])}" if rule.get("not_on") else ""))


def other_text(situation: str, fields) -> str:
    """The part of a situation sentence that names no reported field: its clauses (split at commas) without those
    that hold one of `fields` as a word."""
    keep = [c.strip() for c in str(situation or "").split(",")
            if c.strip() and not any(re.search(rf"\b{re.escape(f)}\b", c) for f in fields or [])]
    return ", ".join(keep)


def generalization_result(path: Path, source: str, generalization: dict | None = None, confirmed=(), not_on=(),
                          untested=(), effects: dict | None = None) -> dict | None:
    """Write what a generalization and its tests gave onto the item that came from experiment `source`: the
    generalization itself under "generalization" (kept, not shown to the agent), each object a test confirmed into
    the rule's "object", each object a test refuted into "not_on", each test that was not run or tested nothing into
    "untested". effects: {confirmed object: the effect the test showed on it}, where that is not the rule's own
    (the same work on another thing gives another item). Returns the item, or None when no item of that source
    carries a rule."""
    path = Path(path)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = load(path) or []
        it = next((k for k in reversed(items) if source in (k.get("sources") or [k.get("source")]) and k.get("rule")), None)
        if it is None:
            return None
        if generalization:
            it["generalization"] = {**generalization, "source": source}
        r = it["rule"]
        r["object"] = sorted(set(r.get("object") or []) | {str(x) for x in confirmed})
        if effects:
            r["effects"] = {**(r.get("effects") or {}), **{str(a): str(b) for a, b in effects.items() if str(b) != r.get("effect")}}
        for f, xs in (("not_on", not_on), ("untested", untested)):
            if xs or r.get(f):
                r[f] = sorted(set(r.get(f) or []) | {str(x) for x in xs})
        r["not_on"] = [x for x in r.get("not_on") or [] if x not in r["object"]]
        if not r["not_on"]:
            r.pop("not_on")
        _replace(path, items)
    return it


# ---------------------------------------------------------------- every experiment of every loop on the store
IN_TEST = "in test"


def experiments_path(store: Path) -> Path:
    store = Path(store)
    return store.with_name(store.stem + ".experiments.json")


def experiments(store: Path | None) -> list:
    """Every experiment written so far; [] when the file is not there."""
    f = experiments_path(store) if store else None
    return json.loads(f.read_text()) if f and f.exists() else []


def _experiment_write(store: Path, entry: dict) -> None:
    f = experiments_path(store)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = json.loads(f.read_text()) if f.exists() else []
        key = lambda x: (x.get("loop"), x.get("task"), x.get("k"))  # noqa: E731
        old = next((x for x in items if key(x) == key(entry)), None)
        if old is not None:
            entry = {**{k: v for k, v in old.items() if k in ("started", "signature")}, **{k: v for k, v in entry.items() if v is not None}}
            items[items.index(old)] = entry
        else:
            items.append(entry)
        _replace(f, items)


def experiment_started(store: Path, loop: str, task: str, k: int, item: str, statement: str, rule: dict | None,
                       sig=None) -> None:
    """An experiment begins: other loops on the store see it as "in test" until experiment_finished replaces it.
    `sig`: the signature the hypothesis has before anything was measured (action and objects of the failed work,
    the effect under test, the field and direction of its condition); it is what blocking() compares."""
    now = time.time()
    _experiment_write(store, {"loop": loop, "task": task, "k": k, "item": item, "statement": statement, "rule": rule,
                              "signature": list(sig) if sig else None, "verdict": IN_TEST, "measured": "",
                              "started": now, "time": now})


def experiment_finished(store: Path, loop: str, task: str, k: int, item: str, statement: str, rule: dict | None,
                        verdict: str, measured: str, setup_held: bool = True) -> None:
    """The experiment's verdict, in place of its "in test" entry (the signature written at the start is kept).
    setup_held False: the verdict says nothing about the condition (the set-up did not hold at the work)."""
    _experiment_write(store, {"loop": loop, "task": task, "k": k, "item": item, "statement": statement, "rule": rule,
                              "verdict": verdict, "measured": measured, "setup_held": bool(setup_held), "time": time.time()})


def current(entries: list, hours: float = 6, now: float | None = None) -> list:
    """The entries that count: an "in test" entry older than `hours` belongs to a loop that ended without writing
    its verdict (killed, crashed) and is left out, as is one marked abandoned."""
    now = time.time() if now is None else now
    return [e for e in entries or [] if e.get("verdict") != "abandoned"
            and not (e.get("verdict") == IN_TEST and now - float(e.get("started") or e.get("time") or 0) > hours * 3600)]


def tested_lines(entries: list, item: str, me: tuple, hours: float = 6, limit: int = 12, chars: int = 400) -> str:
    """For the proposal: what the other episodes on this store tested or are testing for `item` (me: (loop, task) of
    the asking loop, whose own experiments are in its record already), newest first."""
    rows = [e for e in current(entries, hours) if e.get("item") == item and (e.get("loop"), e.get("task")) != tuple(me)]
    rows.sort(key=lambda e: -float(e.get("time") or 0))
    out = []
    for e in rows[:limit]:
        r = e.get("rule") or {}
        out.append("\n".join(
            [f"hypothesis ({e.get('task')}, experiment {e.get('k')}): {str(e.get('statement', ''))[:chars]}"]
            + ([f"as a rule: {rule_line(r)}"] if r.get("action") or r.get("conditions") else [])
            + [f"verdict: {e.get('verdict')}" + ("" if e.get("setup_held", True) or e.get("verdict") == IN_TEST else " (its set-up did not hold at the work: not tested)")]
            + ([f"measured: {str(e['measured'])[:chars]}"] if e.get("measured") else [])))
    return "\n\n".join(out)


def blocking(entries: list, rule: dict, me: tuple, hours: float = 6) -> dict | None:
    """The entry of another loop that makes testing `rule` now a repeat: one "in test" with the same signature, or
    one Refuted with its set-up held whose measured turns already met the rule's condition (">= v": the field
    reached v or more at its turns of work and the result did not follow; without measured values: its bound was
    at least as far). None when `rule` has no signature."""
    sig = signature(rule)
    if not sig:
        return None
    mine = {(c["field"], c["op"]): c for c in rule["conditions"]}
    for e in current(entries, hours):
        if (e.get("loop"), e.get("task")) == tuple(me) or not same_test(e.get("signature"), sig):
            continue
        if e.get("verdict") == IN_TEST:
            return e
        if e.get("verdict") == "Refuted" and e.get("setup_held", True):
            theirs = {(c["field"], c["op"]): c for c in (e.get("rule") or {}).get("conditions") or []}
            met = True
            for key, c in mine.items():
                d = theirs.get(key)
                if not d:
                    met = False
                    break
                w = d.get("with")
                reach = (w[1] if key[1] == ">=" else w[0]) if w else d["value"]
                met = met and (reach >= c["value"] if key[1] == ">=" else reach <= c["value"])
            if met:
                return e
    return None


def supported(items) -> list:
    return [k for k in items or [] if k.get("verdict", "Supported") == "Supported"]


def set_generalized(path: Path, rule: dict, source: str) -> None:
    """Keep one Generalized item (designer/abstract.py) in the store, replacing the previous one."""
    path = Path(path)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = [k for k in load(path) or [] if k.get("verdict") != "Generalized"]
        items.append({"statement": rule["rule"], "situation": "", "action": "", "result": "", "verdict": "Generalized",
                      "supported_by": rule.get("supported_by", ""), "tests": rule.get("tests", []), "source": source})
        tmp = path.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(items, indent=1, ensure_ascii=False))
        os.replace(tmp, path)


def step_of(k: dict) -> str:
    """The step an item is about: its result ("gain iron_ingot"), in one spelling. Items are kept per step."""
    return " ".join(str(k.get("result", "")).lower().split())


def by_step(items) -> dict:
    """{step: {"confirmed": [items], "alone": [items]}} in the order the steps first appear. confirmed: Supported, the
    result followed with the situation held. alone: Refuted, the situation was the one thing changed and the result
    did not follow; that does not say the situation is not needed, the step may need it together with another."""
    out = {}
    for k in items or []:
        if k.get("verdict") == "Generalized":
            continue
        d = out.setdefault(step_of(k), {"confirmed": [], "alone": []})
        d["confirmed" if k.get("verdict", "Supported") == "Supported" else "alone"].append(k)
    return out


def lines(items) -> str:
    """The Designer's view (designer/terms.py KNOWLEDGE_LINES): one block per step, its confirmed conditions first,
    then the conditions that were changed alone without the result; the Generalized rule last."""
    blocks = []
    for step, d in by_step(items).items():
        row = lambda k: ((_rule_row(k) if k.get("rule") else f"{k.get('situation', '')} | action: {k.get('action', '')}")  # noqa: E731
                         + f" ({k.get('k', '?')} of {k.get('n', '?')} rollouts; from {', '.join(x for x in k.get('sources') or [k.get('source', '')] if x)})")
        blocks.append("\n".join([f"step: {step or '(no result named)'}"] +
                                [f"  confirmed: {row(k)}" for k in d["confirmed"]] +
                                [f"  alone not enough: {row(k)}" for k in d["alone"]]))
    blocks += [f"generalized, not tested itself: {k['statement']}" for k in items or [] if k.get("verdict") == "Generalized"]
    return "\n\n".join(blocks)


def _rule_row(k: dict) -> str:
    """An item with a measured rule: the rule line first, then the part of its situation that is no reported field."""
    r = k["rule"]
    return rule_line(r) + (f" | also in the tested situation: {r['other']}" if r.get("other") else "")


NOTE_RULES = ("\nA line that starts with IF is a rule as the program measured it: IF <conditions>: <work> <thing worked "
              "on> -> <result>. Do that work on that thing only while every condition before the colon holds: a "
              "condition on a field is read from your state line, \"held\" is what is in your hand. \"not on\" names "
              "things the rule was tested on and did not hold for.")


NOTE_GIVEN = ("\n\nRules of this world, written by a person who knows the world. Each says what an action does "
              "in a situation, and what to do about it.\n{items}")


def prompt_text(items, reached: set | None = None) -> str:
    """The agent's view: per step, the confirmed conditions (Supported), then the Generalized rule marked as not
    tested itself. reached (executor.knowledge_by_subgoal): items of the plan's sub-goals already reached; the steps
    that gain one of them are left out, so the agent is shown the steps it still has ahead."""
    g = [k for k in items or [] if k.get("verdict") == "Generalized"]
    s = supported(items)
    given = s and all(str(k.get("source", "")).startswith("hand-written") for k in s)  # setup/compose_envs.py
    if given:
        text = "\n".join(f"- {k['statement']}" for k in s)
        return NOTE_GIVEN.format(items=text)
    rows = []
    for step, d in by_step(s).items():
        if reached and step.startswith("gain ") and step[5:].strip() in reached:
            continue
        for k in d["confirmed"]:
            if k.get("rule"):
                rows.append(f"- {rule_line(k['rule'])}" + (f". Also part of the tested situation: {k['rule']['other']}" if k["rule"].get("other") else ""))
                continue
            rows.append(f"- to {step or 'get the result'}: first {k.get('situation', '')}; then {k.get('action', '')}" if k.get("situation") and k.get("action")
                        else f"- {k['statement']}")
    rows += [f"- Generalized from the items above, not tested itself: {k['statement']}" for k in g]
    return NOTE.format(items="\n".join(rows)) + (NOTE_RULES if any(k.get("rule") for k in s) else "") if s else ""
