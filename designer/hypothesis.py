"""The Designer, step 2: one hypothesis at one failure point (designer/terms.py "Hypothesis"): the situation and action
under which the agent gains the failure point's item, in the words of the log, the change the agent is given, and the
prediction (when, what) the rollouts are judged by. A retry at the same failure point gets that point's experiment
record; the gains of the item in this timeline and in earlier episodes come as <gains>. The hypothesis sentence goes to
World Knowledge with its verdict (stored under "statement").
"""
from __future__ import annotations

import json
import re

from llm_json import ask_json
from terms import COMMANDS_INPUT, KNOWLEDGE_LINES, MILESTONES_INPUT, PLAN_INPUT, tagged, terms

HEAD = """You are the Designer. You propose one hypothesis at one failure point of a failed attempt at a {domain}
task, and the experiment that tests it.

""" + terms("Episode", "Attempt", "Timeline", "Milestone", "Turn row", "Failure point", "Gain", "World Knowledge", "Restart point", "Rollout", "Window", "Hypothesis", "Change", "Prediction",
            "Experiment record") + """

Input:
- <task>: the task, one line.
""" + COMMANDS_INPUT + "\n" + MILESTONES_INPUT + """
- <failure_point>: the failure point to work on, one field per line:
    milestone: <item> <count>
    held: <how many the agent held at the timeline end>
    segment: <n>, T<first>-T<last>
- <restart>: the restart point, one line:
    step <step> (after T<turn>), window <window steps> steps, y <height>, inventory: <item> <n>, <item> <n>, ...
- <log>: the timeline the failure point is in: segment headings, turn rows and markers for episodes
  replayed from a save. One more marker shows where the restart point is:
    -- Restart point: the experiment starts here --
- <knowledge>: the World Knowledge, one entry per block (may be empty):
""" + KNOWLEDGE_LINES + """
- <record>: the experiment record of this failure point, one experiment per block (may be empty):
    hypothesis: <in this situation, doing this action leads to this result>
    change: start <...>; do <...>; stop <...>
    prediction: when <...>; what <...>
    verdict: <Refuted | Not reached | Unclear: the result followed in too few rollouts to hold>
    observed: <what the log of each rollout showed>
- <gains>: gains of the failure point's item, in this timeline and in earlier episodes, newest first,
  each with the turn rows before it, up to the previous gain (may be empty):
    == <this timeline | earlier episode of <task>> ==
    <turn rows before the gain>
    <turn row of the gain>"""

WORK = """

Write, in this order:
1. hypothesis: the situation and action under which the agent gains the failure point's item, and
   the result "gain <item>". Read <gains> first: what held at the gains (the height, what was held, the
   commands before them), and what did not hold in the turns of <log> of the failure point's segment,
   where the agent fell short of the milestone. When <gains> is empty, use <log> and your own knowledge.
   Within the window, the agent must be able to meet the situation and do the action. A hypothesis whose
   test needs longer than the window is the wrong hypothesis: pick a situation and action that come
   sooner. It must not be in <knowledge> or <record>, unless an observation there shows what is
   different; then say what is different.
2. change: start, what to do, stop, using <commands>. It brings the agent to the situation and has it do
   the action. The agent is given the change, not the hypothesis or the prediction.
3. plan: the few steps of the change only; after it the agent goes on with the task on its own.
4. prediction: when and what. If <record> has a verdict Not reached, pick a situation and action the
   agent will meet sooner.

Output:
- hypothesis: string, one sentence: in this situation, doing this action leads to this result
- situation: string, only the conditions the result depends on, in the words of the log
- action: string, the command or short sequence of commands, each as its type and main argument
- result: string. "gain <item>" with the failure point's item; or, when the work for the item passes through
  stages that the rows and what was seen show apart (the struck thing breaks; the broken thing gives the item; the
  placed thing starts to work) and the condition decides an earlier stage, that stage in the words of what is seen
  ("the struck block breaks"). The hypothesis is about the stage the failed turns did not reach: where the thing
  struck stayed in view, the stage is its breaking, not the item
- change: object with start (string, a situation, not a turn number), do (string), stop (string)
- plan: string, the few steps of the change
- prediction: object with when (string) and what (string)
- differs_from: string, the <knowledge> entry, <record> experiment or <gains> rows it draws on or revises
  and how, or "" when none

Answer with JSON only:
{{"hypothesis": "...", "situation": "...", "action": "...", "result": "...",
 "change": {{"start": "...", "do": "...", "stop": "..."}}, "plan": "...",
 "prediction": {{"when": "...", "what": "..."}}, "differs_from": "..."}}"""


