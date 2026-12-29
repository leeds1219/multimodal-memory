"""The set-up plan of an experiment, as a step of its own (12-26).

Until 12-25 one call wrote the hypothesis and the way its condition is brought about. When the way did not come about
the next call was free to drop the condition, and it did: "light" was passed over five times for cheap candidates,
or the same climb was repaired five times. The two questions are separate. WHAT is tested (the condition) is decided
by hypothesis.propose and stays until it has a verdict. HOW it is brought about is decided here, as an ordered list of
ways, and the loop walks down the list when an experiment tests nothing.

The order is fixed by what each way rests on, most certain first:
  1. a save of the same episode at which the condition already held where the agent stood (nothing to bring about);
  2. the restart point, with something the agent holds there;
  3. a save at which the agent held what the set-up needs;
  4. the restart point, making what is needed from what is held;
  5. going where the condition holds, or getting something the rows and frames do not show to be in reach (a search).
"""
from __future__ import annotations

from llm_json import ask_json
from terms import COMMANDS_INPUT, tagged

SYSTEM = """You are the Designer. A hypothesis about a failed step is already chosen. You do not change it. You plan how its
condition is brought about for the experiment: every way there is, in a fixed order.

Input:
- <hypothesis>: the condition under test (situation), the work (action) and the result
- <work>: the command of the work as the failed attempt gave it; every way ends with exactly this work
""" + COMMANDS_INPUT + """
- <restart>: the restart point (step, state where the agent stood, what it held), then earlier saves of the same
  episode the experiment may start from instead, each with its step, the state where the agent stood, what it held,
  and where the thing of the work was next worked on after it
- <first_way>: the way the hypothesis call wrote (it may be kept, moved or dropped)
- <failed>: ways that were already run and did not come about (do not give them again, nor a repair of them that
  uses the command that failed)

List every way, each of one kind, in this order of kinds:
1. "save_holds": start from a listed save at which the condition already held where the agent stood (its line shows
   it), with the thing of the work near (the line says where it was next worked on). The do is then only the work.
2. "held": at the restart point, bring the condition about with something the agent holds there.
2b. "save_then_thing": start from a listed save at which the condition held where the agent stood but the thing of the
   work was not near (12-26: a save in light 12 with the pickaxe in hand was passed over because the stone was first
   worked on much later, and the only way given was a climb that could not be done). The do gets to such a thing
   from there while the condition keeps holding (the nearest one in that place, uncovered or reached the short way),
   then does the work.
3. "save_has": start from a listed save at which the agent held what the set-up needs and does not hold now.
4. "make": at the restart point, make what is needed from what is held, then bring the condition about.
5. "search": go where the condition holds, or get something that neither the rows nor a listed save show to be in
   reach.
Within a kind, fewer commands first, and a later save before an earlier one. When the condition is a quantity
(how bright, how high, how worn, how many), a way that brings it further along comes before one that brings it less
far, whatever its kind's place among the saves: the save where the quantity was strongest, the means that makes it
strongest. The do of each way says the value it reaches. Leave a kind out when there is no such
way. The set-up never uses up what the work needs: count it, and get more first when it would be short. Only the
condition under test is made different; the work stays as <work>.

Output, JSON only:
{"ways": [{"kind": "save_holds|held|save_then_thing|save_has|make|search", "start_step": <step of the listed save, or null for the
restart point>, "do": "<the commands of the set-up in order, then the work>", "why": "<what in the input shows this way
is open, a few words>"}]}"""


def plan(hyp: dict, work: str, commands: str, restart: str, steps: set, failed: list, events: list) -> list:
    """The ways to bring hyp's condition about, in the fixed order of kinds; [] when the answer is unusable (the
    loop then runs the way the proposal wrote). steps: the steps of the listed saves (a start_step outside is
    dropped)."""
    h = hyp["hypothesis"]
    user = tagged(hypothesis=f"situation: {h['situation']}\naction: {h['action']}\nresult: {h['result']}",
                  work=work or h["action"],  # 12-26 s69: a placeholder here was copied into the do
                  commands=commands, restart=restart, first_way=hyp["change"]["do"],
                  failed="\n".join("- " + f for f in failed) or "none")
    out = ask_json(SYSTEM, user, events, "setup_plan", max_tokens=6000)
    order = {"save_holds": 0, "held": 1, "save_then_thing": 2, "save_has": 3, "make": 4, "search": 5}
    ways = []
    for w in (out or {}).get("ways") or []:
        if not (isinstance(w, dict) and isinstance(w.get("do"), str) and w["do"].strip() and w.get("kind") in order):
            continue
        s = w.get("start_step") if isinstance(w.get("start_step"), int) and w.get("start_step") in steps else None
        if w["kind"] in ("save_holds", "save_has", "save_then_thing") and s is None:
            continue  # a way that names a save must name a listed one
        ways.append({"kind": w["kind"], "start_step": s, "do": w["do"].strip(), "why": str(w.get("why") or "")[:200]})
    ways.sort(key=lambda w: order[w["kind"]])  # the order of kinds is kept by the program, not by the answer
    return ways


READS = """A hypothesis names a condition. The agent's state is reported at every save as fields with numbers. Say whether the
condition under test can be read from one of these fields, and how.

Input:
- <situation>: the condition under test
- <fields>: the fields and their values at one save
- <set_up>: what the experiment does to bring the condition about, and the state it starts from
- <other_side>: the situation of the experiment's other side, or "-". The condition under test is what the two
  situations differ in. A condition both of them state (one that is kept the same on both sides) is not under test:
  do not give its field.

When the situation gives no number for the field ("in the light", "high up", "a fresh tool"), give the value the
set-up reaches, as <set_up> shows it (the value at the save it starts from, or the value its commands name).

Output, JSON only: {"field": "<one of the fields, or null when none carries the condition>", "side": "at_least|at_most",
"value": <number>}"""


def reads(hyp: dict, fields: dict, events: list, set_up: str = "", other: str = "") -> tuple | None:
    """12-26 (user: go back to the point that fits the hypothesis): (field, side, value) when the condition under test
    is carried by a state field, so that the program can pick, from all saves, the ones at which it held."""
    out = ask_json(READS, tagged(situation=hyp["hypothesis"]["situation"],
                                 fields=", ".join(f"{k} {v}" for k, v in fields.items()), set_up=set_up or "-",
                                 other_side=other or "-"), events, "setup_reads", max_tokens=300)
    if (isinstance(out, dict) and out.get("field") in fields and out.get("side") in ("at_least", "at_most")
            and isinstance(out.get("value"), (int, float))):
        return out["field"], out["side"], float(out["value"])
    return None
