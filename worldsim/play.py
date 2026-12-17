"""Drive a worldsim env by hand (or by any outside agent), one command file at a time; no LLM inside.

Server (keeps the env open):
    xvfb-run -a python -m worldsim.play serve <world> --task <task> --dir <D>
Client (one action, waits for the result, prints the state; the frame is <D>/frame.png):
    python -m worldsim.play act <D> '{"keys": ["forward"], "camera": [0, 10], "n": 20}'
    python -m worldsim.play act <D> '{"helper": ["craft", "crafting_table", 1]}'     # Optimus-1's scripted craft/smelt/equip
    python -m worldsim.play act <D> '{"steve": "kill a zombie", "n": 400, "until": {"rotten_flesh": 1}}'
    python -m worldsim.play act <D> '{"look_at": [x, y, z]}'
Command fields: keys (held for n steps: forward back left right jump sneak sprint attack use), camera [pitch, yaw]
(applied on the first step), hotbar (1-9, selected first), n (steps, default 1); or helper [type, item, n];
or steve (an English instruction STEVE-1 runs for up to n steps, stopping early once every `until` item count is
reached; needs `serve --steve-gpu G`, which starts the Optimus-1 server for STEVE-1 actions only, no LLM);
or look_at [x, y, z] (turns the camera to that point from the eyes, using the agent's own position and angles).
After a steve command <D>/strip.png holds 8 frames sampled over the run.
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


def _look_delta(obs, target) -> list:
    """Camera [dpitch, dyaw] that points the eyes at target (MineRL: yaw 0 = +z, 90 = -x; pitch > 0 = down)."""
    import math
    loc = obs["location_stats"]
    x, y, z = (float(loc[k]) for k in ("xpos", "ypos", "zpos"))
    dx, dy, dz = target[0] - x, target[1] - (y + 1.62), target[2] - z
    yaw = math.degrees(math.atan2(-dx, dz))
    pitch = -math.degrees(math.atan2(dy, math.hypot(dx, dz)))
    dyaw = (yaw - float(loc["yaw"]) + 180) % 360 - 180
    return [max(-90.0, min(90.0, pitch - float(loc["pitch"]))), dyaw]


def _start_steve(gpu: int, port: int, d: Path):
    """The Optimus-1 server on a private workdir; only its STEVE-1 'action' requests are used (no LLM call)."""
    import subprocess
    import urllib.request
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "domains" / "minecraft" / "world"))
    sys.path.insert(0, str(root))
    from optimus_workdir import make_workdir
    wd = make_workdir(d / "steve_wd", "empty")
    (d / "steve_ctx.json").write_text("{}")
    p = subprocess.Popen([str(root / "scripts" / "start_optimus_server.sh"), str(gpu), str(port), str(wd),
                          str(d / "steve_ctx.json"), str(d / "steve_server.log")], start_new_session=True)
    for _ in range(600):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/docs", timeout=5)
            return p
        except Exception:  # noqa: BLE001
            time.sleep(1)
    p.kill()
    raise RuntimeError("STEVE-1 server did not come up (see steve_server.log)")


def serve(world: str, task: str | None, d: Path, seed: int, steve_gpu: int | None = None, steve_port: int = 25710) -> int:
    import numpy as np
    from PIL import Image

    from worldsim import make
    d.mkdir(parents=True, exist_ok=True)
    steve = _start_steve(steve_gpu, steve_port, d) if steve_gpu is not None else None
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
        elif c.get("steve"):
            if steve is None:
                extra["steve"] = "error: serve was started without --steve-gpu"
            else:
                extra["steve"] = _run_steve(env, c, steve_port, d)
        elif c.get("look_at"):
            for _ in range(2):  # the second turn corrects for the camera's rounding
                a = env.noop_action()
                a["camera"] = _look_delta(env.obs, list(map(float, c["look_at"])))
                env.step(a)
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
    if steve is not None:
        import os
        import signal
        os.killpg(steve.pid, signal.SIGTERM)
    return 0


def _run_steve(env, c, port: int, d: Path) -> str:
    import numpy as np
    from PIL import Image
    from worldsim.env import OPTIMUS1
    sys.path.insert(0, str(OPTIMUS1 / "src"))
    from optimus1.util import ServerAPI
    cfg = {"url": "http://127.0.0.1", "port": port, "timeout": 30}
    until = {k: int(v) for k, v in (c.get("until") or {}).items()}
    n, frames, why = int(c.get("n", 100)), [], "steps used up"
    for i in range(n):
        if i % max(1, n // 8) == 0:
            frames.append(np.asarray(env.obs["pov"]).astype("uint8"))
        action = ServerAPI.get_action(cfg, env.obs, str(c["steve"]), step=env.t)
        if isinstance(action, list):
            action = action[0]
        a = env.noop_action()
        for k, v in action.items():
            if k in a:
                a[k] = v
        _, _, done, _ = env.step(a)
        inv = env.obs.get("inventory") or {}
        if until and all(int(inv.get(k, 0)) >= v for k, v in until.items()):
            why = f"until reached at step {i + 1}"
            break
        if done:
            why = f"episode ended at step {i + 1}"
            break
    frames.append(np.asarray(env.obs["pov"]).astype("uint8"))
    small = [np.asarray(Image.fromarray(f).resize((320, 180))) for f in frames[-8:]]
    Image.fromarray(np.concatenate([np.concatenate(small[r:r + 4] + [np.zeros_like(small[0])] * (4 - len(small[r:r + 4])), 1)
                                    for r in range(0, len(small), 4)], 0)).save(d / "strip.png")
    return why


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
        ap.add_argument("--steve-gpu", type=int)
        ap.add_argument("--steve-port", type=int, default=25710)
        a = ap.parse_args()
        return serve(a.world, a.task, Path(a.dir).resolve(), a.seed, a.steve_gpu, a.steve_port)
    return act(Path(sys.argv[2]).resolve(), sys.argv[3])


if __name__ == "__main__":
    raise SystemExit(main())
