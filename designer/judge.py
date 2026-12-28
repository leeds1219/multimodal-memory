"""The Designer, step 3: in the log of one rollout, the occurrence (designer/terms.py "Occurrence"): the first turn
where the agent did the action while the situation held, and whether the result followed. It gets no other hypotheses, no World Knowledge and no
milestones, so the mark depends on this rollout alone; the loop counts the marks into the verdict and frequency
(verdict()).
"""
from __future__ import annotations

from llm_json import ask_json
from terms import TURN_ROW_LAYOUT, tagged, terms

SYSTEM = """You are the Designer. You read the log of one rollout of an experiment and mark the first time its
hypothesis was put to the test, and what happened then.

""" + terms("Turn row", "Restart point", "Rollout", "Window", "Hypothesis", "Prediction", "Occurrence") + """

Input:
- <commands>: the commands the agent can send, one per entry:
    <command form>   <what it is described to do>
- <hypothesis>: the hypothesis and its parts:
    hypothesis: <in this situation, doing this action leads to this result>
      situation: <...>
      action: <...>
      result: <...>
- <prediction>: when <...>; what <...>
- <log>: this rollout from the restart point to the end of the window, one turn row per line:
""" + TURN_ROW_LAYOUT + """

Work in this order:
1. Go through <log> from the start. Find the occurrence: the first turn where the turn rows before it
   show every condition of the situation and the command sent is the action. A condition holds only
   when a row records it: a command, a change or what was seen; one no row records has not held, so
   that turn is not the occurrence.
2. Say whether the result followed, as how it ended and the changes record it. Read the result by the
   words of <hypothesis> and <prediction>, no stricter and no looser.
3. If no turn shows the situation and the action, say so. Do not give a verdict; whether the task
   succeeded does not matter.

Output:
- occurrence: object, or null when no turn shows the situation and the action:
  - turn: integer, the turn number without "T"
  - situation_shown_by: string, the turn rows that show the situation
  - result_followed: true or false
  - evidence: string, the turn row of the result

Answer with JSON only:
{"occurrence": {"turn": <integer>, "situation_shown_by": "...", "result_followed": <true | false>,
  "evidence": "..."} | null}"""


def occurrence(commands: str, hyp: dict, log_text: str, events: list, attempts: int = 2) -> dict | None:
    """{turn, situation_shown_by, result_followed, evidence}, or None when no turn showed the situation and the
    action; an answer not as Output specifies is asked again, up to `attempts` calls, and counts as none after
    that (events say which)."""
    h, p = hyp["hypothesis"], hyp["prediction"]
    user = tagged(commands=commands, hypothesis=f"hypothesis: {hyp['statement']}\n  situation: {h['situation']}\n"
                  f"  action: {h['action']}\n  result: {h['result']}", prediction=f"when {p['when']}; what {p['what']}",
                  log=log_text)
    for _ in range(attempts):
        out = ask_json(SYSTEM, user, events, "occurrence")
        if valid(out):
            occ = out["occurrence"]
            return None if occ is None else {k: occ[k] for k in ("turn", "situation_shown_by", "result_followed",
                                                                 "evidence")}
    return None


def valid(out) -> bool:
    """The answer as Output specifies it: occurrence null, or an object with an integer turn, a boolean
    result_followed and string fields."""
    if not isinstance(out, dict) or "occurrence" not in out:
        return False
    o = out["occurrence"]
    return o is None or (isinstance(o, dict) and isinstance(o.get("turn"), int) and not isinstance(o["turn"], bool)
                         and isinstance(o.get("result_followed"), bool)
                         and isinstance(o.get("situation_shown_by"), str) and isinstance(o.get("evidence"), str))


def verdict(occurrences: list, min_k: int = 1, min_frac: float = 0.0) -> tuple[str, int, int]:
    """(verdict, k, n) from the rollouts' occurrences (None = none came): Supported when the result followed in at
    least `min_k` of them and in at least `min_frac` of the n with an occurrence; Unclear when it followed but less
    often; Refuted when occurrences came and the result never followed; Not reached when none came."""
    came = [o for o in occurrences if o]
    k, n = sum(o["result_followed"] for o in came), len(came)
    if not came:
        return "Not reached", 0, 0
    if not k:
        return "Refuted", 0, n
    return ("Supported" if k >= min_k and k >= min_frac * n else "Unclear"), k, n


