"""Offline check of the 12-28 additions (no LLM call, no game, nothing written outside a temporary directory):
(a) the real example stores through wk.lines / wk.prompt_text (items without a rule render as before);
(b) the rule the loop would have stored for real finished experiments, built by the loop's own code
    (Loop.experiment_rules -> measured_rule -> read_work) from their rollout directories;
(c) wk.add merging two items of the same signature;
(d) the shared experiments file: start -> "in test" -> verdict, two loops, the skip, an abandoned entry;
(e) a generalization: which tests would be run, and how their verdicts are written onto the rule.

    MM_HYPERPARAMS=configs/hyperparams_q25.yaml python scripts/dev/check_rules_shared.py
"""
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("MM_HYPERPARAMS", "configs/hyperparams_q25.yaml")
os.environ["LLM_MOCK"] = "1"  # nothing below asks a model; this makes a slip free of cost as well
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402
import ours_loop  # noqa: E402
import world_knowledge as wk  # noqa: E402
from ours_loop import L, Loop  # noqa: E402

B = Path("/home/rag/scratch/mm_work/batches")
dom = domains.load(None)


def head(t):
    print("\n" + "=" * 8, t)


# ---------------------------------------------------------------- (a)
head("(a) real stores, as the Designer (lines) and the agent (prompt_text) get them")
for f in (B / "1227-s105/run_data/memory/wk_s105b_dw.json", B / "1227-s99/run_data/memory/wk_s99_smb.json",
          B / "1227-s99/run_data/memory/wk_handwritten_dark_wear.json"):
    items = wk.load(f)
    print(f"-- {f.name}: {len(items)} items, with a rule: {sum(bool(k.get('rule')) for k in items)}")
    print("lines():\n" + wk.lines(items)[:900])
    print("prompt_text():" + wk.prompt_text(items)[:900])


# ---------------------------------------------------------------- (b)
def offline_loop(loop_dir: Path, e: dict) -> tuple:
    """A Loop object for one finished experiment without its constructor (which makes directories): the domain, the
    timeline reduced to the failed episode, and the turns that worked on the thing read from the file the run left
    (object_turns itself would look at new frames with a model and write the file)."""
    lp = Loop.__new__(Loop)
    lp.dom, lp.events = dom, []
    fp = {**e["failure_point"], "part": 0}
    lp.st = {"timeline": [{"episode": fp["episode"], "until": None}]}

    def object_turns(ep, item, until=None):
        named = {t["turn"] for t in dom.turns(Path(ep)) if dom.asks_for(t) == item}
        f = Path(ep) / "vlm" / f"acted_on_frames_{item}_latest.json"
        got = named or (set(json.loads(f.read_text())["turns"]) if f.exists() else set())
        return {n for n in got if until is None or n <= until}
    lp.object_turns = object_turns
    ks = set()  # as at the top of Loop.experiment: the kinds broken at the failed turns
    bk = dom.broke_kinds(Path(fp["episode"]))
    if bk is not None:
        obj = object_turns(fp["episode"], fp["milestone"][0])
        for t in dom.turns(Path(fp["episode"])):
            if not dom.turn_gains(t) and t["turn"] in obj:
                ks |= set(bk.get(t["turn"]) or {})
    lp.ref_kinds = ks or None
    return lp, fp


def counted_stage(lp, e, rs, from_start=False):
    """The counted turns of a stage experiment, selected as Loop.experiment's by_frames does (the loop does not keep
    them in loop.json): turns of work from the occurrence on, not on another thing, the first loop.stage_turns."""
    out, tot = [], [0, 0]
    for r in rs or []:
        ep = Path(r["episode"])
        o = r.get("occurrence")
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
        gone = sorted(n for n in w if brk.get(n, 0) > 0)
        out.append((ep, w, gone))
        tot[0] += len(gone)
        tot[1] += len(w)
    return out, tot


