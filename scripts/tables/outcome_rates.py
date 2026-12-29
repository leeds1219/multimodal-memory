"""Rates of work that gave what it was done for, from the agents' own records (12-29; MEETING_1230.md, section 0.3).

    python scripts/tables/outcome_rates.py --kinds iron_ore,gold_ore,redstone_ore,diamond_ore \
        --gives iron_ore=iron_ore,gold_ore=gold_ore,redstone_ore=redstone,diamond_ore=diamond \
        --row "No memory=<glob of episode dirs>" --row "Ours=<glob>" [--json out.json]

For every episode of a row (a folder with vlm/turns.jsonl; folders with "crash" in the path are left out):
  yield        turns that broke a block of the kind and got its item / turns that broke it (the item counts when it came
               in that turn or the one before or after: the game's count of broken blocks and the inventory are not
               written in the same step). Which item a kind gives is read from the records of all rows together.
  first        the same, over the first turn of each episode that broke the kind (a kind the agent meets for the first
               time in the episode: no failure on it yet to learn from within the episode)
  command      for each helper command with an item (smelt, craft): turns that got the item / turns that asked for it
  reached      episodes that reached the goal / episodes ended; median steps of those that reached it
  hits         the world's own log of rule hits per episode (not shown to any agent), mean
No LLM, no game. Kinds are given on the command line: nothing here names a game.
"""
import argparse, glob, json, statistics, sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kinds", required=True)
    ap.add_argument("--commands", default="smelt")
    ap.add_argument("--gives", default="", help="kind=item,... for kinds whose item the records are too few to show")
    ap.add_argument("--row", action="append", required=True, help="name=glob[,glob...]")
    ap.add_argument("--json", default="")
    a = ap.parse_args()
    dom = domains.load(None)
    kinds = a.kinds.split(",")
    rows = {}
    for r in a.row:
        name, pat = r.split("=", 1)
        rows[name] = sorted(Path(e) for p in pat.split(",") for e in glob.glob(p)
                            if "crash" not in e and (Path(e) / "vlm" / "turns.jsonl").exists())
    data = {}  # episode -> (turns, gains per turn, kinds broken per turn)
    for eps in rows.values():
        for ep in eps:
            ts = dom.turns(ep)
            bk = dom.broke_kinds(ep) or {}
            data[ep] = (ts, [dom.turn_gains(t) for t in ts], [bk.get(t["turn"]) or {} for t in ts])
    near = lambda i, n: range(max(0, i - 1), min(n, i + 2))  # noqa: E731
    both = Counter()
    for ts, G, B in data.values():
        for i in range(len(ts)):
            for it in G[i]:
                for k in {k for x in near(i, len(ts)) for k in B[x]}:
                    both[k, it] += 1
    gives = {k: max(((n, it) for (k2, it), n in both.items() if k2 == k), default=(0, None))[1] for k in kinds}
    # where the rule makes the item rare, the item that most often comes with the kind is another one (the stone
    # around the ore): the item of a kind is then given on the command line
    gives.update(dict(x.split("=") for x in a.gives.split(",") if x))
    out = {"gives": gives, "rows": {}}
    for name, eps in rows.items():
        y, f, c = Counter(), Counter(), Counter()
        ended, reached, steps, hits = 0, 0, [], Counter()
        for ep in eps:
            ts, G, B = data[ep]
            seen = set()
            for i, t in enumerate(ts):
                for k in B[i]:
                    if k in kinds and gives[k]:
                        ok = any(gives[k] in G[x] for x in near(i, len(ts)))
                        y[k, "n"] += 1; y[k, "ok"] += ok
                        if k not in seen:
                            seen.add(k); f[k, "n"] += 1; f[k, "ok"] += ok
                if t["cmd"].get("type") in a.commands.split(",") and t["cmd"].get("item"):
                    key = f"{t['cmd']['type']} {t['cmd']['item']}"
                    c[key, "n"] += 1; c[key, "ok"] += t["cmd"]["item"] in G[i]
            rj = ep / "result.json"
            if rj.exists():
                r = json.loads(rj.read_text()); ended += 1
                if r.get("success"):
                    reached += 1; steps.append(r.get("steps") or 0)
            hj = ep / "rule_hits.jsonl"
            if hj.exists():
                for line in hj.read_text().splitlines():
                    try:
                        hits[json.loads(line).get("rule")] += 1
                    except Exception:
                        pass
        pair = lambda C, k: [C[k, "ok"], C[k, "n"]]  # noqa: E731
        out["rows"][name] = {"episodes": len(eps), "ended": ended, "reached": reached,
                             "median_steps_reached": statistics.median(steps) if steps else None,
                             "yield": {k: pair(y, k) for k in kinds}, "first": {k: pair(f, k) for k in kinds},
                             "yield_all": [sum(y[k, "ok"] for k in kinds), sum(y[k, "n"] for k in kinds)],
                             "first_all": [sum(f[k, "ok"] for k in kinds), sum(f[k, "n"] for k in kinds)],
                             "command": {k: pair(c, k) for k in sorted({k for k, _ in c})},
                             "hits_per_episode": {k: round(v / max(len(eps), 1), 1) for k, v in sorted(hits.items())}}
    fr = lambda p: f"{p[0]}/{p[1]}" + (f" ({100 * p[0] / p[1]:.0f}%)" if p[1] else "")  # noqa: E731
    print("| row | episodes (ended, reached; median steps) | yield, all kinds | " + " | ".join(kinds) + " | first block of a kind | commands | rule hits per episode |")
    print("|---|---|---|" + "---|" * len(kinds) + "---|---|---|")
    for name, d in out["rows"].items():
        print(f"| {name} | {d['episodes']} ({d['ended']}, {d['reached']}; {d['median_steps_reached']}) | {fr(d['yield_all'])} | "
              + " | ".join(fr(d["yield"][k]) for k in kinds) + f" | {fr(d['first_all'])} | "
              + "; ".join(f"{k} {fr(v)}" for k, v in d["command"].items()) + f" | {d['hits_per_episode']} |")
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
