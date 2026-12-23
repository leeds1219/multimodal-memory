"""Smoke test of the simulator, no LLM: make a world env (optionally on a short task), reset, play `steps` no-op
(or attack) steps, and write the first and last frames, the inventory after the start state and success.

    xvfb-run -a python -m worldsim.smoke dark_stone --task sh_ds_gold_ore --steps 100 --out run_data/state/worldsim_smoke
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("world")
    ap.add_argument("--task")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--steps", type=int, default=100)
    ap.add_argument("--attack", action="store_true")
    ap.add_argument("--out", default="run_data/state/worldsim_smoke")
    a = ap.parse_args()
    from PIL import Image

    from worldsim import make
    out = Path(a.out) / f"{a.world}_{a.task or 'free'}_s{a.seed}"
    out.mkdir(parents=True, exist_ok=True)
    env = make(a.world, a.task, a.seed, workdir=str(out / "mc"))
    try:
        obs = env.reset()
        Image.fromarray(np.asarray(obs["pov"]).astype("uint8")).save(out / "first.png")
        inv0 = {k: int(v) for k, v in (obs.get("inventory") or {}).items() if int(v)}
        info, done = {}, False
        for _ in range(a.steps):
            act = env.noop_action()
            if a.attack:
                act["attack"] = 1
            obs, _, done, info = env.step(act)
            if done:
                break
        Image.fromarray(np.asarray(obs["pov"]).astype("uint8")).save(out / "last.png")
        rep = {"world": a.world, "task": a.task, "seed": a.seed, "inventory_after_start": inv0,
               "steps": info.get("steps"), "success": info.get("success"), "done": done,
               "pos": {k: float(obs["location_stats"][k]) for k in ("xpos", "ypos", "zpos")}}
    finally:
        env.close()
    (out / "smoke.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