head("(b) rules built by the loop's verdict-time code for real finished experiments")
CASES = [("1227-s105/results/ours_loop/p1-s105b_dw-o1_stone_00-s0/o1_stone_00_2019958708", 1),
         ("1227-s105/results/ours_loop/p1-s105b_dw-o1_stone_00-s0/o1_stone_00_2019958708", 2),
         ("1227-s105/results/ours_loop/p1-s105_dwl-o1_iron_02-s0/o1_iron_02_594441413", 2),
         ("1227-s99/results/ours_loop/p1-s99_smb-o1_iron_06-s0/o1_iron_06_1625812633", 1),
         ("1227-s105/results/ours_loop/p1-s105_dw-o1_stone_00-s0/o1_stone_00_2019958708", 7),
         # two from 12-28, whose episodes carry the game's count of broken blocks per kind (the "object" of the rule)
         ("1228-s111/results/ours_loop/s111_dw-o1_stone_06/o1_stone_06_107039996", 1),
         ("1228-s107/results/ours_loop/p1-s107_dw-o1_stone_08-s0/o1_stone_08_1519010849", 1)]
built = {}
for d, k in CASES:
    st = json.loads((B / d / "loop.json").read_text())
    e = next(x for x in st["experiments"] if x["k"] == k)
    lp, fp = offline_loop(B / d, e)
    fp["stage"] = {}
    missing = [r["episode"] for r in e["rollouts"] + (e.get("other_side_rollouts") or []) if not (Path(r["episode"]) / "vlm" / "turns.jsonl").exists()]
    stage = not re.match(r"\s*gain\b", e["hypothesis"]["result"]) and not e.get("outcome")
    counted, note = {}, ""
    if stage:
        counted["set-up"], t1 = counted_stage(lp, e, e["rollouts"])
        counted["other"], t0 = counted_stage(lp, e, e.get("other_side_rollouts"), True)
        note = f"counted again here: gone in {t1[0]} of {t1[1]} turns with, {t0[0]} of {t0[1]} without"
    rules = lp.experiment_rules(e, fp, stage, e.get("field_condition"), e.get("by_item") or {}, counted, e.get("outcome"),
                                e["rollouts"], e.get("other_side_rollouts"), (Path(fp["episode"]), None))
    r = rules[""]
    built[(d, k)] = (e, r)
    print(f"\n-- {d.split('/')[-1]} e{k}: {e['verdict']} {e['frequency']}; path: {'stage' if stage else 'turns' if e.get('outcome') else 'occurrences'}"
          + (f"; rollout dirs missing: {len(missing)}" if missing else ""))
    print("   stored then (sentence): " + e["statement"][:230])
    print("   loop's own record:      " + (re.search(r"measured from the frames:.*", e["observed"]) or re.search(r"read from the turns:[^.]*", e["observed"]) or [""])[0][:230])
    if note:
        print("   " + note)
    print("   kinds broken at the failed turns:", sorted(lp.ref_kinds or []), "| failed work:", lp.work_frame(fp))
    print("   rule: " + json.dumps(r, ensure_ascii=False))
    print("   line: " + wk.rule_line(r) + (f" | also in the tested situation: {r['other']}" if r["other"] else ""))
    print("   signature:", wk.signature(r))

# ---------------------------------------------------------------- (c)
head("(c) wk.add: two items with the same signature become one")
tmp = Path(tempfile.mkdtemp(prefix="wk_check_"))
store = tmp / "wk_check.json"
(e1, r1), (e3, r3) = built[(CASES[0][0], 1)], built[(CASES[2][0], 2)]
for src, (e, r) in (("o1_stone_00/e1", (e1, r1)), ("o1_iron_02/e2", (e3, r3))):
    print(f"add from {src}: signature {wk.signature(r)}")
    wk.add(store, {"statement": e["statement"], **e["hypothesis"], "verdict": "Supported", "k": e["frequency"][0], "n": e["frequency"][1],
                   "source": src, "rule": r})