# 12-28 ablation (the claim of the paper: in the unknown part of the world the kind of the condition is not known in
# advance, so the agent has to choose what to suspect). Here the kinds are fixed in advance, as in the methods that
# test by acting: the items the agent has (ADAM: an item is taken away and the step is done again) and the kind of
# action with the items it is given (XENON: another of its action kinds, another set of required items). Everything
# else of the method stays: the return to the save, the two sides, the verdict.
FIXED_KINDS = """

One more rule for this run, above every other: the condition of your hypothesis may be of two kinds only.
(a) What the agent has: an item being in its hand or inventory or not, or another item in its place.
(b) How the step is done: another kind of action or command for the same step, or other items given to that command.
A condition of any other kind is not allowed: nothing about the place or the surroundings, nothing about the time,
and no number of the state line (only what the hand holds and what the inventory holds may be named). When the
observations point to a condition of another kind, do not write it; choose the best candidate of kinds (a) and (b)."""


def propose_system(vocab, plan: bool) -> str:
    return HEAD.format(domain=vocab.name) + ("\n" + PLAN_INPUT if plan else "") + WORK.format()


def fp_lines(fp: dict) -> str:
    n, first, last = fp["segment"]
    return "\n".join([f"milestone: {fp['milestone'][0]} {fp['milestone'][1]}", f"held: {fp['held']}",
                      f"segment: {n}, " + (f"T{first}-T{last}" if first is not None else "no turns yet")])


def change_text(c) -> str:
    """The change as one line: start, do, stop."""
    return f"start {c.get('start', '')}; do {c.get('do', '')}; stop {c.get('stop', '')}" if isinstance(c, dict) else str(c)


def record_lines(record: list) -> str:
    """One block per experiment. 12-28: an experiment that carries a verdict per stage of the work ("stages",
    memory/world_knowledge.py stage_verdicts) shows it under its verdict, and the verdict line names the stage it is
    about: "verdict: Refuted" alone read as a verdict on the condition for the whole work."""
    import world_knowledge as wk

    def about(e):
        st = next((x["stage"] for x in e.get("stages") or [] if x.get("about")), "")
        return f' (for the stage "{st}" only)' if st and len(e["stages"]) > 1 else ""
    return "\n\n".join("\n".join([f"hypothesis: {e['statement']}", f"change: {change_text(e['change'])}",
                                  f"prediction: when {e['prediction']['when']}; what {e['prediction']['what']}",
                                  f"verdict: {e['verdict']}{about(e)}"]
                                 + (["by stage: " + " | ".join(wk.stage_cells(e["stages"]))] if e.get("stages") else [])
                                 + [f"observed: {e['observed']}"]) for e in record)


