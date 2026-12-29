"""What an episode's own records show as "the work was done and its result did not come", whether or not the episode
reached its goal (12-29, user: the trigger is looking back at one's own experience, not success or failure).
Lists, per (kind of work, thing), the turns that gave nothing and the turns that gave the item, and beside it the
rule hits the game logged (evaluation only: the method never reads them).

    python scripts/dev/review_episode.py <episode dir> [<episode dir> ...]
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(os.environ.get("MM_ROOT") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402

dom = domains.load(None)
eps = [Path(p) for p in sys.argv[1:] if (Path(p) / "vlm" / "turns.jsonl").exists()]
hand = lambda t: t["cmd"].get("type") in ("keys", "steve")  # noqa: E731

# which item a kind of thing gives, from all the episodes given (the experience so far)
both, came = Counter(), Counter()
data = {}
for ep in eps:
    bk = dom.broke_kinds(ep) or {}
    turns = list(dom.turns(ep))
    data[ep] = (bk, turns)
    for t in turns:
        if dom.asks_for(t):
            continue
        g = dom.turn_gains(t)
        for it in g:
            came[it] += 1
            for k in bk.get(t["turn"]) or {}:
                both[k, it] += 1
gives = {}
for (k, it), n in both.items():
    sc = (n * n / came[it], n)
    if 2 * n >= came[it] and sc > gives.get(k, ((0, 0), None))[0]:
        gives[k] = (sc, it)

tot = Counter()
for ep in eps:
    bk, turns = data[ep]
    groups = {}
    for t in turns:
        g, it = dom.turn_gains(t), dom.asks_for(t)
        if it:  # a helper command that names its item
            key = (t["cmd"].get("type"), it)
            if it in g:
                groups.setdefault(key, [0, 0, 0])[1] += 1
            elif not dom.explained(t):
                groups.setdefault(key, [0, 0, 0])[0] += 1
        elif hand(t):
            for k, n in (bk.get(t["turn"]) or {}).items():
                if k in gives:
                    key = ("break", k)
                    groups.setdefault(key, [0, 0, 0])[1 if gives[k][1] in g else 0] += 1
                    if gives[k][1] not in g:
                        groups[key][2] += n
    hits = Counter()
    f = ep / "rule_hits.jsonl"
    if f.exists():
        for line in open(f):
            d = json.loads(line)
            hits[d.get("rule"), d.get("block") or ""] += 1
    res = json.loads((ep / "result.json").read_text()).get("success") if (ep / "result.json").exists() else "running"
    print(f"{ep.parts[-3][-12:]} success={res}")
    for (w, k), (bad, good, lostn) in sorted(groups.items(), key=lambda x: -x[1][0]):
        if bad:
            print(f"   {w} {k}: gave nothing in {bad} turns ({lostn} blocks), gave the item in {good}")
            tot["flag", k] += lostn if w == "break" else bad
    print("   game's rule hits (evaluation):", {f"{r} {b}".strip(): n for (r, b), n in hits.items()})
    for (r, b), n in hits.items():
        tot["hit", b or r] += n
print("TOTAL flagged:", {k: n for (a, k), n in tot.items() if a == "flag"})
print("TOTAL rule hits:", {k: n for (a, k), n in tot.items() if a == "hit"})
