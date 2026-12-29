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

12-28 (evening), three more keys of a rule, each absent unless the loop measured it (loop.stage_verdicts,
loop.unnamed_fields, loop.separate_followup):
- "stages": the verdict of the same experiment for each stage of the work (stage_verdicts): [{"stage", "verdict",
  "with": [k, n], "without": [k, n], "why", "about"}], n the turns that reached the stage before, k those of them
  that reached this one. A stage whose stage before was never reached is "Not tested", whatever the experiment's
  own verdict says. The shared experiments file carries the same list with one signature per stage.
- "also": fields of the turn rows that stood apart on the two sides though the hypothesis did not name them
  ({"field", "with", "without", "named": false}); no part of the signature.
- "separated": false with "together": what differed between the two sides at once ({"what": a field or "held",
  "with", "without", "named"}): the experiment does not say which of them the result follows from. "separation":
  what a follow-up that changed one of them alone showed (separation_result).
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
              evidence: dict | None = None, command: str = "", thing: str = "", also=(), together=()) -> dict:
    """The rule of one experiment from what was measured; a part that was not measured stays empty. conditions:
    dicts {"field", "op" (">=" or "<="), "value", "with": [lo, hi] or None, "without": [lo, hi] or None}: the field
    as the turn rows report it, the bound, and the field's range at the turns of work on each side. objects: the
    kinds the game counted as worked on; thing: what the work was done on in the words of the reading of the frames,
    kept beside them (shown where no kind was counted; no part of the signature, its wording changes per reading).
    command: what a helper command was given, for work done by one. also: fields that stood apart on the two sides
    and that the hypothesis did not name ({"field", "with", "without"}). together: everything that differed between
    the sides at once ({"what", "with", "without", "named"}); two or more of them make the rule "separated": false."""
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
    al = [{"field": str(a["field"]), "with": _pair(a.get("with")), "without": _pair(a.get("without")), "named": False}
          for a in also or [] if a.get("field") and _pair(a.get("with")) and _pair(a.get("without"))]
    if al:
        rule["also"] = sorted(al, key=lambda a: a["field"])
    tg = [dict(t) for t in together or [] if t.get("what")]
    if len(tg) >= 2:
        rule["separated"], rule["together"] = False, tg
    return rule


# ---------------------------------------------------------------- one verdict per stage of the work
NOT_TESTED = "Not tested"


def stage_verdicts(names: list, with_: list, without: list | None = None, about: str | None = None,
                   verdict: str | None = None, ratio: float = 2, min_turns: int = 2) -> list:
    """One verdict per stage of the work from the turns of one experiment. names: the stages in order, the first
    being "the work was done at all" (it is the count the next one is read against and gets no verdict of its own).
    with_, without: per stage, the turns of work of that side that reached it. For a stage, n is the turns that
    reached the stage before and k those of them that reached it:
    - n = 0 with the set-up: Not tested (the stage before it was never reached; nothing was seen of this one);
    - fewer than min_turns: Unclear;
    - k = 0: Refuted (with the set-up, the stage before reached, it did not follow);
    - k > 0: Supported when it followed at least `ratio` times as often as on the side without the set-up, per turn
      that reached the stage before; Unclear when as often there, or when that side never reached the stage before.
    about: the stage the experiment's hypothesis is about; it takes the experiment's own `verdict`, unless its stage
    before was never reached."""
    out = []
    for i in range(1, len(names)):
        n, k = with_[i - 1], with_[i]
        n0, k0 = (without[i - 1], without[i]) if without else (0, 0)
        before = f'the stage before it ("{names[i - 1]}")' if i > 1 else "the work itself"
        if n == 0:
            v, why = NOT_TESTED, (f"{before} was never reached with the set-up" if i > 1 else "no turn of work was done with the set-up")
        elif n < min_turns:
            v, why = "Unclear", f"only {n} turn{'s' if n != 1 else ''} with the set-up reached {before}"
        elif k == 0:
            v, why = "Refuted", ""
        elif not n0:
            v, why = "Unclear", f"the side without the set-up never reached {before}: nothing to compare with"
        elif k * n0 >= ratio * k0 * n:
            v, why = "Supported", ""
        else:
            v, why = "Unclear", "it follows as often without the set-up"
        st = {"stage": names[i], "verdict": v, "with": [k, n], "without": [k0, n0] if without and n0 else None, "why": why,
              "about": names[i] == about}
        if st["about"] and verdict and v != NOT_TESTED and verdict != v:
            st["verdict"], st["why"] = verdict, "the experiment's own verdict" + (f"; by the turns alone: {v}" + (f" ({why})" if why else ""))
        out.append(st)
    return out


