"""The terms the Designer's prompts use, each sentence written once (the "Prompt Definitions" doc, word for word).
Every prompt assembles its "Terms used below" from these, so a term means the same in every prompt. {rollouts},
{window_steps} and {stall_steps} are filled from configs/hyperparams.yaml.
"""
from __future__ import annotations

from hyperparams import HP

TERMS = {  # each term as the prompts list it, line breaks included
    'Episode': """\
- Episode: one play of the game, from its start or from a save to its end.""",
    'Attempt': """\
- Attempt: everything done on one task: its first episode and every experiment episode replayed from it.""",
    'Timeline': """\
- Timeline: one path through an attempt from step 0: an episode up to a save, then the episode replayed
  from that save, and so on; each step appears once.""",
    'Milestone': """\
- Milestone: holding, for the first time, a count of an item the task needs, or of a tool for one; the
  count is how many the step that uses the item needs at once.""",
    'Turn row': """\
- Turn row: one command of the agent: its steps, height, the item in hand, command, how it ended (with the
  game's message when it failed), changes, and the agent's whole thought.""",
    'Segment': """\
- Segment: the turns from one milestone to the next; the last segment ends where the timeline ends.""",
    'Failure point': """\
- Failure point: the first milestone of the timeline the agent never held, with how many of its item it
  held at the timeline end. Code finds it.""",
    'Gain': """\
- Gain: a turn whose changes show one more of an item in the inventory.""",
    'Rollout': """\
- Rollout: one play from the restart point with the change. Each hypothesis gets {rollouts} rollouts from
  the same restart point, taken as independent trials.""",
    'World Knowledge': """\
- World Knowledge: what experiments in any attempt found out about this world, as summaries only: each
  hypothesis that was Supported (it holds) or Refuted (it does not hold), with its verdict, its frequency
  (the result followed in k of its n rollouts) and no log. Hypotheses Not reached or Unclear are not in it. The
  agent is given the Supported ones.""",
    'Restart point': """\
- Restart point: the last save before the agent held the milestone before the failure point, the end of
  the previous segment; for the first milestone, the start of the timeline. The experiment plays on from
  there, and everything after it is played again.""",
    'Window': """\
- Window: the first {window_steps} steps after the restart point, or fewer if the episode ends first. A
  rollout ends once the result follows its occurrence, or at the end of the window. The continuation, which goes on with the timeline from a rollout, plays on
  to the end, or until {stall_steps} steps pass without a new milestone.""",
    'Hypothesis': """\
- Hypothesis: a rule of this world in three parts, each written in the words the log uses and true
  beyond this attempt.
  situation: only the conditions the result depends on, each one turn rows can show: what the
  inventory holds, what is held or placed, the height, how the last command ended. An amount is written
  by what it is enough or short for, not as this attempt's number. The agent must be able to bring the
  situation about with its commands within the window; a situation it can only wait for by chance does
  not count.
  action: a command, or a short sequence of commands, from the commands list, written short: the
  command's type and its main argument, not its full form.
  result: a gain of the failure point's item within the window, written "gain <item>".
  The result may depend on chance.
  The rule says the result can follow when the agent does the action while the situation holds; how
  often is measured by the rollouts. No turn numbers, steps, positions or anything only this attempt
  had; a number only when the rule is about that number. Each part must read true, word for word, in
  another attempt that meets the situation. If Supported, it becomes World Knowledge.""",
    'Change': """\
- Change: what the agent does to test the hypothesis, with its commands: when it starts (a situation,
  not a turn number), what it does, and when it stops. It brings the agent to the situation and has it
  do the action.""",
    'Prediction': """\
- Prediction: what the log will show if the hypothesis is right.
  When: in each rollout, the first time within the window that the agent does the action while the
  situation holds.
  What: whether the agent holds the failure point's milestone after the action, by the end of the
  window. It must be the game's response, never only that the agent did the action.""",
    'Experiment record': """\
- Experiment record: every experiment at one failure point: its hypothesis, change, prediction, verdict
  (Supported, Refuted, Unclear or Not reached), frequency, and what the log of each rollout showed.""",
    'Occurrence': """\
- Occurrence: the first time in a rollout that the agent does the action while the situation holds. It
  is marked with whether the result followed: code checks whether the agent held the failure point's
  milestone at the occurrence or after it, within the window.""",
}