def propose(task: str, commands: str, milestones: str, fp: dict, restart: str, log_text: str, knowledge: str,
            record: list, plan: str | None, events: list, vocab, gains: str = "", attempts: int = 3,
            untried_on: bool = True, common_sense: bool = False, differences: str = "",
            other_side: bool = False, frames: list | None = None, tried: str = "", tested: str = "",
            stages: str = "", fixed_kinds: bool = False) -> dict | None:
    """{hypothesis {situation, action, result}, statement (the hypothesis sentence), change {start, do, stop}, plan,
    prediction {when, what}, differs_from}; `gains` the <gains> rows. An answer not as Output specifies is asked again,
    up to `attempts` calls; None if none is."""
    user = tagged(task=task, commands=commands, milestones=milestones, failure_point=fp_lines(fp), restart=restart,
                  log=log_text, knowledge=knowledge, record=record_lines(record), gains=gains, plan=plan)
    system = propose_system(vocab, bool(plan))
    system += STEPS
    if tried:  # the ways the work was already done without the result, in the failed attempt itself (from its turn rows)
        user += "\n\n" + tagged(tried=tried)
        system += TRIED
    if tested:  # what the other episodes on the same store tested or are testing for this item (memory/world_knowledge.py tested_lines)
        user += "\n\n" + tagged(tested_in_other_episodes=tested)
        system += TESTED
    if stages:  # per condition tested, here or in other episodes, the verdict for each stage of the work (world_knowledge.stage_table)
        user += "\n\n" + tagged(stages=stages)
        system += STAGES
    if differences:  # what the frames showed at the gains and not at the turns that fell short (designer/contrast.py)
        user += "\n\n" + tagged(differences=differences)
        system += DIFFERENCES + (OTHER_SIDE.format() if other_side else "")
    refuted = any(e.get("verdict") == "Refuted" for e in record)  # the prior's own guess failed here first
    left = untried(restart, log_text, record, knowledge) if untried_on and refuted and not gains.strip() else []
    if left:  # no gain to contrast: try what the failed attempt never used (problem 27)
        user += "\n\n" + tagged(untried=", ".join(left))
        system += UNTRIED
    if common_sense and refuted and not gains.strip():  # the log's own words ran out: general knowledge may name the cause
        system += COMMON_SENSE
    if fixed_kinds:  # loop.candidate_kinds == "items_actions" (12-28): the ablation row, see FIXED_KINDS
        system += FIXED_KINDS
    if frames:  # 12-24 (user): the frames the agent saw in the failure segment, not only what earlier steps wrote of them
        from observe import _img
        system += FRAMES
        content = [{"type": "text", "text": user}]
        for label, f0, f1 in frames:
            content += [{"type": "text", "text": f"{label} start"}, _img(f0)]
            if f1 is not None:
                content += [{"type": "text", "text": f"{label} end"}, _img(f1)]
        user = content
    asked_order = False
    for _ in range(attempts + 1):
        out = ask_json(system, user, events, "propose")
        if valid(out) and (not (other_side and differences) or valid_other(out.get("other_side"))):
            # 12-26 s73 (dark_wear): the weighed list held "light 0 at every turn that fell short" and the proposal
            # chose "the top face of the stone under the feet", four times in a row. The order is the program's: a
            # chosen hypothesis with no ground is not taken while a weighed candidate has one; the proposal is asked
            # once more for the candidate whose ground the observations show.
            none = lambda x: str(x or "nothing").strip().lower().rstrip(".") in ("nothing", "none", "")  # noqa: E731
            better = [w for w in (out.get("weighed") or []) if isinstance(w, dict) and not none(w.get("shown"))]
            if none(out.get("ground")) and better and not asked_order:
                asked_order = True
                note = ("\n\nYour last answer chose a hypothesis whose ground is \"nothing\" while these candidates of your own "
                        "weighed list have a ground in the observations:\n" + "\n".join(
                            f"- {w.get('condition')}: {w.get('shown')}" for w in better[:6]) +
                        "\nA candidate with a ground is tested before one without. Answer again with the hypothesis for the "
                        "one of these whose ground covers the most turns that fell short and that <record> and <tried> do "
                        "not already show as tested.")
                if isinstance(user, list):
                    user = user + [{"type": "text", "text": note}]
                else:
                    user = user + note
                events.append({"ev": "proposal_without_ground_asked_again", "chosen": str(out.get("hypothesis"))[:200]})
                continue
            return {"hypothesis": {k: out[k].strip() for k in ("situation", "action", "result")},
                    "statement": out["hypothesis"].strip(),
                    "change": {k: out["change"][k].strip() for k in ("start", "do", "stop")},
                    "plan": out["plan"], "prediction": {k: out["prediction"][k].strip() for k in ("when", "what")},
                    "differs_from": out.get("differs_from", ""), **other(out), "weighed": out.get("weighed"),
                    "other_ways": [w for w in (out.get("other_ways") or []) if isinstance(w, dict) and isinstance(w.get("do"), str) and w["do"].strip()][:4],
                    "start_step": out.get("start_step") if isinstance(out.get("start_step"), int) else None,
                    "ground": str(out.get("ground") or "nothing")[:300]}
    return None


DIFFERENCES = """

- <differences>: what differed between the gains and the turns of the failure point's segment that
  worked on the world and fell short of the milestone, one per line. A line that starts with a field
  name comes from the agent's state in all those turns: the field's values at the gains and at the turns
  that fell short did not overlap. The fields are the height, what the agent held, and the other values
  the game reports where the agent stands (light is the light level of the turn rows); a gain is read at
  the step the item came in, a turn that fell short over the steps it held attack. The other lines are what the camera frames of a sample of those turns
  showed; no field of a turn row carries these. When the item was never gained, the gains are the turns
  of the segment where the same kind of command brought another item in. A difference in the place where
  the agent acts, in the thing it acts on or in what it holds may be the condition the result depends
  on. Each difference that no experiment of <record> tested is a candidate (12-26: it is no longer the
  one the hypothesis must take; the Order rule below weighs it with the others), put in words the agent
  can act on (for a number, the side of the gap the gains lay on); a change that tests it
  first brings it about with <commands> (go where it holds, or make it hold where the agent is with what
  it holds or can make), then does the action. Lines that name the same field and the same side are one
  difference seen on several items. When the difference was seen on other items than the failure
  point's item (that item was never gained), the hypothesis may be about one of those items (the action is
  the kind of command its gains came from, the result "gain <that item>"), but only an item the agent
  still lacks for the milestones: a condition for something it already holds enough of does not get it past
  the failure point (12-26: "light at least 12 gives stick" was tested with 9 sticks held). A line that starts with "nothing to compare
  with" does not come from a comparison: the work never gave the item, and the line names something that
  was the same in the turns that fell short and that the agent could make different. It is a candidate
  like the other lines, taken in the order the Order rule below gives: the hypothesis is that with it changed the same work gives the
  failure point's item; the situation names the changed state, and the change first brings that state
  about with <commands> at the place of the work (the set-up), then does the working commands of the
  turns that fell short. The work must act on the same kind of thing as in those turns: name that thing
  in the situation and in the action as the rows and frames of those turns show it, have the change
  first get to such a thing the way <log> got there, do the set-up at that thing, and give as the
  prediction's "when" the first time the agent does the work on that thing after the set-up. Work on
  another thing says nothing about the candidate. The set-up must still hold at the moment of the work:
  have the change get to the thing first and do the set-up there, right before the work, with nothing
  in between that uses, wears, moves or removes what was set up (a tool made new is not used on anything
  else first). To get to the thing, do not repeat the log's movement and camera commands one by one:
  from another start they lead elsewhere. Say what thing to get to, as the frames show it, and use the
  command of <commands> that searched for it or worked toward it in <log>, until the thing is at the
  crosshair. An experiment of <record> whose observed line says NOT TESTED did not test its candidate:
  propose that candidate again, with a change that keeps the set-up until the work. When its observed
  line names commands of the set-up that failed for something missing, the change first gets what is
  missing with <commands> where it can be got (at the restart point or on the way), carries it to the
  thing, and only there does the set-up."""


