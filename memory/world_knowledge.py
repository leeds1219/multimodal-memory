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
"""
from __future__ import annotations

import fcntl
import json
import os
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
    """Add a judged hypothesis, or merge it into the item of the same rule; returns the item as stored."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # loops of other tasks may write the same pool at the same time
        items = load(path) or []
        old = next((k for k in items if _key(k) == _key(item)), None)
        if old:
            old["k"], old["n"] = old.get("k", 0) + item.get("k", 0), old.get("n", 0) + item.get("n", 0)
            old["verdict"] = "Supported" if old["k"] > 0 else "Refuted"
            old["sources"] = old.get("sources", [old.get("source")]) + [item.get("source")]
            out = old
        else:
            out = {**item, "sources": [item.get("source")]}
            items.append(out)
        tmp = path.with_suffix(f".tmp{os.getpid()}")
        tmp.write_text(json.dumps(items, indent=1, ensure_ascii=False))
        os.replace(tmp, path)
    return out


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
        row = lambda k: (f"{k.get('situation', '')} | action: {k.get('action', '')} "  # noqa: E731
                         f"({k.get('k', '?')} of {k.get('n', '?')} rollouts; from {', '.join(x for x in k.get('sources') or [k.get('source', '')] if x)})")
        blocks.append("\n".join([f"step: {step or '(no result named)'}"] +
                                [f"  confirmed: {row(k)}" for k in d["confirmed"]] +
                                [f"  alone not enough: {row(k)}" for k in d["alone"]]))
    blocks += [f"generalized, not tested itself: {k['statement']}" for k in items or [] if k.get("verdict") == "Generalized"]
    return "\n\n".join(blocks)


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
            rows.append(f"- to {step or 'get the result'}: first {k.get('situation', '')}; then {k.get('action', '')}" if k.get("situation") and k.get("action")
                        else f"- {k['statement']}")
    rows += [f"- Generalized from the items above, not tested itself: {k['statement']}" for k in g]
    return NOTE.format(items="\n".join(rows)) if s else ""
