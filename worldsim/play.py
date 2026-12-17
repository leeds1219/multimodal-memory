"""Drive a worldsim env by hand (or by any outside agent), one command file at a time; no LLM inside.

Server (keeps the env open):
    xvfb-run -a python -m worldsim.play serve <world> --task <task> --dir <D>
Client (one action, waits for the result, prints the state; the frame is <D>/frame.png):
    python -m worldsim.play act <D> '{"keys": ["forward"], "camera": [0, 10], "n": 20}'
    python -m worldsim.play act <D> '{"helper": ["craft", "crafting_table", 1]}'     # Optimus-1's scripted craft/smelt/equip
Command fields: keys (held for n steps: forward back left right jump sneak sprint attack use), camera [pitch, yaw]
(applied on the first step), hotbar (1-9, selected first), n (steps, default 1); or helper [type, item, n].
State: steps used, limit, success, inventory, position, health, last helper answer. Only the agent's own actions:
no chat commands are accepted from the client.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path


def _state(env, obs, extra=None) -> dict:
    loc, life = obs["location_stats"], obs.get("life_stats") or {}
    inv = {k: int(v) for k, v in (obs.get("inventory") or {}).items() if int(v)}
    return {"steps": env.t, "limit": env.limit, "success": env.success(), "inventory": inv,
            "pos": [round(float(loc[k]), 1) for k in ("xpos", "ypos", "zpos")],
            "pitch": round(float(loc.get("pitch", 0)), 1), "yaw": round(float(loc.get("yaw", 0)), 1),
            "health": float(life.get("life", 0)), **(extra or {})}


class _Ctl:
    """What domains/minecraft/agent/tools/craft_helpers.run needs from a controller."""

    def __init__(self, wenv):
        self.wenv, self.env, self._helper, self.info = wenv, wenv.env, None, {}

    def step(self, action, tag):
        obs, _, done, info = self.wenv.step(action)
        # what Optimus-1's env wrapper adds to info and the helper reads (wrapper.py, mods/status.py)
        eq = (obs.get("equipped_items") or {}).get("mainhand") or {}
        self.info = dict(info, isGuiOpen=obs.get("isGuiOpen"), plain_inventory=obs.get("plain_inventory"),
                         location_stats=obs.get("location_stats"), equipment=eq.get("type", "none"),
                         inventory={k: int(v) for k, v in (obs.get("inventory") or {}).items() if int(v)})
        return obs, None, done


def serve(world: str, task: str | None, d: Path, seed: int) -> int:
    import numpy as np
    from PIL import Image

    from worldsim import make
    d.mkdir(parents=True, exist_ok=True)
    env = make(world, task, seed, workdir=str(d / "mc"))
    obs = env.reset()

    def publish(extra=None):
        Image.fromarray(np.asarray(env.obs["pov"]).astype("uint8")).save(d / "frame.tmp.png")
        (d / "frame.tmp.png").replace(d / "frame.png")
        (d / "state.json").write_text(json.dumps(_state(env, env.obs, extra)))

    publish({"ready": True})
    ctl = _Ctl(env)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "domains" / "minecraft" / "agent" / "tools"))
    while True:
        f = d / "cmd.json"
        if not f.exists():
            time.sleep(0.1)
            continue
        c = json.loads(f.read_text())
        f.unlink()
        if c.get("quit"):
            break
        extra = {}
        if c.get("helper"):
            import os
            import craft_helpers
            from worldsim.env import OPTIMUS1
            os.chdir(OPTIMUS1)  # the released helper reads its recipes and tags relative to the Optimus-1 folder
            if env.cfg.get("rules") and any(r["kind"] in ("recipe", "recipe_edit") for r in env.cfg["rules"]):
                os.environ["OPTIMUS_HELPER_RECIPES"] = str(Path(__file__).resolve().parents[1] / "run_data" / "infra" / "worlds" / f"{world}.helper")
            typ, item, n = c["helper"]
            ctl.env.can_change_hotbar = ctl.env.can_open_inventory = True
            try:
                extra["helper"] = craft_helpers.run(ctl, typ, item, int(n), "play")
            except Exception as e:  # noqa: BLE001  (a helper crash must not end the session)
                extra["helper"] = f"error: {e!r}"[:200]
        else:
            for i in range(int(c.get("n", 1))):
                a = env.noop_action()
                for k in c.get("keys", []):
                    a[k] = 1
                if i == 0 and c.get("camera"):
                    a["camera"] = list(map(float, c["camera"]))
                if i == 0 and c.get("hotbar"):
                    a[f"hotbar.{int(c['hotbar'])}"] = 1
                _, _, done, _ = env.step(a)
                if done:
                    break
        publish(extra)
    env.close()
    return 0


def act(d: Path, cmd: str) -> int:
    before = (d / "state.json").stat().st_mtime if (d / "state.json").exists() else 0
    (d / "cmd.tmp").write_text(cmd)
    (d / "cmd.tmp").replace(d / "cmd.json")
    for _ in range(6000):
        if (d / "state.json").exists() and (d / "state.json").stat().st_mtime > before and not (d / "cmd.json").exists():
            print((d / "state.json").read_text())
            return 0
        time.sleep(0.1)
    print("timeout")
    return 1


def main() -> int:
    if sys.argv[1] == "serve":
        import argparse
        ap = argparse.ArgumentParser()
        ap.add_argument("mode")
        ap.add_argument("world")
        ap.add_argument("--task")
        ap.add_argument("--dir", required=True)
        ap.add_argument("--seed", type=int, default=0)
        a = ap.parse_args()
        return serve(a.world, a.task, Path(a.dir).resolve(), a.seed)
    return act(Path(sys.argv[2]).resolve(), sys.argv[3])


if __name__ == "__main__":
    raise SystemExit(main())