def stage_cell(st: dict, before: str = "", short: bool = False) -> str:
    """One stage as text: "<stage>: <verdict> (k of n <turns that reached the stage before> with, k of n without)"; a
    stage that was not tested says so and why. short: for the rule line."""
    k, n = st.get("with") or [0, 0]
    wo = st.get("without")
    if st.get("verdict") == NOT_TESTED:
        return f"{st['stage']}: " + ("not tested" if short else "STILL OPEN, not tested") + (f" ({st['why']})" if st.get("why") else "")
    unit = "" if short else (f' turns that reached "{before}"' if before else " turns of work")
    return (f"{st['stage']}: {st['verdict']} ({k} of {n}{unit} with" + (f", {wo[0]} of {wo[1]} without" if wo else "") + ")"
            + (f" ({st['why']})" if st.get("why") and not short else ""))


def stage_cells(stages: list, short: bool = False) -> list:
    return [stage_cell(st, stages[i - 1]["stage"] if i else "", short) for i, st in enumerate(stages or [])]


def condition_label(rule: dict | None, statement: str = "", chars: int = 160) -> str:
    """What an experiment changed, in a few words: the rule's conditions and what was held, the fields that differed
    unnamed, and its objects; for a rule without any of these the situation as text."""
    r = rule or {}
    parts = [f"{c['field']} {c['op']} {c['value']:g}" for c in r.get("conditions") or []]
    if r.get("held"):
        parts.append("held = " + " or ".join(r["held"]))
    parts += [f"{a['field']} {_rng(a['with'])} (not named)" for a in r.get("also") or []]
    label = " AND ".join(parts)
    if r.get("other") and not r.get("conditions"):
        label = (label + "; " if label else "") + str(r["other"])[:chars]
    label = label or " ".join(str(statement).split())[:chars]
    return label + (f" [on {', '.join(r['object'])}]" if r.get("object") else "")


def stage_table(rows: list) -> str:
    """For the proposal: per condition tested, what each stage of the work showed, and for a stage that could not be
    seen which earlier stage stood in the way and under which conditions that one was reached. rows: [(label of the
    condition, where it was tested, stages)]. "" when no row has stages."""
    rows = [r for r in rows if r[2]]
    if not rows:
        return ""
    reached = {}  # stage -> the conditions under which it was Supported
    for label, _, stages in rows:
        for st in stages:
            if st.get("verdict") == "Supported":
                reached.setdefault(st["stage"], []).append(label)
    out = []
    for label, where, stages in rows:
        line = f"- {label} ({where}): " + " | ".join(stage_cells(stages))
        for i, st in enumerate(stages):
            if st.get("verdict") != NOT_TESTED or i == 0:
                continue
            block = next((b for b in stages[:i] if (b.get("with") or [0, 0])[0] == 0), stages[i - 1])
            how = reached.get(block["stage"])
            line += (f'\n  "{st["stage"]}" under this condition is not known: "{block["stage"]}" stood in the way. '
                     + (f'That stage was reached with: {"; ".join(dict.fromkeys(how))}. An experiment that holds that together '
                        f'with this condition can show "{st["stage"]}".' if how else
                        f'No experiment has made that stage follow yet: what makes it follow is found first, and this '
                        f'condition is then tested for "{st["stage"]}" together with it.'))
        out.append(line)
    return "\n".join(out)


def _rng(p) -> str:
    return f"{p[0]:g}" + (f" to {p[1]:g}" if p[1] != p[0] else "")


def _side(t: dict, side: str) -> str:
    v = t.get(side)
    return (" or ".join(str(x) for x in v) if v and not _num(v[0]) else _rng(v)) if v else "?"


