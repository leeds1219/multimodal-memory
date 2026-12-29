"""What the camera showed at the gains of an item and did not show at the turns that fell short of it (any domain with
a camera). 12-19: a condition of the world outside the commands and the inventory (how bright it is where the agent
acts, what is above or next to it) is in no field of a turn row, so a hypothesis drawn from the rows alone restates
the action. The frames of both kinds of turn go to a vision model in one call; its differences go to the Designer as
<differences> (designer/hypothesis.py).
"""
from __future__ import annotations

import json
import re

from observe import _img

KINDS = {  # which turns are compared
    "item": "In the GAIN turns the agent gained {item}. In\nthe SHORT turns the agent tried for {item} and did not gain it.",
    # 12-19: an item never gained has no gain turn (coal in dark_stone, ore in deep_tier); its segment is compared
    # within itself, by whether the kind of command the agent kept sending brought anything in
    "any": "The agent tried for {item} and never gained it. In\nthe GAIN turns its command brought something else into the inventory. In the SHORT turns the same kind of command\nbrought nothing.",
}

SYSTEM = """You compare camera frames of two kinds of turn of an agent. {kind} Each turn comes with its row (what the agent did and
the changes the environment reported), its start frame and its end frame.

Write what differs between the two kinds in what the frames show of the place where the agent acts and of the thing
it acts on: something every GAIN turn shows and no SHORT turn shows, or the other way round. Look at the whole frame,
not only its centre. Leave out what the rows already say (the commands, the inventory, the height), text overlays, and
the traces of the action itself (cracks, debris, the hole it leaves): those are its result, not what it depends on.
At most 5 differences, the one that holds over the most turns first; none when the frames do not differ in kind.

Answer with JSON only:
{{"differences": [{{"gain": "<what the GAIN frames show>", "short": "<what the SHORT frames show instead>"}}]}}"""


def differences(item: str, gain: list, short: list, events: list, kind: str = "item") -> list:
    """gain, short: [(label, the turn's row without the thought, start frame path, end frame path)] ->
    [{"gain", "short"}]; [] when either list is empty or the answer is unusable."""
    if not gain or not short:
        return []
    from client import LLMClient
    content = []
    for side, turns in (("GAIN", gain), ("SHORT", short)):  # 12-24: this loop variable was named kind and overwrote the argument: KINDS["SHORT"] -> KeyError, so the comparison never ran
        for label, row, f0, f1 in turns:
            content += [{"type": "text", "text": f"{side} turn {label}: {row}"}, {"type": "text", "text": "start"}, _img(f0),
                        {"type": "text", "text": "end"}, _img(f1)]
    try:
        r = LLMClient().chat.completions.create(model="FROM_CONFIG", max_tokens=2000, json=True,
                                                messages=[{"role": "system", "content": SYSTEM.format(kind=KINDS[kind].format(item=item))},
                                                          {"role": "user", "content": content}])
        m = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
        ans = json.loads(m.group(0)) if m else {}
    except Exception as e:
        events.append({"ev": "contrast_llm_error", "error": repr(e)[:300]})
        return []
    out = [{k: str(x.get(k) or "").strip() for k in ("gain", "short")} for x in ans.get("differences", [])
           if isinstance(x, dict)] if isinstance(ans, dict) else []
    out = [x for x in out if x["gain"] and x["short"]][:5]
    events.append({"ev": "contrast", "item": item, "kind": kind, "gain": [g[0] for g in gain], "short": [s[0] for s in short],
                   "differences": out})
    return out


CHANGEABLE = """You look at turns of an agent that tried for {item} and never gained it. In each of these turns it did the same
work ({work}) and the work gave nothing. No turn is known where this work gave the item, so there is nothing to compare
these turns with. Each turn comes with its row (what the agent did and the changes the environment reported), its start
frame and its end frame.

List what the agent itself could make different the next time it does this work. Each entry is something that is the
same over these turns, as the rows or the frames show it:
- in what the agent holds or has, and how that thing looks,
- in the place where it acts (what is above, around and under it, how open or closed, how bright),
- in what stands or lies next to the thing it acts on, or in that nothing does,
- in the thing it acts on,
- in the work itself: what else the rows or frames show the agent could act on, hold or give the command for the
  same end (another kind of thing in view, another thing it carries, something that came in from other work in these
  rows that the task has not used),
- in what the command itself used: when the row shows that the command was given, or used up, the same thing of the
  agent's in all turns, one entry for it, changed by giving it another thing the agent has or can get.
Something that is absent in all these turns counts too: for each kind of thing the agent carries that can be put
down (the hotbar in the frames, the inventory changes in the rows), one entry that nothing of that kind stands next
to the thing it acts on, changed by putting one there. Give these entries last, after the ones about what is there.
For each, say what is the same in the turns, and one way it would be different that the agent could bring about with
its own commands and what it has or can get. Use only what the rows and the frames show; do not use a rule of this
domain that you know from elsewhere. Leave out the kind of command itself, text overlays, and the traces of the action
(cracks, debris, the hole it leaves). At most {n}, the ones seen most plainly in all turns first.

For each entry also give "field": the name of the field that records what is the same, one of [{fields}] (the rows
may write a field in short: y for height, hand for held), or "" when no field records it and only the frames show it.

Answer with JSON only:
{{"candidates": [{{"same": "<what is the same in these turns>", "changed": "<how the agent could make it different>", "field": "<field name or empty>"}}]}}"""


