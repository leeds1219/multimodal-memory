"""E2 finding (run_data/state/monitor_E.md): cost until correct evidence and a correct hypothesis first appear.

Natural exploration: the rule spec's L0 Baseline episodes in time order; for n = 1..N the first n are what was found:
evidence = an episode where the spec's place_item was placed before the gain; hypothesis = the loop's current
propose + check (configs/hyperparams.yaml) on the latest failure among the n, <gains> from the successes among them,
judged correct when its situation matches the spec's hit words. Experiment design: the Track B loops' experiments in
order, cost from the ledger. Writes e2_<rule>.json and prints the curves.

    python e2.py <rule spec> [--reps 2]
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

import yaml

ROOT = Path("/home/rag/data/multimodal-memory")
OUT = ROOT / "run_data/state/bottleneck"
sys.path.insert(0, str(ROOT / "experiments"))
sys.argv, _argv = sys.argv[:1], sys.argv
import ours_loop as OL  # noqa: E402
sys.argv = _argv
import episode_log  # noqa: E402

NATURAL = sorted(ROOT.glob("results/baseline_plan/nolava_darkore/l0_base_o*/l0_iron_ore/*"))
NATURAL = [e for e in NATURAL if "." not in e.name]
LOOPS = {"r2b (it6)": "trackB_l0_r2b", "r5 (it10-12)": "trackB_l0_r5", "r1 (old)": "trackB_l0_r1"}


def gained(ep: Path, item: str) -> int | None:
    ts = episode_log.turns_of(ep)
    return next((i for i, t in enumerate(ts) if re.search(rf'"{item}": [1-9]', t.get("effect") or "")), None)


def evidence(ep: Path, spec: dict, item: str) -> bool:
    ts = episode_log.turns_of(ep)
    g = gained(ep, item)
    placed = next((i for i, t in enumerate(ts) if f'"{spec["use"]["place_item"]}": -' in (t.get("effect") or "")), None)
    return g is not None and placed is not None and placed < g


def cost_of(dirs: list) -> float:
    c = 0.0
    for l in open(ROOT / "run_data/llm_ledger.jsonl"):
        r = json.loads(l)
        d = r.get("episode_dir") or ""
        if any(d.startswith(str(x)) for x in dirs):
            c += r.get("cost", 0)
    return c


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("--reps", type=int, default=2)
    a = ap.parse_args()
    spec = yaml.safe_load(Path(a.spec).read_text())
    item, hit = "iron_ore", re.compile("|".join(spec["use"]["hit_words"]), re.I)
    os.environ.setdefault("LLM_CONFIG", str(ROOT / "configs/llm_g38mon.yaml"))
    ctx = OUT / "ctx_e2.json"
    os.environ["LLM_CTX_FILE"] = str(ctx)
    dom = OL.domains.load("minecraft")
    eps = sorted(NATURAL, key=lambda e: (e / "result.json").stat().st_mtime)
    natural = []
    for n in range(1, len(eps) + 1):
        first = eps[:n]
        succ = [e for e in first if json.loads((e / "result.json").read_text()).get("success")]
        fail = [e for e in first if e not in succ]
        row = {"n": n, "episode_cost": round(sum(json.loads((e / "result.json").read_text()).get("cost_usd") or 0
                                                 for e in first), 3),
               "evidence": any(evidence(e, spec, item) for e in first), "hyp": []}
        if fail:
            pool = OUT / f"e2_pool_{n}.txt"
            pool.write_text("\n".join(map(str, succ)) + "\n")
            for r in range(a.reps):
                ns = argparse.Namespace(name=f"e2_{spec['name']}/n{n}_r{r}", store="e2_empty", milestones="target",
                                        success_pool=str(pool) if succ else None)
                loop = OL.Loop(ns, dom, fail[-1])
                OL.write_ctx(ctx, {"env": dom.env_label, "method": "e2_natural", "chain": "e2", "order_id": "system2",
                                   "task": loop.task, "seed": loop.seed, "episode_dir": str(loop.dir),
                                   "run_id": f"e2/{spec['name']}/n{n}_r{r}"})
                loop.ensure_milestones()
                fp = loop.failure_point()
                state = dom.state_line(Path(fp["episode"]), fp["checkpoint_step"], 600)
                loop.observe([q["episode"] for q in loop.st["timeline"]] + [e for e in loop.pool() if dom.gains(e, item)])
                g = loop.gains(item)
                log_txt = dom.log(loop.parts(), loop.items(), {})
                h = OL.hypothesis.propose(loop.instruction, dom.commands(), loop.milestone_lines(), fp, state, log_txt,
                                          "", [], dom.plan(loop.src), loop.events, dom.vocabulary, g)
                if h and OL.L.get("check_hypothesis"):
                    h = OL.hypothesis.check(h, log_txt, g, loop.events)
                sit = (h or {}).get("hypothesis", {}).get("situation", "")
                row["hyp"].append({"correct": bool(hit.search(sit)), "situation": sit,
                                   "cost": round(cost_of([loop.dir]), 3)})
        natural.append(row)
        print(n, row["episode_cost"], row["evidence"], [x["correct"] for x in row["hyp"]], flush=True)
    design = {}
    for label, name in LOOPS.items():
        rows, spent, base = [], 0.0, ROOT / "results/ours_loop" / name
        for d in sorted(base.glob("l0_*")):
            st = json.loads((d / "loop.json").read_text())
            for i, e in enumerate(st["experiments"], 1):
                spent = cost_of([d])  # cumulative over this failure; summed below per experiment
                rows.append({"failure": d.name, "e": i, "torch": bool(hit.search(e["hypothesis"]["situation"])),
                             "verdict": e["verdict"], "frequency": e["frequency"]})
        total = cost_of([base])
        first_t = next((i for i, r in enumerate(rows, 1) if r["torch"]), None)
        first_s = next((i for i, r in enumerate(rows, 1) if r["torch"] and r["verdict"] == "Supported"), None)
        design[label] = {"experiments": len(rows), "cost": round(total, 2), "first_torch_hypothesis": first_t,
                         "first_torch_supported": first_s, "rows": rows}
        print(label, len(rows), round(total, 2), first_t, first_s)
    (OUT / f"e2_{spec['name']}.json").write_text(json.dumps({"natural": natural, "design": design}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
