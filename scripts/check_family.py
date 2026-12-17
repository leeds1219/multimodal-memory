"""Check a family of sibling worlds without an LLM (configs/families/<name>.yaml).

Every fix script of the family is played in every sibling world on every paired task (worldsim, scripted commands).
Expected: a script succeeds in a world only if it is that world's own fix (or the script named `both`); `none`, the
vanilla way, fails everywhere. A family can instead list, per world and task, the scripts expected to succeed
(`expect:`), for worlds where another sibling's fix also works or where a task is not affected. So one scene has a different working fix per sibling, and the fix recorded in one
sibling does not carry over to the other.

    xvfb-run -a python scripts/check_family.py configs/families/mining_nothing.yaml --world dark_stone
    -> run_data/state/family_check/<family>/<world>.json (one row per task and script) and the last frame of each run
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def fill(obj, params: dict):
    if isinstance(obj, str):
        for k, v in params.items():
            obj = obj.replace("{" + k + "}", str(v))
        return obj
    if isinstance(obj, list):
        return [fill(o, params) for o in obj]
    if isinstance(obj, dict):
        return {k: fill(v, params) for k, v in obj.items()}
    return obj


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("family")
    ap.add_argument("--world", required=True)
    ap.add_argument("--tasks", nargs="*")
    ap.add_argument("--scripts", nargs="*")
    ap.add_argument("--out")
    a = ap.parse_args()
    fam = yaml.safe_load(Path(a.family).read_text())
    out = Path(a.out or ROOT / "run_data/state/family_check" / fam["name"]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    import numpy as np
    from PIL import Image

    from worldsim import make, play
    from worldsim.env import task_spec
    sys.path.insert(0, str(ROOT / "domains" / "minecraft" / "agent" / "tools"))
    own = fam["siblings"][a.world].get("fix")
    tasks = a.tasks or list(fam["tasks"])
    env = make(a.world, tasks[0], 0, workdir=str(out / f"mc_{a.world}"))
    rows = []
    try:
        for task in tasks:
            env.task, env.spec = task, task_spec(task)
            env.limit = int(env.spec["env"]["OPTIMUS_MAX_STEPS"])
            for name in a.scripts or fam["tasks"][task].get("scripts") or list(fam["scripts"]):
                env.reset()
                ctl = play._Ctl(env)
                notes = []
                for part in fam["scripts"][name]:
                    for c in fill(fam["parts"][part], fam["tasks"][task]):
                        if "n" in c:
                            c["n"] = int(c["n"])
                        extra = play.execute(env, ctl, a.world, c, out, None)
                        if extra.get("helper") not in (None, "done"):
                            notes.append(f"{c}: {extra['helper']}")
                tgt = env.spec["target"]["any_of"]
                inv = env.obs.get("inventory") or {}
                exp = ((fam.get("expect") or {}).get(a.world) or {}).get(task)  # scripts expected to succeed here
                expect = name in exp if exp is not None else name in (own, "both")
                row = {"world": a.world, "task": task, "script": name, "success": env.success(), "expect": expect,
                       "pass": env.success() == expect, "steps": env.t, "got": {i: int(inv.get(i, 0)) for i in tgt},
                       "notes": notes}
                Image.fromarray(np.asarray(env.obs["pov"]).astype("uint8")).save(out / f"{a.world}_{task}_{name}.png")
                print(json.dumps(row), flush=True)
                rows.append(row)
    finally:
        env.close()
    rep = {"family": fam["name"], "world": a.world, "own_fix": own, "rows": rows,
           "pass": sum(r["pass"] for r in rows), "total": len(rows), "llm_calls": 0}
    (out / f"{a.world}.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: rep[k] for k in ("family", "world", "pass", "total")}))
    return 0 if rep["pass"] == rep["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
