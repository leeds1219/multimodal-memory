"""What a domain provides to the method (the Designer and the learning-from-failure loop, experiments/ours_loop.py).

The method never reads a domain's files or runs its episodes itself; it calls these. A new domain is a folder
domains/<name>/ with a module domain.py whose DOMAIN is an instance of a Domain subclass, plus whatever that domain
needs (its world, its Executor agent, its log reader). Select it with MM_DOMAIN=<name> (paths.py puts its folders on
the import path) and `--domain <name>` where a script takes one.

An episode is a folder. Whatever is inside is the domain's business; the method only gets:
  result(ep)                 {"task", "seed", "instruction", "success", "steps", "horizon_steps"}
  turns(ep, until)           one dict per agent turn that started before clock `until`: {"turn", "t0", "t1", "cmd",
                             "thought", "outcome", "effect"}; t0/t1 = the domain's clock (e.g. game steps)
  commands()                 the commands the agent can send, as its prompt describes them
  log(parts, milestones, markers)
                             the log the Designer reads (designer/terms.py LOG_LAYOUT): parts [(episode, until, marker)]
                             of a timeline, grouped by segment when milestones are given, markers {turn: [lines]}
  checkpoints(ep)            the clocks of ep's saves
  save_before(ep, turn)      (save, clock) of the last save at or before the start of `turn`; ("", 0) when the turn
                             comes before the first save; None when `turn` is not a turn of ep
  state_line(ep, clock, window)
                             the restart point as the Designer is told it (clock, window, state)
  plan(ep)                   the agent's initial plan in ep, or None (planning off)
  progress(parts, milestones) where a timeline stands at its first milestone never held: the milestone, how many of its
                             item are held at the end, the segment it ends in, the turn the item was last gained in
  gains(ep, item, until)     ep's turns that gained one more of `item`, each as (log line before, log line)
  count_at(ep, clock, item)  how many of `item` the agent held at `clock` of ep
  run_episode(...)           play one episode (see Domain.run_episode)
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Vocabulary:
    """The domain's words in the Designer's prompts (designer/*.py)."""
    name: str  # "a <name> task", "a <name> agent", "in <name>"


class Domain:
    name = "base"
    vocabulary: Vocabulary
    env_label = ""  # "env" field of the LLM call context (ledger, call logs)

    def result(self, ep: Path) -> dict:
        raise NotImplementedError

    def turns(self, ep: Path, until: int | None = None) -> list[dict]:
        raise NotImplementedError

    def commands(self) -> str:
        raise NotImplementedError

    def log(self, parts: list, milestones: list | None = None, markers: dict | None = None) -> str:
        raise NotImplementedError

    def milestones_reached(self, parts: list, milestones: list) -> int:
        """How far the parts (as in log) got: 1 + the order of the furthest milestone reached, 0 when none."""
        raise NotImplementedError

    def milestone_held(self, ep: Path, from_turn: int, milestone: tuple) -> bool:
        """Whether, at the end of turn `from_turn` of ep or a later one, the agent held the milestone (item, count)."""
        raise NotImplementedError

    def checkpoints(self, ep: Path) -> list[int]:
        raise NotImplementedError

    def save_before(self, ep: Path, turn: int) -> tuple[str | Path, int] | None:
        raise NotImplementedError

    def state_line(self, ep: Path, clock: int, window: int) -> str:
        raise NotImplementedError

    def plan(self, ep: Path) -> str | None:
        """The sub-goals the agent wrote before its first turn in ep, one per line, or None when it did not plan."""
        return None

    def progress(self, parts: list, milestones: list) -> dict | None:
        """At the first milestone the parts (as in log) never held: {"milestone", "held" (its item's count at the end),
        "segment" (number, first turn, last turn), "before" ((part index, clock) the previous milestone was first
        held at; None for the first milestone)}; None when all were held."""
        raise NotImplementedError

    def gains(self, ep: Path, item: str, until: int | None = None, before: int = 1) -> list:
        """The turns of ep before `until` that gained one more of `item`: per gain a tuple of the log lines of up to
        `before` turns before it and its own line."""
        raise NotImplementedError

    def count_at(self, ep: Path, clock: int, item: str) -> int:
        """How many of `item` the agent held at `clock` of ep."""
        raise NotImplementedError

    def settle(self, ep: Path) -> None:
        """Make the results of an episode a killed run left elsewhere (e.g. on a scratch disk) a plain folder at ep."""

    def item_vocabulary(self) -> set | None:
        """The item ids the environment API reports (its observation), as the log writes them; None: not known."""
        return None

    def turn_frames(self, ep: Path) -> dict:
        """{turn: (frame at its start, frame at its end)} for the turns of ep with both frames; {}: none recorded."""
        return {}

    def action_rows(self, ep: Path) -> dict:
        """{turn: its row without the agent's thought}: what the agent did and what the environment reported."""
        return {}

    def use_seen(self, version: str) -> None:
        """Read and write the observe answers of this observe version (its prompt), so a new prompt looks again."""

    def save_seen(self, ep: Path, seen: dict) -> None:
        """Keep {turn: {"disappeared", "appeared"}} (designer/observe.py) with ep; its log rows show them."""

    def seen(self, ep: Path) -> dict:
        return {}

    def asks_for(self, turn: dict) -> str | None:
        """The item a turn's command asked for by name, when the command is one that makes or fetches a named item
        itself (the turn is then work for that item, with no judge); None for every other command."""
        return None

    def works_on(self, turn: dict) -> str:
        """For a turn with asks_for: the thing in the world its command does the work on, in words; "" if unknown."""
        return ""

    def work_stages(self, item: str, turn: dict | None = None) -> list:
        """12-28: the stages a piece of work for `item` goes through, in order, as names (the first: the work was
        done at all; the last: the item came in), for the kind of work of `turn` (the work the hand does when None).
        [] where the domain names none: an experiment then has one verdict, as before."""
        return []

    def turn_stages(self, ep: Path, item: str) -> dict | None:
        """{turn: the names of work_stages the turn reached}, for every turn of the episode that did work; None where
        the episode's records do not show every stage."""
        return None

    def describes_held(self, field: str) -> bool:
        """The field of the turn rows is a property of the kind of thing held, the same for every piece of that kind:
        it differs whenever what is held differs and is no difference of its own."""
        return False

    def task_target(self, task: str) -> tuple | None:
        """(item, count) the task's success check asks for, from the environment's task spec; None: not known."""
        return None

    def llm_config(self, opts: dict) -> str:
        """The LLM config file (configs/llm_*.yaml) the domain's episodes run with."""
        raise NotImplementedError

    def run_episode(self, task: str, seed: int, ep: Path, start_save: str | Path, extras_file: Path,
                    opts: dict) -> dict:
        """Play `task` in the world of `seed` into the new folder `ep`, from `start_save` ("" = from the beginning).
        `extras_file` (JSON: {"hypothesis", "knowledge", "from_start"}) is what the method adds to the agent
        (executor/extras.py). `opts`: the loop's run options (domain-specific ones such as world rules, plus gpu/port,
        mock, save_every and max_steps: the episode ends that many clock units after its start). Returns at least
        {"status", "success", "steps"}; status "finished" or "anomaly" = the episode counts, anything else = crashed,
        and the loop retries it."""
        raise NotImplementedError