OTHER_SIDE = """

The experiment has two sides. The first is the change above: where the condition taken from
<differences> holds, the action gives the result. When <gains> shows gains of the item the hypothesis is
about, the change's "do" repeats the working commands of those gain rows (the gain turn and the turns of
the same work just before it), started where the condition holds: those commands are known to bring the
item in there; another way of getting to the thing the action acts on may not get there within the
window. Do not copy the moves and camera turns that only led to that place in that episode; name the
place by the condition, with the value the agent can read. The other side is tested only if the
first side is supported: where the condition does not hold, the same action must not give the result;
if it gives it there too, the result does not depend on the condition. Add to the output:
- other_side: object with
  - situation: string, the situation with that one condition not holding (for a number, the side of the
    gap the turns that fell short lay on, with the value from <differences>), the rest the same
  - statement: string, one sentence: in this situation, doing this action does not lead to this result
  - change: object with start, do, stop, using <commands>: it brings the agent to where the condition
    does not hold and the thing the action acts on is of the same kind as at the gains, and has it do
    the same action there. For a number, aim at the half of the range of the turns that fell short that
    lies away from the gains, and give that range: the values next to the gap are the least certain.
    "do" also says how the agent gets there with <commands> from where the gains came (the turns of
    <log> that fell short show ways), to stay out of places where the condition holds, and to do the
    action there in at least eight turns; "stop" is after those turns
  - plan: string, the few steps of that change
  - when: string, the first time in the rollout that the agent does the action there
When the condition is not a number of the turn rows (something the agent holds, has made, has placed, or
that stands or lies near the thing it acts on; how often or how long something was used), the two sides
start at the same restart point and differ in one thing only. The first side's "do" has two parts: the
set-up, the commands that bring the condition about there, then the working commands of the action; its
"when" names what the turn rows show once the set-up is done (an inventory change, or what is then
seen). The other side's "do" is the same working commands at the same place on the same kind of thing,
without the set-up, in at least eight turns, and it says not to do the set-up. Each side is read from
the turn rows afterwards: whether the result item came into the inventory in the turns of that work.
In the JSON, after "differs_from":
 "other_side": {{"situation": "...", "statement": "...", "change": {{"start": "...", "do": "...", "stop": "..."}},
   "plan": "...", "when": "..."}}"""


FRAMES = """

After the tagged text come frames: what the agent saw at turns of the failure point's segment, each named by its
turn as in <log> ("T63 start" is the frame before the command of T63, "T63 end" the frame after it). Turns where
the work for the failure point's item was done and gave nothing come with both frames. Look at them yourself:
what stands or lies near the thing the agent acted on, what is above and around it, how bright or dark the place
is, what is absent. A condition the frames show and no turn row names may be the situation of the hypothesis, if
the agent can change it with <commands>. Ignore text overlays."""


