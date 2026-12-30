"""Where the ore went, per row, from the records alone (no new run). For every turn that broke an ore block:
whether its item came (that turn or the one before or after), the state at that turn (light, wear of the held
pickaxe against the world's limits, which pickaxe, sky), and whether the turn aimed at that ore (the thought names it
or the agent's own current subgoal is its item). Evaluation only: the limits are the world's, which no agent sees.
Usage (cwd = a batch): loss_causes.py "name=glob[,glob]" ..."""
import bisect, collections, glob, gzip, json, sys
from pathlib import Path
sys.path.insert(0, "/home/rag/scratch/mm_work/run_main"); sys.path.insert(0, "/home/rag/scratch/mm_work/run_main/experiments")
import paths, domains  # noqa: E402,F401
dom = domains.load(None)
ORE = {"iron_ore": ("iron_ore", "iron"), "gold_ore": ("gold_ore", "gold"), "redstone_ore": ("redstone", "redstone"), "diamond_ore": ("diamond", "diamond")}
LIM = {"wooden_pickaxe": 17, "stone_pickaxe": 39, "iron_pickaxe": 75, "diamond_pickaxe": 468}


def ever_held(ep):
    ts, ever, cur = [], [], set()
    try:
        for l in gzip.open(ep / "trajectory.jsonl.gz", "rt"):
            r = json.loads(l)
            if "inv" in r:
                cur = cur | {k for k, v in r["inv"].items() if v}
                ts.append(r["t"]); ever.append(cur)
    except Exception:
        pass
    return lambda t: ever[max(0, bisect.bisect_right(ts, t) - 1)] if ever else set()


def rows(pats):
    for pat in pats:
        for ep in sorted(glob.glob(pat)):
            if "crash" in ep:
                continue
            ep = Path(ep)
            if not (ep / "vlm/turns.jsonl").exists():
                continue
            try:
                plan = json.load(open(ep / "vlm/plan.json"))["plan"]
            except Exception:
                plan = []
            for p_ in plan:
                p_["item"] = {"raw_iron": "iron_ore", "raw_gold": "gold_ore"}.get(p_["item"], p_["item"])
            ts, bk, rv = dom.turns(ep), dom.broke_kinds(ep) or {}, dom.row_values(ep)
            G, ever = [dom.turn_gains(t) for t in ts], ever_held(ep)
            raw = {}
            for l in open(ep / "vlm/turns.jsonl"):
                try:
                    r = json.loads(l); raw[r.get("turn")] = r
                except Exception:
                    pass
            for i, t in enumerate(ts):
                for k in (bk.get(t["turn"]) or {}):
                    if k not in ORE:
                        continue
                    it, w = ORE[k]
                    r, v = raw.get(t["turn"], {}), rv.get(t["turn"]) or {}
                    txt = str(r.get("thought")).lower().replace("_", " ")
                    try:
                        sg = plan[int(r.get("subgoal"))]["item"]
                    except Exception:
                        sg = None
                    held, dm, li = v.get("held"), v.get("hand_damage"), v.get("light")
                    yield dict(kind=k, got=any(it in G[x] for x in range(max(0, i - 1), min(len(ts), i + 2))),
                               aimed=(w + " ore" in txt) or (w in ("redstone", "diamond") and w in txt) or sg == it,
                               dark=li is not None and li < 10, worn=dm is not None and held in LIM and dm > LIM[held],
                               held=held, sky=bool(v.get("can_see_sky")), torch="torch" in ever(int(r.get("t0", 0))))


for arg in sys.argv[1:]:
    name, pats = arg.split("=", 1)
    R = list(rows(pats.split(",")))
    got, lost = [r for r in R if r["got"]], [r for r in R if not r["got"]]
    print(f"\n== {name}: {len(R)} turns broke an ore block; the item came in {len(got)}")
    c = collections.Counter(("sky" if r["sky"] else "torch crafted earlier in the episode" if r["torch"] else "no torch ever held") for r in got if not r["dark"])
    print(f"  turns with the item, by where the light came from: {dict(c)}; at light < 10 (read a turn off or picked up): {sum(r['dark'] for r in got)}")
    print(f"  all {len(R)} turns by state: lit and not worn {sum(1 for r in R if not r['dark'] and not r['worn'])} (item came in {sum(1 for r in R if not r['dark'] and not r['worn'] and r['got'])}), "
          f"dark only {sum(1 for r in R if r['dark'] and not r['worn'])}, worn only {sum(1 for r in R if r['worn'] and not r['dark'])}, both {sum(1 for r in R if r['dark'] and r['worn'])}")
    print(f"  share of turns under the sky {sum(r['sky'] for r in R)}/{len(R)}; with a torch crafted earlier {sum(r['torch'] for r in R)}/{len(R)}")
    print("  turns without the item | aimed | in passing")
    for lab, f in (("dark only, stone pickaxe or other", lambda r: r["dark"] and not r["worn"] and r["held"] != "iron_pickaxe"),
                   ("dark only, iron pickaxe", lambda r: r["dark"] and not r["worn"] and r["held"] == "iron_pickaxe"),
                   ("worn only, stone pickaxe", lambda r: r["worn"] and not r["dark"] and r["held"] == "stone_pickaxe"),
                   ("worn only, iron pickaxe", lambda r: r["worn"] and not r["dark"] and r["held"] == "iron_pickaxe"),
                   ("dark and worn, stone pickaxe", lambda r: r["worn"] and r["dark"] and r["held"] == "stone_pickaxe"),
                   ("dark and worn, iron pickaxe", lambda r: r["worn"] and r["dark"] and r["held"] == "iron_pickaxe"),
                   ("neither (both conditions met, no item within a turn)", lambda r: not r["worn"] and not r["dark"])):
        x = [r for r in lost if f(r)]
        print(f"    {lab} | {sum(r['aimed'] for r in x)} | {sum(not r['aimed'] for r in x)}")
    print(f"    total | {sum(r['aimed'] for r in lost)} | {sum(not r['aimed'] for r in lost)}")
