"""Offline check of the 12-28 evening additions (no LLM call, no game, nothing written outside a temporary directory):
loop.stage_verdicts, loop.unnamed_fields, loop.separate_followup, on the finished experiments of batch 1228-s113,
task o1_stone_08 (world: an item drops only in light; a worn tool hardly gets through a block):
(a) e1 "with more light, the thing gives way", Refuted 0 of 18 turns: the verdict per stage;
(b) e3 "hand <another tool>: the thing gives way", Supported: the verdict per stage, the field that stood apart
    unnamed, "not separated", and the follow-up hypothesis the loop would set;
(c) what the next proposal is shown: <record> of this episode, <tested_in_other_episodes> as another episode gets it,
    and the <stages> table;
(d) the shared experiments file: one signature per stage; what blocking() does with them;
(e) the store: the rule line the agent gets, a made-up verdict of the follow-up written onto the rule, a merge.
Everything is built by the loop's own code (Loop.experiment_rules, Loop.experiment_stages, Loop.separation_test) from
the rollout directories; only the turns counted for a stage experiment are selected again here, as
scripts/dev/check_rules_shared.py does (the loop does not keep them in loop.json).

    MM_HYPERPARAMS=configs/hyperparams_q25.yaml python scripts/dev/check_stages.py
"""
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("MM_HYPERPARAMS", "configs/hyperparams_q25.yaml")
os.environ["LLM_MOCK"] = "1"  # nothing below asks a model
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402
import hypothesis  # noqa: E402
import ours_loop  # noqa: E402,F401
import world_knowledge as wk  # noqa: E402
from ours_loop import L, Loop  # noqa: E402

B = Path("/home/rag/scratch/mm_work/batches")
D = B / "1228-s113/results/ours_loop/s113_dw-o1_stone_08/o1_stone_08_1519010849"
dom = domains.load(None)
print("loop keys:", {k: L.get(k) for k in ("stage_verdicts", "stage_min_turns", "unnamed_fields", "apart_min_share", "separate_followup")})


def head(t):
    print("\n" + "=" * 8, t)


st = json.loads((D / "loop.json").read_text())
lp = Loop.__new__(Loop)  # without the constructor (it makes directories)
lp.dom, lp.events, lp.task, lp.seed = dom, [], st["task"], st["seed"]
lp.st = {"timeline": st["timeline"], "experiments": []}


def object_turns(ep, item, until=None):  # from the file the run left (object_turns itself would ask a model)
    named = {t["turn"] for t in dom.turns(Path(ep)) if dom.asks_for(t) == item}
    f = Path(ep) / "vlm" / f"acted_on_frames_{item}_latest.json"
    got = named or (set(json.loads(f.read_text())["turns"]) if f.exists() else set())
    return {n for n in got if until is None or n <= until}


lp.object_turns = object_turns


def counted_stage(e, rs):
    """The counted turns of a stage experiment, selected as Loop.experiment's by_frames does."""
    out = []
    for r in rs or []:
        ep, o = Path(r["episode"]), r.get("occurrence")
        if not o or not (ep / "vlm" / "turns.jsonl").exists():
            continue
        fr, it = dom.turn_frames(ep), e["milestone"][0]
        w = [t["turn"] for t in dom.turns(ep) if t["turn"] >= o["turn"] and t["turn"] in fr and dom.worked(t)
             and t["cmd"].get("type") in ("keys", "steve") and not [x for x in dom.turn_gains(t) if x != it]]
        bk = dom.broke_kinds(ep) if lp.ref_kinds else None
        if bk is not None:
            w = [n for n in w if not bk.get(n) or (set(bk[n]) & lp.ref_kinds)]
        w = w[:L.get("stage_turns", 8)]
        brk = dom.broke(ep) or {}
        out.append((ep, w, sorted(n for n in w if brk.get(n, 0) > 0)))
    return out


