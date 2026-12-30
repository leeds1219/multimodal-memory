"""Ours (EXPERIMENTS.md 6): the learning-from-failure loop. The terms are designer/terms.py's; the hyperparameters
come from configs/hyperparams.yaml (loop.*) only.

For each failed episode (run with saves, `experiments/run.py --method baseline --world nolava --save 600`), one
attempt:
  0. Milestones: the Designer decides the task's milestones from the first episode's log and the World Knowledge
     (designer/milestones.py); again whenever World Knowledge grows. Code cuts every log into segments at them.
  1. Failure point: code takes the first milestone the current timeline never held and how many of its item it held
     at the end (designer/terms.py "Failure point"); the restart point is the last save before the previous milestone
     was first held (the start of the timeline for the first milestone).
  2. Hypothesis: at the failure point, the Designer proposes the situation and action under which the agent gains
     the item (result "gain <item>"), the change and the prediction (designer/hypothesis.py), seeing the point's
     experiment record and <gains>: the item's gains in this timeline, then, with --success-pool, in the pool's
     episodes outside it, newest first (loop.gain_rows in all, loop.gains_per_episode per episode).
  3. Rollouts: loop.rollouts episodes from the restart point, loop.parallel_rollouts at a time (each on its own port,
     the same GPU), each ending loop.window_steps after it; the agent gets the change and the Supported World
     Knowledge (executor/extras.py), never the hypothesis or the prediction.
  4. Occurrence: the Designer marks, in each rollout, the first time the agent did A while S held and whether R
     followed (designer/judge.py); code checks whether the milestone was held at the occurrence or after it and counts the
     verdict (Supported if R followed in at least one rollout, Refuted
     if occurrences came and R never followed, Not reached if none came) and the frequency k/n. Supported and
     Refuted go to World Knowledge (memory/world_knowledge.py, <runs>/memory/wk_<store>.json); every experiment goes
     to the failure point's experiment record (one per milestone, kept across timelines).
  5. Supported: the timeline goes on with a rollout where R followed (the one furthest along the milestones at its
     last save; fewer steps on a tie), up to its last save, then a continuation
     episode from that save, whose agent is also given the hypothesis just Supported. It plays to the episode end,
     or stops once loop.stall_steps have passed without a new milestone; the failure point is taken again in the
     new timeline, with loop.tries_per_failure_point tries again.
  Ends on task success, after loop.max_experiments hypotheses, when every milestone was held, or after
  loop.tries_per_failure_point hypotheses at one failure point of one timeline without support.
  A rollout is judged at every world save while it plays and ends at the next turn once its occurrence shows.
Everything about the environment goes through the domain (domains/base.py; --domain, default minecraft). --world is
Minecraft's run option.

    python experiments/ours_loop.py --name pl1 --episodes eps.txt --world nolava --gpu 0 --port 28300 --store pl1
        [--plan] [--success-pool pool.txt]
eps.txt: one failed episode dir per line (from results/baseline/nolava_save600/). pool.txt: episode dirs of the run,
one per line; the loop appends its own rollouts and continuations to it (experiments/phase1.py). Output:
<runs>/results/ours_loop/<name>/<task>_<seed>/ (loop.json, system2.jsonl, e<k>_r<i>/ rollouts, e<k>_cont/).
"""
from __future__ import annotations

import argparse
import json
import os
import queue
import re
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPRO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPRO))
import paths  # noqa: E402,F401

import domains  # noqa: E402
import hypothesis  # noqa: E402
import observe  # noqa: E402
import contrast  # noqa: E402
import abstract  # noqa: E402
import judge  # noqa: E402
import milestones  # noqa: E402
import world_knowledge as wk  # noqa: E402
from extras import change_text  # noqa: E402
from hyperparams import HP  # noqa: E402
from llm_context import write_ctx  # noqa: E402
from paths import RESULTS, RUN_DATA  # noqa: E402

L = HP["loop"]


def log(msg: str) -> None:
    print(time.strftime("%m-%d %H:%M:%S"), msg, flush=True)


STAGE_EFFECT = "the thing worked on gives way"  # the effect of every experiment whose result is that stage, in one spelling


def read_work(dom, sides: dict, ref_kinds=None) -> dict:
    """What the turn rows say about the turns of work of an experiment, per side. sides: {"with": [(episode, turns
    of work, the turns among them at which the result came)], "without": [...]}. Returns per side {"n": turns, "hits":
    turns with the result, "actions": Counter of the kind of work (Domain.kind), "held": Counter of what the hand held,
    "objects": Counter of the kinds of block broken (where the game counts them per kind; with ref_kinds, only those
    kinds), "commands": Counter of the helper commands, "values": {field: [lo, hi]} for every numeric field of the rows}.
    held and objects are counted at the turns with the result when the side has any, else at all its turns; held
    only at turns whose work the hand did (a helper command says what it uses in its own arguments)."""
    out = {}
    for side, eps in sides.items():
        d = {"n": 0, "hits": 0, "actions": Counter(), "held": Counter(), "objects": Counter(), "commands": Counter(), "values": {}}
        rows = []  # (turn dict, its values, kinds broken in it, result came)
        for ep, turns, hit in eps:
            ep = Path(ep)
            if not turns or not (ep / "vlm" / "turns.jsonl").exists():
                continue
            ts, vals = {t["turn"]: t for t in dom.turns(ep)}, dom.row_values(ep)
            bk = dom.broke_kinds(ep) if hasattr(dom, "broke_kinds") else None
            for n in sorted(set(turns)):
                if n in ts:
                    v_, k_ = vals.get(n) or {}, (bk or {}).get(n) or {}
                    if n in set(hit) and bk and ref_kinds and not (set(k_) & set(ref_kinds)):
                        # 12-29: the item can reach the record a turn before or after the turn that broke the thing
                        # (the agent has walked on: a gain "at light 0"). The state is read at the turn that broke it.
                        m = next((m for m in (n - 1, n + 1) if set(bk.get(m) or {}) & set(ref_kinds) and m in vals), None)
                        if m is not None:
                            v_, k_ = vals[m], bk[m]
                    rows.append((ts[n], v_, k_, n in set(hit)))
        d["n"], d["hits"] = len(rows), sum(1 for r in rows if r[3])
        for t, v, kinds, got in rows:
            d["actions"][dom.kind(t)] += 1
            if t["cmd"].get("type") not in ("keys", "steve"):
                d["commands"][" ".join(f"{a}={b}" for a, b in sorted(t["cmd"].items()) if a not in ("type", "n"))] += 1
            for f, x in v.items():
                # 12-29: at the turns with the result when the side has any (as held and objects below): the side with
                # the set-up also has turns of work before the set-up held, and "light 0 to 13 with" gave "light >= 0"
                if isinstance(x, (int, float)) and not isinstance(x, bool) and (got or not d["hits"]):
                    lo, hi = d["values"].get(f, [x, x])
                    d["values"][f] = [min(lo, x), max(hi, x)]
            if got or not d["hits"]:
                if v.get("held") and t["cmd"].get("type") in ("keys", "steve"):
                    d["held"][str(v["held"])] += 1
                for kind in kinds:
                    if not ref_kinds or kind in ref_kinds:
                        d["objects"][kind] += 1
        out[side] = d
    return out


def broke_then_gave(dom, ep, min_failed: int, only=None) -> tuple | None:
    """12-29: work done by hand, in an episode that succeeded. (item, failed turns, step of the gain) for the kind of
    thing that was broken and left nothing in at least min_failed turns before a turn broke it and its item came, or
    None. The helper commands name their item; breaking does not, so which item a kind gives is read from the
    episode itself: the item that came in turns that broke the kind and in few others (an item taken up late from
    another block comes in many turns that did not break the kind). Only turns of hand work count (a helper command
    breaks the table it put down). Three iron episodes of dark_worn_ore succeeded after 1, 3 and 5 ore blocks had
    broken and left nothing, and the loop said "nothing to learn from". Among several such kinds, the one with the
    largest share of its broken turns that left nothing."""
    bk = dom.broke_kinds(ep) if hasattr(dom, "broke_kinds") else None
    if not bk:
        return None
    turns = [t for t in dom.turns(ep) if not dom.asks_for(t)]  # a helper command that names its item breaks the table it put down
    hand = lambda t: t["cmd"].get("type") in ("keys", "steve")  # noqa: E731
    both, came = Counter(), Counter()
    for i, t in enumerate(turns):
        g = dom.turn_gains(t)
        for it in g:
            came[it] += 1
            ks = set()
            for x in range(max(0, i - 1), min(len(turns), i + 2)):
                ks |= set(bk.get(turns[x]["turn"]) or {})
            for k in ks:
                both[k, it] += 1
    gives = {}
    for (k, it), n in both.items():
        sc = (n * n / came[it], n)  # often with the kind, and seldom without it
        if 2 * n >= came[it] and sc > gives.get(k, ((0, 0), None))[0]:
            gives[k] = (sc, it)
    failed, total, lost, first = Counter(), Counter(), Counter(), {}
    # 12-29: the game's count of what broke reaches the record up to a turn after the item does (o1_iron_10 of
    # dark_worn_ore2: the item in T282, "iron_ore broken" in T283), so the item counts for a turn that broke the kind
    # when it came in that turn or in the one before or after it; an item that came with no such turn near it was
    # lying there from an earlier turn, which therefore did not leave nothing.
    G = [dom.turn_gains(t) for t in turns]
    B = [bk.get(t["turn"]) or {} for t in turns]
    item_of = {v[1]: k for k, v in gives.items()}
    near = lambda i, f: any(f(x) for x in range(max(0, i - 1), min(len(turns), i + 2)))  # noqa: E731
    for i, t in enumerate(turns):
        for it, n in G[i].items():
            k = item_of.get(it)
            if k and not near(i, lambda x: k in B[x]):
                failed[k] = max(0, failed[k] - n)
                lost[k] = max(0, lost[k] - n)
        for k in B[i]:
            if k not in gives:
                continue
            it = gives[k][1]
            total[k] += 1
            if near(i, lambda x: it in G[x]):
                if failed[k] >= min_failed and k not in first:
                    first[k] = (it, failed[k], t["t0"])
                failed[k] = 0
            elif hand(t):
                failed[k] += 1
                lost[k] += 1
    # 12-29: and only a kind that left nothing in a good share of the turns that broke it over the episode: two
    # stone blocks whose item was taken up late opened loops on cobblestone (2 and 4 turns of dozens)
    first = {k: v for k, v in first.items() if lost[k] >= L.get("hard_won_share", 0.3) * total[k]}
    if only is not None:  # only the task's milestones (grass leaves seeds now and then; a torch is taken down again)
        first = {k: v for k, v in first.items() if v[0] in only}
    if not first:
        return None
    k = max(first, key=lambda k_: (lost[k_] / total[k_], -first[k_][2]))
    return first[k]


def _broke_rows(dom, ep):
    bk = dom.broke_kinds(ep) if hasattr(dom, "broke_kinds") else None
    if not bk:
        return None
    turns = [t for t in dom.turns(ep) if not dom.asks_for(t)]
    return turns, [dom.turn_gains(t) for t in turns], [bk.get(t["turn"]) or {} for t in turns]


def broke_split(dom, eps: list, item: str) -> dict:
    """12-29: the agent's own record, for an item that comes from breaking something: {episode: {"kind", "gave":
    [turn], "lost": [turn]}} - the turns of each episode that broke the kind that gives the item, parted by whether
    the item came (in that turn or the one before or after it: see broke_then_gave). Which kind gives the item is
    read over all the episodes together (in one episode a torch taken down in the turn the item came ties with the
    ore). The order of the turns plays no part: work that gave the item first and nothing later is read like work
    that gave nothing first (o1_iron_10 of dark_worn_ore2: 16 ore blocks left nothing after the pickaxe had worn,
    and the gains the loop compared them with were turns that walked over an item lying on the ground)."""
    rows = {str(e): r for e in eps for r in [_broke_rows(dom, e)] if r}
    rng = lambda i, n: range(max(0, i - 1), min(n, i + 2))  # noqa: E731
    both, came = Counter(), 0
    for turns, G, B in rows.values():
        for i in range(len(turns)):
            if item in G[i]:
                came += 1
                for k in {k for x in rng(i, len(turns)) for k in B[x]}:
                    both[k] += 1
    kind = max(both, key=lambda k: both[k], default=None)
    if kind is None or 2 * both[kind] < came:
        return {}
    out = {}
    for e, (turns, G, B) in rows.items():
        d = out[e] = {"kind": kind, "gave": [], "lost": []}
        for i, t in enumerate(turns):
            if kind in B[i] and t["cmd"].get("type") in ("keys", "steve"):
                d["gave" if any(item in G[x] for x in rng(i, len(turns))) else "lost"].append(t["turn"])
    return out


def explained_by_rules(dom, parts: list, kinds: set, item: str, rules: list) -> tuple:
    """12-29: which failed turns a stored rule already accounts for. parts: [(episode, until)]; kinds: the kinds of
    thing broken at the failed turns; rules: the store's Supported items. A failed turn (broke one of the kinds, the
    item did not come) is accounted for when a rule measured for that thing and that result has a condition on a
    recorded field that did not hold at the turn. Returns (failed turns, those accounted for, the conditions that
    did not hold as text). o1_iron_14 of dark_worn_ore: the light rule was in the store, the failed turns had light
    8 to 13, and the loop spent an experiment on the light again."""
    conds = []
    for k in rules or []:
        r = k.get("rule") or {}
        if r.get("effect") == f"gain {item}" and (not r.get("object") or set(r["object"]) & set(kinds)):
            conds += [c for c in r.get("conditions") or [] if isinstance(c.get("value"), (int, float))]
    failed, acc, why = [], [], Counter()
    for ep, until in parts:
        ep = Path(ep)
        bk = dom.broke_kinds(ep) if hasattr(dom, "broke_kinds") else None
        if bk is None:
            continue
        vals = dom.row_values(ep)
        for t in dom.turns(ep, until):
            if dom.turn_gains(t) or not (set(bk.get(t["turn"]) or {}) & set(kinds)):
                continue
            failed.append((ep.name, t["turn"]))
            v = vals.get(t["turn"]) or {}
            miss = [c for c in conds if isinstance(v.get(c["field"]), (int, float)) and not isinstance(v.get(c["field"]), bool)
                    and not (v[c["field"]] >= c["value"] if c["op"] == ">=" else v[c["field"]] <= c["value"])]
            if miss:
                acc.append((ep.name, t["turn"]))
                for c in miss:
                    why[f"{c['field']} {c['op']} {c['value']:g}"] += 1
    return failed, acc, ", ".join(f"{k} did not hold at {n} turns" for k, n in why.most_common())


def stage_counts(dom, sides: dict, item: str) -> tuple | None:
    """(the stages of the work in order, {side: per stage, the turns of work of that side that reached it}) for the
    turns of work of an experiment (sides as for read_work), read from the records by the domain (Domain.work_stages,
    Domain.turn_stages): no rollout is played for it. The first stage is the work itself: every turn given counts.
    A turn reached a stage when it reached every stage before it too. None where the domain names no stages, an
    episode's records do not show them, or no turn of work was given."""
    if not hasattr(dom, "turn_stages") or not hasattr(dom, "work_stages"):
        return None
    per = {}
    for side, eps in (sides or {}).items():
        rows = []
        for ep, turns, _ in eps:
            ep = Path(ep)
            if not turns or not (ep / "vlm" / "turns.jsonl").exists():
                continue
            got = dom.turn_stages(ep, item)
            if got is None:
                return None
            ts = {t["turn"]: t for t in dom.turns(ep)}
            rows += [(ts[n], got.get(n) or []) for n in sorted(set(turns)) if n in ts]
        per[side] = rows
    base = per.get("with") or per.get("without")
    if not base:
        return None
    names = list(Counter(tuple(dom.work_stages(item, t)) for t, _ in base).most_common(1)[0][0])  # of the kind of work most turns did
    if len(names) < 2:
        return None
    counts = {}
    for side, rows in per.items():
        c = [len(rows)] + [0] * (len(names) - 1)
        for _, g in rows:
            for i in range(1, len(names)):
                if names[i] not in g:
                    break
                c[i] += 1
        counts[side] = c
    return names, counts


def measured_rule(dom, hyp: dict, sides: dict, effect: str, frame: dict | None = None, ref_kinds=None,
                  bounds: list | None = None, spans: dict | None = None) -> dict:
    """The rule of one experiment (memory/world_knowledge.py make_rule) from its turns of work, with no judge:
    action, object and held from the rows of the side with the set-up (read_work; `frame`, the same read from the
    failed turns, where that side has none); a condition for each bound given (`bounds`: [{"field", "op", "value"}],
    a condition the program compared by number), for the field the program read at each turn of work (hyp["reads"],
    its bound), and for each other recorded field that the statement names and that stood apart on the two sides
    (the bound is then the end of the "with" range towards the other side); each with the field's range on both
    sides. Evidence: turns of work with the result out of all turns of work, per side.
    loop.unnamed_fields (12-28): a recorded field that stood apart on the two sides and that the statement does not
    name goes into the rule as well, under "also" and not among the conditions (it is no part of the signature);
    and when more than one thing differed between the sides (fields apart, named or not, and what was held) the
    rule says so ("separated": false, "together"). spans: {field: (lo, hi)} the field took in the records of the
    failed attempt; a field counts as apart when the gap between the sides is at least loop.apart_min_share of the
    range it was ever seen in (one block of height between two rollouts is not a difference of the set-up)."""
    frame = frame or {}
    got = read_work(dom, sides, ref_kinds)
    w, o = got.get("with") or {}, got.get("without") or {}
    wv, ov_ = w.get("values") or {}, o.get("values") or {}
    conds, seen = [], set()
    for b in bounds or []:
        conds.append({**b, "with": wv.get(b["field"]), "without": ov_.get(b["field"])})
        seen.add(b["field"])
    rd, fr = hyp.get("reads"), hyp.get("fail_range")
    if rd and rd[0] not in seen:
        conds.append({"field": rd[0], "op": ">=" if rd[1] == "at_least" else "<=", "value": rd[2], "with": wv.get(rd[0]),
                      "without": ov_.get(rd[0]) or (fr[1:3] if fr and fr[0] == rd[0] else None)})
        seen.add(rd[0])
    # 12-28: the value written into the rule is the end of the range the work succeeded in, on the side of the other
    # range ("light >= 12" when it worked at 12 and failed at 0), not the edge of the failed range ("light >= 1"):
    # the values between the two ranges were not tested, and the agent that reads the rule should bring about what
    # was seen to work. Both ranges stay in the rule.
    for c in conds:
        w_ = c.get("with")
        if w_ and c.get("op") in (">=", "<="):
            c["value"] = w_[0] if c["op"] == ">=" else w_[1]
    for f in sorted(set(wv) & set(ov_) - seen):
        if not re.search(rf"\b{re.escape(f)}\b", str(hyp.get("statement", ""))):
            continue
        if wv[f][1] < ov_[f][0]:
            conds.append({"field": f, "op": "<=", "value": wv[f][1], "with": wv[f], "without": ov_[f]})
        elif wv[f][0] > ov_[f][1]:
            conds.append({"field": f, "op": ">=", "value": wv[f][0], "with": wv[f], "without": ov_[f]})
    # 12-28 (s113 o1_stone_08 e3): "hand wooden_pickaxe: attack coal_ore -> gives way" was Supported 6 of 20 against
    # 3 of 24 and stored with no condition; the turns with the set-up held a pickaxe at hand_damage 9 to 11, those
    # without it one at 51 to 52. The statement named the kind of tool and not its wear, the loop above adds only
    # fields the statement names, and the rule read as "this kind of tool does it". What stood apart is written
    # down whether named or not, and two things that changed at once are marked as not separated.
    also, together = [], []
    if L.get("unnamed_fields") and w.get("n") and o.get("n"):
        share = float(L.get("apart_min_share", 0.1))
        hw, ho = set(w.get("held") or []), set(o.get("held") or [])
        held_apart = bool(hw and ho and not hw & ho)
        fixed = getattr(dom, "describes_held", lambda f: False)
        for f in sorted(set(wv) & set(ov_) - {c["field"] for c in conds}):
            a, b = wv[f], ov_[f]
            gap = a[0] - b[1] if a[0] > b[1] else b[0] - a[1] if b[0] > a[1] else 0
            sp = (spans or {}).get(f)
            width = (max(sp[1], a[1], b[1]) - min(sp[0], a[0], b[0])) if sp else 0
            if gap <= 0 or (width and gap < share * width) or fixed(f):  # a property of the kind held is the difference in "held" itself
                continue
            also.append({"field": f, "with": a, "without": b})
        text = str(hyp.get("statement", "")).lower().replace("_", " ")
        if held_apart:
            together.append({"what": "held", "with": sorted(hw), "without": sorted(ho),
                             "named": any(h.lower().replace("_", " ") in text for h in hw)})
        for c in conds:
            a, b = c.get("with"), c.get("without")
            if a and b and (a[0] > b[1] or b[0] > a[1]):
                together.append({"what": c["field"], "with": a, "without": b, "named": True})
        together += [{"what": a["field"], "with": a["with"], "without": a["without"], "named": False} for a in also]
    top = lambda c: c.most_common(1)[0][0] if c else ""  # noqa: E731
    action = top(w.get("actions")) or top(o.get("actions")) or frame.get("action", "")
    ev = {"unit": "turns of work"}
    if w.get("n"):
        ev["with"] = [w["hits"], w["n"]]
    if o.get("n"):
        ev["without"] = [o["hits"], o["n"]]
    return wk.make_rule(action=action, objects=list(w.get("objects") or []) or frame.get("objects") or [],
                        held=list(w.get("held") or []) or frame.get("held") or [], effect=effect, conditions=conds,
                        other=wk.other_text((hyp.get("hypothesis") or {}).get("situation", ""), [c["field"] for c in conds]),
                        evidence=ev if len(ev) > 1 else None, thing=frame.get("thing", ""),
                        command=top(w.get("commands")) if w.get("commands") and 2 * sum(w["commands"].values()) >= w["n"] else "",
                        also=also, together=together)



def free_gpu(gpu: int, need_mib: int = 12000) -> int:
    """12-28 s119: the helper model of an episode did not load on a GPU that other users had filled (three rollouts
    crashed three times, the loop ended). Not the method: where an episode runs. $MM_LOOP_GPUS (e.g. 4,5,6,7), or the
    file run_data/state/loop_gpus.txt with the same line (read at every episode, so it reaches loops started by a
    run already going), lists the GPUs the loop may use; the given one is kept while it has need_mib free, else the
    listed one with the most free memory is taken. Without either, or when nvidia-smi cannot be read: the given one."""
    import os
    import subprocess
    f_ = RUN_DATA / "state" / "loop_gpus.txt"
    txt = os.environ.get("MM_LOOP_GPUS") or (f_.read_text() if f_.exists() else "")
    allowed = [int(x) for x in txt.strip().split(",") if x.strip().isdigit()]
    if not allowed:
        return gpu
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=index,memory.free", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=20).stdout
        free = {int(a_): int(b_) for a_, b_ in (ln.split(",") for ln in out.strip().splitlines())}
    except Exception:
        return gpu
    if free.get(gpu, 0) >= need_mib:
        return gpu
    best = max(allowed, key=lambda g: free.get(g, 0))
    return best if free.get(best, 0) > free.get(gpu, 0) else gpu