e2, r2 = built[(CASES[1][0], 2)]
wk.add(store, {"statement": e2["statement"], **e2["hypothesis"], "verdict": "Supported", "k": e2["frequency"][0], "n": e2["frequency"][1],
               "source": "o1_stone_00/e2", "rule": r2})
items = wk.load(store)
print(f"items in the store: {len(items)} (three adds; the two stage items differ in every word of situation/action/result)")
for it in items:
    print("  ", it["sources"], f"k/n {it['k']}/{it['n']}")
    print("     ", json.dumps(it["rule"]["conditions"]), it["rule"]["evidence"])
print("lines():\n" + wk.lines(items))
print("prompt_text():" + wk.prompt_text(items))

# ---------------------------------------------------------------- (d)
head("(d) the shared experiments file")
A, Bn = ("loopA", "o1_stone_00_1"), ("loopB", "o1_stone_02_2")
print("file there before any experiment:", wk.experiments_path(store).exists(), "| tested_lines on it:", repr(wk.tested_lines(wk.experiments(store), "cobblestone", Bn)),
      "| blocking:", wk.blocking(wk.experiments(store), r2, Bn))
prop = wk.make_rule(action="attack", objects=["stone"], effect="gain cobblestone", conditions=[{"field": "light", "op": ">=", "value": 1.0}])
wk.experiment_started(store, *A, 2, "cobblestone", "light higher than at the failed turns ... leads to gain cobblestone", prop, wk.signature(prop))
print("after loop A starts e2:", [(x["task"], x["k"], x["verdict"]) for x in wk.experiments(store)])
same = wk.make_rule(action="attack", objects=["stone", "andesite"], effect="gain cobblestone", conditions=[{"field": "light", "op": ">=", "value": 8.0}])
diff = wk.make_rule(action="attack", objects=["stone"], effect="gain cobblestone", conditions=[{"field": "hand_damage", "op": "<=", "value": 7.0}])
text_only = wk.make_rule(action="attack", objects=["stone"], effect="gain cobblestone", other="next to a placed thing")
print("loop B proposes the same field and direction -> blocked by:", (wk.blocking(wk.experiments(store), same, Bn) or {}).get("verdict"))
print("loop B proposes another field -> blocked by:", wk.blocking(wk.experiments(store), diff, Bn))
print("loop B proposes a condition that is only text (no signature) -> blocked by:", wk.blocking(wk.experiments(store), text_only, Bn))
print("loop A itself is never blocked by its own entry:", wk.blocking(wk.experiments(store), same, A))
print("what loop B's proposal is shown:\n" + wk.tested_lines(wk.experiments(store), "cobblestone", Bn))
wk.experiment_finished(store, *A, 2, "cobblestone", e2["statement"], r2, "Supported", e2["outcome"]["observed"])
print("after loop A's verdict:", [(x["task"], x["k"], x["verdict"], x["signature"]) for x in wk.experiments(store)])
print("Supported there -> blocked:", wk.blocking(wk.experiments(store), same, Bn), "(it is in the store; the proposal sees it in <knowledge>)")

ref = wk.make_rule(action="attack", objects=["stone"], effect="gain cobblestone", conditions=[{"field": "height", "op": ">=", "value": 60.0, "with": [62, 70]}],
                   evidence={"unit": "turns of work", "with": [0, 9]})
wk.experiment_started(store, *A, 3, "cobblestone", "higher up ... leads to gain cobblestone", ref, wk.signature(ref))
wk.experiment_finished(store, *A, 3, "cobblestone", "higher up ... leads to gain cobblestone", ref, "Refuted", "with the set-up, cobblestone came in 0 of 3 rollouts")
mk = lambda v: wk.make_rule(action="attack", objects=["stone"], effect="gain cobblestone", conditions=[{"field": "height", "op": ">=", "value": v}])  # noqa: E731
print("Refuted at height 62 to 70; loop B proposes height >= 65 -> blocked:", (wk.blocking(wk.experiments(store), mk(65.0), Bn) or {}).get("verdict"),
      "| height >= 90 (beyond what was measured) -> blocked:", wk.blocking(wk.experiments(store), mk(90.0), Bn))