def changeable(item: str, short: list, events: list, work: str = "", n: int = 6, fields: tuple = ()) -> list:
    """12-21: a failure with no success to compare with (the work never gave the item, here or in any earlier
    episode). short: [(label, row, start frame, end frame)] of the turns that fell short -> [{"same", "changed"}],
    things the agent could make different, read from those turns alone; [] when the answer is unusable."""
    if not short:
        return []
    from client import LLMClient
    content = []
    for label, row, f0, f1 in short:
        content += [{"type": "text", "text": f"turn {label}: {row}"}, {"type": "text", "text": "start"}, _img(f0),
                    {"type": "text", "text": "end"}, _img(f1)]
    try:
        r = LLMClient().chat.completions.create(model="FROM_CONFIG", max_tokens=2000, json=True,
                                                messages=[{"role": "system", "content": CHANGEABLE.format(item=item, work=work or "one kind of command", n=n, fields=", ".join(fields))},
                                                          {"role": "user", "content": content}])
        m = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
        ans = json.loads(m.group(0)) if m else {}
    except Exception as e:
        events.append({"ev": "changeable_llm_error", "error": repr(e)[:300]})
        return []
    out = [{k: str(x.get(k) or "").strip() for k in ("same", "changed", "field")} for x in ans.get("candidates", [])
           if isinstance(x, dict)] if isinstance(ans, dict) else []
    out = [x for x in out if x["same"] and x["changed"]][:n]
    events.append({"ev": "changeable", "item": item, "work": work, "short": [s[0] for s in short], "candidates": out})
    return out


def rank_changeable(cands: list, short_vals: list, gain_vals: list) -> list:
    """12-27 (user): the candidates in the order of what the observation records, set by the program and not by where
    the model put them. A condition is a predicate over properties the observation shows, so a candidate that rests on
    a recorded field comes before one only the frames suggest: tier 1, the field's value differed among the turns that
    fell short or lay elsewhere at turns that brought something in; tier 2, the field is recorded and was the same;
    tier 3, no field records it ("a stone without black spots"). short_vals / gain_vals: [{field: value}] of the turns
    that fell short / of turns of the same episode that brought something in. The model's order is kept inside a tier."""
    for c in cands:
        f = c.get("field") or ""
        sv = [v[f] for v in short_vals if f in v]
        if not f or not sv:
            c.update(tier=3, note="seen in the frames only; no field of the rows records it")
            continue
        gv = [v[f] for v in gain_vals if f in v]
        span = lambda xs: (f"{min(xs):g} to {max(xs):g}" if all(isinstance(x, (int, float)) for x in xs)  # noqa: E731
                           else ", ".join(sorted({str(x) for x in xs})[:4]))
        differs = len(set(sv)) > 1 or any(g not in set(sv) for g in gv)
        c.update(tier=1 if differs else 2,
                 note=f"recorded as {f}: {span(sv)} at the turns that fell short"
                      + (f"; {span(gv)} at turns that brought something in" if gv else ""))
    return sorted(cands, key=lambda c: c["tier"])


def changeable_lines(cands: list) -> str:
    return "\n".join(f"- nothing to compare with; the same in the turns that fell short: {c['same']}; the agent could change "
                     f"it: {c['changed']}" + (f" [{c['note']}]" if c.get("note") else "") for c in cands)


def lines(diffs: list) -> str:
    return "\n".join(f"- at the gains: {d['gain']}; at the turns that fell short: {d['short']}" for d in diffs)