ACTED_ON = """You are the Designer. You read the log of an agent that was trying to gain one item, and you mark the turns in
which its command worked directly on a thing it could expect to give that item.

""" + terms("Turn row") + """

Input:
- <item>: the item the agent was trying to gain
- <log>: one turn row per line:
""" + TURN_ROW_LAYOUT + """

Mark a turn when its row says that the work of the command was done on such a thing: the command names it, or the
thought says it is the thing under the crosshair or the thing the command is applied to, or what was seen names it
where the work was done. The agent's own statement in the thought is enough; you do not have to confirm it. It does
not matter whether the item came: turns where the work gave nothing are the ones most needed. Do not mark turns that
only travelled or searched for such a thing, or whose work was on something else (clearing the way).

Output, JSON only:
{"thing": "<how the rows name the thing worked on, a few words>", "turns": [<turn numbers without "T">]}"""


def acted_on(item: str, log_text: str, events: list) -> tuple[set, str]:
    """12-22: the turn rows do not record what a command worked on (prop_mine 12-21: "a log placed, then attack" was
    judged on rollouts that dug stone and never reached ore). (turns whose work was on a thing expected to give
    `item`, how the rows name that thing), read by the Designer from the commands, thoughts and what was seen; (set(), "")
    when the answer is unusable."""
    out = ask_json(ACTED_ON, tagged(item=item, log=log_text), events, "acted_on", max_tokens=3000)
    if not isinstance(out, dict) or not isinstance(out.get("turns"), list):
        return set(), ""
    return {int(t) for t in out["turns"] if isinstance(t, (int, float)) or (isinstance(t, str) and t.isdigit())}, str(out.get("thing") or "")


SETUP_HELD = """You are the Designer. An experiment set up a situation and then did some work on a thing. You check, for each
listed turn of work, whether the situation the experiment set up still held at the moment of that work.

""" + terms("Turn row") + """

Input:
- <situation>: the situation of the hypothesis (what the experiment set up)
- <turns>: the turns to check (their work was done on the thing)
- <log>: the rollout, one turn row per line:
""" + TURN_ROW_LAYOUT + """

For each listed turn, read the rows up to it: what the agent held, made, placed and where it was, and what it did
with those since. The situation held at that turn only if every part of it that the experiment had to bring about was
true at that moment. Something set up earlier that was used, used up, worn by use, left behind, removed or changed
before the turn no longer holds; count from the rows how much it was used since it was set up when the situation is
about its state. A part of the situation that no row shows being brought about did not hold. The listed turns are
already known to be work on the thing: a part of the situation that only names that thing, or says the agent faces
it or is at it, held at these turns and is not checked (12-26: "with an empty hand, facing a dark oak log" was read
as "dark oak log not brought about" and three good rollouts counted as not tested). What is checked is what the
experiment made different: the state of the agent, of what it holds, of the place, of what is at the thing.

Output, JSON only:
{"held": [<turn numbers>], "not_held": [{"turn": <n>, "why": "<a few words>"}]}"""


def setup_held(situation: str, turns: list, log_text: str, events: list) -> tuple[set, list]:
    """12-22: a rollout can do the set-up and lose it before the work (blunt_pick_fast: a new pickaxe was made, then
    used on the way, and was worn again at the ore). (turns of `turns` at which the situation still held, the
    reasons for the others); (set(), []) when the answer is unusable: nothing then counts as tested."""
    if not turns:
        return set(), []
    out = ask_json(SETUP_HELD, tagged(situation=situation, turns=", ".join(f"T{t}" for t in sorted(turns)), log=log_text),
                   events, "setup_held", max_tokens=3000)
    if not isinstance(out, dict) or not isinstance(out.get("held"), list):
        return set(), []
    ok = {int(t) for t in out["held"] if isinstance(t, (int, float)) or (isinstance(t, str) and t.isdigit())}
    return ok & {int(t) for t in turns}, [x for x in out.get("not_held") or [] if isinstance(x, dict)][:20]


ACTED_ON_FRAMES = """You look at turns of an agent that was trying to gain {item}. Each turn comes with its row (what the agent
did and the changes the environment reported; the agent's own thoughts are left out) and its start and end camera
frames. For each turn, say whether the work of the command was done on a thing that gives {item}: the thing at the
centre of the view (the crosshair) while the command ran, as the frames show it. Judge by what the frames show, not by
what the agent meant to do. A turn whose frames show the work being done on something else, or show no such thing at
the crosshair, is not one.

Answer with JSON only:
{{"thing": "<how that thing looks in the frames, a few words>", "turns": [<the labels of the turns whose work was on it>],
  "others": [{{"turn": "<label>", "on": "<what the work was done on instead>"}}]}}"""