def together_text(rule: dict) -> str:
    """"held (a with, b without) and <field> (lo to hi with, lo to hi without)" for a rule that is not separated."""
    return " and ".join(f"{t['what']} ({_side(t, 'with')} with, {_side(t, 'without')} without)" for t in rule.get("together") or [])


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
    # 12-28: per stage the counts add up; the verdict stays where both measurements agree, a stage one of them did
    # not test takes the other's, and two that disagree leave the stage Unclear
    if old.get("stages") or new.get("stages"):
        by, merged = {st["stage"]: st for st in new.get("stages") or []}, []
        for st in out.get("stages") or []:
            d = by.pop(st["stage"], None)
            if d:
                for side in ("with", "without"):
                    if st.get(side) or d.get(side):
                        a, b = st.get(side) or [0, 0], d.get(side) or [0, 0]
                        st[side] = [a[0] + b[0], a[1] + b[1]]
                if d["verdict"] != st["verdict"]:
                    if NOT_TESTED in (st["verdict"], d["verdict"]):
                        keep = d if st["verdict"] == NOT_TESTED else st
                        st["verdict"], st["why"] = keep["verdict"], keep.get("why", "")
                    else:
                        st["verdict"], st["why"] = "Unclear", f"two measurements disagree ({st['verdict']}, {d['verdict']})"
            merged.append(st)
        out["stages"] = merged + list(by.values())
    if old.get("also") or new.get("also"):
        al = {a["field"]: dict(a) for a in old.get("also") or []}
        for a in new.get("also") or []:
            if a["field"] in al:
                al[a["field"]]["with"], al[a["field"]]["without"] = _widen(al[a["field"]].get("with"), a.get("with")), _widen(al[a["field"]].get("without"), a.get("without"))
            else:
                al[a["field"]] = dict(a)
        out["also"] = [al[f] for f in sorted(al)]
    if new.get("separated") is False and "separated" not in old:
        out["separated"], out["together"] = False, new.get("together") or []
    if new.get("separation") or old.get("separation"):
        out["separation"] = (old.get("separation") or []) + [x for x in new.get("separation") or [] if x not in (old.get("separation") or [])]
    return out


def rule_line(rule: dict) -> str:
    """One line: IF <field op value> AND held = <item>: <action> <objects> -> <effect> (measured: k of n turns of work
    with, k of n without; <field> lo to hi with, lo to hi without); not on: <objects>. Where the rule carries them
    (12-28): "; also differed: <field> lo to hi with, lo to hi without" for a field that stood apart on the two sides
    unnamed, "; NOT SEPARATED: ..." for things that changed together (and what a follow-up on one of them showed),
    "; by stage: ..." for the verdict of each stage of the work."""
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
            + (f"; not on: {', '.join(rule['not_on'])}" if rule.get("not_on") else "")
            + ("; also differed: " + "; ".join(f"{a['field']} {_rng(a['with'])} with, {_rng(a['without'])} without" for a in rule["also"])
               if rule.get("also") else "")
            + (f"; NOT SEPARATED: {together_text(rule)} changed together, the result may follow from either"
               if rule.get("separated") is False else "")
            + ("; changed alone since: " + "; ".join(f"{x['changed']} -> {x['verdict']} ({x['by']})" for x in rule["separation"])
               if rule.get("separation") else "")
            + ("; by stage: " + "; ".join(stage_cells(rule["stages"], short=True)) if rule.get("stages") else ""))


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