wk.experiment_started(store, *Bn, 1, "cobblestone", "a loop that was killed", diff, wk.signature(diff))
ents = wk.experiments(store)
print("loop B killed in test; loop A proposes the same now -> blocked:", (wk.blocking(ents, diff, A) or {}).get("verdict"),
      "| seven hours later -> blocked:", wk.blocking([{**x, "started": x["started"] - 7 * 3600} if x["verdict"] == wk.IN_TEST else x for x in ents], diff, A))
wk.experiment_finished(store, *Bn, 1, "cobblestone", "a loop that was killed", None, "abandoned", "the loop ended before a verdict")
print("marked abandoned by Loop.run's exception path -> blocked:", wk.blocking(wk.experiments(store), diff, A))
print("the proposal of a third loop is shown:\n" + wk.tested_lines(wk.experiments(store), "cobblestone", ("loopC", "t")))

# ---------------------------------------------------------------- (e)
head("(e) a generalization: tests chosen, verdicts written onto the rule")
d, k = CASES[5]
st = json.loads((B / d / "loop.json").read_text())
e = next(x for x in st["experiments"] if x["k"] == k)
lp, fp = offline_loop(B / d, e)
lp.task, lp.seed = st["task"], st["seed"]
fp["checkpoint"] = "save.zip"
gen = next(x for x in wk.load(B / "1228-s111/run_data/memory/wk_s111_dw.json") if x.get("verdict") == "Generalized")
r6 = built[CASES[5]][1]
src = "o1_stone_06/e1"
wk.add(store, {"statement": e["statement"], **e["hypothesis"], "verdict": "Supported", "k": e["frequency"][0], "n": e["frequency"][1], "source": src, "rule": r6})
print("the item it was drawn from, added to the store of (c):", [x["sources"] for x in wk.load(store) if src in x["sources"]],
      "(not merged into the light item of (c): that one, from an episode without the count per kind, names no object)")
gen = {"rule": gen["statement"], "supported_by": gen["supported_by"], "tests": gen["tests"]}
print("generalization as the run stored it (and showed it to the agent):", gen["rule"])
run, left = lp.generalization_tests(fp, e, gen, r6, False)
for h in run:
    print("to run:", json.dumps(h["generalization_test"], ensure_ascii=False))
    print("   statement:", h["statement"][:260])
    print("   milestone:", h["milestone"], "| object kinds counted as work:", h["object_kinds"], "| added to change.do:", h["change"]["do"].splitlines()[-1][:200])
for x in left:
    print("left untested:", x[:220])
wk.generalization_result(store, src, gen, untested=left)
print("agent's text holds the generalization sentence:", gen["rule"] in wk.prompt_text(wk.load(store)))
print("-- then, with made-up verdicts for two tests (no game was run):")
for verdict, obj in (("Supported", "andesite"), ("Refuted", "dirt")):
    wk.generalization_result(store, src, confirmed=[obj] if verdict == "Supported" else [], not_on=[obj] if verdict == "Refuted" else [],
                             effects={obj: "gain andesite"} if verdict == "Supported" else None)
it = next(x for x in wk.load(store) if src in x["sources"])
print("rule after a test Supported on andesite and one Refuted on dirt:\n   " + wk.rule_line(it["rule"]))
print("   object", it["rule"]["object"], "| not_on", it["rule"].get("not_on"), "| untested", len(it["rule"].get("untested") or []), "| generalization kept:", bool(it.get("generalization")))
old = L.get("generalize_tests")
L["generalize_tests"] = 0
run0, left0 = lp.generalization_tests(fp, e, gen, r6, False)
L["generalize_tests"] = old
print(f"with loop.generalize_tests 0: to run {len(run0)}, left untested {len(left0)}")
import shutil  # noqa: E402
shutil.rmtree(tmp)