STEPS = """

<knowledge> and <record> are read by step. For the step of the failure point's item:
- Every confirmed situation of that step stays: the situation of the hypothesis includes it and the change brings it
  about before the work, whatever else is being tested. A new hypothesis adds to what is confirmed.
- A situation that was changed alone without the result ("alone not enough" in <knowledge>, Refuted in <record>) is
  not shown to be unneeded: the step may need several things at once, and then each one alone gives nothing. Such
  situations are held together in one hypothesis when there is a reason to think the step needs both: each is a
  thing this kind of work could depend on (what feeds or drives the thing worked on, what it uses up, what must be
  at or around it, the state of the tool), or the inputs show it (what differs between the groups of <tried>, a line
  of <differences> that comes from a comparison with gains). The set-ups are each done at the thing right before
  the work. Situations whose only ground is that they were the same in all turns that fell short, and that this
  kind of work has no reason to depend on, are not put together with each other. A set already held together in an
  experiment is not tested again.
- What a candidate may be. The failed step can be wrong in its conditions or in its work, and nothing here limits
  the hypothesis to one of them. (a) The same work under a condition that did not hold (the place, the light, what
  is at or around the thing, the state of the tool). (b) Other work for the same item: another thing to act on,
  another tool in the hand, another command, other inputs than the ones the failed work used. (c) Another way to
  what the item is for: when the world does not give the item this way, what it is needed for may be reachable
  through something else the world does give. Grounds for (b) and (c) are what the log shows the world doing that
  the usual course does not expect: an item that came in from work that usually gives something else or nothing,
  work that usually gives its item and gave nothing every time, a failure message that names what is missing or
  refused, something held or seen that the task has not used. The "weighed" list below carries candidates of every
  kind the inputs give ground for, not only the lines of <differences>; when the same work gave nothing at every
  try under conditions that varied (<tried>, the ranges of the fields), kinds (b) and (c) stand higher than one more
  condition around the same work.
- Order. Each experiment is costly, so the next hypothesis is the one most worth its cost. The rules looked for are
  ones this world has and the usual knowledge of such worlds does not: "work of this kind does not usually depend
  on it" is therefore no ground to put a candidate low (12-25: light was weighed "no reason, low" and passed over;
  it was the rule). What counts is what the observations show: a candidate stands high when it is a property the
  observation itself reports (a field of the rows, something plain in the frames) whose value at the failed work is
  at an end of its range or differs from its value where other work of the agent gave its result, or when <tried>
  shows it was varied without the result (then it is not enough alone and is held together with another). A
  candidate that is only the absence of some arbitrary thing near the work stands low. Between candidates about
  equally high, the one whose set-up needs fewer commands from where the experiment starts, counted with what the
  agent holds or can make there (a state can often be brought about on the spot instead of going where it holds).
- The situation of the hypothesis names only the condition under test: what the experiment makes different from the
  failed work (and, for a set held together, each of those). What was already so at the failed work and stays so
  (what the hand holds, what the inventory has for the command, where the agent stands) is not part of it: the
  check of each rollout asks whether every part of the situation held at the work, and a part that is not under
  test only makes a good rollout count as not tested (12-25: "light above 0, holding a stone pickaxe": three
  rollouts gained the item with a torch placed, and none counted, because the hand held the torch).
- One change at a time. When a condition is under test, the work of the experiment is the work of the failed
  attempt, done the same way (the same command, given the same things); only the condition is different. When
  other work is under test (kind b or c), the work is what differs and the conditions stay as they were. The set-up must leave what that
  work needs: count what the set-up uses up against what the work uses, and when the agent would be short, the
  set-up first gets more of it (or is done another way). The work is not changed to fit the set-up (12-25: the
  only coal went into the torch and the smelt was given planks instead: two changes at once, and "light" was
  Refuted though it was the rule). A verdict that was reached with the work done differently than in the failed
  attempt (<knowledge> and <record> give the action it was tested with) says nothing about the condition with the
  original work: that pair is still open and stands as high as the condition did before.
- Graded conditions. When the condition is a quantity (how bright, how high or deep, how worn, how many, how far),
  the hypothesis does not know where the line lies. The experiment therefore brings the quantity to the strongest
  value in reach (the brightest the agent can make or a listed save shows, a new tool and not a less worn one), and
  the situation says that value ("light at least 11", the value the set-up reaches), not "above" the value of the
  failed work. If the result does not follow at the strongest value in reach, it would not at a weaker one. A Refuted
  verdict of <record> or <knowledge> reached at a weak value (12-26: "light above 2" was tested where light was 3
  and Refuted; the rule was light 10) says nothing about stronger values: the condition is still open at the
  strongest value in reach and stands as high as it did before, and it is tested there before it is left.
- Conditions in the words of the state line, without a number of your own. When a field of the state line or of
  the turn rows carries the condition or goes with it (light, can_see_sky, sky light, sun brightness, height, what
  the hand holds), the situation names that field and the direction against the turns that gave nothing ("light
  higher than at the failed turns", "can_see_sky 1", "hand wooden_pickaxe"), together with what brings it about
  ("next to a placed torch", "under the open sky by day"), not only a description of the place ("a wider open
  space", "clearly visible"). Do not write a threshold ("light at least 14"): no turn has shown where the boundary
  lies. The program takes the boundary from the turns (beyond every value at which the work gave nothing), reads at
  each turn of work whether the condition held, tells the rollout the value to keep, and writes the measured
  values into what is stored. A condition no field carries is written as before.
- Being listed in <untried> is not something the observations show: such a candidate stands low unless rows or
  frames speak for it.
- So that the order is weighed and not taken from where a line stands, the JSON starts with one more field, before
  "hypothesis": "weighed": [{"condition": "...", "shown": "what in the rows, frames or <tried> speaks for it, or 'nothing'",
  "stands": "high|medium|low", "commands": <number of commands of its set-up>}, ...], one entry for each open
  candidate (the lines of <differences> without a verdict, what <tried> and the frames suggest, sets to hold
  together). The hypothesis is the entry the Order rule puts first.
- The JSON also carries "ground": what in the rows, the frames, <tried> or a failure message speaks for the
  condition of the chosen hypothesis (the "shown" of its weighed entry), or the one word "nothing" when it is only
  something that could be changed. A condition with no ground that is Refuted is left; only conditions with a
  ground are kept as "not enough alone" and brought about together later.
- <restart> may list earlier saves of the same episode under its first line, each with its step, the state where
  the agent stood (height, light, ...) and what it held. The experiment starts at the restart point unless one of
  those saves is nearer to the set-up: the agent held there what the set-up needs and does not hold now, or stood
  where the condition under test already held. Then start from the latest such save, add "start_step": <its step>
  to the JSON, and write "start" and "do" for that save (the work for the item is then done from there, with the
  set-up). A line may end with where the thing was next worked on after that save: a save is near only when the
  thing to work on is near too. Bringing the state about again from the restart point is the choice only when no listed save is nearer.
- Ways. A condition can usually be brought about in more than one way (with something the agent holds, with
  something it can make from what it holds or from what is in reach, at another listed save, by going where it
  holds). "change" gives the way that needs the fewest commands; the JSON also carries, after "change",
  "other_ways": [{"do": "<the whole do of that way, set-up and then the same work>", "commands": <number>,
  "start_step": <the step of the listed save this way starts from, when it is not the restart point>}, ...],
  the other ways to bring the same condition about, fewest commands first ([] when there is none). When the
  experiment tests nothing because its set-up did not come about, the loop runs the next of these ways for the
  same hypothesis before anything else is proposed. A way counts its commands honestly: getting a thing
  that neither the rows nor the frames show to be in reach (an ore "nearby", a place "just outside") is a search,
  not a few commands, and stands after a way that starts from a listed save where the agent held that thing or
  stood in that state (12-25: a save 6000 steps earlier held coal in light 10; two experiments went looking for
  coal ore instead and tested nothing).
- A set-up that did not come about. When <record> shows the same condition left Unclear because its set-up did not
  hold at the work, the condition is still open, but the next experiment does not repair the same way a third
  time: after two such experiments it brings the condition about another way (another listed save, another means
  the agent holds or can make, another place), and repairs the old way only when there is no other.
- Say in differs_from which confirmed and which "alone not enough" situations the hypothesis holds together."""


