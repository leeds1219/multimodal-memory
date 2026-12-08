"""Q1 (run_data/state/WORK_ORDER_1208.md): label every stored memory item as experience or knowledge.

A fixed rubric prompt answers five tests per item; the label follows from them by a fixed rule (knowledge when it is
stated over variables, holds when place, height, item or tool change, and predicts situations not yet tried;
experience otherwise). Items go 10 per call. Out: run_data/state/bottleneck/q1_labels.jsonl and a share table.

    python q1_label.py            label the stores listed in STORES (skips items already labelled)
    python q1_label.py --report   print the share table
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path("/home/rag/data/multimodal-memory")
RUBRIC = "v2"  # v1 was too lenient on variables and invariance (run_data/state/monitor_E.md)
OUT = ROOT / f"run_data/state/bottleneck/q1_labels_{RUBRIC}.jsonl"
M = ROOT / "run_data/memory"

# (group shown in the report, method or loop version, store file, how to read an item's text)
STORES = [
    ("standard runs, torch rule", "Ours", "wk_dk_ours.json", "wk"),
    ("standard runs, torch rule", "MineEvolve", "me_dk_me.json", "me"),
    ("short task loop", "old loop (r1)", "wk_trackB_l0_r1.json", "wk"),
    ("short task loop", "+success timelines, check (r2b)", "wk_trackB_l0_r2b.json", "wk"),
    ("short task loop", "+minimality, relative to object (r3)", "wk_trackB_l0_r3.json", "wk"),
    ("short task loop", "+judge, change brings conditions (r4)", "wk_trackB_l0_r4.json", "wk"),
    ("short task loop", "+support threshold (r5)", "wk_trackB_l0_r5.json", "wk"),
    ("one-ore task loop", "r5 knowledge + one-ore loop", "wk_trackB_l1_r1.json", "wk"),
    ("full iron task loop", "one-ore knowledge + iron loop", "wk_trackB_l2_r2.json", "wk"),
    ("both-together test", "natural successes", "wk_e3_natural.json", "wk"),
    ("both-together test", "handed-over successes", "wk_e3_forced.json", "wk"),
    ("chain from the short task", "generalize without failures (v1)", "wk_q4_chain.json", "wk"),
    ("chain from the short task", "generalize with failures (v2, it16)", "wk_q4_chain2.json", "wk"),
    ("rubric check, hand-written", "single case", "wk_e1_torch_light_case.json", "wk"),
    ("rubric check, hand-written", "general rule", "wk_e1_torch_light_abstract.json", "wk"),
    ("rubric check, hand-written", "true rule", "wk_e1_torch_light_oracle.json", "wk"),
    ("rubric check, hand-written", "generalize step output", "wk_l2_from_l1g.json", "gen"),
]

SYSTEM = """You judge items an agent stored in its memory about a world. Judge each item alone, by its own words,
the same way every time. Answer six tests with yes or no:
1. variables: it is stated over kinds or properties broader than what was met ("any ore block", "a light source",
   "a block that falls"), not over one named block type, tool, place or episode. "an iron ore block" with "a stone
   pickaxe" names specific types: no.
2. invariant: replace each named block type, item, tool, place or height with another of the same kind; by its own
   words would it still hold? If it names specific ones and does not say it holds for others: no.
3. necessary: it names a cause without which the effect does not happen, not only an action that once worked.
4. predicts: it says what happens in a situation not yet tried.
5. observable: it uses only what an agent can see or have.
6. recipe: it is mainly a sequence of commands or key presses to send (keys, camera angles, named commands).

Answer with JSON only:
{"items": [{"id": <id>, "variables": "yes|no", "invariant": "yes|no", "necessary": "yes|no", "predicts": "yes|no",
  "observable": "yes|no", "recipe": "yes|no", "note": "<a few words>"}]}"""


def text_of(item: dict, kind: str) -> str | None:
    if kind == "me":
        u = item.get("u") or {}
        return "; ".join(str(x) for x in (u.get("risk_pattern"), u.get("lesson"), u.get("rule"), u.get("repair_action"))
                         if x) or json.dumps(u)[:400]
    if kind == "gen":
        return item["statement"] if item.get("verdict") == "Generalized" else None
    return item.get("statement")


def label(r: dict) -> str:
    yes = lambda k: r.get(k) == "yes"  # noqa: E731
    return "knowledge" if yes("variables") and yes("invariant") and yes("predicts") and not yes("recipe") else "experience"


def run() -> None:
    sys.path.insert(0, str(ROOT))
    import paths  # noqa: F401
    from llm_json import ask_json
    from llm_context import write_ctx
    os.environ.setdefault("LLM_CONFIG", str(ROOT / "configs/llm_g38mon.yaml"))
    ctx = ROOT / "run_data/state/bottleneck/ctx_q1.json"
    os.environ["LLM_CTX_FILE"] = str(ctx)
    write_ctx(ctx, {"env": "O", "method": "q1_label", "chain": "q1", "order_id": "q1", "task": "q1", "seed": 0,
                    "episode_dir": str(ROOT / "run_data/state/bottleneck/q1"), "run_id": f"q1_label_{RUBRIC}"})
    done = {(r["store"], r["i"]) for r in map(json.loads, open(OUT))} if OUT.exists() else set()
    for group, method, store, kind in STORES:
        if not (M / store).exists():
            continue
        items = json.loads((M / store).read_text())
        todo = [(i, t, it.get("verdict", "")) for i, it in enumerate(items)
                if (t := text_of(it, kind)) and (store, i) not in done]
        for b in range(0, len(todo), 10):
            batch = todo[b:b + 10]
            user = "\n".join(f"<item id={i}>{t}</item>" for i, t, _ in batch)
            out = ask_json(SYSTEM, user, [], "q1") or {}
            got = {x.get("id"): x for x in out.get("items", []) if isinstance(x, dict)}
            with open(OUT, "a") as f:
                for i, t, v in batch:
                    r = got.get(i) or got.get(str(i)) or {}
                    f.write(json.dumps({"group": group, "method": method, "store": store, "i": i, "verdict": v,
                                        "text": t, **{k: r.get(k) for k in ("variables", "invariant", "necessary",
                                                                            "predicts", "observable", "recipe", "note")},
                                        "label": label(r) if r else None}, ensure_ascii=False) + "\n")
            print(store, b + len(batch), "/", len(todo), flush=True)


def report() -> None:
    rows = [json.loads(l) for l in open(OUT)]
    print("| group | method or version | items | knowledge | share | of Supported: knowledge |")
    print("|---|---|---|---|---|---|")
    for group, method, store, _ in STORES:
        rs = [r for r in rows if r["store"] == store and r["label"]]
        if not rs:
            continue
        k = sum(r["label"] == "knowledge" for r in rs)
        sup = [r for r in rs if r["verdict"] in ("Supported", "Generalized", "")]
        ks = sum(r["label"] == "knowledge" for r in sup)
        print(f"| {group} | {method} | {len(rs)} | {k} | {k / len(rs):.0%} | {ks}/{len(sup)} |")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    report() if a.report else run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
