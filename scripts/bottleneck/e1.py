"""E1 form (run_data/state/monitor_E.md): hand-written knowledge of one rule in three forms, no exploration.

    python e1.py make    <rule spec> [--reps 3]   stores memory/wk_e1_<rule>_<form>.json and run_e1_<rule>.sh
    python e1.py measure <rule spec>              success, use, retrieval hit per form and task -> e1_<rule>.json

Forms: case and abstract are mixed with the spec's unrelated items (rule item at a seeded random place); oracle is
the true rule alone; none is the Baseline agent. Use: the spec's place_item placed before the first mining command.
Hit: a thought before the first mining command mentions a hit word.
"""
from __future__ import annotations

import argparse
import glob
import json
import random
import re
import sys
from pathlib import Path

import yaml

ROOT = Path("/home/rag/data/multimodal-memory")
OUT = ROOT / "run_data/state/bottleneck"
FORMS = ["none", "case", "abstract", "oracle"]


def store_items(spec: dict, form: str) -> list:
    rule = [{"statement": s, "situation": "", "action": "", "result": "", "verdict": "Supported", "k": 3, "n": 3,
             "source": f"hand-written {form}"} for s in spec["forms"][form]]
    if form == "oracle":
        return rule
    items = [{"statement": s, "situation": "", "action": "", "result": "", "verdict": "Supported", "k": 3, "n": 3,
              "source": "hand-written unrelated"} for s in spec["distractors"]]
    rng = random.Random(f"{spec['name']}-{form}")
    for r in rule:
        items.insert(rng.randint(0, len(items)), r)
    return items


def make(spec: dict, reps: int) -> None:
    name = spec["name"]
    for form in FORMS[1:]:
        f = ROOT / f"run_data/memory/wk_e1_{name}_{form}.json"
        f.write_text(json.dumps(store_items(spec, form), indent=1, ensure_ascii=False))
    tasks = ",".join(spec["tasks"])
    lines = ["#!/usr/bin/env bash", f"# E1 {name}: forms {FORMS} x tasks {tasks} x {reps} reps; 3 chains per GPU on 4-7.",
             "cd /home/rag/data/multimodal-memory", f"export OPTIMUS_MAX_STEPS={spec['max_steps']} OPTIMUS_FRAME_EVERY_TURN=1",
             "P=/opt/conda/envs/mcagent/bin/python", "mkdir -p run_data/logs/bottleneck"]
    i = 0
    for form in FORMS:
        for r in range(reps):
            m = "--method baseline" if form == "none" else f"--method ours --knowledge e1_{name}_{form}"
            order = f"e1_{name}_{form}_o{r}"
            lines.append(f"$P experiments/chain.py {m} --world {spec['world']} --plan --tasks {tasks} --order {order} "
                         f"--gpu {4 + i % 4} --port {38000 + 10 * i} --seed-offset {r} --retries 1 "
                         f">> run_data/logs/bottleneck/{order}.log 2>&1 &")
            i += 1
    lines += ["wait", f'echo "$(date -u +%T) E1 {name} done"']
    (OUT / f"run_e1_{name}.sh").write_text("\n".join(lines) + "\n")
    print(OUT / f"run_e1_{name}.sh")


def episode_measures(ep: Path, use: dict) -> dict:
    sys.path.insert(0, str(ROOT))
    import paths  # noqa: F401
    import episode_log
    ts = episode_log.turns_of(ep)
    res = json.loads((ep / "result.json").read_text())

    def mines(t):
        c = t.get("cmd") or {}
        return bool(set(c.get("keys") or []) & set(use["mine_keys"])) or c.get("type") in use["mine_commands"]
    first_mine = next((i for i, t in enumerate(ts) if mines(t)), len(ts))
    placed = next((i for i, t in enumerate(ts) if f'"{use["place_item"]}": -' in (t.get("effect") or "")), None)
    words = re.compile("|".join(use["hit_words"]), re.I)
    hit = any(words.search(t.get("thought") or "") for t in ts[:first_mine + 1])
    return {"success": bool(res.get("success")), "use": placed is not None and placed < first_mine, "hit": hit,
            "steps": res.get("steps"), "cost": res.get("cost_usd") or res.get("cost")}


def measure(spec: dict) -> None:
    name, out = spec["name"], {}
    for form in FORMS:
        for task in spec["tasks"]:
            eps = [Path(e) for e in glob.glob(str(ROOT / f"results/*/{spec['world']}/e1_{name}_{form}_o*/{task}/*"))
                   if "." not in Path(e).name and (Path(e) / "result.json").exists() and (Path(e) / "vlm" / "turns.jsonl").exists()]
            ms = [episode_measures(e, spec["use"]) for e in eps]
            out[f"{form}/{task}"] = {k: sum(m[k] for m in ms) for k in ("success", "use", "hit")} | {"n": len(ms)}
    (OUT / f"e1_{name}.json").write_text(json.dumps(out, indent=1))
    print(f"| form | task | success | use | hit | n |\n|---|---|---|---|---|---|")
    for k, v in out.items():
        f, t = k.split("/")
        print(f"| {f} | {t} | {v['success']} | {v['use']} | {v['hit']} | {v['n']} |")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["make", "measure"])
    ap.add_argument("spec")
    ap.add_argument("--reps", type=int, default=3)
    a = ap.parse_args()
    spec = yaml.safe_load(Path(a.spec).read_text())
    make(spec, a.reps) if a.what == "make" else measure(spec)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