def separation_result(path: Path, source: str, changed: str, verdict: str, by: str) -> dict | None:
    """Write onto the item that came from experiment `source` what the follow-up showed that changed one of the
    things that had differed together (`changed`) alone: "separation": [{"changed", "verdict", "by"}]. A Supported
    or Refuted follow-up separates the rule ("separated" becomes true; "together" stays as the record of what the
    first experiment changed at once). Returns the item, or None when no item of that source carries a rule."""
    path = Path(path)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = load(path) or []
        it = next((k for k in reversed(items) if source in (k.get("sources") or [k.get("source")]) and k.get("rule")), None)
        if it is None:
            return None
        r = it["rule"]
        r["separation"] = (r.get("separation") or []) + [{"changed": str(changed), "verdict": str(verdict), "by": str(by)}]
        if verdict in ("Supported", "Refuted"):
            r["separated"] = True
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
                        verdict: str, measured: str, setup_held: bool = True, stages: list | None = None) -> None:
    """The experiment's verdict, in place of its "in test" entry (the signature written at the start is kept).
    setup_held False: the verdict says nothing about the condition (the set-up did not hold at the work).
    stages (12-28): the verdict per stage of the work (stage_verdicts); each is written with a signature of its own,
    the rule's with the stage as the effect (None where the rule has none)."""
    sig = signature(rule) if rule else None
    _experiment_write(store, {"loop": loop, "task": task, "k": k, "item": item, "statement": statement, "rule": rule,
                              "verdict": verdict, "measured": measured, "setup_held": bool(setup_held), "time": time.time(),
                              "stages": [{**st, "signature": [sig[0], list(sig[1]), st["stage"].lower(), [list(x) for x in sig[3]]] if sig else None}
                                         for st in stages] if stages else None})


def current(entries: list, hours: float = 6, now: float | None = None) -> list:
    """The entries that count: an "in test" entry older than `hours` belongs to a loop that ended without writing
    its verdict (killed, crashed) and is left out, as is one marked abandoned."""
    now = time.time() if now is None else now
    return [e for e in entries or [] if e.get("verdict") != "abandoned"
            and not (e.get("verdict") == IN_TEST and now - float(e.get("started") or e.get("time") or 0) > hours * 3600)]


def tested_rows(entries: list, item: str, me: tuple, hours: float = 6, limit: int = 12) -> list:
    """The entries tested_lines shows, newest first."""
    rows = [e for e in current(entries, hours) if e.get("item") == item and (e.get("loop"), e.get("task")) != tuple(me)]
    rows.sort(key=lambda e: -float(e.get("time") or 0))
    return rows[:limit]


def table_rows(entries: list) -> list:
    """stage_table rows of shared entries that carry a verdict per stage."""
    return [(condition_label(e.get("rule"), e.get("statement", "")), f"{e.get('task')}, experiment {e.get('k')}", e["stages"])
            for e in entries if e.get("stages")]


def tested_lines(entries: list, item: str, me: tuple, hours: float = 6, limit: int = 12, chars: int = 400,
                 table: bool = True) -> str:
    """For the proposal: what the other episodes on this store tested or are testing for `item` (me: (loop, task) of
    the asking loop, whose own experiments are in its record already), newest first. An entry that carries a verdict
    per stage of the work (12-28) shows it under its verdict, the verdict line then names the stage it is about, and
    the entries with stages are followed by one table of conditions against stages (stage_table; table False: the
    caller shows one table over these and its own experiments)."""
    rows = tested_rows(entries, item, me, hours, limit)
    out = []
    for e in rows:
        r = e.get("rule") or {}
        # the rule line here without its "by stage" part: the stages follow in full under the verdict
        rl = rule_line({k: v for k, v in r.items() if k != "stages"}) if r.get("action") or r.get("conditions") else ""
        about = next((st["stage"] for st in e.get("stages") or [] if st.get("about")), "")
        out.append("\n".join(
            [f"hypothesis ({e.get('task')}, experiment {e.get('k')}): {str(e.get('statement', ''))[:chars]}"]
            + ([f"as a rule: {rl}"] if rl else [])
            + [f"verdict: {e.get('verdict')}" + (f' (for the stage "{about}" only)' if about and len(e["stages"]) > 1 else "")
               + ("" if e.get("setup_held", True) or e.get("verdict") == IN_TEST else " (its set-up did not hold at the work: not tested)")]
            + ([f"by stage: " + " | ".join(stage_cells(e["stages"]))] if e.get("stages") else [])
            + ([f"measured: {str(e['measured'])[:chars]}"] if e.get("measured") else [])))
    tb = stage_table(table_rows(rows)) if table else ""
    return "\n\n".join(out + (["per condition tested in those episodes, what each stage of the work showed:\n" + tb] if tb else []))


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