# The layouts of the inputs, shared by the prompts that get them.
TURN_ROW_LAYOUT = """\
    T<turn> | <first step>-<last step> | y <start>-><end> | hand <item>; light <level> | <command> | <how it ended> | <changes> | thought: "<the whole thought>"
  <hand> is the item in the main hand ("hand <first>-><last>" when it changed during the turn, "air" for an
  empty hand); <light> is the light level the game reports where the agent stands, 0 (dark) to 15 ("light
  <first>-><last>" when the turn ended at another level than it began; left out in episodes recorded without
  it); <how it ended> is "done" or "failed: <the game's message>"; <changes> lists inventory changes as
  "inv <item> +<n>, <item> -<n>" and other changes (deaths, movement), and, when the camera frames were looked
  at, "seen: <what> disappeared, <what> appeared" between the turn's first and last frame. Turns in a row where nothing
  changed are one line:
    T<first>-T<last> | <first step>-<last step> | y <start>-><end> | hand <item>; light <level> | <n> turns of <command type>, e.g. <one command> | nothing changed"""
THOUGHT_NOTE = """\
  The thought says what the agent expected the command to do; how it ended and the changes say what the
  game did."""
COMMANDS_INPUT = """\
- <commands>: the commands the agent can send, one per entry:
    <command form>   <what it is described to do>
  This is what the agent knew about its commands; the game may not do exactly this."""
MILESTONES_INPUT = """\
- <milestones>: the milestones of the task, one per line, in order:
    <n>. <item> <count>: <what it is for>"""
TIMELINE_LOG = """\
- <log>: one timeline of this attempt, grouped by segment, with three kinds of lines.
  A segment heading:
    == Segment <n>: T<first>-T<last>, steps <first>-<last> (<count> steps), ended with milestone <item> <count> ==
    (the last segment says "ended at the timeline end" when its milestone never came)
  A turn row:
""" + TURN_ROW_LAYOUT + """
  A marker, where the timeline goes on in an episode replayed from a save:
    -- Step <step>: replayed from a save. Failure point tried: <item> <count>, <held> held. Change given to the agent from here: "<change>". Verdict: <verdict> --
""" + THOUGHT_NOTE
KNOWLEDGE_LINES = """\
    step: <the result, "gain <item>">
      confirmed: <situation> | action: <action> (<k> of <n> rollouts; from <experiments>)
      alone not enough: <situation> | action: <action> (<k> of <n> rollouts; from <experiments>)
  One block per step, blocks separated by a blank line. A confirmed line: with that situation held, the action
  gave the result. An "alone not enough" line: an experiment changed that one thing and the result did not
  follow; the step may still need it together with something else.
  A line may give its content as a rule the program measured, in place of "<situation> | action: <action>":
  IF <field> >= or <= <bound> AND held = <item>: <work> <thing worked on> -> <result> (measured: turns of work with
  the result out of all turns of work, with and without the condition; the field's range on each side); not on:
  <things the same rule was tested on and did not hold for> | also in the tested situation: <the rest, as text>."""
PLAN_INPUT = """\
- <plan>: the sub-goals the agent wrote before its first turn, one per line, in order:
    <n>. have <count> <item>"""


def fill(text: str) -> str:
    for k in ("rollouts", "window_steps", "stall_steps"):
        text = text.replace("{" + k + "}", str(HP["loop"][k]))
    return text


def term(name: str) -> str:
    """One term as the prompts list it ("- Name: definition", the doc's line breaks), placeholders filled."""
    return fill(TERMS[name])


def terms(*names: str) -> str:
    return "Terms used below:\n" + "\n".join(term(n) for n in names)


def tagged(**parts) -> str:
    """The user message: each input between its tags, in the order given; None parts are left out."""
    return "\n\n".join(f"<{k}>\n{v}\n</{k}>" for k, v in parts.items() if v is not None)