def row_lines(gain: list, short: list, min_gain: int = 2, min_short: int = 3, of: str = "", scored: bool = False):
    """What the turn rows themselves say apart: gain, short = [{field: value}] over ALL the gain turns and all the
    turns that fell short (not the sample the frames are asked about). A number field gives a line when its two
    ranges do not overlap, a text field when no value is in both; "" otherwise or with too few turns. No LLM call:
    a reader of 300 rows does not reliably see that every gain lay above a height and every miss below it."""
    if len(gain) < min_gain or len(short) < min_short:
        return [] if scored else ""
    out, of = [], f" of {of}" if of else ""
    for f in sorted({k for v in gain + short for k in v}):
        g, s = [v[f] for v in gain if f in v], [v[f] for v in short if f in v]
        if len(g) < min_gain or len(s) < min_short:
            continue
        if all(isinstance(x, (int, float)) for x in g + s):
            if max(s) < min(g) or min(s) > max(g):
                out.append((1.0, f"- {f}, in the turn rows of all {len(g)} gains{of} and all {len(s)} turns that fell short: at the "
                            f"gains {min(g):g} to {max(g):g}; at the turns that fell short {min(s):g} to {max(s):g}"))
        elif not set(g) & set(s):
            out.append((1.0, f"- {f}, in the turn rows of all {len(g)} gains{of} and all {len(s)} turns that fell short: at the "
                        f"gains {', '.join(sorted(set(map(str, g))))}; at the turns that fell short "
                        f"{', '.join(sorted(set(map(str, s))))}"))
    return out if scored else "\n".join(x for _, x in out)


def side_lines(gain: list, short: list, of: str, min_gain: int = 2, min_short: int = 10, share: float = 0.5,
               scored: bool = False, stray: float = 0.1):
    """Like row_lines for turns that fell short for more than one reason (an attack that met no block also brings
    nothing): a number field gives a line when no gain lies where at least `share` of the turns that fell short
    lie, below the lowest gain or above the highest. The line gives the counts, so the reader can weigh it.
    scored (both functions): [(share of the turns that fell short that lie apart from the gains, line)]."""
    out = []
    for f in sorted({k for v in gain + short for k in v}):
        g, s = [v[f] for v in gain if f in v], [v[f] for v in short if f in v]
        if len(g) < min_gain or not s or not all(isinstance(x, (int, float)) for x in g + s):
            continue
        for side, xs in (("below", [x for x in s if x < min(g)]), ("above", [x for x in s if x > max(g)])):
            if len(xs) >= min_short and len(xs) >= share * len(s):
                out.append((len(xs) / len(s), f"- {f}, over all {len(g)} gains of {of} and all {len(s)} turns that fell "
                            f"short: every gain at {min(g):g} to {max(g):g}; {len(xs)} of the turns that fell short lie "
                            f"{side} that, at {min(xs):g} to {max(xs):g}"))
        # 12-29: over many episodes a few gains lie on the far side (an item taken up a turn late, a value read a turn
        # off): 173 of 181 gains at light 10 and above, 8 below, and 143 of 189 turns that fell short below 10 gave
        # no line at all, since "below the lowest gain" was light 1. When the field gave no line as above, the bound
        # is the one that parts the two groups best with at most `stray` of the gains left on the far side; the line
        # says how many gains those are.
        if not any(x.startswith(f"- {f},") for _, x in out) and stray and len(g) >= 20:
            best = None
            for t in sorted(set(g)):
                for side in ("below", "above"):
                    gi = [x for x in g if (x >= t if side == "below" else x <= t)]
                    xs = [x for x in s if (x < t if side == "below" else x > t)]
                    if len(gi) >= (1 - stray) * len(g) and len(gi) < len(g) and len(xs) >= min_short and len(xs) >= share * len(s):
                        sc = len(gi) / len(g) + len(xs) / len(s)
                        if best is None or sc > best[0]:
                            best = (sc, side, gi, xs)
            if best:
                _, side, gi, xs = best
                far = [x for x in g if (x < min(gi) if side == "below" else x > max(gi))]
                out.append((len(xs) / len(s), f"- {f}, over all {len(g)} gains of {of} and all {len(s)} turns that fell "
                            f"short: every gain at {min(gi):g} to {max(gi):g}; {len(xs)} of the turns that fell short lie "
                            f"{side} that, at {min(xs):g} to {max(xs):g}; except {len(far)} of the {len(g)} gains, which lay {side} "
                            f"it too, at {min(far):g} to {max(far):g}"))
    return out if scored else "\n".join(x for _, x in out)

