"""Which condition does a lesson name before any experiment? (RQ2's premise; run_data/state/WORLDS_1216.md, 12-19)

For each failed Baseline episode: the loop's own first proposal (designer/hypothesis.py propose + check, the settings
of configs/hyperparams.yaml), asked --reps times, with nothing to contrast (no success pool) and no experiment run.
Writes <out>/<world>.json: the proposals. Judging against the world's true condition is done by reading them
(the `hit` words only pre-sort them).

    python scripts/lesson_check.py --out run_data/state/lesson_check_1219 --reps 5 world=episode_dir ...
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments"))
sys.argv, _argv = sys.argv[:1], sys.argv
import ours_loop as OL  # noqa: E402
sys.argv = _argv


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("pairs", nargs="+", help="world=episode_dir")
    ap.add_argument("--out", required=True)
    ap.add_argument("--reps", type=int, default=5)
    ap.add_argument("--tag", default="lesson_1219")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("LLM_CONFIG", str(ROOT / "configs/llm_g38mon.yaml"))
    ctx = out / "ctx.json"
    os.environ["LLM_CTX_FILE"] = str(ctx)
    dom = OL.domains.load("minecraft")
    for pair in a.pairs:
        world, ep = pair.split("=", 1)
        f = out / f"{world}.json"
        rows = json.loads(f.read_text()) if f.exists() else []
        for r in range(len(rows), a.reps):
            ns = argparse.Namespace(name=f"{a.tag}/{world}_r{r}", store="lesson_empty", milestones="target", success_pool=None)
            loop = OL.Loop(ns, dom, Path(ep))
            OL.write_ctx(ctx, {"env": dom.env_label, "method": "lesson_check", "chain": "lesson", "order_id": "system2",
                               "task": loop.task, "seed": loop.seed, "episode_dir": str(loop.dir),
                               "run_id": f"{a.tag}/{world}_r{r}"})
            loop.ensure_milestones()
            fp = loop.failure_point()
            if fp is None:
                print(world, r, "no failure point", flush=True)
                break
            item = fp["milestone"][0]
            state = dom.state_line(Path(fp["episode"]), fp["checkpoint_step"], 600)
            loop.observe([q["episode"] for q in loop.st["timeline"]])
            log_txt = dom.log(loop.parts(), loop.items(), {})
            h = OL.hypothesis.propose(loop.instruction, dom.commands(), loop.milestone_lines(), fp, state, log_txt,
                                      "", [], dom.plan(loop.src), loop.events, dom.vocabulary, "")
            first = dict(h or {})
            if h and OL.L.get("check_hypothesis"):
                h = OL.hypothesis.check(h, log_txt, "", loop.events)
            loop.save()
            rows.append({"rep": r, "item": item, "statement": (h or {}).get("statement"),
                         "hypothesis": (h or {}).get("hypothesis"), "change": (h or {}).get("change"),
                         "before_check": first.get("statement")})
            f.write_text(json.dumps(rows, indent=1, ensure_ascii=False))
            print(world, r, (rows[-1]["statement"] or "")[:200], flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
