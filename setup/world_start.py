"""Seeded start conditions of a custom world (configs/worlds/<name>.yaml, `start:`): day time and weather at the start
of an episode, drawn from sha256(world, seed, task) so the same seed always gives the same start. Vanilla episodes keep
the env default (time 0, clear) as the control; nothing here changes env defaults.

    start = world_start.draw(cfg, seed, task)   # {"time": int, "rain": bool}
    world_start.commands(start)                 # chat commands that apply it after the env reset
    python setup/world_start.py configs/worlds/<name>.yaml [--n 1000]   # distribution summary + determinism check
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

import yaml

HOLD = 1_000_000  # weather duration in ticks: longer than any horizon, so the weather never changes by itself


def _unit(*parts) -> float:
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    return int.from_bytes(h[:8], "big") / 2 ** 64


def draw(cfg: dict, seed: int, task: str) -> dict:
    st = cfg.get("start") or {}
    wins = st.get("time") or [[0, 0, 1.0]]
    total = sum(w for _, _, w in wins)
    u, acc = _unit(cfg["name"], seed, task, "window") * total, 0.0
    lo, hi = wins[-1][:2]
    for a, b, w in wins:
        acc += w
        if u < acc:
            lo, hi = a, b
            break
    t = lo + int(_unit(cfg["name"], seed, task, "time") * max(hi - lo, 1))
    rain = _unit(cfg["name"], seed, task, "rain") < float(st.get("rain", 0.0))
    out = {"time": t % 24000, "rain": rain}
    if st.get("difficulty"):
        out["difficulty"] = st["difficulty"]
    if st.get("commands"):  # a world built at the start (e.g. the one block and its ledge of a void world)
        out["commands"] = list(st["commands"])
    return out


def commands(start: dict) -> list:
    out = [f"/time set {start['time']}", f"/weather {'rain' if start['rain'] else 'clear'} {HOLD}"]
    if start.get("difficulty"):  # mobs: peaceful / easy / normal / hard (MineRL creates every world on hard)
        out.append(f"/difficulty {start['difficulty']}")
    return out + list(start.get("commands") or [])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--n", type=int, default=1000)
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    tasks = [f"t{i}" for i in range(a.n)]
    s1 = [draw(cfg, 0, t) for t in tasks]
    s2 = [draw(cfg, 0, t) for t in tasks]
    night = sum(1 for s in s1 if 12500 <= s["time"] < 23500) / a.n
    print(json.dumps({"world": cfg["name"], "deterministic": s1 == s2, "n": a.n,
                      "rain": round(sum(s["rain"] for s in s1) / a.n, 3), "night_start": round(night, 3),
                      "time_min": min(s["time"] for s in s1), "time_max": max(s["time"] for s in s1),
                      "example_seed0_o1_wooden_00": draw(cfg, 0, "o1_wooden_00")}))
    return 0 if s1 == s2 else 1


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    raise SystemExit(main())