TRIED = """

- <tried>: the turns of the failed attempt that did the work for the failure point's item and gave nothing, grouped
  by their command as the turn rows show it, each group with how often, and the values the turn rows report where
  the agent stood (their range over the group). Each group is evidence like an "alone not enough" line: the work
  was done that way and the result did not follow. What differs between two groups (what the command was given, where
  it was done) was therefore tried each way without the result, and no way is shown to be unneeded: the step may
  need one of them together with a condition that held in none of the groups. A hypothesis that tests a new
  condition says which way of <tried> the work is done with it, and when it gives nothing with one way, the same
  condition with another way of <tried> has not been tested yet.
  Lines that start with "experiment N" are the same turns from the rollouts of the experiments already run at this
  failure point, those that gave nothing and those that gave the item. All lines together are the table of what
  has been done: each line one combination of the way the work was done and the values where it was done. Before
  you choose, find the combinations of grounded candidates that no line covers (a way of the work that was only
  done at some values, a value that was only met with some ways). Such a combination comes before any candidate
  with no ground, and a combination a line already covers without the item is not proposed again. Among
  candidates, the one whose ground covers the most turns that fell short is tested first."""


TESTED = """

- <tested_in_other_episodes>: experiments that other episodes in this same world ran, or are running right now, for
  the failure point's item, one per block: the hypothesis, the rule the program measured for it where it has one
  (IF <field and bound> AND held = <item>: <work> <thing> -> <result> (measured: turns of work with the result out
  of all, with and without the condition; the field's range on each side)), its verdict, and what was measured. The
  world and its rules are the same there, so these count like <record>:
  - verdict "in test": another episode is testing it now. Do not propose it; its verdict will come from there.
  - verdict Refuted: the condition was brought about, the work was done and the result did not follow. Do not
    propose it again as it stands. It may come back only changed in something its block states: together with a
    second condition, with the work done another way, or at values of the field beyond those measured there.
  - verdict Supported: it is in <knowledge> already. A hypothesis for this failure point builds on it, it does not
    repeat it.
  - verdict Unclear or Not reached, or marked "not tested": the candidate is still open; "measured" says why the
    experiment did not decide it, and a new experiment on it avoids that.
  A block may carry a line "by stage": the same experiment read once for every stage of the work. Its verdict then
  holds for the one stage named beside it, and the other stages are read from that line (see <stages>).
  A rule line may end with "also differed: <field> <range> with, <range> without": that field was different on the
  two sides though the hypothesis did not name it; and with "NOT SEPARATED: ... changed together": the result may
  follow from any one of the things named or from all of them. Such a rule is not yet a statement about one of
  them: a hypothesis that changes one alone, the others kept as on the side without the set-up, is a candidate."""