def replay(k):
    e = next(x for x in st["experiments"] if x["k"] == k)
    fp = {**e["failure_point"], "part": 0, "stage": {}, "checkpoint": "<the save the experiment started from>"}
    ks, bk = set(), dom.broke_kinds(Path(fp["episode"]))  # as at the top of Loop.experiment
    obj = object_turns(fp["episode"], fp["milestone"][0])
    for t in dom.turns(Path(fp["episode"])):
        if not dom.turn_gains(t) and t["turn"] in obj:
            ks |= set((bk or {}).get(t["turn"]) or {})
    lp.ref_kinds = ks or None
    stage = not re.match(r"\s*gain\b", e["hypothesis"]["result"]) and not e.get("outcome")
    counted = {"set-up": counted_stage(e, e["rollouts"]), "other": counted_stage(e, e.get("other_side_rollouts"))} if stage else {}
    rules = lp.experiment_rules(e, fp, stage, e.get("field_condition"), e.get("by_item") or {}, counted, e.get("outcome"),
                                e["rollouts"], e.get("other_side_rollouts"), (Path(fp["episode"]), None))
    stages = lp.experiment_stages(e, rules, stage, e["verdict"])
    rule = rules[""]
    stored = e.get("rule")
    if stages:
        rule["stages"] = stages
    e = {**e, "rule": rule, "stages": stages}
    print(f"-- e{k}: {e['verdict']} {e['frequency']} (the experiment's own verdict, unchanged); path: {'stage' if stage else 'turns'}")
    print("   hypothesis: " + e["statement"][:260])
    print("   stages of the work, from the domain:", dom.work_stages(e["milestone"][0]))
    print("   turns per stage:", ours_loop.stage_counts(dom, lp.sides_read[""], e["milestone"][0])[1])
    for s_ in stages:
        print("   stage:", json.dumps(s_, ensure_ascii=False))
    print("   rule as the run stored it:  " + (wk.rule_line(stored) if stored else "(none)"))
    print("   rule now:                   " + wk.rule_line(rule))
    print("   new keys of the rule:", json.dumps({x: rule[x] for x in ("also", "separated", "together") if x in rule}, ensure_ascii=False))
    print("   signature (unchanged by the new keys):", wk.signature(rule), "| stored then:", wk.signature(stored) if stored else None)
    return e, fp


head("(a) e1: one verdict for one stage")
e1, fp1 = replay(1)
head("(a') e2 (a condition that is no recorded field), for the table below")
e2, fp2 = replay(2)
head("(b) e3: a field that stood apart unnamed; not separated")
e3, fp3 = replay(3)
print("   range of the fields in the failed attempt (what apart_min_share is taken of):",
      {f: lp.field_spans().get(f) for f in ("hand_damage", "hand_maxDamage", "height", "light")})
print("   fields the domain says describe the held kind itself (left out, the difference is in 'held'):",
      [f for f in lp.field_spans() if dom.describes_held(f)])
h = lp.separation_test(fp3, e3, e3["rule"])
print("-- the follow-up the loop would set (fp['pending']), run before the generalization and the continuation:")
for f in ("statement", "hypothesis", "reads", "fail_range", "milestone", "checkpoint", "differs_from", "separation_test", "prediction"):
    print(f"   {f}: {json.dumps(h.get(f), ensure_ascii=False)}")
print("   change.do:\n      " + h["change"]["do"].replace("\n", "\n      "))
print("   other side (the Supported experiment's own, unchanged): " + json.dumps(h["other_side"]["change"], ensure_ascii=False)[:300])
print("   with rule 'separated' absent (e1):", lp.separation_test(fp1, e1, e1["rule"]))

# ---------------------------------------------------------------- (c)
head("(c) what the next proposal of this episode is shown")
lp.st["experiments"] = [e1, e2, e3]
record = [{**{x: e[x] for x in ("statement", "change", "prediction", "verdict", "observed")}, "stages": e["stages"]} for e in (e1, e2, e3)]
txt = hypothesis.record_lines(record)
print("<record> (change, prediction and observed cut here):")
print("\n".join(x[:330] for x in txt.splitlines() if not x.startswith(("change:", "prediction:", "observed:"))))
print("\n<stages> (Loop._propose: wk.stage_table over this episode's experiments and the other episodes'):")
print(wk.stage_table(lp.stage_rows(fp1)))
print("\nrecord_lines without stages is as before:", "by stage" not in hypothesis.record_lines([{x: e1[x] for x in ("statement", "change", "prediction", "verdict", "observed")}]))