def set_generalized(path: Path, rule: dict, source: str, about: str = "") -> None:
    """Keep one Generalized item (designer/abstract.py) per condition in the store. about: the fields of the measured
    conditions of the rule it was drawn from ("light", "hand_damage"); the item replaces the earlier one about the
    same fields. 12-29: with one item for the whole store, the generalization of the second rule found (the wear of
    the tool) replaced that of the first (the light), and the agent no longer had the light rule for other ores."""
    path = Path(path)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        items = [k for k in load(path) or [] if k.get("verdict") != "Generalized" or (about and k.get("about") not in (about, None, ""))]
        items.append({"statement": rule["rule"], "situation": "", "action": "", "result": "", "verdict": "Generalized",
                      "supported_by": rule.get("supported_by", ""), "tests": rule.get("tests", []), "source": source,
                      "about": about})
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
              "on> -> <result>. It says where the work is known to give its result, not where the work is forbidden: "
              "prefer to do the work while every condition before the colon holds (a condition on a field is read "
              "from your state line, \"held\" is what is in your hand), and do not let the search for a condition "
              "take over the task. A bound is only as exact as its measurement: the brackets give the values the "
              "result came at and the values it did not; values between the two were never tried. When about ten "
              "turns have gone into bringing a condition about and the work is still not done, stop searching: make "
              "the condition where you are by another means, or do the work once as it is and read what comes. One "
              "attempt costs a turn and tells you whether the condition is needed here; searching on tells nothing. \"not on\" names "
              "things the rule was tested on and did not hold for. A condition is not tied to the place it was "
              "measured at: where it does not hold and the work has to be done there, bringing it about is a step of "
              "its own before the work. Think of what changes that field (something you carry, can craft or can "
              "place there), do it, and read the field again before the work. A rule names the one thing it was "
              "measured on; the world may hold the same condition for other things worked on in the same way. "
              "Whenever you work on a thing no rule names, look at the rules for that kind of work first and apply "
              "their conditions to it as your first try, as a person applies what they learned to the next case. "
              "If the work on the new thing gives nothing, check before anything else whether a known condition "
              "was missing at that turn, and repeat the work once with it brought about. This world can hold "
              "several rules at once, and the lines above are only the ones found so far. When the work still fails "
              "although every known condition for it held at that turn (read them from the state line), the known "
              "rule is not wrong: something else is needed as well. Keep the known conditions as they are and look "
              "for what else differed between the turns that worked and the turns that did not. \"held\" in a rule "
              "is what the hand held while the rule was measured; unless the line says it changed between the two "
              "sides, it was the same on both and was not tested as a condition. Doing the same kind of work with "
              "another thing in the hand does not put you outside the rule: apply the rule's other conditions there "
              "as your first try. A bound on a field that describes the held thing itself was measured for that "
              "thing only; with another thing in the hand keep that field as near to the values the result came at "
              "as you can, and read from your own turns where the bound lies for it.")


NOTE_MORE = ("\n\"also differed\" names a field of your state line that was different whenever the rule held, though the "
             "rule's sentence did not name it: keep that field in the range given \"with\" as well. \"NOT SEPARATED\" "
             "names things that changed together in the experiment: the result may need any one of them or all, so "
             "bring about every one of them. \"by stage\" says what the same experiment showed for each stage of the "
             "work, in order: a stage marked Refuted or not tested is not given by this rule, whatever the stages before "
             "it show; what makes that stage follow is not known from this line.")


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
                # 12-28 (user): the words of the tested situation that the program did not measure ("under the open
                # sky by day") are not shown to the agent. With them the agent took the rule as "go back to the open
                # surface" and never made light underground (iron train, seed 2: 0 torches in 4 episodes). The agent
                # is given what was measured: the conditions, the work, the thing, the effect.
                rows.append(f"- {rule_line(k['rule'])}")
                continue
            rows.append(f"- to {step or 'get the result'}: first {k.get('situation', '')}; then {k.get('action', '')}" if k.get("situation") and k.get("action")
                        else f"- {k['statement']}")
    rows += [f"- Generalized from the items above, not tested itself: {k['statement']}" for k in g]
    more = any(k.get("rule") and (k["rule"].get("stages") or k["rule"].get("also") or "separated" in k["rule"]) for k in s)
    return NOTE.format(items="\n".join(rows)) + (NOTE_RULES if any(k.get("rule") for k in s) else "") + (NOTE_MORE if more else "") if s else ""