STAGES = """

- <stages>: the work for the item goes through stages in order (the work is done on the thing; then what the records
  show of the thing; last, the item comes in), and a later stage can only be seen once the one before it was reached.
  Each experiment was read once per stage from its own turns of work. One line per condition tested, in <record> or
  in another episode of this world, with a cell per stage: the verdict and "k of n" (n: the turns that reached the
  stage before, k: those of them that reached this one), with the set-up and without it.
  - A verdict holds for its stage alone. A condition Refuted for one stage is not refuted for the stages after it,
    and a condition Supported for one stage does not give the stages after it.
  - A cell "STILL OPEN, not tested" is a candidate that no experiment has decided: under that condition the stage
    before was never reached, so nothing was seen of this one. The line under it says which stage stood in the way
    and under which conditions that stage was reached. The hypothesis for it holds those conditions together with
    this one, so that the stage before is reached and this stage shows; when no condition is known to reach the
    stage before, the hypothesis is about that stage first.
  - The result of the hypothesis is the stage it is about, in the words of its cell. A condition is not proposed
    again for a stage whose cell is Supported or Refuted; it may be proposed for a stage whose cell is open."""


UNTRIED = """

- <untried>: items held at the restart point that no turn of <log> held or commanded and no experiment
  of <record> used. With <gains> empty and a Refuted hypothesis in <record>, the ways of doing the
  action in <log> and <record> already failed, so the
  missing cause is more likely a condition that never changed there. The situation must include a
  condition brought about with one item of <untried> near the object the action acts on, and the change
  brings it about first."""


COMMON_SENSE = """

With <gains> empty and a Refuted hypothesis in <record>, the actions of <log> and <record> already failed
under the conditions the log shows. Ask what a person would expect the result to depend on besides the
action, from general knowledge of how such things work (a property of the object, of what the agent
holds or uses, of the surroundings), and test that. The situation may then name a condition the log
never shows, if the agent can bring it about within the window with <commands> and what it holds or can
make from it."""


def untried(restart: str, log_text: str, record: list, knowledge: str = "") -> list:
    """Items of the restart line's inventory that no turn row held or commanded and that no experiment's change and no
    World Knowledge entry names (an item counts as named with "_" read as a space too)."""
    m = re.search(r"inventory: (.*)", restart)
    held = [x.rsplit(" ", 1)[0].strip() for x in m.group(1).split(",")] if m else []
    rows = [l.split(" | ") for l in log_text.splitlines() if re.match(r"T\d", l)]
    used = " ".join([" ".join(r[3:5]) for r in rows if len(r) > 4] + [change_text(e["change"]) + " " + e["statement"]
                                                                     for e in record] + [knowledge]).replace("_", " ")
    return [h for h in held if h and not re.search(rf"\b{re.escape(h.replace('_', ' '))}\b", used, re.I)]


def valid(out) -> bool:
    """The answer as Output specifies it: non-empty strings, change and prediction objects with all their fields."""
    def strs(d, keys):
        return isinstance(d, dict) and all(isinstance(d.get(k), str) and d[k].strip() for k in keys)
    return (strs(out, ("hypothesis", "situation", "action", "result")) and isinstance(out.get("plan"), str)
            and isinstance(out.get("differs_from", ""), str) and strs(out.get("change"), ("start", "do", "stop"))
            and strs(out.get("prediction"), ("when", "what")))


def valid_other(o) -> bool:
    """The other side as OTHER_SIDE specifies it."""
    def strs(d, keys):
        return isinstance(d, dict) and all(isinstance(d.get(k), str) and d[k].strip() for k in keys)
    return strs(o, ("situation", "statement", "plan", "when")) and strs(o.get("change"), ("start", "do", "stop"))


def other(out: dict) -> dict:
    """{"other_side": {...}} of an answer that has a valid one, else {}."""
    o = out.get("other_side")
    if not valid_other(o):
        return {}
    return {"other_side": {**{k: o[k].strip() for k in ("situation", "statement", "plan", "when")},
                           "change": {k: o["change"][k].strip() for k in ("start", "do", "stop")}}}