class Loop:
    def __init__(self, a, dom, ep: Path):
        self.a, self.dom, self.src = a, dom, Path(ep).resolve()  # episodes run in their own working directory
        res = dom.result(self.src)
        if (res.get("world") or {}).get("game"):
            # 12-24: the episode sets these for itself (world/episode.py); the Designer runs in this process and was shown
            # the released command list (no place, no fuel, no up), so it could not propose "place a torch"
            os.environ["MM_TOOLS"] = "ours"
            if os.environ.get("MM_STEVE") != "1":
                os.environ["MM_NO_STEVE"] = "1"
        self.task, self.seed, self.instruction = res["task"], int(res["seed"]), res.get("instruction", res["task"])
        self.horizon = int(res.get("horizon_steps") or 0)
        self.dir = RESULTS / "ours_loop" / a.name / f"{self.task}_{self.seed}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_f = self.dir / "loop.json"
        self.store = RUN_DATA / "memory" / f"wk_{a.store}.json"
        self.st = json.loads(self.state_f.read_text()) if self.state_f.exists() else {
            "source": str(self.src), "task": self.task, "seed": self.seed, "settings": dict(L), "done": None,
            "milestones": None, "milestones_wk": None,
            "timeline": [{"episode": str(self.src), "until": self.hard_won(a), "marker": None, "start_ckpt": "", "start_step": 0}],
            "failure_points": [], "experiments": []}
        self.events = []
        self.me = (a.name, f"{self.task}_{self.seed}")  # this loop in <store>.experiments.json
        self.open_experiment = None  # (k, item, statement) of the experiment written there as "in test"

    def save(self):
        self.state_f.write_text(json.dumps(self.st, indent=1, ensure_ascii=False))
        with open(self.dir / "system2.jsonl", "a") as f:
            for e in self.events:
                f.write(json.dumps(e, ensure_ascii=False) + "\n")
        self.events = []

    # ---------------------------------------------------------------- inputs
    def parts(self) -> list:
        return [(Path(p["episode"]), p["until"], p["marker"]) for p in self.st["timeline"]]

    def items(self) -> list:
        return [(m["item"], m.get("count", 1)) for m in self.st["milestones"] or []]

    def milestone_lines(self) -> str:
        return "\n".join(f"{i}. {m['item']} {m.get('count', 1)}: {m['why']}" for i, m in enumerate(self.st["milestones"] or [], 1))

    def knowledge(self) -> list:
        return wk.load(self.store) or []

    def ensure_milestones(self) -> bool:
        """Milestones decided for the World Knowledge as it is now (0.); False when the answer was unparsable."""
        n = len(self.knowledge())
        if self.st["milestones"] is not None and self.st["milestones_wk"] == n:
            return True
        if self.a.milestones == "target":  # a short task: the task spec's target is the only milestone, no LLM call
            t = self.dom.task_target(self.task)
            if t is None:
                return False
            self.st.update(milestones=[{"item": t[0], "count": t[1], "why": "the task's target"}], milestones_wk=n)
            log(f"  milestones: the task's target {t[0]} {t[1]}")
            return True
        ms = milestones.decide(self.instruction, self.dom.log([(self.src, None, None)]), wk.lines(self.knowledge()),
                               self.events, self.dom.vocabulary)
        if ms is None:
            return False
        vocab = self.dom.item_vocabulary()  # the environment API's item ids: a milestone it never reports is dropped
        if vocab is not None:
            out = [m["item"] for m in ms if m["item"] not in vocab]
            if out:  # asked once more with the ids named: a dropped step moves the failure point past it
                self.events.append({"ev": "milestone_not_in_vocabulary_asked_again", "items": out})
                ms = milestones.decide(self.instruction, self.dom.log([(self.src, None, None)]),
                                       wk.lines(self.knowledge()), self.events, self.dom.vocabulary, out) or ms
                out = [m["item"] for m in ms if m["item"] not in vocab]
            if out:
                self.events.append({"ev": "milestone_not_in_vocabulary", "items": out})
                log(f"  milestone items the environment never reports, dropped: {', '.join(out)}")
                ms = [m for m in ms if m["item"] in vocab]
                if not ms:
                    return False
        # 12-25 s43: the list ended at iron_ore (the answer named raw_iron, not an id of this version, and the second
        # answer left the last step out), so a failed episode read "every milestone held". The task's target is a
        # milestone by definition: it closes the list when the answer does not hold it.
        t = self.dom.task_target(self.task)
        if t is not None and not any(m["item"] == t[0] and m["count"] >= t[1] for m in ms):
            ms = [m for m in ms if m["item"] != t[0]] + [{"item": t[0], "count": t[1], "why": "the task's target"}]
            self.events.append({"ev": "milestone_target_added", "item": t[0]})
        self.st.update(milestones=ms, milestones_wk=n)
        log("  milestones: " + ", ".join(f"{i} {n}" for i, n in self.items()))
        return True

    # ---------------------------------------------------------------- 1. the failure point
    def failure_point(self) -> dict | None:
        """The failure point of the current timeline: its entry in st["failure_points"] (one per milestone; its
        experiment record is kept across timelines, its tries start again in a new one). None when every milestone
        was held."""
        sig = json.dumps(self.st["timeline"])
        pr = self.dom.progress(self.parts(), self.items())
        if pr is None:
            return None
        m = list(pr["milestone"])
        fp = next((x for x in self.st["failure_points"] if x["milestone"] == m), None)
        if fp is None:
            fp = {"milestone": m, "record": [], "tries": 0, "timeline": None}
            self.st["failure_points"].append(fp)
        if fp["timeline"] != sig:
            if fp["timeline"] is not None:
                # 12-23: the same milestone fails again on a new timeline (after a continuation that used the stored
                # World Knowledge): the failed work may be another one now (first the mining, then the smelting), so
                # what was read from the old timeline's turns is read again. The experiment record is kept.
                # 12-27 s99: where the work fell short is read again too (after "a new pickaxe makes the block give
                # way" was Supported, the old reading "still there in 7 of 8" stayed and the same hypothesis was tested
                # a second time, though the blocks now gave way and left nothing).
                for key in ("changeable", "changeable_first", "retested", "differences", "differences_of", "stage",
                            "ways_left", "ways_of", "compared"):
                    fp.pop(key, None)
            i, (ck, step) = self.restart(pr["before"])
            if len(self.st["timeline"]) > 1 and L.get("restart_at_latest_part", True) and not L.get("restart_from_start"):
                # 12-27 s99: on a timeline that goes on after a Supported experiment the failure to explain is the one
                # of its latest part, played with the new knowledge. The restart point is that part's start (below:
                # its last save before the failed work), not a save of the first episode (seen: restart at step 813,
                # before the pickaxe had worn, where every rollout got the item at once and nothing was tested).
                i = len(self.st["timeline"]) - 1
                ck, step = self.st["timeline"][i]["start_ckpt"], self.st["timeline"][i]["start_step"]
            if L.get("restart_from_start"):
                # 12-23 (comparison setting): no return to a save right before the failure; every experiment episode
                # and every continuation plays the task again from its beginning
                i, (ck, step) = 0, (self.st["timeline"][0]["start_ckpt"], self.st["timeline"][0]["start_step"])
            if L.get("restart_at_failed_work") and pr["segment"][1] is not None and not L.get("restart_from_start"):
                # 12-21 23:40: a command that names the item and gave nothing (smelt iron_ingot) marks where the
                # failed work was done: the rollouts start from the last save before the first such turn, with what
                # the work needs already in hand, not from the save before the whole segment (spark_furnace: the
                # rollouts spent their window gathering ore again and never reached the set-up)
                p_, ep_ = self.st["timeline"][i], Path(self.st["timeline"][i]["episode"])
                named = [t for t in self.dom.turns(ep_, p_["until"]) if pr["segment"][1] <= t["turn"] <= pr["segment"][2]
                         and not self.dom.turn_gains(t) and m[0] in json.dumps(t["cmd"])
                         and not (L.get("object_frames") and t["cmd"].get("type") in ("keys", "steve"))]  # "mine coal" searches, it is not work on the thing
                if not named and L.get("object_turns"):  # no such command: the turns that worked on a source of the item
                    obj = self.object_turns(ep_, m[0], p_["until"])
                    lo_ = 0 if L.get("object_frames") else pr["segment"][1]  # the thing may have been worked on before the segment
                    named = [t for t in self.dom.turns(ep_, p_["until"]) if lo_ <= t["turn"] <= pr["segment"][2]
                             and t["turn"] in obj and not self.dom.turn_gains(t)]
                # 12-22: with loop.object_frames the last save before the first such turn, also when it lies before
                # the usual restart point (blunt_pick_fast: coal ore was first worked on at step 1615, the usual
                # restart point was 2415)
                saves = [x for x in self.dom.checkpoints(ep_) if named and (step < x or L.get("object_frames")) and x <= named[0]["t0"]
                         and (ep_ / "ckpt" / f"s{x:06d}.zip").stat().st_size]
                if saves:
                    step = max(saves)
                    ck = ep_ / "ckpt" / f"s{step:06d}.zip"
            fp.update(timeline=sig, tries=0, held=pr["held"], segment=list(pr["segment"]), part=i,
                      episode=self.st["timeline"][i]["episode"], checkpoint=str(ck), checkpoint_step=step)
            log(f"  failure point: {m[0]} {m[1]}, {pr['held']} held; restart at step {step}")
        return fp

    def restart(self, before) -> tuple[int, tuple]:
        """(timeline part, (save, step)) of the restart point: the part's last save before `before` (part index, step
        the previous milestone was first held at); the part's own start when it has none. `before` None: the start
        of the timeline."""
        if before is None:
            p = self.st["timeline"][0]
            return 0, (p["start_ckpt"], p["start_step"])
        i, h = before
        p = self.st["timeline"][i]
        ep = Path(p["episode"])
        saves = [x for x in self.dom.checkpoints(ep) if p["start_step"] < x < h and (p["until"] is None or x <= p["until"])
                 and (ep / "ckpt" / f"s{x:06d}.zip").stat().st_size]  # not a save phase1 emptied after an earlier loop
        x = max(saves, default=None)
        return i, ((ep / "ckpt" / f"s{x:06d}.zip", x) if x is not None else (p["start_ckpt"], p["start_step"]))

    # ---------------------------------------------------------------- 2. <gains>
    def gains(self, item: str, other: bool = False) -> str:
        """<gains>: the gains of `item` in the current timeline (the latest ones), then in the pool's episodes outside
        it, newest first; loop.gain_rows gains in all, loop.gains_per_episode per pool episode; "" when none. With
        `other`, the item is not the failure point's item but one the difference was seen on: each block is headed
        with the item, and fewer gains and rows are shown (loop.other_gain_rows, other_gains_per_episode,
        other_gain_context_turns)."""
        rows, per, ctx = ((L.get("other_gain_rows", 8), L.get("other_gains_per_episode", 2),
                           L.get("other_gain_context_turns", 6)) if other else
                          (L["gain_rows"], L["gains_per_episode"], L.get("gain_context_turns", 1)))
        of = f", gains of {item}" if other else ""
        out, n = [], 0
        tl = [g for p in self.st["timeline"] for g in self.dom.gains(Path(p["episode"]), item, p["until"], ctx)]
        if tl:
            tl = tl[-rows:]
            out.append([f"== this timeline{of} =="] + [r for g in tl for r in g if r])
            n = len(tl)
        if self.a.success_pool and Path(self.a.success_pool).exists():
            own = {x["episode"] for x in self.st["timeline"]}
            eps = [Path(e) for e in dict.fromkeys(Path(self.a.success_pool).read_text().split()) if e not in own]
            # an episode that crashed before its first turn has no vlm/turns.jsonl and no gains
            eps = sorted((e for e in eps if (e / "result.json").exists() and (e / "vlm" / "turns.jsonl").exists()),
                         key=lambda e: (e / "result.json").stat().st_mtime, reverse=True)
            for e in eps:
                if n >= rows:
                    break
                gs = self.dom.gains(e, item, None, ctx)[:min(per, rows - n)]
                if gs:
                    out.append([f"== earlier episode of {self.dom.result(e)['task']}{of} =="] + [r for g in gs for r in g if r])
                    n += len(gs)
        return "\n\n".join("\n".join(x) for x in out)

    def pool(self) -> list:
        """The success pool's episodes that have turns (a crashed one has none)."""
        if not (self.a.success_pool and Path(self.a.success_pool).exists()):
            return []
        eps = [Path(e) for e in dict.fromkeys(Path(self.a.success_pool).read_text().split())]
        return [e for e in eps if (e / "result.json").exists() and (e / "vlm" / "turns.jsonl").exists()]

    def tried(self, fp: dict) -> str:
        """The ways the failed attempt already did the work for the failure point's item without the result, read
        from its turn rows with no judge: the turns whose command asks for the item (Domain.asks_for) and gained
        nothing, grouped by command (count left out), each with the range of the reported values over the group."""
        item, out = fp["milestone"][0], {}
        for ep, until, _ in self.parts():
            vals = self.dom.row_values(ep)
            for t in self.dom.turns(ep, until):
                if self.dom.asks_for(t) == item and item not in self.dom.turn_gains(t):
                    key = json.dumps({k: v for k, v in t["cmd"].items() if k != "n"}, sort_keys=True)
                    out.setdefault(key, []).append(vals.get(t["turn"]) or {})
        def rows(groups, head=""):
            ls = []
            for key, vs in groups.items():
                rng = []
                for f in sorted({f for v in vs for f in v}):
                    xs = [v[f] for v in vs if isinstance(v.get(f), (int, float)) and not isinstance(v.get(f), bool)]
                    if xs:
                        rng.append(f"{f} {min(xs)}" + (f" to {max(xs)}" if max(xs) != min(xs) else ""))
                ls.append(f"{head}{key} x{len(vs)}" + (": " + ", ".join(rng) if rng else ""))
            return ls

        lines = rows(out)
        # 12-26 s71 smelter: after "coal" was Refuted (done in the dark) the next two experiments did the smelt with
        # planks and with a log again, which the failed attempt had done 15 times. The rollouts of the experiments at
        # this failure point are the same kind of evidence as the failed attempt's turns: they go into the same
        # table, with the values at the turn, so that the proposal sees which combination was never done.
        if L.get("tried_experiments", True):
            for e in self.st["experiments"]:
                if e["failure_point"]["milestone"] != fp["milestone"]:
                    continue
                no, yes = {}, {}
                for r in e.get("rollouts") or []:
                    ep = Path(r["episode"])
                    if not (ep / "vlm" / "turns.jsonl").exists():
                        continue
                    vals = self.dom.row_values(ep)
                    for t in self.dom.turns(ep):
                        if self.dom.asks_for(t) == item:
                            key = json.dumps({k: v for k, v in t["cmd"].items() if k != "n"}, sort_keys=True)
                            (yes if item in self.dom.turn_gains(t) else no).setdefault(key, []).append(vals.get(t["turn"]) or {})
                # 12-26 s76b (dark_wear): work no command names (attack on a stone block) had no line here, so "light 15,
                # nothing" at night and "light 15, cobblestone" by day never stood side by side. The turns the verdict
                # already read as work on the thing (outcome.first: gain_turns, work_turns_without) go in the same way,
                # grouped by what the hand held.
                if not no and not yes:
                    for r, x in zip(e.get("rollouts") or [], (e.get("outcome") or {}).get("first") or []):
                        ep = Path(r["episode"])
                        if not (ep / "vlm" / "turns.jsonl").exists():
                            continue
                        vals = self.dom.row_values(ep)
                        for side, ts_ in ((yes, x.get("gain_turns") or []), (no, x.get("work_turns_without") or [])):
                            for t_ in ts_:
                                v_ = vals.get(t_) or {}
                                side.setdefault(f"work on the thing, hand {v_.get('held', '?')}", []).append(v_)
                lines += rows(no, f"experiment {e['k']}, gave nothing: ") + rows(yes, f"experiment {e['k']}, GAVE {item}: ")
        return "\n".join(lines)

    def propose_frames(self, fp: dict) -> list:
        """loop.propose_frames = N > 0: [(label, start frame, end frame or None)] of at most N turns of the failure
        segment for the proposal itself. The turns that worked for the item and gave nothing (their command names
        it, or failed) come first with both frames; the rest are spread evenly over the segment, start frame only."""
        n = int(L.get("propose_frames", 0) or 0)
        if not n:
            return []
        ep, (_, first, last) = Path(fp["episode"]), fp["segment"]
        if first is None:
            return []
        p, item = self.st["timeline"][fp["part"]], fp["milestone"][0]
        fr = self.dom.turn_frames(ep)
        seg = [t for t in self.dom.turns(ep, p["until"]) if first <= t["turn"] <= last and t["turn"] in fr]
        key = [t for t in seg if not self.dom.turn_gains(t) and (item in json.dumps(t["cmd"]) or str(t.get("outcome", "")).startswith("failed"))]
        spread = lambda xs, k: xs if len(xs) <= k else [] if k < 1 else xs[:1] if k == 1 else [xs[round(i * (len(xs) - 1) / (k - 1))] for i in range(k)]  # noqa: E731
        key = spread(key, max(1, n // 2))
        have = {t["turn"] for t in key}
        rest = spread([t for t in seg if t["turn"] not in have], max(0, n - len(key)))
        out = [(f"T{t['turn']}", fr[t["turn"]][0], fr[t["turn"]][1] if t["turn"] in have else None)
               for t in sorted(key + rest, key=lambda t: t["turn"])]
        self.events.append({"ev": "propose_frames", "turns": [o[0] for o in out], "both": sorted(have)})
        return out

    def observe(self, eps: list):
        """loop.observe_frames: each turn's start and end frames described once (designer/observe.py), shown in the
        log rows as "seen: ..."."""
        if not L.get("observe_frames"):
            return
        self.dom.use_seen(observe.VERSION)
        for ep in dict.fromkeys(Path(e) for e in eps):
            fr, have = self.dom.turn_frames(ep), self.dom.seen(ep)
            todo = [n for n in sorted(fr) if n not in have]
            if not todo:
                continue
            rows = self.dom.action_rows(ep)  # no thought: the images, not the agent's reading of them
            pairs = [(n, rows.get(n, f"T{n}"), *fr[n]) for n in todo]
            got = observe.look(pairs, self.events, L.get("observe_batch", 6))
            self.dom.save_seen(ep, got)
            log(f"  observed {len(got)}/{len(todo)} turns of {ep}")

    def differences(self, fp: dict) -> str:
        """loop.contrast_frames: <differences> between the gains of the failure point's item (this timeline, then the
        pool's episodes) and the turns of its segment that worked on the world and fell short: first what the turn
        rows' own fields say apart over all such turns (contrast.row_lines, no LLM), then what the frames of a sample
        of them showed (one vision call). An item never gained has no gain turn: its segment is then compared within
        itself, turns where the kind of command the agent kept sending brought another item in against turns where
        it brought nothing. Asked once per timeline of the failure point; "" when there is nothing to compare."""
        if not L.get("contrast_frames"):
            return ""
        if fp.get("differences_of") == fp["timeline"]:
            return fp.get("differences", "")
        item, p = fp["milestone"][0], self.st["timeline"][fp["part"]]
        num = lambda line: int(line.split(" | ")[0][1:])  # noqa: E731  "T17 | ..."
        spread = lambda xs, k: xs if len(xs) <= k else [xs[round(i * (len(xs) - 1) / (k - 1))] for i in range(k)]  # noqa: E731
        gain, kinds, gvals, kind = [], set(), [], "item"
        eps = [(Path(q["episode"]), q["until"]) for q in self.st["timeline"]] + \
            [(e, None) for e in self.pool() if str(e) not in {q["episode"] for q in self.st["timeline"]}]
        # 12-29: an item that comes from breaking something is compared over the turns that broke it, in the whole of
        # each episode: those where the item came against those where nothing came (broke_split)
        splits = broke_split(self.dom, [e for e, _ in eps], item) if L.get("contrast_by_broken") else {}
        mine = splits.get(fp["episode"]) or {}
        for ep, until in eps:
            sp = splits.get(str(ep))
            gs = sp["gave"] if sp and mine.get("lost") else [num(g[-1]) for g in self.dom.gains(ep, item, until, 0)]
            if not gs:
                continue
            fr, rows, ts, vals = (self.dom.turn_frames(ep), self.dom.action_rows(ep),
                                  {t["turn"]: t for t in self.dom.turns(ep)}, self.dom.row_values(ep))
            gvals += [vals[n] for n in gs if n in vals]
            for n in gs[-L.get("contrast_gains_per_episode", 3):]:
                if n in fr and len(gain) < L.get("contrast_gain_turns", 6):
                    gain.append((f"G{len(gain) + 1}", rows.get(n, ""), *fr[n]))
                    kinds.add(ts[n]["cmd"].get("type"))
        ep, (_, first, last) = Path(fp["episode"]), fp["segment"]
        short, svals, by_item = [], [], []
        if first is not None:
            fr, rows, vals = self.dom.turn_frames(ep), self.dom.action_rows(ep), self.dom.row_values(ep)
            seg = [t for t in self.dom.turns(ep, p["until"]) if first <= t["turn"] <= last]
            worked = [t for t in seg if self.dom.worked(t)]  # not the turns that only moved or looked
            seg = worked if len(worked) >= 3 else seg
            if mine.get("lost") and gvals:
                lost_ = set(mine["lost"])
                seg = [t for t in self.dom.turns(ep) if t["turn"] in lost_]
                kinds = {t["cmd"].get("type") for t in seg}
            if not gvals:  # never gained: the segment against itself
                kind = "any"
                idle = [t for t in seg if not self.dom.turn_gains(t)]
                top = Counter(t["cmd"].get("type") for t in idle).most_common(1)
                kinds = {top[0][0]} if top else set()
                got = [t for t in seg if self.dom.turn_gains(t) and t["cmd"].get("type") in kinds]
                gvals = [vals[t["turn"]] for t in got if t["turn"] in vals]
                gain = [(f"G{i + 1}", rows.get(t["turn"], ""), *fr[t["turn"]]) for i, t in enumerate(
                    spread([t for t in got if t["turn"] in fr], L.get("contrast_gain_turns", 6)))]
                seg = idle
                # the agent's state, per item: an item this kind of turn brought in with the same thing held, whose
                # gains lie apart from the turns that brought nothing (deep_tier: cobblestone above height 40, nothing
                # below). Over this episode up to the segment's end and the pool's episodes: the item that shows the
                # condition may have been gained only elsewhere (dark_stone: coal never, cobblestone in another task).
                held = {vals[t["turn"]].get("held") for t in idle if t["turn"] in vals and t["cmd"].get("type") in kinds}
                work = {self.dom.kind(t) for t in idle if t["cmd"].get("type") in kinds}  # the kinds of work that fell short
                per, none = {}, []  # item -> [state] of its gains by that kind of work; [state] of the turns without a gain
                at = {}  # item -> {(episode, turn)} of those gains: items that came in in the same turn come from the same work
                for e, upto in [(ep, last)] + [(q, None) for q in self.pool() if Path(q) != ep]:
                    ev = vals if e == ep else self.dom.row_values(e)
                    for t in self.dom.turns(e, p["until"] if e == ep else None):
                        v = ev.get(t["turn"])
                        if not v or v.get("held") not in held or self.dom.kind(t) not in work or (upto and t["turn"] > upto):
                            continue
                        for it in self.dom.turn_gains(t):
                            per.setdefault(it, []).append(v)
                            at.setdefault(it, set()).add((str(e), t["turn"]))
                        if not self.dom.turn_gains(t):
                            none.append(v)
                fp["compared"] = {"held": sorted(x for x in held if x), "work": sorted(x for x in work if x),
                                  "together": {a: sorted(b for b in at if b != a and at[a] & at[b]) for a in at}}
                found = []
                for it, gv in sorted(per.items()):
                    found += contrast.row_lines(gv, none, of=it, scored=True) or contrast.side_lines(gv, none, of=it, scored=True)
                # the lines that part the most turns first (the proposal takes the first one not yet tested)
                by_item = [x for _, x in sorted(found, key=lambda x: -x[0])][:L.get("contrast_item_lines", 6)]
            same = [t for t in seg if t["cmd"].get("type") in kinds]  # turns that did the kind of command the gains came from
            seg = same if len(same) >= 3 else seg
            svals = [vals[t["turn"]] for t in seg if t["turn"] in vals]
            if gain:
                short = [(f"S{i + 1}", rows.get(t["turn"], ""), *fr[t["turn"]]) for i, t in enumerate(
                    spread([t for t in seg if t["turn"] in fr], L.get("contrast_short_turns", 8)))]
        # 12-29 (t_ours_a3 o1_gold_05): the wear rule was stored; 21 of the 24 turns that lost the item were its own and
        # 3 were not. The comparison ran over all 24, named hand_damage once more, and the hypothesis fell back to what
        # the frames showed. With a rule stored, the failure still to explain is the turns that lost the item with
        # every stored condition holding, and one episode has few of them: they are taken from every episode of the
        # record (this one and the pool's), as the gains already are.
        if mine.get("lost") and gvals and L.get("contrast_open_turns", True):
            try:
                conds_ = [c for k_ in wk.supported(self.knowledge()) for r_ in [k_.get("rule") or {}] if r_.get("effect") == f"gain {item}"
                          for c in r_.get("conditions") or [] if isinstance(c.get("value"), (int, float))]
                if conds_:
                    ok_ = lambda v: all(not isinstance(v.get(c["field"]), (int, float)) or  # noqa: E731
                                        ((v[c["field"]] >= c["value"]) if c["op"] == ">=" else (v[c["field"]] <= c["value"])) for c in conds_)
                    lost_n, open_v, per_ = 0, [], 0
                    for e_, sp_ in splits.items():
                        rv_ = self.dom.row_values(Path(e_))
                        vs_ = [rv_[n_] for n_ in sp_.get("lost") or [] if n_ in rv_]
                        lost_n += len(vs_)
                        o_ = [v for v in vs_ if ok_(v)]
                        open_v += o_
                        per_ += bool(o_)
                    if len(open_v) >= 3 and len(open_v) < lost_n:
                        g_ok = [v for v in gvals if ok_(v)]
                        log(f"  compared over the turns no stored rule accounts for: {len(open_v)} of {lost_n} turns that lost {item}, from {per_} episodes "
                            f"(this episode alone: {len([v for v in svals if ok_(v)])}), against {len(g_ok)} gains with every stored condition holding")
                        svals, gvals = open_v, (g_ok if len(g_ok) >= 2 else gvals)
            except Exception as ex:  # the wider comparison must not stop the loop
                log(f"  comparison not widened: {ex}")
        if mine.get("lost") and gvals:
            num_f = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)  # noqa: E731
            fp["gain_range"] = {f: [min(x), max(x)] for f in {k for v in gvals for k in v}
                                for x in [[v[f] for v in gvals if num_f(v.get(f))]] if x}
        by_rows = "\n".join(by_item) if kind == "any" else (
            contrast.row_lines(gvals, svals) or (contrast.side_lines(gvals, svals, of=item) if mine.get("lost") else ""))
        d = contrast.differences(item, gain, short, self.events, kind)
        ch = []
        if kind == "any" and L.get("changeable") and first is not None:
            # 12-21: the item was never gained, so no turn shows the work giving it. What the agent could make
            # different is read from the turns that fell short alone (contrast.changeable), and goes after the
            # differences seen on other items. Asked once per failure point.
            if "changeable" not in fp:
                # the turns whose command names the item itself (a helper command asked for it and gave nothing:
                # spark_furnace, smelt iron_ingot) are the failed work; without any, the kind of command the
                # agent kept sending (12-21: spark_furnace's candidates were read from digging turns)
                named = [t for t in self.dom.turns(ep, p["until"]) if first <= t["turn"] <= last and t["turn"] in fr
                         and not self.dom.turn_gains(t) and item in json.dumps(t["cmd"])]
                if not named and L.get("object_turns"):
                    obj = self.object_turns(ep, item, p["until"])
                    named = [t for t in self.dom.turns(ep, p["until"]) if first <= t["turn"] <= last and t["turn"] in fr
                             and t["turn"] in obj and not self.dom.turn_gains(t)]
                src = named or [t for t in seg if t["turn"] in fr]
                k_ = L.get("contrast_short_turns", 8)
                if named and len(named) < k_:  # 12-22: few such turns (blunt_pick_fast: 4, and the worn pickaxe was not
                    # among the candidates): the other turns of the segment that worked and fell short fill the sample
                    have = {t["turn"] for t in named}
                    src = sorted(named + [t for t in seg if t["turn"] in fr and t["turn"] not in have][:k_ - len(named)],
                                 key=lambda t: t["turn"])
                work = sorted({t["cmd"].get("type") for t in named} or {x for x in kinds if x})
                sh = [(f"S{i + 1}", rows.get(t["turn"], ""), *fr[t["turn"]]) for i, t in enumerate(
                    spread(src, L.get("contrast_short_turns", 8)))]
                keys = sorted({k for t in src for k in vals.get(t["turn"], {})})
                fp["changeable"] = contrast.changeable(item, sh, self.events, ", ".join(work), L.get("changeable_max", 6), tuple(keys))
                if L.get("rows_first", True):  # the program orders the candidates by what the rows record
                    gv_ = [vals[t["turn"]] for t in self.dom.turns(ep, p["until"]) if t["turn"] <= last
                           and t["turn"] in vals and self.dom.turn_gains(t)]
                    fp["changeable"] = contrast.rank_changeable(fp["changeable"], [vals[t["turn"]] for t in src if t["turn"] in vals], gv_)
                    log("  candidates in the program's order: " + " / ".join(
                        f"[{c['tier']}] {c['same'][:60]} ({c['note'][:70]})" for c in fp["changeable"]))
                # the failed work is a command of another kind than the turns the differences were read from
                # (smelting failed; the differences are between digging turns): the candidates go first
                fp["changeable_first"] = bool(named)  # 21:30: also when the segment's commonest command is that one (the lines of other items then come from other work)
                log(f"  nothing to compare with; could be changed ({len(sh)} turns): "
                    + " / ".join(f"{c['same']} -> {c['changed']}" for c in fp["changeable"])[:900])
            ch = fp["changeable"]
            rec = [c for c in ch if c.get("tier", 3) < 3]
            if L.get("rows_first", True) and rec and fp.get("tries", 0) < len(rec):
                ch = rec  # the candidates no field records are held back until as many experiments as recorded candidates were run here
        parts = [by_rows, contrast.lines(d)]
        parts = [contrast.changeable_lines(ch)] + parts if fp.get("changeable_first") else parts + [contrast.changeable_lines(ch)]
        fp.update(differences="\n".join(x for x in parts if x), differences_of=fp["timeline"])
        log(f"  differences ({kind}; rows of {len(gvals)} gains and {len(svals)} turns that fell short; frames of "
            f"{len(gain)} and {len(short)}): " + (" / ".join([by_rows.replace(chr(10), " / ")] * bool(by_rows) + [
                f"{x['gain']} vs {x['short']}" for x in d])[:600] or "none"))
        return fp["differences"]

    # ---------------------------------------------------------------- a condition that is a reported number
    LINE = re.compile(r"- (\w+), over all \d+ gains of (\w+) and all \d+ turns that fell short: every gain at "
                      r"([-\d.e+]+) to ([-\d.e+]+); \d+ of the turns that fell short lie (below|above) that, at "
                      r"([-\d.e+]+) to ([-\d.e+]+)")

    def field_condition(self, diff_txt: str, hyp: dict, fp: dict) -> dict | None:
        """The line of <differences> the hypothesis took its condition from, when that is a number the game reports
        (contrast.side_lines): {field, side (where the turns that fell short lay: below or above the gains), edge (the
        gains' end on that side), short [lo, hi], items (the hypothesis' item, and every item with a line of the same field and side
        that came in in the same turn as it at least once: the same work brings them), action, held, work}; None when loop.other_side is off or the situation names no such field for the hypothesis' item."""
        if not (L.get("other_side") and fp.get("compared")):
            return None
        item, sit = hyp["milestone"][0], hyp["hypothesis"]["situation"].lower()
        lines = [m.groups() for m in map(self.LINE.match, diff_txt.splitlines()) if m]
        mine = next((x for x in lines if x[1] == item and x[0].lower() in sit), None)
        if not mine:
            return None
        f, _, lo, hi, side, slo, shi = mine
        return {"field": f, "side": side, "edge": float(lo if side == "below" else hi), "short": [float(slo), float(shi)],
                "items": list(dict.fromkeys([item] + [x[1] for x in lines if x[0] == f and x[4] == side
                                                      and x[1] in fp["compared"]["together"].get(item, [])])),
                "action": hyp["hypothesis"]["action"], "held": fp["compared"]["held"], "work": fp["compared"]["work"]}

    def far(self, fe: dict, x: float) -> bool:
        """x lies in the half of the short turns' range that is away from the gains."""
        mid = (fe["short"][0] + fe["short"][1]) / 2
        return x <= mid if fe["side"] == "below" else x >= mid

    def field_reading(self, ep, fe: dict, item: str) -> tuple[list, list]:
        """In one rollout: [(turn, field value)] at the gains of `item` with the compared thing held, and at
        the turns of the compared kind of work, with that thing held, that gained nothing."""
        ep = Path(ep)
        vals, G, S = self.dom.row_values(ep), [], []
        for t in self.dom.turns(ep):
            v = vals.get(t["turn"]) or {}
            if fe["field"] not in v:
                continue
            got = self.dom.turn_gains(t)
            if item in got and v.get("held") in fe["held"]:
                G.append((t["turn"], v[fe["field"]]))
            elif not got and v.get("held") in fe["held"] and self.dom.kind(t) in fe["work"]:
                S.append((t["turn"], v[fe["field"]]))
        return G, S

    def field_verdicts(self, eps: list, fe: dict) -> dict:
        """{item: {verdict, statement, situation, observed, rollouts_with_gain}} from the step logs of the rollouts of
        both sides. With `edge` the end of the gains on the side of the turns that fell short, taken from these
        rollouts: Supported when the item came in at least support_min_k rollouts and at least that many rollouts have
        loop.other_side_turns or more turns of the same work beyond the edge that brought nothing; Refuted when it
        came beyond the edge the hypothesis gave and no such turns lie beyond the new edge; Not reached when it never
        came; else Unclear."""
        mk, need, below = L.get("support_min_k", 1), L.get("other_side_turns", 3), fe["side"] == "below"
        beyond = (lambda x, e: x < e) if below else (lambda x, e: x > e)
        word, held = ("at least" if below else "at most"), " or ".join(fe["held"])
        out = {}
        for it in fe["items"]:
            per = [self.field_reading(ep, fe, it) for ep in eps]
            G, S = [x for g, _ in per for _, x in g], [x for _, s in per for _, x in s]
            n_gain = sum(bool(g) for g, _ in per)
            base = {"rollouts_with_gain": n_gain, "situation": f"hand {held}, {fe['field']} {word} {fe['edge']:g}",
                    "statement": f"With {held} in hand, {fe['action']} brings {it} only where {fe['field']} is {word} {fe['edge']:g}."}
            if not G:
                out[it] = {**base, "verdict": "Not reached", "observed": f"no {it} came in {len(eps)} rollouts"}
                continue
            edge = min(G) if below else max(G)
            A = [x for x in S if beyond(x, edge)]
            n_apart = sum(sum(beyond(x, edge) for _, x in s) >= need for _, s in per)
            crossed = [x for x in G if beyond(x, fe["edge"])]
            # the hypothesis' own edge is where the first side was sent to: the item is taken to come from there on only
            # if it came there in enough rollouts; the gains between it and `edge` came in passing, with turns without
            # a gain among them, so that range is reported as not settled (12-20: "at least 11" from one gain at 11
            # sent the agent mining under cover at 12, where nothing came)
            n_sure = sum(any(not beyond(x, fe["edge"]) for _, x in g) for g, _ in per)
            sure = fe["edge"] if n_sure >= mk else edge
            mid = lambda xs: [x for x in xs if beyond(x, sure) and not beyond(x, edge)]  # noqa: E731
            seen = (f"{len(G)} gains in {n_gain} of {len(eps)} rollouts, at {fe['field']} {min(G):g} to {max(G):g}; "
                    + (f"{len(A)} turns of the same work at {fe['field']} {min(A):g} to {max(A):g} brought nothing, in "
                       f"{n_apart} rollouts with {need} or more such turns" if A else
                       f"no turn of the same work beyond {edge:g} without a gain"))
            if n_gain >= mk and n_apart >= mk:
                between = (f" Between, at {fe['field']} {min(mid(G) + mid(S)):g} to {max(mid(G) + mid(S)):g}, it is not "
                           f"settled: {len(mid(G))} gains and {len(mid(S))} turns of the same work without one."
                           if sure != edge and mid(G) + mid(S) else "")
                out[it] = {"rollouts_with_gain": n_gain, "verdict": "Supported", "bound": sure,
                           "situation": f"hand {held}, {fe['field']} {word} {sure:g}",
                           "statement": (f"With {held} in hand, {fe['action']} brings {it} where {fe['field']} is {word} "
                                         f"{sure:g}; at {fe['field']} {min(A):g} to {max(A):g} the same work brings nothing."
                                         f"{between} (Experiment: {seen}.)"), "observed": seen}
            elif n_gain >= mk and crossed:
                out[it] = {**base, "verdict": "Refuted", "observed": seen + f"; {len(crossed)} gains came beyond {fe['edge']:g}"}
            else:
                out[it] = {**base, "verdict": "Unclear", "observed": seen}
        return out

    # ---------------------------------------------------------------- 3. rollouts
    # ---------------------------------------------------------------- a condition that is no reported number
    def object_turns(self, ep, item: str, until=None) -> set:
        """loop.object_turns: the turns of `ep` whose work was done on a thing expected to give `item` (judge.acted_on,
        one call per episode and item, kept in <episode>/vlm/acted_on_<item>.json)."""
        if not L.get("object_turns"):
            return set()
        ep = Path(ep)
        # 12-25 s31a: the work for iron_ingot is "smelt iron_ingot", and the frames step looks at attack turns only: it found
        # 0 turns of work in every rollout, every experiment read NOT TESTED and the same candidate was tested four times.
        # A helper command that names the item is work on its source, with no judge.
        named_ = {t["turn"] for t in (self.dom.turns(ep) if (ep / "vlm" / "turns.jsonl").exists() else [])
                  if self.dom.asks_for(t) == item}
        if named_:
            return {n for n in named_ if until is None or n <= until}
        rk_ = getattr(self, "ref_kinds", None)
        bk_ = self.dom.broke_kinds(ep) if (rk_ and hasattr(self.dom, "broke_kinds")) else None
        if bk_ is not None:
            # 12-29: where the game counts what each turn broke, and the kinds broken at the failed turns are known,
            # a turn that broke one of those kinds is a turn of work on the thing: no frames are looked at. The side
            # without the light broke the ore 14 and 11 times and got nothing, the frames step (dark frames) read
            # "0 of 56 turns on the thing", and the rollouts played their whole window (50 minutes) unstopped.
            return {n for n, k in bk_.items() if set(k) & set(rk_) and (until is None or n <= until)}
        if L.get("object_frames"):
            # 12-22: read from the camera frames, not from the agent's thought (a rollout that follows instructions
            # writes "mining the coal ore" while it digs granite). The turns looked at: those that worked on the
            # world by attack or by a helper command and did not... (all worked turns, the latest loop.object_frames_max).
            f = ep / "vlm" / f"acted_on_frames_{item}_latest.json"
            # 12-28 s107: this file was written at the first check of a rollout still playing (1 to 3 turns looked
            # at, none on the thing) and read back unchanged ever after: the other side never reached its turns of
            # work, played its whole 6000-step window (55 minutes) and would be read as 0 turns. The turns that came
            # since the file was written are looked at too, and only those.
            got = json.loads(f.read_text()) if f.exists() else {"item": item, "thing": "", "turns": [], "looked_at": [], "others": {}}
            fr, rows = self.dom.turn_frames(ep), self.dom.action_rows(ep)
            # 12-28 (user): every turn of work is looked at, not the latest 80. An episode that failed for 268 turns
            # from step 5,650 on had only its latest 80 looked at, so "the first turn that worked on the thing and got
            # nothing" was the first of those 80 (step 16,607, by night) and the rollouts started 11,000 steps after
            # the failure began. loop.object_frames_max: 0 all turns; a number, the latest that many (as before).
            cand = [t["turn"] for t in self.dom.turns(ep) if self.dom.worked(t) and t["turn"] in fr
                    and t["cmd"].get("type") in ("keys", "steve")][-L.get("object_frames_max", 80):]
            new_ = [n for n in cand if n not in set(got["looked_at"])]
            if new_:
                unread_ = set()  # 12-28: turns of a call that failed stay to be read; they were kept as "not on the thing"
                ok, thing, others = judge.acted_on_frames(item, [(n, rows.get(n, ""), *fr[n]) for n in new_], self.events, unread=unread_)
                if unread_:
                    log(f"  frames: {len(unread_)} turns of {ep.name} not read (call failed), read again at the next use")
                    new_ = [n for n in new_ if n not in unread_]
                got = {"item": item, "thing": thing or got["thing"], "turns": sorted(set(got["turns"]) | set(ok)),
                       "looked_at": sorted(set(got["looked_at"]) | set(new_)), "others": {**got["others"], **{str(a): b for a, b in others.items()}}}
                f.write_text(json.dumps(got))
                log(f"  frames: worked on a source of {item} ({got['thing']}) in {len(got['turns'])} of {len(got['looked_at'])} turns of {ep.name}")
            return {n for n in got["turns"] if until is None or n <= until}
        f = ep / "vlm" / f"acted_on_{item}.json"
        if f.exists():
            got = json.loads(f.read_text())
        else:
            turns, thing = judge.acted_on(item, self.dom.log([(ep, None, None)]), self.events)
            got = {"item": item, "thing": thing, "turns": sorted(turns)}
            f.write_text(json.dumps(got))
            log(f"  worked on a source of {item} ({thing}) in {len(turns)} turns of {ep.name}")
        return {n for n in got["turns"] if until is None or n <= until}

    def outcome_reading(self, ep, item: str, kinds: set | None = None, held: set | None = None, named: str | None = None) -> dict:
        """What a rollout's own turns say about the result, with no judge: the turns that gained `item`, the kind of
        work most of them were and what the agent held in them, and the turns of work that did not gain it (of
        `kinds` and with one of `held` in hand when given: the same work with the same thing, not the wood chopped
        on the way)."""
        ep = Path(ep)
        ts = self.dom.turns(ep) if (ep / "vlm" / "turns.jsonl").exists() else []
        vals = self.dom.row_values(ep) if ts else {}
        h = lambda t: (vals.get(t["turn"]) or {}).get("held")  # noqa: E731
        got = [t for t in ts if item in self.dom.turn_gains(t)]
        # 12-28 s105b: "in the light cobblestone comes" was Supported 3 of 3 against 0 of 3 by rollouts that broke the
        # cobblestone blocks of a house, not stone. Where the game counts the kind of block broken, a turn that broke
        # only kinds other than the failed turns' is work on another thing: it is no gain and no failure of this work.
        ref_ = getattr(self, "ref_kinds", None)
        bk_ = self.dom.broke_kinds(ep) if (ref_ and ts and hasattr(self.dom, "broke_kinds")) else None
        other_thing = (lambda t: bool(bk_.get(t["turn"])) and not (set(bk_[t["turn"]]) & ref_)) if bk_ is not None else (lambda t: False)
        got = [t for t in got if not other_thing(t)]
        # 12-29 (t_ours_a1 o1_iron_00 e1-e3): the item lay on the ground at the saved moment; all six rollouts of both
        # sides walked over it, "the item came in 3 of 3 and 3 of 3" three experiments in a row, and the sides never
        # parted. Where the game counts the kind of block broken and the failed turns broke such a kind, an item that
        # comes in a turn with no such block broken in it or in the turn before or after (the count and the inventory
        # are not written in the same step) was picked up, not got by the work: it is no gain of this work.
        if L.get("gain_needs_work", True) and bk_ is not None:
            idx_ = {t["turn"]: i for i, t in enumerate(ts)}
            near_ = lambda t: any(set(bk_.get(ts[j]["turn"]) or {}) & ref_ for j in range(max(0, idx_[t["turn"]] - 1), min(len(ts), idx_[t["turn"]] + 2)))  # noqa: E731
            picked_ = [t["turn"] for t in got if not near_(t)]
            if picked_:
                log(f"  {ep.name}: {item} came at turns {picked_} with no block of the kind broken near: picked up, not counted as a gain of the work")
            got = [t for t in got if near_(t)]
        top = Counter(self.dom.kind(t) for t in got).most_common(1)
        # 12-27 s101 (smelter_b): "a furnace next to a placed torch" was Refuted 0/3 by two rollouts whose smelt failed
        # with "no room to put the furnace down" — the command never ran. A command whose own message names why it
        # could not be carried out is not work whose result says anything about the condition.
        ex_ = getattr(self.dom, "explained", lambda t: False)
        none = [t for t in ts if self.dom.worked(t) and item not in self.dom.turn_gains(t) and not ex_(t) and not other_thing(t)
                and (kinds is None or self.dom.kind(t) in kinds) and (held is None or h(t) in held)]
        if L.get("object_turns") and ts:  # only the turns whose work was on a thing expected to give the item
            obj = self.object_turns(ep, item)
            none = [t for t in none if t["turn"] in obj]
        if named:
            # 12-25 s53: the set-up used up the coal, the rollouts gave the smelt planks instead, and "light" was
            # Refuted by work the experiment never asked for. A helper command whose arguments the experiment's
            # instruction does not name is other work, not a test of the hypothesis.
            def asked(t):
                c = t["cmd"]
                return c.get("type") in ("keys", "steve") or all(v in named for k, v in c.items() if k != "type" and isinstance(v, str))
            none = [t for t in none if asked(t)]
        return {"gain_turns": [t["turn"] for t in got], "kinds": [top[0][0]] if top else [],
                "held": sorted({h(t) for t in got if h(t)}), "work_turns_without": [t["turn"] for t in none]}

    def outcome_verdict(self, item: str, first: list, other: list, hyp: dict | None = None, base=None) -> dict:
        """Verdict of a two-sided experiment whose condition is no reported number, read from the turns of its
        rollouts: the first side did the set-up and then the work, the other side the same work from the same
        restart point without the set-up. The evidence is the gain of the result item in each side.
        Supported: the item came in at least loop.support_min_k rollouts of the first side, each with the set-up
        shown before the gain, and in none of the other side, where at least that many rollouts did the same kind
        of work in loop.other_side_turns turns or more. Refuted: the set-up was shown and the work done in that
        many first-side rollouts and the item came in none of them. Else Unclear (not stored).
        loop.setup_check (12-22, needs loop.object_turns): a first-side rollout counts only through the turns of
        work on the thing at which the set-up still held (judge.setup_held); a rollout with such work but none of it
        with the set-up holding is a failed set-up, not a result. With fewer than support_min_k rollouts that
        tested the set-up the verdict is Unclear and the record says the candidate was not tested."""
        mk, mt = L.get("support_min_k", 1), L.get("other_side_turns", 3)
        fr = [self.outcome_reading(r["episode"], item, named=((hyp or {}).get("change") or {}).get("do")) for r in first]
        shown = [bool(r["occurrence"]) for r in first]  # the Designer's reading that the set-up was done before the action
        kinds = {k for x in fr for k in x["kinds"]} or None
        held = {k for x in fr for k in x["held"]} or None
        check = bool(L.get("setup_check") and L.get("object_turns") and hyp)
        failed = 0
        if check:
            mt = L.get("setup_work_turns", 1)  # one turn of work on the thing with the set-up holding is a test
            for r, x in zip(first, fr):
                ep = Path(r["episode"])
                turns = sorted(set(x["gain_turns"]) | set(x["work_turns_without"]))
                ok, why = self._held(hyp, turns, ep, None) if turns else (set(), [])
                x.update(setup_held=sorted(ok), setup_not_held=why,
                         gain_turns_held=[t for t in x["gain_turns"] if t in ok],
                         work_turns_without_held=[t for t in x["work_turns_without"] if t in ok])
                failed += bool(turns) and not ok
            a = sum(1 for x in fr if x["gain_turns_held"])
            a_none = sum(1 for x in fr if not x["gain_turns_held"] and len(x["work_turns_without_held"]) >= mt)
        else:
            a = sum(1 for x, sh in zip(fr, shown) if x["gain_turns"] and sh)
            a_none = sum(1 for x, sh in zip(fr, shown) if not x["gain_turns"] and sh and len(x["work_turns_without"]) >= mt)
        orr = [self.outcome_reading(r["episode"], item, kinds, held) for r in other]
        # 12-29 (dark_wear_ore, o1_iron_10): "smelt with fuel coal" gave the ingot in 3 of 3 rollouts; the other side
        # gave the command with another fuel, got nothing, then gave the set-up's own command and got the ingot, and
        # the verdict was "Unclear 3/6". A condition that is an argument of the command is read at each turn, like a
        # recorded field: a turn of the other side that gave exactly the command the first side gained with is a
        # turn with the set-up; the other side's evidence is its turns of the same command with other arguments.
        sig_ = lambda t: json.dumps({k_: v_ for k_, v_ in sorted((t.get("cmd") or {}).items()) if k_ != "n"}, sort_keys=True)  # noqa: E731
        won_ = set()
        for r_, x in zip(first, fr):
            ts_ = {t["turn"]: t for t in self.dom.turns(Path(r_["episode"]))} if x["gain_turns"] else {}
            won_ |= {sig_(ts_[n_]) for n_ in x["gain_turns"] if n_ in ts_ and ts_[n_]["cmd"].get("type") not in ("keys", "steve")}
        if len(won_) == 1 and all(x["gain_turns"] for x in fr):
            moved_ = 0
            for r_, x in zip(other, orr):
                ts_ = {t["turn"]: t for t in self.dom.turns(Path(r_["episode"]))}
                same_g = [n_ for n_ in x["gain_turns"] if n_ in ts_ and sig_(ts_[n_]) in won_]
                diff_none = [n_ for n_ in x["work_turns_without"] if n_ in ts_ and ts_[n_]["cmd"].get("type") not in ("keys", "steve") and sig_(ts_[n_]) not in won_]
                if same_g and len(same_g) == len(x["gain_turns"]) and diff_none:
                    x.update(gain_turns_same_command=same_g, gain_turns=[], work_turns_without=diff_none)
                    moved_ += len(same_g)
            if moved_:
                log(f"  the other side gave the set-up's own command at {moved_} gaining turns: those turns count with the set-up; "
                    f"its turns of the same command with other arguments are the other side ({sum(len(x['work_turns_without']) for x in orr)} turns, none gave {item})")
        b_gain = sum(1 for x in orr if x["gain_turns"])
        # 12-29 (t_ours_a3 o1_iron_02 e1-e9): "smelt with coal" gave the ingot in 3 of 3 rollouts nine times and stayed
        # Unclear, because the other side's evidence was one failed smelt with planks and three turns were asked for.
        # Three turns are asked of work that goes on over turns (a block that has not given way yet). A helper command
        # is done within its turn and names what it was given: one turn of the same command with another argument
        # that gave nothing is a whole observation (commands whose own message says why they could not run are
        # left out above).
        need_ = 1 if (len(won_) == 1 and L.get("one_turn_for_commands", True)) else L.get("other_side_turns", 3)
        b_work = sum(1 for x in orr if not x["gain_turns"] and len(x["work_turns_without"]) >= min(need_, L.get("stop_after_failed_work") or 99))  # 12-25 s44: rollouts stop after stop_after_failed_work (2) failed works, so 3 could never be met: 3 of 3 with, 0 of 3 without read "Unclear"
        turns = sum(len(x["work_turns_without"]) for x in orr)
        untested = check and a + a_none < mk
        why_lost, failed_types = "", []
        if untested:  # 12-22: why the set-up was lost, for the next proposal: the Designer's reasons and the commands that failed
            from collections import Counter as _C
            reasons = _C(str(w.get("why"))[:80] for x in fr for w in (x.get("setup_not_held") or [])).most_common(2)
            fails = _C()
            for r in first:
                ep_ = Path(r["episode"])
                for t in (self.dom.turns(ep_) if (ep_ / "vlm" / "turns.jsonl").exists() else []):
                    out_ = str(t.get("outcome") or "")
                    if out_.startswith("failed") and t["cmd"].get("type") not in ("keys", "steve"):
                        fails[f"{t['cmd'].get('type')} {t['cmd'].get('item', '')}: {out_[:70]}"] += 1
                        if self.dom.asks_for(t) != item and t["cmd"].get("type") not in failed_types:
                            failed_types.append(t["cmd"].get("type"))  # a set-up command that failed (not the work itself)
            why_lost = ("; why: " + "; ".join(k for k, _ in reasons) if reasons else "") + \
                ("; commands that failed in these rollouts: " + "; ".join(f"{k} (x{n})" for k, n in fails.most_common(3)) if fails else "")
        # 12-27 s101: from a success in daylight the other side was to block the daylight (dirt overhead); the light
        # stayed 15, the item came in 3 of 3, and the record only said "Unclear 3/6". When a recorded field carries the
        # condition, the program reads it at the other side's gaining turns: if the condition still held there, the
        # thing was not taken away, and the record says so with the values.
        kept_note, still = "", []
        if other and b_gain and hyp and hyp.get("reads"):
            f_, side_, v_ = hyp["reads"]
            still = []
            for r_, x in zip(other, orr):
                rv_ = self.dom.row_values(Path(r_["episode"])) if x["gain_turns"] else {}
                still += [(rv_.get(n_) or {}).get(f_) for n_ in x["gain_turns"]]
            still = [z for z in still if isinstance(z, (int, float)) and not isinstance(z, bool) and (z >= v_ if side_ == "at_least" else z <= v_)]
            if still:
                kept_note = (f"; THE OTHER SIDE DID NOT TAKE IT AWAY: at {len(still)} of its gaining turns {f_} was still "
                             f"{min(still):g} to {max(still):g} ({side_.replace('_', ' ')} {v_:g}), so both sides did the work with "
                             f"the condition holding; the other side needs a way that changes {f_} for real, checked on the state line before the work")
        # 12-27 s101: twice the other side could not take the light away at the surface (3 of 3 gains on both sides,
        # Unclear, the next experiment the same). An other side that did its work with the condition still holding is
        # no other side: the failed episode's own turns without the condition are the evidence then, as when the
        # other side never got to the thing.
        no_other = bool(kept_note) and len(still) >= sum(len(x["gain_turns"]) for x in orr)
        base_none = []
        if check and base is not None and a >= mk and ((b_gain == 0 and b_work < mk) or no_other) and L.get("other_from_failed_episode"):
            # 12-22: no rollout of the other side got to the thing. The failed episode the experiment started from
            # already holds the other side's observation: turns of work on the thing, without the set-up, that gave
            # nothing. Only its turns at which the set-up did not hold count (judge.setup_held). Weaker than a
            # rollout from the same restart point (nothing rules out an effect of the restart itself), so the record
            # says where the other side's evidence comes from.
            bep, until = base
            obj = sorted(self.object_turns(bep, item, until))
            gained = {t["turn"] for t in self.dom.turns(bep, until) if item in self.dom.turn_gains(t)}
            ok, _ = self._held(hyp, obj, bep, until) if obj else (set(), [])
            base_none = [t for t in obj if t not in ok and t not in gained]
            brk_ = self.dom.broke(bep) if hasattr(self.dom, "broke") else None
            if brk_ is not None:
                # where the game counts what the work got through: only turns in which the thing gave way and left
                # nothing say that the item did not come (a turn that never got through the thing fell short earlier)
                base_none = [t for t in base_none if brk_.get(t, 0) > 0]
        a_raw = sum(1 for x in fr if x["gain_turns"])
        by_sides = False
        if a >= mk and other and b_gain == 0 and b_work >= mk:
            verdict = "Supported"
        elif check and other and len(first) >= 2 and a_raw == len(first) and b_gain == 0 and b_work == len(other):
            # 12-25 s52: every rollout with the set-up gained the item and no rollout without it did, from the same
            # restart point: the two sides differ only in what the experiment did, so the outcome is the evidence.
            # The reading of the rows that says whether the set-up held guards a failed rollout against counting
            # as a test; it must not take a clean two-sided result away (it read "furnace not yet placed" off the
            # wording of the situation, twice today).
            verdict, by_sides, untested = "Supported", True, False
        elif len(base_none) >= need_:
            verdict = "Supported"
        elif a == 0 and a_none >= mk and (L.get("outcome_refutes") or L.get("object_turns")):
            # 12-21 22:05: off by default. The turns do not say what the work acted on: prop_mine's "a log placed,
            # then attack" was Refuted 0/3 by rollouts that dug stone and never reached ore. Without the item on the
            # first side the experiment says nothing about the condition: Unclear.
            # 12-29 (t_ours_b4 o1_iron_02 e5): "light of at least 10" gave nothing in 23 turns at light 11 to 14 and
            # was Refuted; the pickaxe was worn in those turns, a second condition the agent did not know. An outcome
            # follows only where every one of its conditions holds, so work that gives nothing with one condition
            # holding does not show that the condition is not needed: another one may be missing. A condition is
            # refuted when the result comes without it (the other side gained the item). Else Unclear, and the record
            # says that the condition alone was not enough.
            if L.get("refute_only_by_other_side", True) and b_gain == 0:
                verdict = "Unclear"
                kept_note = (kept_note or "") + ("; NOT ENOUGH ALONE: with the set-up holding the work gave nothing; this does not show the "
                                                 "condition is not needed, another condition may be missing as well: the next candidate keeps "
                                                 "this condition and adds what else differs from the turns that gave the item")
            else:
                verdict = "Refuted"
        else:
            verdict = "Unclear"
        # 12-26 s75 smelter: in all three rollouts the smelt failed with the furnace in the hand (T244) and gave the ingot
        # two turns later, after the agent had turned round into an open place; "furnace in the hand" was Supported.
        # A rollout in which the work gave nothing while the set-up held and gave the item later shows that the set-up
        # did not make the difference there: when every gaining rollout is such a one the verdict is Unclear, and
        # the record names the two turns, between which what made the difference lies.
        first_t = lambda g: min((y[0] if isinstance(y, (list, tuple)) else y) for y in g)  # noqa: E731
        mixed = []
        for r_, x in zip(first, fr):
            if x["gain_turns"]:
                before = [t for t in (x.get("work_turns_without_held") if check else x["work_turns_without"]) or [] if t < first_t(x["gain_turns"])]
                # 12-27 s104: "higher up" gave cobblestone in 3 of 3 rollouts and in 0 of 3 without it, and was Unclear
                # because the turn before each gain had "given nothing" — the block had not yet given way in it. Where
                # the game counts it, only a turn that got through the thing and left nothing is a turn that gave nothing.
                brk_ = self.dom.broke(Path(r_["episode"])) if hasattr(self.dom, "broke") else None
                if brk_ is not None:
                    before = [t for t in before if brk_.get(t, 0) > 0]
                # 12-29 (t_ours_b4 o1_iron_10 e10): the block was broken in T446 and its item reached the record in T447,
                # in all three rollouts, and that read as "first nothing, the item later": NOT THE SET-UP, Unclear, for 3
                # of 3 against 177 turns. An item can reach the record a turn after the turn that broke the thing
                # (broke_split reads it so): the turn right before the gain is the gain's own work.
                before = [t for t in before if t != first_t(x["gain_turns"]) - 1]
                if before:
                    mixed.append(f"{Path(r_['episode']).name}: nothing in T{before[-1]} with the set-up holding, the item in T{first_t(x['gain_turns'])}")
        mixed_note = ""
        # 12-29 (t_ours_b4 o1_iron_02 e1; t_ours_a1 earlier): "a pickaxe little used" gave the ore in 9 of 20 turns
        # and the worn one in 0 of 29, and the verdict was Unclear by the lines below: a second condition the agent
        # did not know yet (the light) took the other 11 turns. An outcome follows only where every one of its
        # conditions holds, so a test of one condition shows whether it is needed, not that it is enough. Where the
        # other side did the same work and never got the item, the condition is needed: Supported, and the record
        # says that it is not enough and names the two turns between which the next condition lies.
        needed_ = bool(other) and b_gain == 0 and b_work >= mk and L.get("needed_not_enough", True)
        if verdict == "Supported" and mixed and len(mixed) >= a_raw and needed_:
            mixed_note = ("; NEEDED, NOT ENOUGH: without the set-up the same work never gave the item; with it the work "
                          "first gave nothing and gave the item later (" + "; ".join(mixed[:3]) + "): one more condition "
                          "decides, what changed between those two turns is the next candidate")
        elif verdict == "Supported" and mixed and len(mixed) >= a_raw:
            verdict, untested = "Unclear", False
            mixed_note = ("; NOT THE SET-UP: in every rollout that gained the item the same work first gave nothing with the set-up "
                          "holding and gave the item later (" + "; ".join(mixed[:3]) + "): what changed between those two turns "
                          "is what made the difference, and it is the next candidate")
        if by_sides:
            a = a_raw
        observed = (f"read from the turns: with the set-up, {item} came in {a} of {len(first)} rollouts"
                    + (f" (set-up {'holding at the work' if check else 'shown'} and work done without it in {a_none})" if a_none else "")
                    + (f"; in {failed} rollouts the work was done but the set-up did not hold at that moment" if failed and not by_sides else "")
                    + ("; every rollout with the set-up gained it and none without: read from the two sides" if by_sides else "")
                    + ("; NOT TESTED: too few rollouts did the work with the set-up holding, so this candidate is still open" + why_lost if untested else "")
                    + (f"; without the set-up, in {b_gain} of {len(other)} rollouts, over {turns} turns of the same "
                       f"work ({', '.join(sorted(kinds or []))} with {', '.join(sorted(held or [])) or 'anything'} in hand)" if other else "; the other side was not run")
                    + (f"; no rollout of the other side got to the thing: the other side's evidence is the failed episode "
                       f"itself, {len(base_none)} turns of work on the thing without the set-up that gave nothing "
                       f"(T{', T'.join(map(str, base_none[:12]))})" if base_none else "") + mixed_note + kept_note)
        return {"verdict": verdict, "k": a, "observed": observed, "first": fr, "other": orr, "untested": untested, "failed_setup_commands": failed_types,
                "other_from_failed_episode": base_none}

    def run_episode(self, name: str, ckpt: str, exp_f: Path, max_steps: int | None,
                    stop_file: Path | None = None, slot: int = 0) -> tuple[Path, dict]:
        """One episode on port --port + slot, under a chain order of its own slot, so episodes of different slots can
        play at the same time."""
        ep = self.dir / name
        opts = {"name": f"{self.a.name}_p{slot}", "world": self.a.world, "save_every": L["save_every"],
                "gpu": free_gpu(self.a.gpu), "port": self.a.port + slot, "mock": self.a.mock, "max_steps": max_steps,
                "stop_file": stop_file, "plan": self.a.plan, "env": dict(e.split("=", 1) for e in self.a.env)}
        for attempt in range(3):
            self.dom.settle(ep)  # a folder a killed run left on scratch: its results come to the NAS first
            if ep.exists():
                ep.rename(ep.with_name(f"{ep.name}.crash{int(time.time())}"))
            ep.mkdir(parents=True)
            try:
                res = self.dom.run_episode(self.task, self.seed, ep, ckpt, exp_f, opts)
            except Exception as e:
                res = {"status": "crashed", "error": repr(e)}
            log(f"  {name} attempt {attempt + 1}: {res.get('status')} success={res.get('success')} steps={res.get('steps')}")
            if res.get("status") in ("finished", "anomaly"):
                if self.a.success_pool:  # later experiments draw <gains> from it
                    with open(self.a.success_pool, "a") as f:
                        f.write(f"{ep}\n")
                return ep, res
        if L.get("crash_as_no_result") and res.get("steps") is None:
            # 12-26 s74: 18 rollouts in a row died before their first step (CUDA out of memory on a full GPU) and
            # were counted as rollouts without the result; the loop went on to other hypotheses on no evidence. A
            # rollout that never played a step is a failure of the machine, not of the hypothesis: the loop stops.
            raise RuntimeError(f"episode {name} crashed 3 times before its first step (see its server.log)")
        if L.get("crash_as_no_result"):
            # 12-22: a rollout that ends the same way three times (the environment reported the episode over at step
            # 183: the agent died) is a rollout without the result, not a reason to lose the whole experiment
            log(f"  {name}: crashed 3 times, counted as a rollout without the result")
            return ep, {"status": "crashed", "success": False, "steps": res.get("steps")}
        raise RuntimeError(f"episode {name} crashed 3 times")

    def occurrence(self, ep: Path, hyp: dict, occ: dict | None = None) -> dict | None:
        """The occurrence in rollout ep (judged by the Designer unless given); for a milestone result, whether it
        followed is code's check that the milestone was held at the occurrence or after it."""
        occ = occ or judge.occurrence(self.dom.commands(), hyp, self.dom.log([(ep, None, None)]), self.events)
        if occ and hyp.get("milestone"):
            occ = {**occ, "result_followed_designer": occ.get("result_followed_designer", occ["result_followed"]),
                   "result_followed": self.dom.milestone_held(ep, occ["turn"], tuple(hyp["milestone"]))}
        return occ

    def rollout(self, name: str, ckpt: str, exp_f: Path, window: int, hyp: dict,
                slot: int = 0) -> tuple[Path, dict, dict | None]:
        """One rollout, judged at every world save while it plays (4.): once its occurrence shows (for a milestone
        result, and the milestone is held), the loop writes the stop file and the episode ends at the next turn;
        otherwise it ends with the window. Returns the episode, its result and the occurrence (judged again on the
        whole log when none was seen while it played)."""
        seen = {}

        def check(ep, saves):
            occ = self.occurrence(ep, hyp, seen.get("occ"))
            if occ:
                seen["occ"] = occ
            if hyp.get("stage_stop"):
                # 12-27 s99: a rollout of a stage experiment played to the end of its window (87 turns, 50 minutes for
                # one experiment) though only its first loop.stage_turns turns of work are read. It ends once that
                # many turns of work on the thing are in: from the occurrence on, or from the start on the other side.
                it_ = hyp["milestone"][0]
                from_ = occ["turn"] if occ else (0 if hyp.get("stage_from_start") else None)
                if from_ is not None:
                    w_ = [t for t in self.dom.turns(ep) if t["turn"] >= from_ and self.dom.worked(t)
                          and t["cmd"].get("type") in ("keys", "steve") and not [x for x in self.dom.turn_gains(t) if x != it_]]
                    # 12-28 s119: turns that worked on something else on the way (dirt, sand) were counted too, the
                    # rollout ended with 0 to 3 turns on the thing, and the verdict was read from those (Refuted from
                    # 2 turns). loop.stop_on_thing_turns: only turns that worked on the thing count towards the end.
                    if L.get("stop_on_thing_turns") and L.get("object_turns") and len(w_) >= L.get("stage_turns", 8) + 1:
                        obj_s = self.object_turns(ep, it_)
                        w_ = [t for t in w_ if t["turn"] in obj_s]
                    if len(w_) >= L.get("stage_turns", 8) + 1:  # one more, so the last counted turn is complete
                        return {"stopped": f"{len(w_)} turns of work on the thing are in", **(occ or {})}
            if occ and hyp.get("milestone") and not occ["result_followed"]:
                # the action came; play on until the milestone or the window end. 12-25 s29a: a rollout repeated the
                # failing smelt 9 times over 6000 steps (22 minutes an experiment): loop.stop_after_failed_work = N ends
                # it once the command that names the item failed N times from the occurrence on.
                n_, item_ = int(L.get("stop_after_failed_work", 0) or 0), hyp["milestone"][0]
                if n_:
                    failed = [t for t in self.dom.turns(ep) if t["turn"] >= occ["turn"] and self.dom.asks_for(t) == item_
                              and str(t.get("outcome", "")).startswith("failed") and not self.dom.explained(t)]
                    if len(failed) >= n_:
                        return {"stopped": f"{len(failed)} failed commands for {item_} from the occurrence on", **occ}
                # 12-26 s65 (flint_age): work that no command names (attack on a log) never counted here; three
                # rollouts of "empty hand, attack the log" played their whole 6000-step window, 77 minutes for one
                # experiment. The same end for such work: loop.stop_after_worked_turns turns that worked on the world
                # from the occurrence on without the item.
                k_ = int(L.get("stop_after_worked_turns", 0) or 0)
                if k_:
                    worked = [t for t in self.dom.turns(ep) if t["turn"] >= occ["turn"] and self.dom.worked(t)
                              and item_ not in self.dom.turn_gains(t)]
                    if L.get("stop_on_thing_turns") and L.get("object_turns") and len(worked) >= k_:
                        obj_s = self.object_turns(ep, item_)  # as above: the turns on the thing only
                        worked = [t for t in worked if t["turn"] in obj_s]
                    if len(worked) >= k_:
                        return {"stopped": f"{len(worked)} turns of work from the occurrence on without {item_}", **occ}
                return None
            if not occ and hyp.get("milestone") and L.get("stop_after_failed_work"):
                item_ = hyp["milestone"][0]  # the work was done again and again and the situation never held
                failed = [t for t in self.dom.turns(ep) if self.dom.asks_for(t) == item_
                          and str(t.get("outcome", "")).startswith("failed")]
                if len(failed) >= 2 * int(L["stop_after_failed_work"]):
                    return {"stopped": f"{len(failed)} failed commands for {item_} and no occurrence"}
            return None if hyp.get("stage_stop") else occ  # a stage experiment ends by its turns of work (above), not at the first turn judged

        ep, res = self.watched_episode(name, ckpt, exp_f, window, check, slot)
        occ = self.occurrence(ep, hyp, seen.get("occ"))
        return ep, res, occ

    def watched_episode(self, name: str, ckpt: str, exp_f: Path, max_steps: int | None, check,
                        slot: int = 0) -> tuple[Path, dict]:
        """run_episode, with `check(episode, saves)` called at every new world save while it plays: once it returns
        something, the loop writes it to the stop file and the episode ends at the next turn."""
        stop = self.dir / f"{name}.stop"
        stop.unlink(missing_ok=True)
        done = threading.Event()

        def watch():
            n_saves = 0
            while not done.wait(30):
                ep = self.dir / name
                saves = self.dom.checkpoints(ep) if (ep / "ckpt").exists() else []
                if len(saves) <= n_saves:
                    continue
                n_saves = len(saves)
                try:
                    why = check(ep, saves)
                except Exception as e:  # a log read mid-write: try again at the next save
                    self.events.append({"ev": f"{name}_watch_error", "error": repr(e)[:200]})
                    continue
                if why:
                    stop.write_text(json.dumps(why, ensure_ascii=False))
                    return

        th = threading.Thread(target=watch, daemon=True)
        th.start()
        try:
            return self.run_episode(name, ckpt, exp_f, max_steps, stop, slot)
        finally:
            done.set()
            th.join()

    def continuation(self, name: str, ckpt: str, exp_f: Path, before: list, start: int) -> tuple[Path, dict]:
        """The continuation from step `start`, after the timeline parts `before` [(episode, until, marker)]: it plays
        to the episode end, or stops once loop.stall_steps have passed since the last new milestone (or its start)."""
        best = {"reached": self.dom.milestones_reached(before, self.items()), "step": start}

        def check(ep, saves):
            reached = self.dom.milestones_reached(before + [(ep, saves[-1], None)], self.items())
            if reached > best["reached"]:
                best.update(reached=reached, step=saves[-1])
            elif saves[-1] - best["step"] >= L["stall_steps"]:
                return {"stalled": f"no new milestone since step {best['step']}", "milestones_reached": reached}
            return None

        return self.watched_episode(name, ckpt, exp_f, None, check)

    # ---------------------------------------------------------------- the rule, as measured (loop.structured_rules)
    def work_frame(self, fp: dict) -> dict:
        """{action, objects, held, thing} of the failed work at the failure point, from its turn rows: the turns of the
        segment that asked for the item by name (Domain.asks_for), else those that worked on a source of it
        (object_turns, already read for this episode), and gained nothing. It stands in where an experiment
        measured none of these, and it is the part of a hypothesis' signature known before any rollout."""
        ep, p, item = Path(fp["episode"]), self.st["timeline"][fp["part"]], fp["milestone"][0]
        if fp["segment"][1] is None:
            return {"action": "", "objects": [], "held": []}
        key = (str(ep), p["until"], tuple(fp["segment"]), tuple(sorted(getattr(self, "ref_kinds", None) or [])))
        if getattr(self, "_frame", (None, None))[0] == key:  # read once per failure point and kind of thing
            return self._frame[1]
        ts = [t for t in self.dom.turns(ep, p["until"]) if fp["segment"][1] <= t["turn"] <= fp["segment"][2]
              and item not in self.dom.turn_gains(t)]
        named, thing = [t for t in ts if self.dom.asks_for(t) == item], ""
        if not named and L.get("object_turns"):
            obj = self.object_turns(ep, item, p["until"])
            named = [t for t in ts if t["turn"] in obj and self.dom.worked(t)]
            f = ep / "vlm" / (f"acted_on_frames_{item}_latest.json" if L.get("object_frames") else f"acted_on_{item}.json")
            thing = (fp.get("stage") or {}).get("thing") or (json.loads(f.read_text()).get("thing", "") if f.exists() else "")
        got = read_work(self.dom, {"with": [(ep, [t["turn"] for t in named], [])]}, getattr(self, "ref_kinds", None))["with"]
        self._frame = (key, {"action": got["actions"].most_common(1)[0][0] if got["actions"] else "",
                             "objects": sorted(getattr(self, "ref_kinds", None) or got["objects"]),
                             "held": [h for h, _ in got["held"].most_common(1)], "thing": thing})
        return self._frame[1]

    def proposed_rule(self, fp: dict, hyp: dict, early: bool, fe: dict | None = None) -> dict:
        """The rule a hypothesis stands for before any rollout: the failed work (work_frame), the effect it will be
        judged by (the stage, or its result), and the condition the program will read (hyp["reads"], or the compared
        field). Its signature is what the loops on one store compare (memory/world_knowledge.py blocking)."""
        res = str(hyp["hypothesis"].get("result", ""))
        gain = bool(re.match(r"\s*gain\b", res, re.I))
        effect = STAGE_EFFECT if ((early and gain) or (L.get("stage_results", True) and not gain)) and not fe else " ".join(res.split())
        frame = self.work_frame(fp)
        bounds = [{"field": fe["field"], "op": ">=" if fe["side"] == "below" else "<=", "value": fe["edge"]}] if fe else None
        return measured_rule(self.dom, hyp, {}, effect, frame, bounds=bounds)

    def experiment_rules(self, hyp: dict, fp: dict, stage: bool, fe, by_item: dict, counted: dict, ov, rollouts: list,
                         other, base) -> dict:
        """{item or "": rule} for the experiment whose verdict is being written, from the turns of work the verdict
        itself was read from: a compared number (fe): per item, the turns at or past the bound against those beyond
        it; a stage: the counted turns of both sides and those at which the thing was gone; a result read from the
        turns (ov): the turns of work with the set-up holding and the gain turns, against the other side's (or the
        failed episode's own turns); else the occurrence turns the Designer marked."""
        frame = self.work_frame(fp)
        rk = getattr(self, "ref_kinds", None)
        first = lambda g: [(y[0] if isinstance(y, (list, tuple)) else y) for y in g or []]  # noqa: E731
        sp = self.field_spans() if L.get("unnamed_fields") else None
        self.sides_read = kept = {}  # {item or "": the sides the rule was read from}, for the verdict per stage (stage_counts)
        if fe:
            out = {}
            op = ">=" if fe["side"] == "below" else "<="
            for it, v in by_item.items():
                b = v.get("bound", fe["edge"])
                past = (lambda x: x >= b) if op == ">=" else (lambda x: x <= b)  # noqa: E731
                sides = {"with": [], "without": []}
                for r in rollouts + (other or []):
                    G, S = self.field_reading(r["episode"], fe, it)
                    sides["with"].append((r["episode"], [n for n, x in G + S if past(x)], [n for n, x in G if past(x)]))
                    sides["without"].append((r["episode"], [n for n, x in G + S if not past(x)], [n for n, x in G if not past(x)]))
                h = {**hyp, "reads": None, "hypothesis": {**hyp["hypothesis"], "situation": v.get("situation", "")}}
                kept[it] = sides
                out[it] = measured_rule(self.dom, h, sides, f"gain {it}", {**frame, "held": fe.get("held")}, rk,
                                        [{"field": fe["field"], "op": op, "value": b}], spans=sp)
            return out
        if stage:
            sides = kept[""] = {"with": counted.get("set-up") or [], "without": counted.get("other") or []}
            return {"": measured_rule(self.dom, hyp, sides, STAGE_EFFECT, frame, rk, spans=sp)}
        effect = " ".join(str(hyp["hypothesis"].get("result", "")).split())
        if ov:
            sides = {"with": [], "without": []}
            for r, x in zip(rollouts, ov.get("first") or []):
                hit = first(x.get("gain_turns_held") if "gain_turns_held" in x else x.get("gain_turns"))
                sides["with"].append((r["episode"], hit + first(x.get("work_turns_without_held") if "work_turns_without_held" in x else x.get("work_turns_without")), hit))
            for r, x in zip(other or [], ov.get("other") or []):
                hit = first(x.get("gain_turns"))
                sides["without"].append((r["episode"], hit + first(x.get("work_turns_without")), hit))
            if ov.get("other_from_failed_episode") and base is not None:
                sides["without"].append((base[0], list(ov["other_from_failed_episode"]), []))
            kept[""] = sides
            return {"": measured_rule(self.dom, hyp, sides, effect, frame, rk, spans=sp)}
        sides = kept[""] = {"with": [(r["episode"], [r["occurrence"]["turn"]], [r["occurrence"]["turn"]] if r["occurrence"].get("result_followed") else [])
                                     for r in rollouts if r.get("occurrence")]}
        return {"": measured_rule(self.dom, hyp, sides, effect, frame, rk, spans=sp)}

    def field_spans(self) -> dict:
        """{field: (lowest, highest)} every numeric field of the turn rows took over the episodes of the timeline; read
        once per timeline."""
        key = json.dumps([q["episode"] for q in self.st["timeline"]])
        if getattr(self, "_spans", (None, None))[0] != key:
            sp = {}
            for q in self.st["timeline"]:
                if not (Path(q["episode"]) / "vlm" / "turns.jsonl").exists():
                    continue
                for v in self.dom.row_values(Path(q["episode"])).values():
                    for f, x in v.items():
                        if isinstance(x, (int, float)) and not isinstance(x, bool):
                            lo, hi = sp.get(f, (x, x))
                            sp[f] = (min(lo, x), max(hi, x))
            self._spans = (key, sp)
        return self._spans[1]

    def experiment_stages(self, hyp: dict, rules: dict, stage: bool, verdict: str) -> list:
        """loop.stage_verdicts: one verdict per stage of the work (memory/world_knowledge.py stage_verdicts) from the
        turns the experiment's rule was read from (experiment_rules keeps them). The stage the hypothesis is about
        is STAGE_EFFECT for an experiment on that stage, else the last one (the item comes in)."""
        item = hyp["milestone"][0]
        key = "" if "" in rules else item if item in rules else next(iter(rules), "")
        got = stage_counts(self.dom, (getattr(self, "sides_read", None) or {}).get(key), item)
        if not got:
            return []
        names, c = got
        about = STAGE_EFFECT if stage and STAGE_EFFECT in names else names[-1]
        # 12-29: stage_min_turns (5) was set for work done by keys, where one turn is a part of a try. A helper
        # command is a whole try in one turn: three rollouts that gave it once each were "only 3 turns: Unclear".
        # For such work the number of rollouts is the most that can be asked for.
        mt = int(L.get("stage_min_turns", 2))
        sides_ = (getattr(self, "sides_read", None) or {}).get(key) or {}
        cmds_ = set()
        for ep_, turns_, _ in sides_.get("with") or []:
            ts_ = {t["turn"]: t for t in self.dom.turns(Path(ep_))} if turns_ else {}
            cmds_ |= {ts_[n_]["cmd"].get("type") for n_ in turns_ if n_ in ts_}
        if cmds_ and not cmds_ & {"keys", "steve"}:
            mt = min(mt, int(L.get("rollouts", 3)))
        return wk.stage_verdicts(names, c.get("with") or [0] * len(names), c.get("without") if (c.get("without") or [0])[0] else None,
                                 about, verdict, L.get("stage_rate_ratio", 2), mt)

    def stage_rows(self, fp: dict) -> list:
        """world_knowledge.stage_table rows of this attempt's own experiments at the failure point."""
        return [(wk.condition_label(e.get("rule"), e.get("statement", "")), f"this episode, experiment {e['k']}", e["stages"])
                for e in self.st["experiments"] if e["failure_point"]["milestone"] == fp["milestone"] and e.get("stages")]

    def separation_test(self, fp: dict, e: dict, rule: dict) -> dict | None:
        """loop.separate_followup: the hypothesis that follows a Supported experiment whose two sides differed in more
        than one thing (rule["together"]): one of those things as it was with the set-up, every other one as it was
        without it, against the same other side. The one changed alone is the first the statement did not name (it
        came along with the set-up unnoticed); when every one was named, the first field. It is written from the
        experiment's own other side (where everything is as without the set-up) with that one thing added; None when
        the experiment has no other side to write it from."""
        tg = rule.get("together") or []
        base = e.get("other_side")
        if len(tg) < 2 or not isinstance(base, dict) or not isinstance(base.get("change"), dict):
            return None
        # 12-28: only when the hypothesis itself named no recorded field. Where it named one (light), the fields that
        # came along (height, sky) usually cannot be set apart from it at the save, and a follow-up would spend three
        # to six rollouts on "not tested"; the rule is then only marked as not separated. Where it named none (a kind
        # of tool) and a recorded field stood apart (its wear), that field alone is the test worth its rollouts.
        if any(c.get("named", True) for c in rule.get("conditions") or []):
            return None
        x = next((t for t in tg if not t.get("named")), None) or next((t for t in tg if t["what"] != "held"), tg[0])
        rest = [t for t in tg if t is not x]
        say = lambda t, side: f"{t['what']} {'= ' if t['what'] == 'held' else ''}{wk._side(t, side)}"  # noqa: E731
        sit = (f"{say(x, 'with')} (as with the set-up of experiment {e['k']}) and " + ", ".join(say(t, "without") for t in rest)
               + " (as without it)")
        res, act = e["hypothesis"]["result"], e["hypothesis"]["action"]
        h = json.loads(json.dumps({f: e[f] for f in ("other_side", "way_kind", "ground") if f in e}))
        h["change"] = json.loads(json.dumps(base["change"]))
        h["plan"] = base.get("plan") or e.get("plan", "")
        h["hypothesis"] = {"situation": sit, "action": act, "result": res}
        h["statement"] = f"In a situation with {sit}, doing {act} leads to {res}."
        h["change"]["do"] = str(h["change"].get("do", "")).rstrip() + (
            f"\nThis experiment changes one thing alone. In experiment {e['k']} these differed between the two sides at "
            f"once: {wk.together_text(rule)}. Here only {x['what']} is as it was with that set-up: before the work, bring "
            f"about {say(x, 'with')}" + ("" if x["what"] == "held" else " (the state line shows it)")
            + f". Everything else stays as the lines above have it: {', '.join(say(t, 'without') for t in rest)}. "
              f"Do the work only once both hold.")
        h["prediction"] = {"when": f"the first time the agent does the work with {say(x, 'with')} and {', '.join(say(t, 'without') for t in rest)}",
                           "what": res}
        # the field the program reads at each turn of work: the one changed alone at its values with the set-up; when
        # what is held is the one changed, the first other field at its values without it (it must not have moved)
        rd = x if x["what"] != "held" else next((t for t in rest if t["what"] != "held"), None)
        if rd:
            mine, theirs = (rd["with"], rd["without"]) if rd is x else (rd["without"], rd["with"])
            low = mine[1] < theirs[0]
            h["reads"] = [rd["what"], "at_most" if low else "at_least", float(mine[1] if low else mine[0])]
            if rd is x:
                h["fail_range"] = [rd["what"], theirs[0], theirs[1], ((rule.get("evidence") or {}).get("without") or [0, 0])[1]]
        h.update(start_step=None, milestone=list(e["milestone"]), checkpoint=[fp["checkpoint"], fp["checkpoint_step"]],
                 differs_from=f"experiment {e['k']}, with one of the things that changed together there changed alone",
                 separation_test={"of": f"{self.task}_{self.seed}/e{e['k']}", "changed": x["what"], "to": say(x, "with"),
                                  "kept": [say(t, "without") for t in rest]})
        return h

    # ---------------------------------------------------------------- a generalization is tested before it is kept
    def generalization_tests(self, fp: dict, e: dict, gen: dict, rule: dict, fixed_commands: bool) -> tuple[list, list]:
        """(hypotheses to run, tests left untested with the reason). A test of the generalization is run when it
        changes the object only and the records hold that object: its text names a kind of block that the game
        counted as broken in an episode of this timeline or a rollout of this experiment, other than the rule's own.
        The hypothesis is the Supported experiment's own (same set-up, same work, same other side, same save) with
        the work done on that kind; for a rule whose effect is an item, the item is the one the records show that
        kind giving. At most loop.generalize_tests of them."""
        tests = [t for t in gen.get("tests") or [] if isinstance(t, dict) and str(t.get("change", "")).strip()]
        left = lambda t, why: f"{str(t['change']).strip()} ({why})"  # noqa: E731
        limit = int(L.get("generalize_tests") or 0)
        if not limit or not tests:
            return [], [left(t, "tests of a generalization are not run: loop.generalize_tests 0") for t in tests]
        if fixed_commands:
            return [], [left(t, "the experiment replayed fixed commands from a success: it cannot be pointed at another thing") for t in tests]
        if not hasattr(self.dom, "broke_kinds"):
            return [], [left(t, "the records do not count what was broken per kind") for t in tests]
        kinds, gives, alone, empty = Counter(), {}, Counter(), Counter()
        eps = [Path(q["episode"]) for q in self.st["timeline"]] + [Path(r["episode"]) for r in (e.get("rollouts") or []) + (e.get("other_side_rollouts") or [])]
        for ep in dict.fromkeys(eps):
            if not (ep / "vlm" / "turns.jsonl").exists():
                continue
            bk = self.dom.broke_kinds(ep) or {}
            for t in self.dom.turns(ep):
                ks = bk.get(t["turn"]) or {}
                kinds.update(ks.keys())
                if len(ks) == 1 and self.dom.turn_gains(t):
                    gives.setdefault(next(iter(ks)), Counter()).update(self.dom.turn_gains(t).keys())
                if len(ks) == 1:
                    alone[next(iter(ks))] += 1
                    empty[next(iter(ks))] += not self.dom.turn_gains(t)
        own = set(rule.get("object") or []) | set(rule.get("not_on") or [])
        nothing = {x for x in alone if 2 * empty[x] > alone[x]}  # in most turns that broke only this kind, nothing came in
        run, untested = [], []
        words = lambda x: " ".join(str(x).lower().replace("_", " ").split())  # noqa: E731
        for t in tests:
            # 12-28: only a kind that showed the rule's own symptom in the records (broken, nothing came in): the
            # first version picked dirt for a rule about stone giving nothing, which gives its item on both sides
            named = [x for x in kinds if x not in own and x in nothing and re.search(rf"\b{re.escape(words(x))}\b", words(t["change"]))]
            if not named:
                untested.append(left(t, "it names no other thing that the records show broken with nothing coming in"))
                continue
            if len(run) >= limit:
                untested.append(left(t, f"more than loop.generalize_tests ({limit})"))
                continue
            x = max(named, key=lambda z: (len(z), kinds[z]))
            stage = rule.get("effect") == STAGE_EFFECT
            result, ms = e["hypothesis"]["result"], list(e["milestone"])
            if not stage:
                y = gives.get(x)
                if not y:
                    untested.append(left(t, f"the records do not show what {x} gives"))
                    continue
                y = y.most_common(1)[0][0]
                result, ms = f"gain {y}", [y, self.dom.count_at(Path(fp["episode"]), fp["checkpoint_step"], y) + 1]
            note = (f"\nThis experiment does the same on another thing: wherever the lines above work on a thing, do that "
                    f"work on {x} instead (the nearest {x}; find one first if none is in reach), with everything else as written.")
            h = json.loads(json.dumps({f: e[f] for f in ("hypothesis", "change", "plan", "prediction", "other_side", "reads",
                                                         "fail_range", "way_kind", "ground") if f in e}))
            h["hypothesis"] = {"situation": e["hypothesis"]["situation"], "action": f"the same work ({e['hypothesis']['action']}) done on {x} instead", "result": result}
            h["statement"] = f"In {e['hypothesis']['situation']}, the same work ({e['hypothesis']['action']}) done on {x} instead leads to {result}."
            h["change"]["do"] = str(h["change"].get("do", "")).rstrip() + note
            if isinstance(h.get("other_side"), dict) and isinstance(h["other_side"].get("change"), dict):
                h["other_side"]["change"]["do"] = str(h["other_side"]["change"].get("do", "")).rstrip() + note
            h["prediction"] = {"when": f"the first time the agent does the work on {x} with the set-up", "what": result}
            h.update(start_step=None, milestone=ms, object_kinds=[x], checkpoint=[fp["checkpoint"], fp["checkpoint_step"]],
                     differs_from=f"the same experiment as e{e['k']}, on another thing",
                     generalization_test={"object": x, "of": f"{self.task}_{self.seed}/e{e['k']}", "rule": gen.get("rule", ""), "test": str(t["change"]).strip()})
            run.append(h)
        return run, untested

    def _propose(self, fp, state, log_text, gains_txt, diff_txt, two):
        # loop.share_experiments: what the other episodes on this store tested or are testing for this item
        tested = wk.tested_lines(wk.experiments(self.store), fp["milestone"][0], self.me, L.get("in_test_hours", 6),
                                 table=not L.get("stage_verdicts")) if L.get("share_experiments") else ""
        # loop.stage_verdicts (12-28): one table over this attempt's experiments and the other episodes': per condition
        # tested, what each stage of the work showed and which stage is still open
        stages = ""
        if L.get("stage_verdicts"):
            others = wk.table_rows(wk.tested_rows(wk.experiments(self.store), fp["milestone"][0], self.me, L.get("in_test_hours", 6))) if L.get("share_experiments") else []
            stages = wk.stage_table(self.stage_rows(fp) + others)
        return hypothesis.propose(self.instruction, self.dom.commands(), self.milestone_lines(), fp, state,
                                  log_text, wk.lines(self.knowledge()),
                                  fp["record"], self.dom.plan(self.src), self.events, self.dom.vocabulary, gains_txt,
                                  untried_on=L.get("untried", False),
                                  common_sense=L.get("common_sense", False), differences=diff_txt, other_side=two,
                                  frames=self.propose_frames(fp), tried=self.tried(fp), tested=tested,
                                  **({"stages": stages} if stages else {}),
                                  **({"fixed_kinds": True} if L.get("candidate_kinds") == "items_actions" else {}))

    def experiment(self, k: int, fp: dict) -> bool:
        """One hypothesis at fp (2.-5.); True when the task succeeded in one of its episodes."""
        p = self.st["timeline"][fp["part"]]
        # the kinds of block that broke at the failed turns (no item came), over the timeline's parts from the failure
        # point's on; None where the episodes carry no count per kind
        self.ref_kinds = None
        if hasattr(self.dom, "broke_kinds"):
            ks_ = set()
            for q_ in self.st["timeline"][fp["part"]:]:
                bk_ = self.dom.broke_kinds(Path(q_["episode"]))
                if bk_ is None:
                    continue
                obj_k = self.object_turns(Path(q_["episode"]), fp["milestone"][0], q_["until"]) if L.get("object_turns") else None
                for t_ in self.dom.turns(Path(q_["episode"]), q_["until"]):
                    if not self.dom.turn_gains(t_) and (obj_k is None or t_["turn"] in obj_k):
                        ks_ |= set(bk_.get(t_["turn"]) or {})
            self.ref_kinds = ks_ or None
            if ks_:
                log(f"  kinds of block broken at the failed turns: {sorted(ks_)}")
                if True:
                    f_, a_, why_ = explained_by_rules(self.dom, [(q_["episode"], q_["until"]) for q_ in self.st["timeline"][fp["part"]:]],
                                                      ks_, fp["milestone"][0], wk.supported(self.knowledge()))
                    if a_:
                        log(f"  {len(a_)} of {len(f_)} failed turns are accounted for by a stored rule ({why_}); {len(f_) - len(a_)} are not")
                    # 12-29 (t_ours_b5 o1_iron_06 e1): the light rule was stored, 22 of 67 failed turns were its own, the
                    # contrast over the other 45 named hand_damage (gains at 1 to 31, short at 44 to 120) — and the
                    # experiment started from the save before the FIRST failed turn (step 3645, a light failure, the
                    # pickaxe at 20): the other side never held a worn pickaxe and nothing parted. The failure still to
                    # explain begins at the first failed turn no stored rule accounts for: the restart point is the last
                    # save before that turn, when it lies after the usual one.
                    if a_ and len(a_) < len(f_) and L.get("restart_at_unexplained", True):
                        try:
                            # the turns that broke the kind the item comes from and lost it (broke_split: the item
                            # counted in the turn before or after too; stone broken on the way is no failed turn)
                            ep_u, it_u = Path(fp["episode"]), fp["milestone"][0]
                            lost_ = (broke_split(self.dom, [ep_u], it_u).get(str(ep_u)) or {}).get("lost") or []
                            conds_ = [c for k_ in wk.supported(self.knowledge()) for r_ in [k_.get("rule") or {}] if r_.get("effect") == f"gain {it_u}"
                                      for c in r_.get("conditions") or [] if isinstance(c.get("value"), (int, float))]
                            rv_u = self.dom.row_values(ep_u)
                            holds_ = lambda n: all(not isinstance((rv_u.get(n) or {}).get(c["field"]), (int, float)) or  # noqa: E731
                                                   ((rv_u[n][c["field"]] >= c["value"]) if c["op"] == ">=" else (rv_u[n][c["field"]] <= c["value"])) for c in conds_)
                            open_ = sorted(n_ for n_ in lost_ if holds_(n_))
                            t0_ = next((t_["t0"] for t_ in self.dom.turns(ep_u) if open_ and t_["turn"] == open_[0]), None)
                            sv_ = [x for x in self.dom.checkpoints(ep_u) if t0_ is not None and x <= t0_ and (ep_u / "ckpt" / f"s{x:06d}.zip").stat().st_size]
                            if sv_ and max(sv_) > int(fp["checkpoint_step"]):
                                log(f"  restart moved from step {fp['checkpoint_step']} to step {max(sv_)}: the last save before T{open_[0]}, the first of "
                                    f"{len(open_)} turns that lost {it_u} with every stored condition holding ({len(lost_) - len(open_)} lost it where a stored condition did not hold)")
                                fp["checkpoint"], fp["checkpoint_step"] = str(ep_u / "ckpt" / f"s{max(sv_):06d}.zip"), max(sv_)
                        except Exception as ex:  # the choice of the restart point must not stop the loop
                            log(f"  restart point not moved: {ex}")
                    if f_ and len(a_) == len(f_) and L.get("skip_explained"):
                        self.st["done"] = (f"every failed turn at {fp['milestone'][0]} is accounted for by a stored rule ({why_}): "
                                           "nothing new to test here")
                        return False
        # 12-29 (t_ours_a1 o1_iron_02): "smelt with coal" was in the store from another task, Supported; this loop
        # tested it eight more times (the other side took coal itself, Unclear each time) and held the level open
        # for two hours. A failed turn of a helper command is accounted for when a stored rule for the same command
        # and result names arguments and the turn gave another value for one of them. When every failed turn of the
        # failure point is such a one there is nothing new to test here. (Exact arguments, no bound to get wrong:
        # this is on while loop.skip_explained, which reads numeric bounds, stays off.)
        if L.get("skip_explained_commands", True):
            it_ = fp["milestone"][0]
            stored_ = [dict(x.split("=", 1) for x in str((k_.get("rule") or {}).get("command") or "").split() if "=" in x) | {"type": (k_.get("rule") or {}).get("action")}
                       for k_ in wk.supported(self.knowledge()) if (k_.get("rule") or {}).get("command") and (k_.get("rule") or {}).get("effect") == f"gain {it_}"]
            if stored_:
                f_c, a_c = 0, 0
                for q_ in self.st["timeline"][fp["part"]:]:
                    for t_ in self.dom.turns(Path(q_["episode"]), q_["until"]):
                        c_ = t_["cmd"]
                        if c_.get("item") != it_ or it_ in self.dom.turn_gains(t_) or c_.get("type") in ("keys", "steve"):
                            continue
                        same_ = [r_ for r_ in stored_ if r_["type"] == c_.get("type")]
                        if not same_:
                            continue
                        f_c += 1
                        named_ = {k: {r_[k] for r_ in same_ if k in r_} for r_ in same_ for k in r_ if k not in ("type", "item")}
                        a_c += any(k in c_ and str(c_[k]) not in vs for k, vs in named_.items())
                if f_c:
                    log(f"  {a_c} of {f_c} failed commands for {it_} gave an argument a stored rule names with another value")
                if f_c and a_c == f_c:
                    self.st["done"] = f"every failed command for {it_} is accounted for by a stored rule: nothing new to test here"
                    return False
        if fp.get("restart_default"):  # the last experiment started from an earlier save: back to the restart point
            fp["checkpoint"], fp["checkpoint_step"] = fp.pop("restart_default")
        # a hypothesis the program set for this experiment (a test of a generalization, generalization_tests; one of two
        # things that changed together changed alone, separation_test): no
        # proposal is asked for; it starts from the save its source experiment started from, and the turns that
        # count as work are those on the kind of thing it names
        pend = fp.pop("pending", None)
        if pend:
            if pend.get("checkpoint") and pend["checkpoint"][1] != fp["checkpoint_step"]:
                fp["restart_default"] = [fp["checkpoint"], fp["checkpoint_step"]]
                fp["checkpoint"], fp["checkpoint_step"] = pend.pop("checkpoint")
            pend.pop("checkpoint", None)
            if pend.get("object_kinds"):
                self.ref_kinds = set(pend["object_kinds"])
            log(f"  hypothesis set by the program: {pend['statement'][:160]}")
        ck, item = fp["checkpoint_step"], fp["milestone"][0]
        restart = next((t["turn"] for t in self.dom.turns(Path(fp["episode"]), p["until"]) if t["t0"] >= ck), None)
        window = L["window_steps"] if (L.get("window_past_horizon", True) or not self.horizon) else min(L["window_steps"], max(1, self.horizon - ck))
        markers = {restart: ["-- Restart point: the experiment starts here --"]} if restart is not None else {}
        state = self.dom.state_line(Path(fp["episode"]), ck, window)
        # 12-25 s36b: the restart point held no coal and no torch, so "a torch next to the furnace" needed an 11-step
        # set-up and three experiments in a row never reached it; 4000 steps earlier the agent held coal. The proposal
        # may start its experiment from an earlier save of the same episode where the agent held what the set-up needs:
        # the latest save of each different set of held things, newest first.
        def sig_(line):  # what was held, and the state where the agent stood (12-25 dark_wear: the agent stood in daylight at earlier saves; four set-ups that climbed back up to it failed)
            return (tuple(sorted(re.findall(r"(\w+) \d+", line.split("inventory:")[-1]))),
                    tuple(re.findall(r", (light|can_see_sky) ([\d.]+)", line.split("inventory:")[0])))
        earlier, seen_ = {}, set(sig_(state))  # the latest save of each set of held things, and of each state stood in
        # 12-27 s105: after a continuation the restart point lies in the timeline's latest part (deep in the mine, light
        # 0, no blocks left to climb with): the light experiments spent an hour each on getting out and were NOT
        # TESTED four times. The earlier saves offered are those of the whole timeline up to the restart point, not
        # only of its latest part: the agent stood in every state it has been in at one of them.
        save_of = {}  # step -> its save file, over the timeline's parts up to the failure point's
        for q_ in self.st["timeline"][:fp["part"] + 1]:
            for x in self.dom.checkpoints(Path(q_["episode"])):
                f_ = Path(q_["episode"]) / "ckpt" / f"s{x:06d}.zip"
                if q_.get("start_step", 0) <= x < ck and (q_["until"] is None or x <= q_["until"]) and f_.exists() and f_.stat().st_size:
                    save_of[x] = (Path(q_["episode"]), f_)
        if L.get("earlier_restarts"):
            for s_ in sorted(save_of, reverse=True):
                line_ = self.dom.state_line(save_of[s_][0], s_, window)
                kinds_ = sig_(line_)
                if set(kinds_) - seen_:
                    seen_ |= set(kinds_)
                    earlier[s_] = line_
                if len(earlier) >= int(L["earlier_restarts"]):
                    break
            # 12-25 s52 (dark_wear): the proposal started from a save in light 11, but no stone was there, and the
            # rollouts walked down into the dark again. Each line also says where the thing was next worked on after
            # that save, and the saves right before work on the thing in a state not yet listed are added.
            ep_ = Path(fp["episode"])
            tt_ = {t["turn"]: t for t in self.dom.turns(ep_, p["until"])}
            obj_ = sorted(self.object_turns(ep_, item, p["until"])) if L.get("object_turns") else []
            for n_ in obj_:
                sv_ = self.dom.save_before(ep_, n_)
                if not sv_ or not sv_[0] or not (p.get("start_step", 0) <= sv_[1] < ck) or sv_[1] in earlier:
                    continue
                line_ = self.dom.state_line(ep_, sv_[1], window)
                if set(sig_(line_)[1:]) - seen_:
                    seen_ |= set(sig_(line_)[1:])
                    earlier[sv_[1]] = line_
            for s_ in list(earlier):
                nxt = next((n_ for n_ in obj_ if n_ in tt_ and tt_[n_]["t0"] >= s_), None)  # 12-27 s98: KeyError 265, a turn of the frames reading that the episode's turns up to the failure do not hold
                if nxt is not None:
                    at_ = self.dom.state_line(ep_, tt_[nxt]["t0"], window).split(", inventory:")[0].split("steps, ")[-1]
                    earlier[s_] += f"; the thing was next worked on at step {tt_[nxt]['t0']} (T{nxt}; {at_})"
            if earlier:
                state += "\nearlier saves the experiment may start from instead:\n" + "\n".join(earlier[x] for x in sorted(earlier, reverse=True))
        # pool episodes are shown only through their gains of the item: only those are looked at
        self.observe([p["episode"] for p in self.st["timeline"]] + [e for e in self.pool() if self.dom.gains(e, item)])
        gains_txt = self.gains(item)
        diff_txt = self.differences(fp)
        # 12-22: an experiment whose set-up did not hold at the work did not test its candidate (record: NOT TESTED).
        # It goes first, to be tested again with the set-up kept until the work, at most loop.retest_max times
        # (the proposal did not take it up again by the prompt alone: blunt_pick_fast, 10:43).
        again = fp.setdefault("retested", {})
        settled = {r["statement"] for r in fp["record"] if r.get("verdict") in ("Refuted", "Supported")}  # 12-25 s34b: tested again after its Refuted (40 minutes)
        open_ = [r for r in fp["record"] if "NOT TESTED" in str(r.get("observed")) and again.get(r["statement"], 0) < L.get("retest_max", 2)
                 and r["statement"] not in settled]
        if open_ and L.get("setup_check") and not pend:
            r = open_[-1]
            again[r["statement"]] = again.get(r["statement"], 0) + 1
            diff_txt = (f"- nothing to compare with; NOT TESTED so far and to be tested again now, before every other line: "
                        f"{r['statement']} In its experiment the set-up was lost before the work ({r['observed'][:700]}); "
                        f"the agent could change it: do the same set-up right at the thing, immediately before the work\n" + diff_txt)
            log(f"  to be tested again: {r['statement'][:140]}")
        if L.get("object_turns") and diff_txt:
            # 12-22: the thing the failed work was done on, as the rows name it (judge.acted_on). Without it the
            # proposal named another thing (blunt_pick_fast: "a grey stone block" for work that failed on coal ore),
            # the set-up was done there, and it was lost before the ore.
            f_ = Path(fp["episode"]) / "vlm" / (f"acted_on_frames_{item}_latest.json" if L.get("object_frames") else f"acted_on_{item}.json")
            thing = json.loads(f_.read_text()).get("thing") if f_.exists() else ""
            # 12-25 s29a: the failed work was "smelt iron_ingot" and the thing was read from the mining turns ("gray stone
            # block with tan spots", the ore), so the experiment smelted "at" an ore block. A command that asks for the item
            # by name works on what the domain says it works on (Domain.works_on).
            seg_ = [t for t in self.dom.turns(Path(fp["episode"]), p["until"]) if fp["segment"][1] is not None
                    and fp["segment"][1] <= t["turn"] <= fp["segment"][2] and not self.dom.turn_gains(t)]
            things_ = [x for x in (self.dom.works_on(t) for t in seg_ if self.dom.asks_for(t) == item) if x]
            if things_:
                thing = things_[-1]
            if thing:
                diff_txt = (f"- the thing the failed work was done on, to be named in the situation, the action and both "
                            f"sides of the experiment: {thing}. The set-up is done at such a thing and the work is done on "
                            f"it, on both sides.\n" + diff_txt)
        # 12-27 (dark_wear): the pickaxe was worn, the struck block hardly ever broke, and every candidate ("under the
        # open sky", "next to andesite") was tested for "gain cobblestone" and Refuted 0/3 — a condition of the later
        # stage (the broken block gives the item) cannot show while the earlier stage (the block breaks) fails. Where
        # the work fell short is read from the frames of the failed turns, once per failure point: when the thing
        # worked on was mostly still there, the result under test is that it gives way, not the item.
        if L.get("stage_reading", True) and L.get("object_turns") and L.get("object_frames") and "stage" not in fp \
                and fp["segment"][1] is not None:
            # the failed turns of the timeline's parts from the failure point's part on (after a continuation: the
            # parts played with the new knowledge), the latest loop.stage_turns of them
            # 12-28 (user: the whole episode is read): loop.fell_short_turns 0 reads every failed turn of work, not the
            # latest loop.stage_turns (seen: 8 of 175 failed turns decided at which stage the work fell short)
            w_, got_, th_, left_ = [], {}, "", (L.get("fell_short_turns", L.get("stage_turns", 8)) or 10 ** 9)
            for q_ in reversed(self.st["timeline"][fp["part"]:]):
                if left_ <= 0:
                    break
                ep_ = Path(q_["episode"])
                fr_, rows_ = self.dom.turn_frames(ep_), self.dom.action_rows(ep_)
                obj_ = self.object_turns(ep_, item, q_["until"])
                wq_ = [t["turn"] for t in self.dom.turns(ep_, q_["until"]) if fp["segment"][1] <= t["turn"] <= fp["segment"][2]
                       and t["turn"] in obj_ and t["turn"] in fr_ and not self.dom.turn_gains(t)
                       and t["cmd"].get("type") in ("keys", "steve")][-left_:]
                f2_ = ep_ / "vlm" / f"acted_on_frames_{item}_latest.json"
                th_ = th_ or (json.loads(f2_.read_text()).get("thing", "") if f2_.exists() else "")
                brk_ = self.dom.broke(ep_)
                if brk_ is not None:
                    got_.update({n: ("gone" if brk_.get(n, 0) > 0 else "there") for n in wq_})
                elif wq_:
                    got_.update(judge.stage_frames(item, th_, [(n, rows_.get(n, ""), *fr_[n]) for n in wq_], self.events))
                w_, left_ = wq_ + w_, left_ - len(wq_)
            fp["stage"] = {"there": sum(v == "there" for v in got_.values()), "gone": sum(v == "gone" for v in got_.values()),
                           "turns": len(w_), "thing": th_}
            log(f"  where the work fell short, from {len(w_)} failed turns: the thing was still there in "
                f"{fp['stage']['there']}, gone with nothing coming in in {fp['stage']['gone']}")
        st_ = fp.get("stage") or {}
        early = bool(st_.get("there", 0) >= 2 and st_["there"] > st_.get("gone", 0))
        if early and diff_txt:
            diff_txt = (f"- where the work fell short: in {st_['there']} of {st_['turns']} failed turns the thing worked on "
                        f"({st_.get('thing') or 'see the frames'}) was still there at the end of the turn; the work did not get "
                        f"through it. The hypothesis is about this stage: what makes the same work get through the thing. Its "
                        f"result is \"the thing worked on gives way (is gone at the end of the work)\", not the item; whether an "
                        f"item then comes is a later question. Candidates that could only decide whether a thing that gave way "
                        f"leaves an item are not tested now.\n" + diff_txt)
        others = [o for o in dict.fromkeys(re.findall(r"gains of (\w+) ", diff_txt)) if o != item]
        if not gains_txt and others:  # the item was never gained: the gains of the items the difference was seen on,
            # so the change can repeat the commands that brought them in
            gains_txt = "\n\n".join(g for o in others[:2] if (g := self.gains(o, other=True)))
        two = bool(L.get("other_side") and diff_txt)
        log_text = self.dom.log(self.parts(), self.items(), markers)
        # 12-25 s54: "after two set-ups that did not come about, another way" stood in the instructions and the same
        # climb was repaired five times. The loop keeps it: the commands that failed in the set-ups of the last two
        # experiments in a row that tested nothing are named as not to be used, and an answer that uses one is asked
        # again.
        run_, avoid = [], ""
        for e_ in reversed([x for x in self.st["experiments"] if x["failure_point"]["milestone"] == fp["milestone"]]):
            if not (e_.get("outcome") or {}).get("untested"):
                break
            run_.append(e_)
        banned = sorted({c for e_ in run_[:2] for c in (e_["outcome"].get("failed_setup_commands") or [])}) if len(run_) >= 2 else []
        if len(run_) >= 2:
            avoid = ("These set-ups did not come about, two experiments in a row:\n" + "\n".join("- " + e_["change"]["do"][:400] for e_ in run_[:2])
                     + ("\nThe next experiment keeps that condition (\"" + ((run_[0].get("hypothesis") or {}).get("situation") or "")[:200] + "\") and "
                        "starts from one of the listed earlier saves: the latest one where the condition already held where the agent "
                        "stood, or where the agent held what the set-up needs. Give its step as \"start_step\" and write \"do\" from "
                        "there. Do not propose another candidate." if earlier else
                        "\nThe next experiment brings its condition about another way (another thing the agent holds or can make, "
                        "another place), or tests another candidate.")
                     + (f" Its \"do\" does not use: {', '.join(banned)}." if banned else ""))
            if L.get("setup_plan"):  # the ways were planned and run in order (setup_plan): none is left for that condition
                banned, earlier_req = [], False
                avoid = ("These set-ups did not come about:\n" + "\n".join("- " + e_["change"]["do"][:300] for e_ in run_[:3])
                         + "\nEvery planned way to bring that condition about was run. It stays open in <record>; test another candidate now.")
            log(f"  two set-ups in a row did not come about: another way asked for" + (f" (not: {', '.join(banned)})" if banned else ""))
        # 12-25 s55: told to take another way, the proposal dropped the condition instead (light, the best-grounded
        # candidate) and went on to cheap ones. The condition stays and the way changes: an experiment that tested
        # nothing is followed by the next way its own proposal listed (hypothesis.STEPS "Ways"), with no new proposal.
        hyp, last_ = pend, next((x for x in reversed(self.st["experiments"]) if x["failure_point"]["milestone"] == fp["milestone"]), None)
        if not pend and last_ and (last_.get("outcome") or {}).get("untested") and fp.get("ways_left") and fp.get("ways_of"):
            w_ = fp["ways_left"].pop(0)
            hyp = json.loads(json.dumps(fp["ways_of"]))
            hyp["change"]["do"] = w_["do"].strip()
            hyp["start_step"] = w_.get("start_step") if isinstance(w_.get("start_step"), int) else None
            log(f"  same hypothesis, next way ({len(fp['ways_left'])} left): {hyp['change']['do'][:200]}")
        # 12-25 s57b: "light" was Refuted with the smelt given planks; the failed attempt had also given it coal
        # (<tried>), and the next proposal went on to "dirt next to the furnace". A verdict reached with the work
        # done one way says nothing about the other ways the failed attempt did it: the loop names the pair that
        # is still open and the proposal writes its experiment.
        if not hyp and L.get("open_pair", True) and last_ and last_.get("verdict") == "Refuted" and not (last_.get("outcome") or {}).get("untested"):
            sig = lambda c: json.dumps({k_: v_ for k_, v_ in c.items() if k_ != "n"}, sort_keys=True)  # noqa: E731
            done_ = Counter(sig(t["cmd"]) for r in last_["rollouts"] if (Path(r["episode"]) / "vlm" / "turns.jsonl").exists()
                            for t in self.dom.turns(Path(r["episode"])) if self.dom.asks_for(t) == item and item not in self.dom.turn_gains(t))
            seen_w = [sig(t["cmd"]) for t in self.dom.turns(Path(fp["episode"]), p["until"]) if self.dom.asks_for(t) == item]
            used = done_.most_common(1)[0][0] if done_ else None
            sit = (last_.get("hypothesis") or {}).get("situation", "")
            fp.setdefault("paired", [])
            open_ = [w for w in dict.fromkeys(seen_w) if used and w != used and [sit, w] not in fp["paired"]]
            if open_:
                fp["paired"].append([sit, open_[0]])
                avoid = (avoid + "\n\n" if avoid else "") + (
                    f"The next hypothesis is set: the condition of the last experiment (\"{sit}\") was tested only with the work done as "
                    f"{used}, and the failed attempt also did the work as {open_[0]}. Test that condition together with the work "
                    f"done as {open_[0]}: same condition, the work as that command, everything it needs in hand (a listed save "
                    f"where the agent held it, if not held now). Do not propose another candidate.")
                log(f"  open pair: the last condition with the work as {open_[0]}")
        # 12-26: a result that needs two conditions at once is not found by changing one at a time: each alone is
        # Refuted. The verdicts say only "not enough alone". So when two or more conditions stand Refuted at this
        # failure point, the next experiment brings them about together (the program sets this, the proposal writes
        # it). If the result follows, the conjunction is what is stored.
        if (not hyp and L.get("together", True) and last_ and last_.get("verdict") == "Refuted"
                and not (last_.get("outcome") or {}).get("untested") and "The next hypothesis is set" not in (avoid or "")):
            fp.setdefault("together_at", [])
            alone = [x for j, x in enumerate(self.st["experiments"]) if x["failure_point"]["milestone"] == fp["milestone"]
                     and x.get("verdict") == "Refuted" and not (x.get("outcome") or {}).get("untested")
                     and j not in fp["together_at"]
                     # 12-26 s68 flint_age: "hand air", "hand dirt", "dirt next to the log" were put together again and
                     # again; none had a ground. Only a condition the observations spoke for is "not enough alone".
                     and str(x.get("ground") or "nothing").strip().lower().rstrip(".") != "nothing"]
            sits = list(dict.fromkeys((x.get("hypothesis") or {}).get("situation", "") for x in alone if x.get("hypothesis")))
            fp.setdefault("together_sets", [])
            if len(sits) >= 2 and sorted(sits) not in fp["together_sets"]:
                fp["together_sets"].append(sorted(sits))
                fp["together_at"].append(len(self.st["experiments"]))
                avoid = (avoid + "\n\n" if avoid else "") + (
                    "The next hypothesis is set: each of these conditions was brought about alone and the result did not "
                    "follow:\n" + "\n".join("- " + x for x in sits) + "\nThat shows only that none is enough alone. Test them "
                    f"together: one situation in which up to {L.get('together_max', 3)} of them hold at once (those the rows and "
                    "frames ground best, and that can hold at the same time), the same work. Do not propose another candidate.")
                log(f"  together: {len(sits)} conditions that were Refuted alone")
        # 12-26 (user): "if it ever worked, even by chance, start from there; if it never did, change the failure — people
        # do the same". s77 smelter: the smelt failed 17 times in the episode and worked in 5 of 6 rollouts whatever the
        # experiment set up; "what to add to the failure" had no answer, "what to take away from the success" has.
        # When a rollout at this failure point gave the item, the next experiment starts from that rollout's save
        # just before the turn that gave it: first side the same work again (nothing changed), other side one thing
        # that held there taken away, then the same work.
        succ = self.success_at(fp) if not hyp and L.get("from_success", True) and fp.get("from_success_n", 0) < L.get("from_success_max", 3) else None
        if succ and L.get("look_back", True):
            seen_ = self.look_back(k, fp, succ)
            if seen_:
                succ["diff"] += "\nSeen when both saved moments were opened again and the agent only looked around (not in the records of the turns):\n" + seen_
        if succ:
            fp["from_success_n"] = fp.get("from_success_n", 0) + 1
            fp["restart_default"] = [fp["checkpoint"], fp["checkpoint_step"]]
            fp["checkpoint"], fp["checkpoint_step"] = succ["ckpt"], succ["step"]
            ck = succ["step"]
            window = L["window_steps"] if (L.get("window_past_horizon", True) or not self.horizon) else min(L["window_steps"], max(1, self.horizon - ck))
            two = bool(L.get("other_side"))
            diff_txt = (diff_txt + "\n" if diff_txt else "") + succ["diff"]
            avoid = (avoid + "\n\n" if avoid else "") + (
                f"The next experiment is set, and it starts from a success, not from the failure. In rollout {succ['name']} the "
                f"work gave {item} at T{succ['turn']}. The experiment starts from that rollout's save at step {succ['step']}, just "
                f"before that turn (NOT from the restart point above), with everything as it was there:\n{succ['rows']}\n"
                "Values the program read at the turn that gave the item, and at the turns of the failed attempt that did the "
                f"same work and gave nothing:\n{succ['diff']}\n"
                "Write the hypothesis for ONE thing that held at the turn that gave the item and did not hold at the failed "
                "turns (a value above, what the frames or rows show of the place, what the command was given): 'where <that "
                "one thing> holds, <the work> leads to gain " + item + "'. change.do: only the commands of the rows above that "
                "did the work, unchanged, so that the item comes in again. other_side.change.do: from the same save, the "
                "fewest commands that take that one thing away and leave the rest as it is (block it, cover it, move the one "
                "step that loses it, give the command the other value), then the same work commands; there the item must not "
                "come in. Things already taken away in <record> without losing the item are not proposed again. "
                # 12-27 s83: the look back listed four differences (a lit torch near the place and none at the failed
                # work; light 12 against 6; the hotbar; the block in front) and the proposal took the block in front.
                "Order among the differences: first one that two sources show together, a thing seen in the looks whose "
                "presence accounts for a value that differs in the state lines (name both in the hypothesis); then a "
                "difference only one source shows. What the agent carries or faces only because of where the attempt "
                "had got to comes last.")
            log(f"  from a success: {succ['name']} T{succ['turn']}, save at step {succ['step']}; one thing is taken away on the other side")
        # loop.share_experiments (12-28): two loops side by side tested the same hypothesis, and one Refuted in an
        # episode was proposed again in the next: only Supported items were shared. A proposal whose signature is "in
        # test" in another loop on this store, or was Refuted there with the set-up held at values that meet its
        # condition, is not run: the proposal is asked again (loop.share_retries times) and told which one it was.
        # A hypothesis the program set itself (the next way of the same one, from a success, a pending test) is run.
        preset, shared_with = hyp is not None, None
        for share_try in range(1 + (int(L.get("share_retries", 2)) if L.get("share_experiments") else 0)):
            for _try in range(0 if hyp else 3 if (banned or (len(run_) >= 2 and earlier and not L.get("setup_plan"))) else 1):
                hyp = self._propose(fp, state + ("\n\n" + avoid if avoid else ""), log_text, gains_txt, diff_txt, two)
                # loop.candidate_kinds "items_actions" (ablation): a hypothesis that still reads a recorded field other than
                # what the hand holds is not of the allowed kinds; the field is not read for it
                if hyp and L.get("candidate_kinds") == "items_actions" and (hyp.get("reads") or [None])[0] not in (None, "held"):
                    log(f"  candidate kinds fixed: the proposal read {hyp['reads'][0]}; not read in this run")
                    hyp.pop("reads", None)
                if hyp:
                    hyp.setdefault("other_ways", [])  # 12-26 s64 mx: a proposal without the field skipped the set-up plan
                if not hyp or not (any(re.search(rf"\b{re.escape(c)}\b", hyp["change"]["do"]) for c in banned)
                                   or (len(run_) >= 2 and earlier and not L.get("setup_plan") and hyp.get("start_step") not in earlier)):
                    break
                self.events.append({"ev": "proposal_used_failed_setup_command", "do": hyp["change"]["do"][:300]})
            if not hyp:
                self.st["done"] = "proposal unparsable"
                return False
            if "other_ways" in hyp:  # a new proposal: its other ways wait for an experiment that tests nothing
                fp["ways_left"], fp["ways_of"] = list(hyp.pop("other_ways") or []), json.loads(json.dumps(hyp))
                if L.get("setup_plan") and not succ:  # from a success: the start and the commands are set, no plan of ways
                    # 12-26: what is tested and how it is brought about are two steps (designer/setup_plan.py). The ways
                    # come in a fixed order of kinds, the loop runs the first and walks down when one tests nothing.
                    import setup_plan
                    work_ = next((json.dumps(t["cmd"]) for t in reversed(self.dom.turns(Path(fp["episode"]), p["until"]))
                                  if self.dom.asks_for(t) == item), "")
                    # 12-26 s63b: the failed attempt's last command smelted with coal while the hypothesis kept planks, and
                    # the plan took the command: two things changed at once. The work is the one the proposal itself ends with.
                    last_ = [x for x in hyp["change"]["do"].strip().splitlines() if x.strip().startswith("{")]
                    work_ = last_[-1].strip() if last_ else work_
                    failed_ = [e_["change"]["do"][:300] for e_ in self.st["experiments"]
                               if e_["failure_point"]["milestone"] == fp["milestone"] and (e_.get("outcome") or {}).get("untested")]
                    # 12-26 (user): go back to the point that fits the hypothesis. The saves listed so far were picked
                    # before the hypothesis was known (12 of them, by what was held and where). Once the condition is
                    # known and a state field carries it, the program reads every save up to the restart point and adds
                    # the ones at which the condition held: the latest two and the one where it was strongest.
                    num_ = lambda line: {k_: float(v_) for k_, v_ in re.findall(r"\b([a-z_]+) (-?\d+(?:\.\d+)?)(?=,|$| )", line.split(", inventory")[0]) if k_ not in ("step", "window", "steps")}  # noqa: E731
                    rd_ = setup_plan.reads(hyp, num_(state.splitlines()[0]), self.events) if state and L.get("saves_by_condition") else None  # off unless set: no run has shown it is needed yet
                    if rd_ and L.get("saves_by_condition"):
                        f_, side_, v_ = rd_
                        ep_ = Path(fp["episode"])
                        fit_ = []
                        for s_ in self.dom.checkpoints(ep_):
                            if s_ >= ck or s_ < p.get("start_step", 0):
                                continue
                            line_ = self.dom.state_line(ep_, s_, window)
                            x_ = num_(line_).get(f_)
                            if x_ is not None and (x_ >= v_ if side_ == "at_least" else x_ <= v_):
                                fit_.append((s_, x_, line_))
                        pick_ = fit_[-2:] + ([max(fit_, key=lambda z: z[1] if side_ == "at_least" else -z[1])] if fit_ else [])
                        new_ = [z for z in dict.fromkeys(pick_) if z[0] not in earlier]
                        for s_, x_, line_ in new_:
                            earlier[s_] = line_ + f"; the condition under test held here ({f_} {x_:g})"
                        if new_:
                            head_ = state.split("\nearlier saves the experiment may start from instead:\n")[0]
                            state = head_ + "\nearlier saves the experiment may start from instead:\n" + "\n".join(
                                earlier[x] for x in sorted(earlier, reverse=True))
                        log(f"  condition read from the saves: {f_} {side_} {v_:g}: held at {len(fit_)} saves" + (f", added {[z[0] for z in new_]}" if new_ else ""))
                    ways_ = setup_plan.plan(hyp, work_, self.dom.commands(), state, set(earlier), failed_, self.events)
                    # 12-26 s71 dark_wear: "at a stone block clearly visible under ambient light" started from a save in
                    # light 12, the rollouts dug down into the dark, and the reading of the rows said the set-up held:
                    # Refuted 0/3 though no stone was struck in the light. When a state field carries the condition, whether
                    # it held at a turn of work is read from that field by the program, not judged from the text.
                    st_ = (earlier.get(ways_[0]["start_step"]) if ways_ and ways_[0]["start_step"] in earlier else state.splitlines()[0]) if state else ""
                    # 12-30: as below for a hypothesis from a success: a field a stored rule for this result already
                    # bounds is a known condition, held on both sides; it is not offered as the field under test
                    # (seen: "light at_least 8" read for "next to a torch, with a pickaxe less worn", light stored).
                    kn_ = {c_.get("field") for k_ in wk.supported(self.knowledge()) for r_ in [k_.get("rule") or {}]
                           if r_.get("effect") == f"gain {item}" for c_ in r_.get("conditions") or []}
                    fl_ = num_(state.splitlines()[0])
                    fl_ = {k_: v_ for k_, v_ in fl_.items() if k_ not in kn_} if isinstance(fl_, dict) and kn_ else fl_
                    rr_ = setup_plan.reads(hyp, fl_, self.events,
                                           set_up=f"starts from: {st_}\ndoes: {(ways_[0]['do'] if ways_ else hyp['change']['do'])[:600]}",
                                           other=str((hyp.get("other_side") or {}).get("situation") or "")) if state else None
                    hyp["reads"] = [{"y": "height"}.get(rr_[0], rr_[0]), rr_[1], rr_[2]] if rr_ else None
                    if rr_ and L.get("bound_from_turns", True):
                        # 12-27 (user: "빛이 얼마 이상 이런식으로 … 숫자가 들어가는게 고민이 필요"): the number in "light at
                        # least 14" was a guess of the proposal, and a right idea with a wrong number was Refuted or stored
                        # with a boundary nobody measured (15; 11; 14). The hypothesis says the field and the direction; the
                        # boundary of the test comes from the turns: beyond every value at which the work gave nothing.
                        f_ = hyp["reads"][0]
                        bv_ = self.dom.row_values(Path(fp["episode"]))
                        # 12-27 s103: for work that no command names (attack on stone) no failed turn was found here, the
                        # proposal's own number stayed (light at least 15), and rollouts that gained cobblestone at light
                        # 8 and 10 were read as "set-up did not hold". The failed turns are also the turns that worked on
                        # the thing and gave nothing (where the game counts it: got through the thing and gave nothing).
                        obj_f = self.object_turns(Path(fp["episode"]), item, p["until"]) if L.get("object_turns") else set()
                        brk_f = self.dom.broke(Path(fp["episode"])) if hasattr(self.dom, "broke") else None
                        fails_ = [(bv_.get(t["turn"]) or {}).get(f_) for t in self.dom.turns(Path(fp["episode"]))
                                  if item not in self.dom.turn_gains(t) and not self.dom.explained(t) and (
                                      self.dom.asks_for(t) == item or (t["turn"] in obj_f and (brk_f is None or brk_f.get(t["turn"], 0) > 0)))]
                        fails_ = [x for x in fails_ if isinstance(x, (int, float)) and not isinstance(x, bool)]
                        if fails_:
                            b_ = max(fails_) + 1 if rr_[1] == "at_least" else min(fails_) - 1
                            # 12-27 s99 (smelter_b): "under the open sky" got the bound can_see_sky at least 2, a value the
                            # field never takes, and the same hypothesis was "not tested" three times. The bound does not go
                            # past the values the field was ever recorded at, in any part of the timeline.
                            seen_ = [x for q_ in self.st["timeline"] for r_ in self.dom.row_values(Path(q_["episode"])).values()
                                     for x in [r_.get(f_)] if isinstance(x, (int, float)) and not isinstance(x, bool)]
                            if seen_:
                                b_ = min(b_, max(seen_)) if rr_[1] == "at_least" else max(b_, min(seen_))
                            hyp["reads"][2] = float(b_)  # the boundary comes from the turns alone, never from the proposal's number
                            hyp["fail_range"] = [f_, min(fails_), max(fails_), len(fails_)]
                        # 12-29: failed turns can have more than one cause (ore that left nothing in the dark and ore that
                        # left nothing under a worn pickaxe are both "failed"): beyond every failed value there is then no
                        # value left (light at least 15; the set-up "did not hold" at light 13 and 14 where the item came).
                        # Where the record has turns that did the work and got the item, the condition held at each of
                        # them: the boundary is the end of the gains on the side of the failed turns.
                        gr_ = (fp.get("gain_range") or {}).get(f_)
                        if gr_:
                            hyp["reads"][2] = float(gr_[0] if rr_[1] == "at_least" else gr_[1])
                            hyp["bound_from_gains"] = gr_
                    if rr_:
                        log(f"  condition read by the program at each turn of work: {hyp['reads'][0]} {rr_[1]} {hyp['reads'][2]:g}"
                            + (f" (the work gave nothing at {hyp['fail_range'][1]:g} to {hyp['fail_range'][2]:g}, {hyp['fail_range'][3]} turns)" if hyp.get("fail_range") else ""))
                    if ways_:
                        log("  set-up plan: " + " / ".join(f"{w['kind']}" + (f"@{w['start_step']}" if w['start_step'] else "") for w in ways_))
                        hyp["change"]["do"], hyp["start_step"] = ways_[0]["do"], ways_[0]["start_step"]
                        hyp["way_kind"] = ways_[0]["kind"]
                        fp["ways_left"], fp["ways_of"] = ways_[1:], json.loads(json.dumps(hyp))
            if succ and hyp and not hyp.get("reads"):
                # 12-28 s119: from a success the differences are written "<field> is A <> <field> is B" by the program
                # itself, the hypothesis took one ("where light is 15.0 ..."), and no field was read for it: the other
                # side worked with the field unchanged, got the item, and four experiments in a row were Unclear 3/6.
                # A hypothesis that names a recorded field with the value of the success is read from that field, in the
                # direction from the failure's value to the success's; the boundary comes from the failed turns, as for
                # any other hypothesis (beyond every value at which the work gave nothing).
                ep_f = Path(fp["episode"])
                bv_ = self.dom.row_values(ep_f)
                flds_ = {k_ for r_ in bv_.values() for k_, x_ in r_.items() if isinstance(x_, (int, float)) and not isinstance(x_, bool)}
                # the field is named with its value ("light is 15.0", "light 15.0") or without one ("hand_damage is lower
                # than at the failed turns", seen 12-28 20:13 in the table run): the name alone is enough, the values come
                # from the look back's lines below
                # 12-30 (t_ours_b5, deep stage): the hypothesis was "in light higher than at the failed turns, next to a
                # placed torch, with hand_damage lower than at the failed turns": the light is the stored rule's
                # condition, kept on both sides, and hand_damage is what is tested. The first field named was read
                # (light), the other side was run in the dark, and the experiment tested the stored rule once more.
                # A field that a stored rule for this result already bounds is a known condition: the field under
                # test is one that no stored rule names, where the hypothesis names one.
                known_f = {c_.get("field") for k_ in wk.supported(self.knowledge()) for r_ in [k_.get("rule") or {}]
                           if r_.get("effect") == f"gain {item}" for c_ in r_.get("conditions") or []}
                named_ = [m_.group(1) for m_ in re.finditer(r"\b([a-z]+(?:_[a-z]+)*)\b", hyp["hypothesis"]["situation"])]
                for f_ in [x_ for x_ in named_ if x_ not in known_f] + [x_ for x_ in named_ if x_ in known_f]:
                    # the look back's lines, as look_back writes them: "- at the gain: <f> is A ...; at the failed work: <f> is B ..."
                    d_ = re.search(rf"at the gain: [^;\n]*?\b{re.escape(f_)} (?:is )?(-?\d+(?:\.\d+)?)[^;\n]*; at the failed work: [^\n]*?\b{re.escape(f_)} (?:is )?(-?\d+(?:\.\d+)?)", succ.get("diff") or "")
                    if f_ not in flds_ or not d_ or float(d_.group(1)) == float(d_.group(2)):
                        continue
                    up_ = float(d_.group(1)) > float(d_.group(2))
                    obj_f = self.object_turns(ep_f, item, p["until"]) if L.get("object_turns") else set()
                    brk_f = self.dom.broke(ep_f) if hasattr(self.dom, "broke") else None
                    fails_ = [(bv_.get(t["turn"]) or {}).get(f_) for t in self.dom.turns(ep_f)
                              if item not in self.dom.turn_gains(t) and not self.dom.explained(t) and (
                                  self.dom.asks_for(t) == item or (t["turn"] in obj_f and (brk_f is None or brk_f.get(t["turn"], 0) > 0)))]
                    fails_ = [x for x in fails_ if isinstance(x, (int, float)) and not isinstance(x, bool)]
                    b_ = (max(fails_) + 1 if up_ else min(fails_) - 1) if fails_ else (float(d_.group(2)) + 1 if up_ else float(d_.group(2)) - 1)
                    b_ = min(b_, float(d_.group(1))) if up_ else max(b_, float(d_.group(1)))  # not past the value of the success itself
                    hyp["reads"] = [f_, "at_least" if up_ else "at_most", float(b_)]
                    hyp["reads_from_success"] = True
                    if fails_:
                        hyp["fail_range"] = [f_, min(fails_), max(fails_), len(fails_)]
                    log(f"  condition read by the program at each turn of work (from a success): {f_} {hyp['reads'][1]} {b_:g}"
                        + (f" (the work gave nothing at {min(fails_):g} to {max(fails_):g}, {len(fails_)} turns)" if fails_ else ""))
                    break
            if not L.get("share_experiments") or preset or succ:
                break
            shared_with = None
            try:
                shared_with = wk.blocking(wk.experiments(self.store), self.proposed_rule(fp, hyp, early), self.me, L.get("in_test_hours", 6))
            except Exception as ex:  # the shared file must not stop an experiment
                log(f"  experiments of the other loops not read: {ex}")
            if not shared_with:
                break
            self.events.append({"ev": "proposal_already_tested_elsewhere", "statement": hyp["statement"][:300],
                                "by": [shared_with.get("loop"), shared_with.get("task"), shared_with.get("k")], "verdict": shared_with.get("verdict")})
            log(f"  not run, {'in test' if shared_with.get('verdict') == wk.IN_TEST else 'Refuted'} in {shared_with.get('task')} e{shared_with.get('k')}: {hyp['statement'][:120]}")
            if share_try == int(L.get("share_retries", 2)):
                log("  no other proposal came: it is run here as well")
                break
            avoid = (avoid + "\n\n" if avoid else "") + (
                f"Not to be proposed again: \"{hyp['statement'][:300]}\". Another episode in this world "
                + ("is testing it right now" if shared_with.get("verdict") == wk.IN_TEST else
                   f"tested it with the set-up holding and the result did not follow ({str(shared_with.get('measured', ''))[:300]})")
                + ". Propose a hypothesis that differs from it in something it states: another condition, the condition "
                  "together with a second one, or another way of doing the work.")
            hyp = None
        if not succ and hyp.get("start_step") in earlier:
            s_ = hyp["start_step"]
            fp["restart_default"] = [fp["checkpoint"], fp["checkpoint_step"]]
            fp["checkpoint"], fp["checkpoint_step"] = str(save_of[s_][1] if s_ in save_of else Path(fp["episode"]) / "ckpt" / f"s{s_:06d}.zip"), s_
            ck = s_
            window = L["window_steps"] if (L.get("window_past_horizon", True) or not self.horizon) else min(L["window_steps"], max(1, self.horizon - ck))
            log(f"  starts from the earlier save at step {s_}: {earlier[s_][:160]}")
        if succ and hyp:
            # 12-27 s78: the proposal wrote the first side as the smelt alone; the save lay one turn before it (100 steps
            # of walking and digging), the rollouts smelted somewhere else and 0 of 3 gained the ingot. The first side
            # is the program's: the commands of the success rollout from the save to the turn that gave the item, as
            # they were. The other side does the same up to the work, then what the proposal takes away, then the work.
            lead, work_ = succ["cmds"][:-1], succ["cmds"][-1]
            say = ("Do exactly these commands, one per turn, in this order, and nothing else before them (they are the "
                   "commands that gave the item from this very save):\n")
            hyp["change"]["do"] = say + "\n".join(lead + [work_])
            if hyp.get("other_side"):
                away = [x for x in str(hyp["other_side"]["change"].get("do", "")).strip().splitlines() if x.strip()]
                hyp["other_side"]["change"]["do"] = (
                    "Do exactly these commands first, one per turn, in this order:\n" + "\n".join(lead) +
                    "\nThen take the one thing away:\n" + "\n".join(away) +
                    ("" if away and away[-1].strip().startswith("{") and json.dumps(json.loads(work_)) in away[-1] else "\nThen the work:\n" + work_))
            if not hyp.get("reads_from_success"):
                hyp.pop("reads", None)  # the condition holds at the save; whether it held is not a question on this side
            # 12-28 21:20: the field read from a success was set above and dropped here, so the turns were judged from
            # the rows ("lower hand_damage not brought about" at hand_damage 8) and the other side, which worked at
            # hand_damage 7 to 13, was never seen to have kept the condition. A field that changes during the work
            # (wear) is a question on this side too: it is read at every turn of both sides.
        if L.get("check_hypothesis") and not pend and not (two and hyp.get("other_side")):  # (the other side tests the condition itself) against the turns that met its situation and action without the result
            hyp = hypothesis.check(hyp, log_text, gains_txt, self.events, differences=diff_txt, other_side=two)
        if not pend:
            hyp["milestone"] = list(fp["milestone"])  # the result is checked as the failure point's milestone held
        m = re.match(r"gain (\w+)", hyp["hypothesis"]["result"])
        if not pend and m and m.group(1) != item and f"gains of {m.group(1)} " in diff_txt:
            # a difference seen on another item (the failure point's item was never gained): the result is checked
            # on that item, one more of it than held at the restart point
            hyp["milestone"] = [m.group(1), self.dom.count_at(Path(fp["episode"]), ck, m.group(1)) + 1]
            log(f"  result checked on {hyp['milestone'][0]} {hyp['milestone'][1]}, the item the difference was seen on")
        log(f"  e{k} at {item} {fp['milestone'][1]}: {hyp['statement'][:120]}")
        # 12-26 s72 (dark_wear): three ways in a row started in light 12 and the rollouts walked into the dark to find
        # stone: "not tested" three times. The condition the program reads at each turn of work is also given to the
        # rollout, as something to keep while it works, with the field of the state line that shows it.
        KEEP = "Keep this while you do the work: "
        if hyp.get("reads") and KEEP not in hyp["change"]["do"]:
            f_, side_, v_ = hyp["reads"]
            f_ = {"height": "y"}.get(f_, f_)
            hyp["change"]["do"] = hyp["change"]["do"].rstrip() + (
                f"\n{KEEP}the state line must show {f_} {side_.replace('_', ' ')} {v_:g} at the turn you work on the thing. "
                f"Read {f_} before each turn of that work. Where it does not hold, do not do the work: bring the condition "
                f"about there first, or go to another place where the thing is and the condition holds.")
        exp_f = self.dir / f"e{k}_experiment.json"
        exp_f.write_text(json.dumps({"hypothesis": {"change": hyp["change"], "plan": hyp["plan"]},
                                     "knowledge": wk.supported(self.knowledge()),
                                     "from_start": not fp["checkpoint"]}, indent=1, ensure_ascii=False))
        slots = queue.Queue()
        for j in range(L["parallel_rollouts"]):
            slots.put(j)

        fe = self.field_condition(diff_txt, hyp, fp)
        # 12-26 s75 smelter: a proposal with no other side went past the program's reading of the turns; "a furnace held in
        # the hand" was Supported 2/3 on the Designer's reading of an occurrence alone and stored. The turns are read
        # by the program whenever the result is an item; the other side is run when the proposal has one.
        # 12-27 (dark_wear, tool wear 0 of 10): "with a fresh pickaxe the stone gives cobblestone" was Refuted 0/3 — all
        # three rollouts struck with a fresh pickaxe and the block broke; the item did not come because the light rule
        # held it back. The work has stages (the block breaks; the block gives the item) and a rule on an earlier
        # stage is hidden behind the rule on the later one while the verdict reads only the item. A hypothesis whose
        # result is a stage, not the item, is judged by that result as the rows and what was seen show it
        # (judge.occurrence), not by the item count.
        if early and hyp.get("milestone") and re.match(r"\s*gain\b", str(hyp["hypothesis"].get("result", "")), re.I):
            # the program sets the result under test to the stage the failed turns did not reach
            hyp["hypothesis"]["result"] = "the thing worked on gives way: it is gone at the end of the work"
            hyp["prediction"] = {**hyp.get("prediction", {}), "what": "the thing worked on is gone at the end of the work (it broke), whether or not an item comes in"}
            hyp["statement"] = re.sub(r"leads to gain \w+", "makes the thing worked on give way (it breaks)", hyp.get("statement", ""))
        stage = bool(L.get("stage_results", True) and hyp.get("milestone")
                     and not re.match(r"\s*gain\b", str(hyp["hypothesis"].get("result", "")), re.I))
        if stage:
            hyp["stage_stop"] = True
            log(f"  result under test is a stage of the work, not the item: {hyp['hypothesis']['result'][:120]}")
        if L.get("share_experiments"):
            try:
                pr_ = self.proposed_rule(fp, hyp, early, fe)
                wk.experiment_started(self.store, *self.me, k, item, hyp["statement"], pr_, wk.signature(pr_))
                self.open_experiment = (k, item, hyp["statement"])
            except Exception as ex:
                log(f"  experiment not written to the shared file: {ex}")
        oc = bool(not stage and not fe and L.get("outcome_by_code") and hyp.get("milestone") and (two and hyp.get("other_side") or L.get("outcome_always", True)))
        if fe:
            log(f"  condition read by code: {fe['field']}, gains {'at least' if fe['side'] == 'below' else 'at most'} "
                f"{fe['edge']:g}, items {', '.join(fe['items'])}")

        def one(i, f=exp_f, tag="r", other_side=False):  # 3., 4.
            j = slots.get()
            try:
                if fe:  # stop by the step log: the item came in (first side); enough turns far on the other side
                    def check(ep, saves):
                        if not other_side:  # every item the difference was seen on came in once
                            return {"gained": fe["items"]} if all(self.field_reading(ep, fe, it)[0] for it in fe["items"]) else None
                        far = [x for _, x in self.field_reading(ep, fe, hyp["milestone"][0])[1] if self.far(fe, x)]
                        return {"turns_on_the_other_side": len(far)} if len(far) >= L.get("other_side_stop_turns", 8) else None
                    ep, res = self.watched_episode(f"e{k}_{tag}{i + 1}", fp["checkpoint"], f, window, check, j)
                    occ = None
                elif oc and other_side:  # stop by the turns: the item came in, or enough turns of work without it
                    def check(ep, saves):
                        x = self.outcome_reading(ep, hyp["milestone"][0])
                        if x["gain_turns"]:
                            return {"gained": hyp["milestone"][0]}
                        n_work = len(x["work_turns_without"])
                        return {"turns_of_work_without_the_item": n_work} if n_work >= L.get("other_side_stop_turns", 8) else None
                    ep, res = self.watched_episode(f"e{k}_{tag}{i + 1}", fp["checkpoint"], f, window, check, j)
                    occ = None
                else:
                    ep, res, occ = self.rollout(f"e{k}_{tag}{i + 1}", fp["checkpoint"], f, window, hyp, j)
            finally:
                slots.put(j)
            return {"episode": str(ep), "occurrence": occ, "success": bool(res.get("success")), "steps": res.get("steps")}

        with ThreadPoolExecutor(L["parallel_rollouts"]) as pool:
            rollouts = list(pool.map(one, range(L["rollouts"])))
        success = any(r["success"] for r in rollouts)
        verdict, kk, n = ("", 0, 0) if fe else judge.verdict([r["occurrence"] for r in rollouts], L.get("support_min_k", 1),
                                       L.get("support_min_frac", 0.0))
        seen = lambda rs: "; ".join(f"rollout {i + 1}: " + (  # noqa: E731
            f"T{o['turn']}, R {'followed' if o['result_followed'] else 'did not follow'}: {o['evidence']}"
            if (o := r["occurrence"]) else "no occurrence in the window") for i, r in enumerate(rs))
        observed = "" if fe else seen(rollouts)
        other, by_item = None, {}
        if fe:  # the condition is a number the game reports: both sides are read from the step logs, per item
            first = lambda: self.field_verdicts([r["episode"] for r in rollouts + (other or [])], fe)  # noqa: E731
            by_item = first()
            if any(v["rollouts_with_gain"] >= L.get("support_min_k", 1) for v in by_item.values()) and hyp.get("other_side"):
                c = hyp["other_side"]
                c_f = self.dir / f"e{k}_other_experiment.json"
                c_f.write_text(json.dumps({"hypothesis": {"change": c["change"], "plan": c["plan"]},
                                           "knowledge": wk.supported(self.knowledge()),
                                           "from_start": not fp["checkpoint"]}, indent=1, ensure_ascii=False))
                with ThreadPoolExecutor(L["parallel_rollouts"]) as pool:
                    other = list(pool.map(lambda i: one(i, c_f, "o", True), range(L["rollouts"])))
                by_item = first()
            main = hyp["milestone"][0]
            if by_item[main]["verdict"] != "Supported":  # the same difference was seen on other items: one may hold
                main = next((it for it, v in by_item.items() if v["verdict"] == "Supported"), main)
            v = by_item[main]
            verdict, kk, n = v["verdict"], v["rollouts_with_gain"], len(rollouts) + len(other or [])
            hyp = {**hyp, "statement": v["statement"], "milestone": [main, hyp["milestone"][1] if main == hyp["milestone"][0] else
                                                                     self.dom.count_at(Path(fp["episode"]), ck, main) + 1],
                   "hypothesis": {"situation": v["situation"], "action": hyp["hypothesis"]["action"], "result": f"gain {main}"}}
            for r in rollouts + (other or []):  # the occurrence of the main item, as the rest of the loop reads it
                g = self.field_reading(r["episode"], fe, main)[0]
                r["occurrence"] = ({"turn": g[0][0], "situation_shown_by": f"{fe['field']} {g[0][1]:g} at the gain",
                                    "result_followed": True, "evidence": f"gain of {main} in T{g[0][0]}"} if g else None)
            observed = "; ".join(f"{it}: {x['verdict']}, {x['observed']}" for it, x in by_item.items())
            log(f"  e{k} read from the step logs: " + observed[:500])
        # 12-27 (s91): the stage path stored "in daylight the stone block gives way" where the rollouts had gained
        # cobblestone, and "with hand_damage higher the ore gives way" (2/3) with nothing to compare with: it had no
        # control side. (1) If the item itself came in a rollout, the experiment is about the item after all and is
        # read as every other one (both sides from the turns). (2) Otherwise a Supported first side is followed by the
        # other side (the same work from the same save without the set-up), judged by the same result; where the
        # result follows there as often, or no other side was proposed, the candidate stays open.
        counted = {}  # side -> [(rollout episode, its counted turns of work)]

        def values_of(side):
            """The recorded fields that the statement names, as they stood at the counted turns of work of one side:
            "hand_damage 1 to 10". 12-27 s99: "hand_damage lower than at the failed turns" was stored without a
            number, and the continuation that was given it could not tell how low."""
            vs = {}
            for ep_, w_, _ in counted.get(side, []):
                rv_ = self.dom.row_values(ep_)
                for n_ in w_:
                    for f_, v_ in (rv_.get(n_) or {}).items():
                        if isinstance(v_, (int, float)) and not isinstance(v_, bool) and re.search(rf"\b{re.escape(f_)}\b", hyp["statement"]):
                            vs.setdefault(f_, []).append(v_)
            ranges[side] = {f_: (min(v_), max(v_)) for f_, v_ in vs.items()}
            return ", ".join(f"{f_} {min(v_):g} to {max(v_):g}" for f_, v_ in sorted(vs.items()))

        ranges = {}

        def by_frames(rs, from_start=False):
            """12-27 (s92): "with a newly crafted pickaxe the stone block gives way" was Refuted 0/3 while the block
            broke 7 to 15 times in each rollout: the rows show no change when a block breaks and leaves nothing, and
            the result was read from the rows. Whether the thing gave way is read from the frames of the turns of
            work from the occurrence on (judge.stage_frames), as it was read at the failed turns."""
            tot = [0, 0]  # turns where the thing was gone, turns of work looked at
            side_ = counted.setdefault("other" if from_start else "set-up", [])
            for r in rs:
                o = r.get("occurrence")
                ep_ = Path(r["episode"])
                if not o and from_start and (ep_ / "vlm" / "turns.jsonl").exists():
                    # the other side has no set-up to look for: its turns of work count from the start of the rollout
                    # (s93: three rollouts with the worn pickaxe were "0 of 0 that did the work" and the candidate stayed open)
                    w0_ = [t["turn"] for t in self.dom.turns(ep_) if self.dom.worked(t) and t["cmd"].get("type") in ("keys", "steve")]
                    if w0_:
                        o = r["occurrence"] = {"turn": w0_[0], "situation_shown_by": "the work without the set-up, from the start of the rollout",
                                               "result_followed": False, "evidence": ""}
                if not o:
                    continue
                fr_, rows_ = self.dom.turn_frames(ep_), self.dom.action_rows(ep_)
                # 12-27 s98: "higher up the block gives way" was Supported 20 of 23 against 2 of 24 — higher up the
                # rollouts dug gravel and sand, the other side andesite. A turn whose work brought in another item
                # than the one the experiment is about was work on another thing and is not counted, on either side.
                it_ = hyp["milestone"][0]
                w_ = [t["turn"] for t in self.dom.turns(ep_) if t["turn"] >= o["turn"] and t["turn"] in fr_
                      and self.dom.worked(t) and t["cmd"].get("type") in ("keys", "steve")
                      and not [x for x in self.dom.turn_gains(t) if x != it_]]
                bkk_ = self.dom.broke_kinds(ep_) if (getattr(self, "ref_kinds", None) and hasattr(self.dom, "broke_kinds")) else None
                if bkk_ is not None:  # a turn that broke only other kinds of block than the failed turns' is work on another thing
                    w_ = [n_ for n_ in w_ if not bkk_.get(n_) or (set(bkk_[n_]) & self.ref_kinds)]
                w_ = w_[:L.get("stage_turns", 8)]
                brk_ = self.dom.broke(ep_)
                if brk_ is not None:  # 12-27: the game's own count of broken blocks, where the episode has it (s94: the frames were wrong in 4 of 24 turns)
                    got_ = {n_: ("gone" if brk_.get(n_, 0) > 0 else "there") for n_ in w_}
                else:
                    got_ = judge.stage_frames(hyp["milestone"][0], (fp.get("stage") or {}).get("thing", ""),
                                              [(n_, rows_.get(n_, ""), *fr_[n_]) for n_ in w_], self.events) if w_ else {}
                gone_ = sorted(n_ for n_, v_ in got_.items() if v_ == "gone")
                side_.append((ep_, w_, gone_))
                o["result_followed"] = bool(gone_)
                o["evidence"] = (f"{'the count of broken blocks' if brk_ is not None else 'frames'} of {len(w_)} turns of work from T{o['turn']}: the thing was gone at the end of "
                                 f"{len(gone_)} ({', '.join('T%d' % x for x in gone_[:4])})")
                tot[0] += len(gone_)
                tot[1] += len(w_)
            return tot
        g1_ = t1_ = 0
        if stage:
            g1_, t1_ = by_frames(rollouts)
            verdict, kk, n = judge.verdict([r["occurrence"] for r in rollouts], L.get("support_min_k", 1), L.get("support_min_frac", 0.0))
            observed = seen(rollouts)
            log(f"  e{k} the result read from the frames: {observed[:400]}")
        if stage and hyp.get("milestone") and any(
                self.outcome_reading(r["episode"], hyp["milestone"][0])["gain_turns"] for r in rollouts):
            hyp["hypothesis"]["result"] = f"gain {hyp['milestone'][0]}"
            hyp["statement"] = re.sub(r"(makes the thing worked on give way \(it breaks\)|leads to [^.]*(gives? way|breaks?)[^.]*)",
                                      f"leads to gain {hyp['milestone'][0]}", hyp.get("statement", ""), count=1)
            stage, oc = False, bool(L.get("outcome_by_code"))
            log(f"  the item came in a rollout: read as an experiment on gain {hyp['milestone'][0]}")
        if stage and verdict == "Supported":
            c = hyp.get("other_side")
            if c:
                c_f = self.dir / f"e{k}_other_experiment.json"
                c_f.write_text(json.dumps({"hypothesis": {"change": c["change"], "plan": c["plan"]},
                                           "knowledge": wk.supported(self.knowledge()),
                                           "from_start": not fp["checkpoint"]}, indent=1, ensure_ascii=False))
                hyp_o = {**hyp, "stage_from_start": True, "hypothesis": {**hyp["hypothesis"], "situation": c.get("situation") or "the same work on the same thing without the set-up"}}

                def one_o(i):
                    j = slots.get()
                    try:
                        ep_, res_, occ_ = self.rollout(f"e{k}_o{i + 1}", fp["checkpoint"], c_f, window, hyp_o, j)
                    finally:
                        slots.put(j)
                    return {"episode": str(ep_), "occurrence": occ_, "success": bool(res_.get("success")), "steps": res_.get("steps")}
                with ThreadPoolExecutor(L["parallel_rollouts"]) as pool:
                    other = list(pool.map(one_o, range(L["rollouts"])))
                g0_, t0_ = by_frames(other, from_start=True)
                # per turn of work, not per rollout: a worn tool still gets through a block now and then over a long
                # rollout, so "ever in the rollout" is the same on both sides where the rate differs fivefold
                observed += (f" | measured from the frames: with the set-up the thing was gone at the end of {g1_} of {t1_} "
                             f"turns of work; without it (other side, same save) of {g0_} of {t0_}")
                if t0_ == 0 or t1_ == 0:
                    verdict = "Unclear"
                    observed += "; NOT TESTED: one side did no work"
                elif not (g1_ * t0_ >= L.get("stage_rate_ratio", 2) * g0_ * t1_ and g1_ > 0):
                    verdict = "Unclear"
                    observed += "; the result comes about as often without the set-up: not shown as a condition"
                else:
                    v1_, v0_ = values_of("set-up"), values_of("other")
                    # 12-27 s104: "with hand_damage lower than at the failed turns … gives way" was Supported 12 of 16
                    # against 6 of 24 while hand_damage was 3 to 18 with it and 2 to 10 without it: the two sides did
                    # not differ in the field the statement names. A recorded field named in the statement must have
                    # stood apart on the two sides (no shared value), or the experiment did not test it.
                    same_ = [f_ for f_ in ranges.get("set-up", {}) if f_ in ranges.get("other", {})
                             and ranges["set-up"][f_][0] <= ranges["other"][f_][1] and ranges["other"][f_][0] <= ranges["set-up"][f_][1]]
                    if same_:
                        verdict = "Unclear"
                        observed += ("; THE TWO SIDES DID NOT DIFFER in " + ", ".join(
                            f"{f_} ({ranges['set-up'][f_][0]:g} to {ranges['set-up'][f_][1]:g} with the set-up, "
                            f"{ranges['other'][f_][0]:g} to {ranges['other'][f_][1]:g} without it)" for f_ in same_)
                            + ": the difference in the result is not shown to come from it; the other side must start where the field has the failed turns' values")
                    if not same_:
                      hyp["statement"] = (f"{hyp['statement']} (Measured: gone at the end of {g1_} of {t1_} turns of work with it"
                                        f"{', at ' + v1_ if v1_ else ''}; {g0_} of {t0_} without it{', at ' + v0_ if v0_ else ''}.)")
            else:
                verdict = "Unclear"
                observed += " | no other side was run; NOT TESTED as a condition: nothing shows that the result stays away without the set-up"
        ov = None
        if oc:  # both sides read from the turns: the gain of the result item
            it = hyp["milestone"][0]
            if hyp.get("other_side") and two and sum(1 for r in rollouts if self.outcome_reading(r["episode"], it)["gain_turns"]) >= L.get("support_min_k", 1):
                c = hyp["other_side"]
                c_f = self.dir / f"e{k}_other_experiment.json"
                c_f.write_text(json.dumps({"hypothesis": {"change": c["change"], "plan": c["plan"]},
                                           "knowledge": wk.supported(self.knowledge()),
                                           "from_start": not fp["checkpoint"]}, indent=1, ensure_ascii=False))
                with ThreadPoolExecutor(L["parallel_rollouts"]) as pool:
                    other = list(pool.map(lambda i: one(i, c_f, "o", True), range(L["rollouts"])))
            ov = self.outcome_verdict(it, rollouts, other or [], hyp, (Path(fp["episode"]), p["until"]))
            for r_, x_ in zip(rollouts, ov["first"]):  # 12-26: a rollout that gained the item, for the continuation below
                r_["gained"] = bool(x_["gain_turns"])
            for r in rollouts:  # 12-23: as on the number path, so that the timeline goes on from a rollout where the item came in
                g = self.outcome_reading(r["episode"], it)["gain_turns"]
                if g and not r["occurrence"]:
                    t_ = g[0][0] if isinstance(g[0], (list, tuple)) else g[0]
                    r["occurrence"] = {"turn": t_, "situation_shown_by": "the set-up of the experiment",
                                       "result_followed": True, "evidence": f"gain of {it} in T{t_}"}
            verdict, kk, n = ov["verdict"], ov["k"], len(rollouts) + len(other or [])
            observed = ov["observed"] + ". Set-up as the Designer read it: " + observed
            if verdict == "Supported" and hyp.get("reads"):
                # the values at which it was measured go into the stored statement (as for a stage rule)
                f_ = hyp["reads"][0]
                gv_ = []
                for r_, x_ in zip(rollouts, ov["first"]):
                    rv_ = self.dom.row_values(Path(r_["episode"])) if x_["gain_turns"] else {}
                    gv_ += [(rv_.get(g_[0] if isinstance(g_, (list, tuple)) else g_) or {}).get(f_) for g_ in x_["gain_turns"]]
                gv_ = [z for z in gv_ if isinstance(z, (int, float)) and not isinstance(z, bool)]
                fr_ = hyp.get("fail_range")
                if gv_:
                    hyp["statement"] = (f"{hyp['statement']} (Measured: the item came at {f_} {min(gv_):g} to {max(gv_):g}"
                                        + (f"; the same work gave nothing at {f_} {fr_[1]:g} to {fr_[2]:g}, {fr_[3]} turns" if fr_ else "") + ".)")
            if verdict == "Supported":
                # 12-26 s75 dark_wear: "in light at least 10 … attack stone leads to cobblestone" was stored without the
                # pickaxe every gaining rollout held; with that knowledge the next episode punched stone by hand for
                # 12,000 steps in good light. What the program reads at every turn that gave the item and that the
                # statement does not say (what the hand held) is stored with it, as part of the work.
                with_ = ""
                try:
                    hands = set()
                    for r_, x_ in zip(rollouts, ov.get("first") or []):
                        vals_ = self.dom.row_values(Path(r_["episode"]))
                        hands |= {str((vals_.get(t_) or {}).get("held") or "") for t_ in (x_.get("gain_turns_held") or x_.get("gain_turns") or [])}
                    hands.discard("")
                    if len(hands) == 1 and next(iter(hands)).lower() not in hyp["statement"].lower():
                        with_ = f" In every turn that gave the item the agent held {next(iter(hands))}; the work without it was not tested."
                    if hyp.get("reads"):  # the values the program read, in place of a number the proposal chose
                        gv_ = []
                        for r_, x_ in zip(rollouts, ov.get("first") or []):
                            vals_ = self.dom.row_values(Path(r_["episode"]))
                            gv_ += [(vals_.get(t_) or {}).get(hyp["reads"][0]) for t_ in (x_.get("gain_turns_held") or x_.get("gain_turns") or [])]
                        gv_ = [x for x in gv_ if isinstance(x, (int, float))]
                        fr_ = hyp.get("fail_range")
                        if gv_:
                            with_ += (f" Measured: the item came at {hyp['reads'][0]} {min(gv_):g} to {max(gv_):g} ({len(gv_)} turns)"
                                      + (f"; the same work gave nothing at {fr_[0]} {fr_[1]:g} to {fr_[2]:g} ({fr_[3]} turns)" if fr_ else "")
                                      + "; values between the two were not tested.")
                except Exception as ex:  # the reading of the rows must not lose a verdict
                    log(f"  hand at the gain turns not read: {ex}")
                hyp = {**hyp, "statement": f"{hyp['statement']}{with_} {(hyp.get('other_side') or {}).get('statement', '')} (Experiment: {ov['observed']}.)"}
            fp["differences_of"] = None  # the rollouts joined the pool
            log(f"  e{k} " + ov["observed"])
        # 12-28 loop.structured_rules: the stored sentence lost parts (a light rule without the tool: the next task
        # struck stone bare-handed) and two items of the same rule could not be told to be one. The rule is also
        # stored as the program measured it: action, object, what was held, effect, each condition as field, bound
        # and the ranges on both sides (experiment_rules). Built from the turns the verdict was read from, by no LLM.
        rules = {}
        if L.get("structured_rules"):
            try:
                rules = self.experiment_rules(hyp, fp, stage, fe, by_item, counted, ov, rollouts, other, (Path(fp["episode"]), p["until"]))
                for r_ in rules.values():
                    # 12-29: the bound of a condition was the value the experiment happened to reach (a pickaxe just
                    # made: hand_damage <= 5; a torch at the feet: light >= 14) and the agent kept to it (a new pickaxe
                    # every few blocks). The agent's own record has turns that did the work and got the item at other
                    # values (fp["gain_range"]): the item came there, so the bound reaches to the end of those gains.
                    # 12-29: a condition the other side did not take away parted nothing (the coal rule came with
                    # "light <= 13": the other side's gaining turns had the same light; the verdict's own text says so).
                    # It is not part of the rule. (A first form of this, "the values with lie inside the values
                    # without", also dropped the light from a rule whose other side had failed at light 14 for another
                    # cause, and a rule with no condition was stored.)
                    if "THE OTHER SIDE DID NOT TAKE IT AWAY" in str(ov.get("observed")) and hyp.get("reads") and r_.get("conditions"):
                        drop_ = [c for c in r_["conditions"] if c.get("field") == hyp["reads"][0]]
                        if drop_:
                            r_["conditions"] = [c for c in r_["conditions"] if c.get("field") != hyp["reads"][0]]
                            r_["not_parted"] = drop_
                    for c_ in r_.get("conditions") or []:
                        gr_ = (fp.get("gain_range") or {}).get(c_.get("field"))
                        if gr_ and isinstance(c_.get("value"), (int, float)):
                            v_ = max(c_["value"], gr_[1]) if c_.get("op") == "<=" else min(c_["value"], gr_[0]) if c_.get("op") == ">=" else c_["value"]
                            # 12-29 (t_ours_b5 o1_redstone_01 e3): 3 of 3 against 0 of 3 over 33 turns, hand_damage; the record's
                            # gains reached 67 (a few turns read late), the bound went to "<= 67", the other side's own
                            # values (44 and up) then met it, and the condition was dropped as parting nothing. The
                            # experiment's two sides are the measurement: a bound is never carried into the values the
                            # other side failed at.
                            wo_ = c_.get("without")
                            if wo_ and all(isinstance(x_, (int, float)) for x_ in wo_) and (
                                    (c_.get("op") == "<=" and v_ >= wo_[0]) or (c_.get("op") == ">=" and v_ <= wo_[1])):
                                v_ = c_["value"]
                            if v_ != c_["value"]:
                                c_["measured_in_experiment"], c_["value"], c_["gains_in_record"] = c_["value"], float(v_), gr_
                    # 12-29 (t_ours_a3 o1_iron_12 e1): "hand_damage >= 0" was stored, Supported: the side without the
                    # set-up had hand_damage 0 to 3. A condition that every value of the other side meets as well
                    # parts nothing: it is no part of the rule (and a rule left with no condition is not stored, below).
                    void_ = [c_ for c_ in r_.get("conditions") or [] if isinstance(c_.get("value"), (int, float)) and c_.get("without")
                             and all(isinstance(v_, (int, float)) for v_ in c_["without"])
                             and all((v_ >= c_["value"]) if c_.get("op") == ">=" else (v_ <= c_["value"]) if c_.get("op") == "<=" else False for v_ in c_["without"])]
                    if void_:
                        r_["conditions"] = [c_ for c_ in r_["conditions"] if c_ not in void_]
                        r_["not_parted"] = (r_.get("not_parted") or []) + void_
                        log("  met on the other side too, not part of the rule: " + ", ".join(f"{c_['field']} {c_['op']} {c_['value']:g}" for c_ in void_))
                    log(f"  rule as measured: {wk.rule_line(r_)[:300]}")
            except Exception as ex:  # the reading of the rows must not lose a verdict
                log(f"  rule not built: {ex}")
        rule = rules.get("") or rules.get(hyp["milestone"][0]) or next(iter(rules.values()), None)
        # 12-29 (t_ours_a1 o1_iron_00 e3): the other side did not take the condition away (its gaining turns had the
        # condition too), the condition was dropped as above, and what was left, a rule with no condition and no
        # command, was stored as Supported: a rule that says nothing, and the hypothesis counted as settled. Both
        # sides did the work with the condition holding, so the experiment parted nothing: Unclear, nothing stored,
        # and the record says what the other side has to change.
        # 12-29 (t_ours_a3 o1_iron_14 e1): "the crosshair is on an iron ore block, not on plain stone" was Supported
        # 7 of 9 against 0 of 6 and stored as a rule with no condition and no command: the two sides worked on
        # different things, which is no condition of the world. A rule the program could measure no condition and no
        # command argument for states nothing an agent can bring about: Unclear, not stored, whatever the route.
        # 12-29 (t_ours_a3 o1_iron_00 e2): the rule "hand_damage <= 40" was Supported by 3 of 3 rollouts against 0 of 3
        # and shown to the agent as "measured: 0 of 3 turns of work with; 0 of 25 without": the turns counted as work
        # were not the turns the item came in. What the agent reads must be what the verdict stood on: where the count
        # by turns shows no gain with the set-up and the verdict is Supported, the evidence is given in rollouts.
        if verdict == "Supported" and rule is not None and ov.get("k") and ((rule.get("evidence") or {}).get("with") or [1])[0] == 0:
            n_o = len(ov.get("other") or [])
            rule["evidence"] = dict({"unit": "rollouts", "with": [ov["k"], len(ov.get("first") or []) or ov["k"]]},
                                    **({"without": [sum(1 for x in ov["other"] if x.get("gain_turns")), n_o]} if n_o else {}))
            log(f"  evidence by turns showed no gain with the set-up; given in rollouts: {rule['evidence']}")
        if verdict == "Supported" and rule is not None and not rule.get("conditions") and not rule.get("command"):
            verdict = "Unclear"
            observed = ("NOT PARTED: both sides did the work with the condition holding, so nothing was tested. " if rule.get("not_parted") else
                        "NO CONDITION MEASURED: the two sides differ in no recorded field and no command argument, so the result states no condition of the world. ") + observed
            log("  no condition and no command in the measured rule: Unclear, not stored")
        # 12-28 loop.stage_verdicts (s113 o1_stone_08 e1): "with more light, attacking the ore makes it give way" was
        # Refuted, 0 of 18 turns. That is a verdict on the stage "gives way"; whether a thing that gave way leaves its
        # item in that light was not seen, since nothing gave way, and the record read as "light: Refuted". The same
        # turns are read once more for every stage of the work (no rollout is added): a stage whose stage before was
        # never reached with the set-up is not tested. The experiment's own verdict stays what it is.
        stages = []
        if L.get("stage_verdicts") and rules and hyp.get("milestone"):
            try:
                stages = self.experiment_stages(hyp, rules, stage, verdict)
                if stages:
                    log("  by stage: " + " | ".join(wk.stage_cells(stages)))
                    if rule is not None:
                        rule["stages"] = stages
            except Exception as ex:  # the reading of the rows must not lose a verdict
                log(f"  stages not read: {ex}")
        gen_test, sep_test = hyp.get("generalization_test"), hyp.get("separation_test")
        e = {"k": k, "failure_point": {x: fp[x] for x in ("milestone", "held", "segment", "episode", "checkpoint_step")},
             **hyp, "rollouts": rollouts, "verdict": verdict, "frequency": [kk, n], "observed": observed,
             "continuation": None, "gains": gains_txt.count("\n== ") + bool(gains_txt),
             "other_side_rollouts": other, "field_condition": fe, "by_item": by_item, "outcome": ov, "rule": rule,
             **({"stages": stages} if stages else {})}
        if gen_test:
            # a test of a generalization is no candidate for this failure point: it does not count as a try, is not in
            # the point's record, and the third element keeps it out of every reading of "the experiments at this
            # failure point" (they compare the milestone as a whole)
            e["failure_point"]["milestone"] = list(fp["milestone"]) + ["generalization test"]
        self.st["experiments"].append(e)
        if not gen_test:
            fp["record"].append({x: e[x] for x in ("statement", "change", "prediction", "verdict", "observed")})
            if stages:  # shown under the experiment's verdict in <record> (designer/hypothesis.py record_lines)
                fp["record"][-1]["stages"] = stages
            fp["tries"] += 1
        log(f"  e{k} {verdict} {kk}/{n}" + ("; task succeeded in a rollout" if success else ""))
        if L.get("share_experiments"):
            try:
                wk.experiment_finished(self.store, *self.me, k, item, hyp["statement"], rule, verdict,
                                       ((ov or {}).get("observed") or observed)[:1200],
                                       setup_held=not (ov or {}).get("untested") and "NOT TESTED" not in observed,
                                       **({"stages": stages} if stages else {}))
                self.open_experiment = None
            except Exception as ex:
                log(f"  verdict not written to the shared file: {ex}")
        if gen_test:
            fp["differences_of"] = None
            return False  # its verdict goes onto the rule it tests (below, in the experiment that set it)
        if fe:
            fp["differences_of"] = None  # the rollouts joined the pool: the next comparison counts them
            for it, v in by_item.items():
                if v["verdict"] in ("Supported", "Refuted"):
                    wk.add(self.store, {"statement": v["statement"], "situation": v["situation"],
                                        "action": hyp["hypothesis"]["action"], "result": f"gain {it}",
                                        "verdict": v["verdict"], "k": v["rollouts_with_gain"], "n": n,
                                        "source": f"{self.task}_{self.seed}/e{k}", **({"rule": rules[it]} if rules.get(it) else {})})
        elif verdict in ("Supported", "Refuted"):
            wk.add(self.store, {"statement": hyp["statement"], **hyp["hypothesis"], "verdict": verdict, "k": kk, "n": n,
                                "source": f"{self.task}_{self.seed}/e{k}", **({"rule": rule} if rule else {})})
        if sep_test:  # its verdict goes onto the rule it separates (below, in the experiment that set it); no continuation from it
            fp["differences_of"] = None
            return False
        # 12-28 loop.separate_followup (s113 o1_stone_08 e3): the Supported experiment changed the kind of tool and its
        # wear at once, and what was stored named the kind. When the two sides of a Supported experiment differed in
        # more than one thing, the next experiment at this failure point is set by the program: one of those things
        # as with the set-up, the others as without it (separation_test). One per Supported verdict; it is an
        # experiment like the others (stored, in the record, counted in loop.max_experiments), and what it showed is
        # also written onto the rule it separates. It runs before the generalization and the continuation, from the
        # same save, so that both go on with the rule as separated.
        if verdict == "Supported" and L.get("separate_followup") and not fe and rule and rule.get("separated") is False:
            src = f"{self.task}_{self.seed}/e{k}"
            h_ = None
            try:
                h_ = self.separation_test(fp, e, rule)
            except Exception as ex:
                log(f"  follow-up on what changed together not written: {ex}")
            if h_ and len(self.st["experiments"]) >= L["max_experiments"]:
                log(f"  not separated ({wk.together_text(rule)}); no follow-up: loop.max_experiments reached")
            elif h_:
                log(f"  not separated: {wk.together_text(rule)}; follow-up changes {h_['separation_test']['changed']} alone")
                keep_ = {x: json.loads(json.dumps(fp.get(x))) for x in ("checkpoint", "checkpoint_step", "restart_default")}
                kinds_ = getattr(self, "ref_kinds", None)
                fp["pending"] = h_
                self.save()
                n0_ = len(self.st["experiments"])
                try:
                    self.experiment(n0_ + 1, fp)
                except Exception as ex:  # a failed follow-up must not lose the Supported experiment
                    log(f"  follow-up failed: {ex}")
                    fp.pop("pending", None)
                g_ = self.st["experiments"][-1] if len(self.st["experiments"]) > n0_ else {}
                v_ = g_.get("verdict") or "not run"
                if g_ and ((g_.get("outcome") or {}).get("untested") or "NOT TESTED" in str(g_.get("observed"))):
                    v_ = "not tested"
                sep_ = {"changed": " with ".join([h_["separation_test"]["to"]] + h_["separation_test"]["kept"]), "verdict": v_,
                        "by": f"{self.task}_{self.seed}/e{g_['k']}" if g_ else ""}
                rule["separation"] = (rule.get("separation") or []) + [sep_]
                if v_ in ("Supported", "Refuted"):
                    rule["separated"] = True
                try:
                    if wk.separation_result(self.store, src, sep_["changed"], v_, sep_["by"]) is None:
                        log("  no stored item with a measured rule for it: the follow-up's verdict stays in loop.json only")
                except Exception as ex:
                    log(f"  follow-up's verdict not written to the store: {ex}")
                log(f"  {sep_['changed']} alone: {v_}")
                for f_, val_ in keep_.items():  # the save the Supported experiment started from, for its continuation
                    if val_ is None:
                        fp.pop(f_, None)
                    else:
                        fp[f_] = val_
                self.ref_kinds = kinds_
        if verdict == "Supported" and L.get("generalize"):  # one rule over a property of the objects, from all items judged so far
            gen = abstract.generalize(wk.lines([x for x in self.knowledge() if x.get("verdict") != "Generalized"]),
                                      self.events, failures=log_text[-L.get("generalize_failure_chars", 12000):])
            if gen and L.get("generalize_tests") is None:  # settings from before 12-28: stored untested, shown to the agent marked so
                wk.set_generalized(self.store, gen, f"{self.task}_{self.seed}/e{k}")
                log(f"  generalized: {gen['rule'][:120]}")
            elif gen:
                # 12-28 loop.generalize_tests: the generalization came with tests that were never run, and wrong ones
                # were shown to the agent ("... follows when solidity holds directly in front"). It is no longer an
                # item of its own: it is kept on the item it was drawn from, not shown, and only what a test showed
                # goes into that item's rule: an object the same experiment confirmed joins "object", one it
                # refuted goes to "not_on", a test not run or one that tested nothing to "untested".
                src = f"{self.task}_{self.seed}/e{k}"
                e["generalization"] = gen
                log(f"  generalization proposed, kept untested: {gen['rule'][:120]}")
                run_g, left_g = self.generalization_tests(fp, e, gen, rule, bool(succ)) if rule else (
                    [], [f"{str(t.get('change', '')).strip()} (the experiment has no measured rule)" for t in gen.get("tests") or [] if isinstance(t, dict)])
                if wk.generalization_result(self.store, src, gen, untested=left_g) is None:
                    log("  no stored item with a measured rule for it: the generalization stays in loop.json only")
                if L.get("generalize_show") and rule and rule.get("conditions"):
                    # 12-28 (user): what the agent carries to the next task goes through the generalization. The
                    # measured rule alone names the one thing and the tested place ("stone", "under the open sky"),
                    # and the agent that had it never made the condition anywhere else. The generalization of a rule
                    # with a measured condition is shown, marked as not tested itself; one drawn from a rule without
                    # a measured condition is not (nothing measured stands behind it).
                    wk.set_generalized(self.store, gen, src, about=",".join(sorted({str(c.get("field")) for c in rule["conditions"]})))
                    log(f"  generalization shown to the agent, marked untested: {gen['rule'][:160]}")
                keep_ = {x: json.loads(json.dumps(fp.get(x))) for x in ("checkpoint", "checkpoint_step", "restart_default")}
                kinds_ = getattr(self, "ref_kinds", None)
                for h_ in run_g:
                    x_, t_ = h_["generalization_test"]["object"], h_["generalization_test"]["test"]
                    fp["pending"] = h_
                    self.save()
                    n0_ = len(self.st["experiments"])
                    try:
                        self.experiment(n0_ + 1, fp)
                    except Exception as ex:  # a failed test of the generalization must not lose the Supported experiment
                        log(f"  test of the generalization on {x_} failed: {ex}")
                        fp.pop("pending", None)
                    g_ = self.st["experiments"][-1] if len(self.st["experiments"]) > n0_ else {}
                    v_ = g_.get("verdict")
                    held_ = not (g_.get("outcome") or {}).get("untested") and "NOT TESTED" not in str(g_.get("observed"))
                    wk.generalization_result(self.store, src,
                                             confirmed=[x_] if v_ == "Supported" else [],
                                             effects={x_: " ".join(str(g_["hypothesis"]["result"]).split())} if v_ == "Supported" and rule.get("effect") != STAGE_EFFECT else None,
                                             not_on=[x_] if v_ == "Refuted" and held_ else [],
                                             untested=[] if v_ == "Supported" or (v_ == "Refuted" and held_) else [f"{t_} (run on {x_}: {v_ or 'no verdict'}; {str(g_.get('observed', ''))[-300:]})"])
                    log(f"  generalization tested on {x_}: {v_ or 'not run'}")
                    for f_, val_ in keep_.items():  # the save the Supported experiment started from, for its continuation
                        if val_ is None:
                            fp.pop(f_, None)
                        else:
                            fp[f_] = val_
                    self.ref_kinds = kinds_
        # 12-26 s59 (dark_wear): "light above 0" was Supported with cobblestone gained in 2 of 3 rollouts, but the
        # milestone is 3 cobblestone and no rollout held 3 inside its window, so the task was not continued and the
        # loop proposed for the same milestone again. A rollout that gained the item is where the task goes on from,
        # with the new knowledge.
        if verdict == "Supported" and not success and any(
                (r["occurrence"] and r["occurrence"]["result_followed"]) or r.get("gained") for r in rollouts):  # 5.
            r, last = self.best_rollout(fp, rollouts)
            e["continued_from"] = r["episode"]
            cont_ckpt = str(Path(r["episode"]) / "ckpt" / f"s{last:06d}.zip") if last is not None else fp["checkpoint"]
            cont_f = self.dir / f"e{k}_cont_experiment.json"  # the change, and the knowledge with this hypothesis in it
            cont_f.write_text(json.dumps({**json.loads(exp_f.read_text()), "knowledge": wk.supported(self.knowledge()),
                                          "knowledge_live": str(self.store), "from_start": not cont_ckpt},
                                         indent=1, ensure_ascii=False))
            before = [(Path(p["episode"]), p["until"], p["marker"]) for p in self.head(fp)] + \
                ([(Path(r["episode"]), last, None)] if last is not None else [])
            cont, res = self.continuation(f"e{k}_cont", cont_ckpt, cont_f, before,
                                          last if last is not None else fp["checkpoint_step"])
            e["continuation"] = str(cont)
            stop = self.dir / f"e{k}_cont.stop"
            e["continuation_stalled"] = json.loads(stop.read_text()) if stop.exists() else None
            success = bool(res.get("success"))
            self.extend_timeline(fp, r["episode"], last, cont, hyp)
        return success

    def success_at(self, fp: dict) -> dict | None:
        """A rollout of an experiment at this failure point in which the work gave the item: its save just before the
        gain turn, the rows from that save to the gain, and the values at the gain turn against those of the failed
        attempt's turns of the same work. The latest such rollout; None when the item never came in."""
        item = fp["milestone"][0]
        ks = [e["k"] for e in self.st["experiments"] if e["failure_point"]["milestone"] == fp["milestone"]]
        for k in reversed(ks):
            for ep in sorted(self.dir.glob(f"e{k}_[ro][0-9]*"), reverse=True):
                if not ep.is_dir() or ".crash" in ep.name or not (ep / "vlm" / "turns.jsonl").exists():
                    continue
                g = self.outcome_reading(str(ep), item)["gain_turns"]
                if not g:
                    continue
                turn = min((y[0] if isinstance(y, (list, tuple)) else y) for y in g)
                sv = self.dom.save_before(ep, turn)
                if not sv or not sv[0] or not Path(sv[0]).exists():
                    continue
                vals = self.dom.row_values(ep)
                ts = [t for t in self.dom.turns(ep) if t["t0"] >= sv[1] and t["turn"] <= turn]
                rows = "\n".join(f"T{t['turn']} {json.dumps(t['cmd'])} -> {str(t.get('outcome'))[:80]} | "
                                 + ", ".join(f"{a} {b}" for a, b in sorted((vals.get(t['turn']) or {}).items())) for t in ts[-10:])
                num = lambda v: {a: b for a, b in v.items() if isinstance(b, (int, float)) and not isinstance(b, bool)}  # noqa: E731
                gv, fails = vals.get(turn) or {}, []
                bep = Path(fp["episode"])
                bvals = self.dom.row_values(bep)
                for t in self.dom.turns(bep):
                    if self.dom.asks_for(t) == item and item not in self.dom.turn_gains(t):
                        fails.append(bvals.get(t["turn"]) or {})
                lines = [f"- at the turn that gave {item}: " + ", ".join(f"{a} {b}" for a, b in sorted(gv.items()))]
                for f in sorted(num(gv)):
                    xs = [v[f] for v in fails if isinstance(v.get(f), (int, float))]
                    if xs:
                        lines.append(f"- {f}: {gv[f]:g} at the gain; {min(xs):g} to {max(xs):g} over the {len(xs)} failed turns"
                                     + (" (the gain lies outside that range)" if not min(xs) <= gv[f] <= max(xs) else ""))
                held = sorted({str(v.get("held")) for v in fails if v.get("held")})
                if held:
                    lines.append(f"- held in the hand at the failed turns: {', '.join(held)}")
                return {"name": ep.name, "turn": turn, "ckpt": str(sv[0]), "step": int(sv[1]), "rows": rows, "diff": "\n".join(lines),
                        "cmds": [json.dumps(t["cmd"]) for t in ts]}
        return None

    def look_back(self, k: int, fp: dict, succ: dict) -> str:
        """designer/lookback.py: the save before the gain (succ) and the save before the last failed turn of the same
        work in the failed episode are opened again; in both the agent only looks around; the two looks are compared.
        Returns the differences as lines ("" when a look could not be made)."""
        from concurrent.futures import ThreadPoolExecutor
        import lookback
        item, bep = fp["milestone"][0], Path(fp["episode"])
        failed = [t["turn"] for t in self.dom.turns(bep) if self.dom.asks_for(t) == item and item not in self.dom.turn_gains(t)]
        def at_end(ep, turn):  # the save taken at the end of that turn (a result came in), where there is one
            t = next((t for t in self.dom.turns(Path(ep)) if t["turn"] == turn), None)
            z = Path(ep) / "ckpt" / f"s{t['t1']:06d}.zip" if t else None
            return (str(z), t["t1"]) if z and z.exists() else None
        sv = (at_end(bep, failed[-1]) or self.dom.save_before(bep, failed[-1])) if failed else None
        a_end = at_end(self.dir / succ["name"], succ["turn"])
        if a_end:
            succ = {**succ, "ckpt": a_end[0], "step": a_end[1]}
        if not sv or not sv[0] or not Path(sv[0]).exists():
            sv = (fp["checkpoint"], fp["checkpoint_step"]) if fp.get("checkpoint") else None
        if not sv:
            return ""
        work = f"the work for {item}"
        f = self.dir / f"e{k}_look_experiment.json"
        f.write_text(json.dumps({"hypothesis": {"change": {**lookback.LOOK, "do": lookback.LOOK["do"].format(work=work)}, "plan": lookback.PLAN},
                                 "knowledge": [], "from_start": False}, indent=1, ensure_ascii=False))
        steps = L.get("look_steps", 240)
        try:
            with ThreadPoolExecutor(2) as pool:
                (ea, _), (eb, _) = pool.map(lambda x: self.run_episode(f"e{k}_look{x[0]}", x[1], f, steps, slot=x[2]),
                                            [("A", succ["ckpt"], 0), ("B", str(sv[0]), 1)])
        except Exception as e:  # a look that could not be made is no reason to lose the experiment
            log(f"  look back: not made ({repr(e)[:160]})")
            return ""

        def shots(ep):
            fr, vals, rows = self.dom.turn_frames(ep), self.dom.row_values(ep), self.dom.action_rows(ep)
            ts = [t for t in sorted(fr) if fr[t][1] and Path(fr[t][1]).exists()][:8]
            return [(rows.get(t, f"T{t}") + " | " + ", ".join(f"{a} {b}" for a, b in sorted((vals.get(t) or {}).items())), fr[t][1]) for t in ts]
        a, b = shots(ea), shots(eb)
        if not a or not b:
            return ""
        diffs = lookback.compare(f"{work}; A is rollout {succ['name']} before T{succ['turn']}, B is the failed attempt before T{failed[-1] if failed else '?'}",
                                 a, b, self.events)
        log(f"  look back: {len(a)} and {len(b)} frames from the saves at steps {succ['step']} and {sv[1]}; {len(diffs)} differences"
            + (": " + " / ".join(f"{d.get('in_A', '')} <> {d.get('in_B', '')}" for d in diffs)[:700] if diffs else ""))
        return "\n".join(f"- at the gain: {d.get('in_A') or '(not there)'}; at the failed work: {d.get('in_B') or '(not there)'}" for d in diffs)

    def _held(self, hyp: dict, turns: list, ep: Path, until) -> tuple[set, list]:
        """Turns of `turns` at which the condition under test held, and the reasons for the others: read from the state
        field when one carries the condition (hyp["reads"]), else judged from the rows (judge.setup_held)."""
        rd = hyp.get("reads")
        if rd:
            f, side, v = rd
            vals = self.dom.row_values(ep)
            ok, why = set(), []
            for t in turns:
                x = (vals.get(t) or {}).get(f)
                if isinstance(x, (int, float)) and (x >= v if side == "at_least" else x <= v):
                    ok.add(t)
                else:
                    why.append({"turn": t, "why": f"{f} was {x}, not {side.replace('_', ' ')} {v:g}"})
            return ok, why[:20]
        return judge.setup_held(hyp["hypothesis"]["situation"], turns, self.dom.log([(ep, until, None)]), self.events)

    def head(self, fp: dict) -> list:
        """The timeline parts up to fp's restart point."""
        i, ck = fp["part"], fp["checkpoint_step"]
        while i > 0 and ck < self.st["timeline"][i].get("start_step", 0):  # the experiment started from a save of an earlier part
            i -= 1
        p = self.st["timeline"][i]
        return self.st["timeline"][:i] + ([{**p, "until": ck}] if ck > p["start_step"] else [])

    def best_rollout(self, fp: dict, rollouts: list) -> tuple[dict, int | None]:
        """(rollout, its last save) the timeline goes on with: of the rollouts where the result followed, the one whose
        last save is furthest along the milestones; on a tie, the one that got there in fewer steps."""
        head = [(Path(p["episode"]), p["until"], p["marker"]) for p in self.head(fp)]
        best = None
        for r in rollouts:
            if not ((r["occurrence"] and r["occurrence"]["result_followed"]) or r.get("gained")):
                continue
            saves = self.dom.checkpoints(Path(r["episode"]))
            last = saves[-1] if saves else None
            reached = self.dom.milestones_reached(head + ([(Path(r["episode"]), last, None)] if last else []),
                                                  self.items())
            key = (reached, -(last if last is not None else fp["checkpoint_step"]))
            r["milestones_reached"] = reached
            if best is None or key > best[0]:
                best = (key, r, last)
        return best[1], best[2]

    def extend_timeline(self, fp: dict, rollout: str, last: int | None, cont: Path, hyp: dict):
        """The timeline up to the restart point, then the rollout up to its last save, then the continuation."""
        ck = fp["checkpoint_step"]
        head = self.head(fp)
        marker = (f"-- Step {ck}: replayed from a save. Failure point tried: {fp['milestone'][0]} {fp['milestone'][1]}, "
                  f"{fp['held']} held. "
                  f"Change given to the agent from here: \"{change_text(hyp['change'])}\". Verdict: Supported --")
        if last is None:  # no save in the rollout: the continuation replays from the restart point itself
            self.st["timeline"] = head + [{"episode": str(cont), "until": None, "marker": marker,
                                           "start_ckpt": fp["checkpoint"], "start_step": ck}]
            return
        self.st["timeline"] = head + [
            {"episode": rollout, "until": last, "marker": marker, "start_ckpt": fp["checkpoint"], "start_step": ck},
            {"episode": str(cont), "until": None, "marker": None,
             "start_ckpt": str(Path(rollout) / "ckpt" / f"s{last:06d}.zip"), "start_step": last}]

    # ---------------------------------------------------------------- the attempt
    def hard_won(self, a) -> int | None:
        """12-26, --hard-won (an episode that succeeded): the step the episode is read up to, or None. smelter s0 failed
        the smelt twice underground, then did it at the surface and finished; the loop only read failed episodes, so
        nothing was learned and the next task meets the rule by chance again. A step whose work gave nothing at least
        loop.hard_won_min times before it gave the item is a failure like the others: the episode is read up to the
        turn before that gain (the first such step), and the gain itself is in the pool as the comparison."""
        self.hard = None
        if not getattr(a, "hard_won", False):
            return None
        failed, sigs = Counter(), {}
        sig = lambda t: json.dumps({k: v for k, v in (t.get("cmd") or {}).items() if k != "n"}, sort_keys=True)  # noqa: E731
        for t in self.dom.turns(self.src):
            it = self.dom.asks_for(t)
            if not it:
                continue
            if it in self.dom.turn_gains(t):
                # 12-29: one failed try counts only when the command that then worked was given differently (another
                # argument: something was changed and it worked). The same command failing once and working the next
                # time ("fail for unknown reason" of the craft helper) opened a loop on wooden_pickaxe; it needs two.
                changed = any(x != sig(t) for x in sigs.get(it, []))
                if failed[it] >= (L.get("hard_won_min", 2) if changed else max(2, L.get("hard_won_min", 2))):
                    self.hard = (it, failed[it], t["t0"])
                    return t["t0"]
                failed[it] = 0
                sigs[it] = []
            elif not (hasattr(self.dom, "explained") and self.dom.explained(t)):
                # 12-26 s68 smelter stone_02: "no room to put the crafting_table down" and "missing material" were
                # counted and the loop opened on stone_axe; a failure whose message names its cause is not one to test
                failed[it] += 1
                sigs.setdefault(it, []).append(sig(t))
        self.hard = ()
        return None

    def run(self):
        if self.st["done"]:
            return
        if getattr(self, "hard", None) == () and self.ensure_milestones():
            # 12-29: no helper command failed before it worked; work done by hand on the source of a milestone that
            # broke the thing and left nothing before its item came is read the same way (broke_then_gave)
            got = broke_then_gave(self.dom, self.src, L.get("hard_won_min_broke", 2), {i for i, _ in self.items()})
            if got:
                self.hard = got
                self.st["timeline"][0]["until"] = got[2]
                self.save()
        if (getattr(self, "hard", None) is None and L.get("review_failed") and not self.st["experiments"]
                and len(self.st["timeline"]) == 1 and self.st["timeline"][0]["until"] is None and self.ensure_milestones()):
            # 12-29 (user: the start is looking back at one's own record, not whether the episode reached its goal):
            # an episode that failed is read the same way. o1_iron_02 lost 60 ore blocks and ended without the ingots;
            # the failure point was "iron_ingot, none held" at the end of the episode and five hypotheses were about
            # the smelt. The work that broke the source of a milestone and left nothing before its item came is the
            # place to start: the episode is read up to that gain. What still fails after it stays for the next loop.
            got = broke_then_gave(self.dom, self.src, L.get("hard_won_min_broke", 2), {i for i, _ in self.items()})
            if got:
                self.hard = got
                self.st["timeline"][0]["until"] = got[2]
                self.save()
        if getattr(self, "hard", None) == ():
            self.st["done"] = "no step that failed before it worked: nothing to learn from"
            self.save()
            return
        if getattr(self, "hard", None):
            log(f"  succeeded episode read up to step {self.hard[2]}: {self.hard[0]} was worked for {self.hard[1]} times without gain before it came")
        while len(self.st["experiments"]) < L["max_experiments"]:
            if not self.ensure_milestones():
                self.st["done"] = "milestones unparsable"
                break
            fp = self.failure_point()  # 1.
            self.save()
            if fp is None:
                self.st["done"] = "every milestone held"
                break
            if L.get("object_turns") and L.get("skip_unreached"):
                # 12-22: a failure that is not the world's condition (the agent never got to work on a source of the
                # item: no tree found, no ore found) gives nothing to test. Seen 12-21/22: loops on "log" and "coal"
                # failures of that kind used up their experiments.
                ep_ = Path(fp["episode"])
                reached = self.object_turns(ep_, fp["milestone"][0]) or any(
                    fp["milestone"][0] in json.dumps(t["cmd"]) for t in self.dom.turns(ep_))
                if not reached:
                    self.st["done"] = f"no turn worked on a source of {fp['milestone'][0]}: not a failure to learn from"
                    break
            if fp["tries"] >= L["tries_per_failure_point"]:
                self.st["done"] = f"{fp['tries']} hypotheses without support at {fp['milestone'][0]} {fp['milestone'][1]}"
                break
            try:
                succeeded = self.experiment(len(self.st["experiments"]) + 1, fp)
            except BaseException:  # also a kill by signal that Python turns into an exception (KeyboardInterrupt, SystemExit)
                if self.open_experiment:
                    k_, item_, st_ = self.open_experiment
                    try:
                        wk.experiment_finished(self.store, *self.me, k_, item_, st_, None, "abandoned", "the loop ended before a verdict")
                    except Exception:
                        pass
                raise
            self.save()
            if self.st["done"]:
                break
            if succeeded and not (L.get("continue_after_success") and self.st["experiments"][-1]["verdict"] != "Supported"):
                # 12-22: with loop.continue_after_success, a rollout that finished the task ends the loop only when
                # its experiment was Supported. Otherwise it is one piece of that experiment's evidence, the cause of
                # the failure is still open, and the next candidate is tested (blunt_pick_fast 12-22: the loop ended
                # at an Unclear experiment with nothing stored).
                self.st["done"] = f"task succeeded at e{len(self.st['experiments'])}"
                break
        self.st["done"] = self.st["done"] or f"max {L['max_experiments']} experiments"
        self.save()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True)
    ap.add_argument("--episodes", required=True, help="file: one failed episode dir per line, in loop order")
    ap.add_argument("--domain", default=None, help="domains/<name> (default $MM_DOMAIN, else minecraft)")
    ap.add_argument("--world", default="nolava", help="world of the experiment episodes (the source episodes' world)")
    ap.add_argument("--store", required=True, help="World Knowledge store memory/wk_<store>.json")
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--plan", action="store_true", help="loop episodes from the beginning plan first (from a save: its plan)")
    ap.add_argument("--hard-won", action="store_true", help="the episode succeeded: learn at a step that failed before it worked")
    ap.add_argument("--success-pool", default=None, help="file of episode dirs the <gains> rows come from")
    ap.add_argument("--milestones", choices=["decide", "target"], default="decide",
                    help="decide: the Designer decides them (long tasks); target: the task spec's target only (short tasks)")
    ap.add_argument("--mock", action="store_true", help="LLM_MOCK: no API calls (the Designer and the agent)")
    ap.add_argument("--env", action="append", default=[], help="KEY=VALUE for every loop episode (repeatable)")
    a = ap.parse_args()
    if a.mock:
        os.environ["LLM_MOCK"] = "1"
    dom = domains.load(a.domain)
    os.environ.setdefault("LLM_CONFIG", dom.llm_config({"world": a.world, "save_every": L["save_every"]}))
    from client import CFG
    ctx = RUN_DATA / "state" / "ours_loop" / a.name / "ctx.json"
    ctx.parent.mkdir(parents=True, exist_ok=True)
    os.environ["LLM_CTX_FILE"] = str(ctx)
    for line in Path(a.episodes).read_text().split():
        loop = Loop(a, dom, Path(line))
        write_ctx(ctx, {"env": dom.env_label, "method": "ours_system2", "chain": a.name, "order_id": "system2",
                        "task": loop.task, "seed": loop.seed, "episode_dir": str(loop.dir),
                        "run_id": f"ours_loop/{a.name}/{loop.task}_{loop.seed}"})
        stop_budget = Path(CFG["log_root"]) / "STOP_BUDGET"
        if stop_budget.exists() and not a.mock:  # mock calls cost nothing (the client skips its tripwire too)
            log("STOP: STOP_BUDGET present")
            return 2
        log(f"loop {loop.task} seed {loop.seed} from {line}")
        loop.run()
        log(f"  -> {loop.st['done']}; experiments {len(loop.st['experiments'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