STAGE_FRAMES = """You look at turns of an agent that was trying to gain {item}. In each of these turns it worked on a thing
that gives {item} ({thing}) and nothing came in. Each turn comes with its row (what the agent did and the changes the
environment reported) and its start and end camera frames. For each turn, say what became of the thing the work was
done on, the one at the centre of the view while the command ran, as the two frames show it:
- "there": at the end of the turn the same thing is still there, whole or only marked by the work;
- "gone": at the end of the turn it is no longer there (the work got through it: an opening, another thing behind it);
- "unclear": the frames do not show which.
Judge by the frames, not by what the agent meant.

Answer with JSON only:
{{"turns": [{{"turn": "<label>", "thing": "there|gone|unclear"}}]}}"""


def stage_frames(item: str, thing: str, turns: list, events: list, batch: int = 10) -> dict:
    """12-27: work for an item passes through stages (the thing worked on gives way; it gives the item). A turn that
    brought nothing in fell short at one of them, and which one is in the frames: turns [(turn number, row, start
    frame, end frame)] -> {turn: "there" | "gone" | "unclear"}."""
    import json as _json
    import re as _re
    from client import LLMClient
    from observe import _img
    out = {}
    for i in range(0, len(turns), batch):
        part = turns[i:i + batch]
        content = []
        for n, row, f0, f1 in part:
            content += [{"type": "text", "text": f"turn T{n}: {row}"}, {"type": "text", "text": "start"}, _img(f0),
                        {"type": "text", "text": "end"}, _img(f1)]
        try:
            r = LLMClient().chat.completions.create(model="FROM_CONFIG", max_tokens=1500, json=True, messages=[
                {"role": "system", "content": STAGE_FRAMES.format(item=item, thing=thing or "as the frames show it")},
                {"role": "user", "content": content}])
            m = _re.search(r"\{.*\}", r.choices[0].message.content or "", _re.S)
            ans = _json.loads(m.group(0)) if m else {}
        except Exception as e:
            events.append({"ev": "stage_frames_llm_error", "error": repr(e)[:300]})
            continue
        have = {n for n, *_ in part}
        for x in ans.get("turns") or []:
            if isinstance(x, dict):
                n = int(_re.sub(r"\D", "", str(x.get("turn"))) or -1)
                if n in have and x.get("thing") in ("there", "gone", "unclear"):
                    out[n] = x["thing"]
        events.append({"ev": "stage_frames", "item": item, "turns": sorted(have), "answer": ans})
    return out


def acted_on_frames(item: str, turns: list, events: list, batch: int = 10, unread: set | None = None) -> tuple[set, str, dict]:
    """12-22: the agent's thought is no evidence of what a command worked on (a rollout that replays instructions
    writes "mining the coal ore" while digging granite). turns: [(turn number, row without the thought, start frame,
    end frame)] -> (turns whose work was on a thing that gives `item`, how it looks, {turn: what else it was on}),
    read from the frames in vision calls of `batch` turns."""
    import json as _json
    import re as _re
    from client import LLMClient
    from observe import _img
    ok, thing, others = set(), "", {}
    num = lambda x: int(_re.sub(r"\D", "", str(x)) or -1)  # noqa: E731

    def one(part):
        content = []
        for n, row, f0, f1 in part:
            content += [{"type": "text", "text": f"turn T{n}: {row}"}, {"type": "text", "text": "start"}, _img(f0),
                        {"type": "text", "text": "end"}, _img(f1)]
        try:
            r = LLMClient().chat.completions.create(model="FROM_CONFIG", max_tokens=2500, json=True, messages=[
                {"role": "system", "content": ACTED_ON_FRAMES.format(item=item)}, {"role": "user", "content": content}])
            m = _re.search(r"\{.*\}", r.choices[0].message.content or "", _re.S)
            return _json.loads(m.group(0)) if m else {}
        except Exception as e:
            return e

    # 12-28: every turn of work is looked at (loop.object_frames_max 0), so the calls run side by side
    from concurrent.futures import ThreadPoolExecutor
    parts = [turns[i:i + batch] for i in range(0, len(turns), batch)]
    with ThreadPoolExecutor(max_workers=8) as ex:
        answers = list(ex.map(one, parts))
    for part, ans in zip(parts, answers):  # in the order of the turns, as before
        if isinstance(ans, Exception):
            events.append({"ev": "acted_on_frames_llm_error", "error": repr(ans)[:300]})
            if unread is not None:  # 12-28: the caller reads these turns again, they were not looked at
                unread.update(n for n, *_ in part)
            continue
        have = {n for n, *_ in part}
        ok |= {num(x) for x in ans.get("turns") or []} & have
        thing = thing or str(ans.get("thing") or "")
        others.update({num(x.get("turn")): str(x.get("on"))[:80] for x in ans.get("others") or [] if isinstance(x, dict)})
        events.append({"ev": "acted_on_frames", "item": item, "turns": sorted(have), "answer": ans})
    return ok, thing, others