CHECK = """You are the Designer. You check one hypothesis against the log it was drawn from, before it is tested.

Input:
- <hypothesis>: the hypothesis as JSON: statement, situation, action, result, change, plan, prediction.
- <log>: the turn rows of the failed attempt.
- <gains>: turn rows before gains of the item in other episodes (may be empty).

Write, in this order:
1. contradicting: the turns of <log> where the situation held and the action was done, and the result did
   not follow. Read every row, its changes included. Judge whether the action was done by its effect in
   the row (what changed, what was seen), not by the exact keys, their order or the command type: a turn
   that did the same thing to the same object counts, however it was commanded.
2. If there are any: the situation misses a condition. Find a value that held in <gains> before the gains
   and did not hold in those turns; any field of the rows, the commands done earlier, what the changes
   report. Revise the hypothesis so its situation includes it, and change, plan and prediction to match.
   If there are none, keep the hypothesis as it is.
3. Then, whether or not there were any, keep in the situation only what the result depends on: a value
   that also held in the turns of <log>, where the result never followed, does not explain it; leave it
   out of the situation, change, plan and prediction.
4. Write each condition of the situation relative to the object the action acts on (where it is, how
   near, what it touches), not relative to the agent's start or the place of the log, so the
   situation can be met wherever that object is.
5. The change must bring the agent to the situation: its "do" first brings about, with the commands the
   log shows, each condition of the situation that does not hold at the restart point, then does the
   action. A condition left to chance makes the rollouts miss the situation.

Answer with JSON only, the hypothesis fields revised or kept:
{{"contradicting": ["T<n>: <why the situation and action held and the result did not>", ...],
 "missing_condition": "<the value, or \\"\\">",
 "hypothesis": "...", "situation": "...", "action": "...", "result": "...",
 "change": {{"start": "...", "do": "...", "stop": "..."}}, "plan": "...",
 "prediction": {{"when": "...", "what": "..."}}, "differs_from": "..."}}"""


CHECK_DIFFERENCES = """

- <differences>: what differed between the gains and the turns of <log> that fell short: a field of the
  turn rows whose values did not overlap over all those turns, or what the camera frames of a sample of
  them showed. A condition of the situation taken from it did not hold in those turns, though no single
  row may say so: keep it in step 3, and in step 1 count a turn as contradicting only if the condition
  held there."""


CHECK_OTHER_SIDE = """

<hypothesis> also has other_side: the second side of the experiment, the same action where the condition
taken from <differences> does not hold (its situation, statement, change, plan and when). Its change
must bring the agent to where that condition does not hold, to a thing of the same kind as at the gains,
and must keep it out of places where the condition holds. When <gains> shows gains of the hypothesis'
item, the first side's "do" repeats the commands of those gain rows, starting where the rows before them
show the condition. Return other_side after "differs_from", revised to match the revised situation or
kept:
 "other_side": {{"situation": "...", "statement": "...", "change": {{"start": "...", "do": "...", "stop": "..."}},
   "plan": "...", "when": "..."}}"""


def check(hyp: dict, log_text: str, gains: str, events: list, attempts: int = 2, differences: str = "",
          other_side: bool = False) -> dict:
    """The hypothesis checked against the turns of the log that met its situation and action without its result,
    revised when there are such turns; `hyp` itself when the answer is unusable. Adds "contradicting" and
    "missing_condition"."""
    two = bool(other_side and differences and hyp.get("other_side"))
    h = {"statement": hyp["statement"], **hyp["hypothesis"], "change": hyp["change"], "plan": hyp["plan"],
         "prediction": hyp["prediction"], **({"other_side": hyp["other_side"]} if two else {})}
    user = tagged(hypothesis=json.dumps(h, ensure_ascii=False), log=log_text, gains=gains)
    system = CHECK.format()
    if differences:
        user += "\n\n" + tagged(differences=differences)
        system += CHECK_DIFFERENCES + (CHECK_OTHER_SIDE.format() if two else "")
    for _ in range(attempts):
        out = ask_json(system, user, events, "check")
        if valid(out) and (not two or valid_other(out.get("other_side"))):
            return {"hypothesis": {k: out[k].strip() for k in ("situation", "action", "result")},
                    "statement": out["hypothesis"].strip(),
                    "change": {k: out["change"][k].strip() for k in ("start", "do", "stop")},
                    "plan": out["plan"], "prediction": {k: out["prediction"][k].strip() for k in ("when", "what")},
                    "differs_from": out.get("differs_from", ""), "contradicting": out.get("contradicting", []),
                    "missing_condition": out.get("missing_condition", ""), "before_check": hyp["statement"],
                    **other(out)}
    return hyp