# ---------------------------------------------------------------- (d)
head("(d) the shared experiments file, and another episode's view")
tmp = Path(tempfile.mkdtemp(prefix="wk_stages_"))
store = tmp / "wk_check.json"
me = ("s113_dw-o1_stone_08", "o1_stone_08_1519010849")
for e in (e1, e2, e3):
    wk.experiment_started(store, *me, e["k"], "coal", e["statement"], e["rule"], wk.signature(e["rule"]))  # as Loop.experiment does before the rollouts
    wk.experiment_finished(store, *me, e["k"], "coal", e["statement"], e["rule"], e["verdict"], e["observed"][:1200], stages=e["stages"])
for x in wk.experiments(store):
    print(f"e{x['k']} {x['verdict']}: signatures per stage:", [(s_["verdict"], s_["signature"]) for s_ in x["stages"]])
other = ("s113_dw-o1_stone_06", "o1_stone_06_107039996")
print("\n<tested_in_other_episodes> as another episode working for the same item gets it (measured cut):")
print("\n".join(x[:420] for x in wk.tested_lines(wk.experiments(store), "coal", other).splitlines() if not x.startswith("measured:")))
mk = lambda eff: wk.make_rule(action="attack", objects=["coal_ore"], effect=eff, conditions=[{"field": "light", "op": ">=", "value": 4.0}])  # noqa: E731
print("\nblocking (unchanged: it compares the signature of the stage the experiment was about):")
print("   another episode proposes light >= 4 for 'the thing worked on gives way' -> blocked by:", (wk.blocking(wk.experiments(store), mk("the thing worked on gives way"), other) or {}).get("verdict"))
print("   another episode proposes light >= 4 for 'gain coal' -> blocked by:", wk.blocking(wk.experiments(store), mk("gain coal"), other))

# ---------------------------------------------------------------- (e)
head("(e) the store")
src = "o1_stone_08/e3"
wk.add(store, {"statement": e3["statement"], **e3["hypothesis"], "verdict": "Supported", "k": e3["frequency"][0], "n": e3["frequency"][1], "source": src, "rule": e3["rule"]})
print("the agent's text for the item:" + wk.prompt_text(wk.load(store)))
print("\n-- with a made-up verdict of the follow-up (no game was run):")
changed = " with ".join([h["separation_test"]["to"]] + h["separation_test"]["kept"])
wk.separation_result(store, src, changed, "Supported", "o1_stone_08/e4")
it = wk.load(store)[0]
print("   " + wk.rule_line(it["rule"]))
print("   separated:", it["rule"]["separated"])
print("-- the same rule measured a second time (the counts per stage add up; made-up second measurement = the first):")
wk.add(store, {"statement": e3["statement"], **e3["hypothesis"], "verdict": "Supported", "k": 3, "n": 3, "source": "o1_stone_09/e1", "rule": e3["rule"]})
items = wk.load(store)
print("   items:", len(items), "(a rule with no condition on a field has no signature: merged only when situation, action and result are the same text)")
print("   " + wk.rule_line(items[0]["rule"]))
print("-- stage_verdicts on made-up counts [turns of work, gave way, item came]:")
names = dom.work_stages("coal")
for w_, o_ in (([18, 0, 0], None), ([20, 6, 0], [24, 3, 0]), ([16, 12, 9], [16, 11, 0]), ([16, 12, 9], [16, 0, 0]), ([8, 1, 1], [8, 4, 0]), ([0, 0, 0], [8, 4, 0])):
    print(f"   with {w_}, without {o_}: " + " | ".join(wk.stage_cells(wk.stage_verdicts(names, w_, o_, names[1], None, 2, 2))))
shutil.rmtree(tmp)
