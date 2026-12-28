"""The log of one vlmtask episode, or of a timeline of episodes, as the Designer reads it (designer/terms.py
LOG_LAYOUT): one turn row per command, with the step range, height y before -> after (from the trajectory's
positions), the command, how it ended, the changes (inventory, health, movement, deaths) and the agent's whole
thought; turns in a row that changed nothing are one line. With milestones, the rows are grouped by segment under a
heading line. Reads only turns.jsonl, trajectory.jsonl.gz and the saves: client.log, which names the ore
placements, is never read.

    python domains/minecraft/episode_log.py <episode dir> [--milestones log,planks:4,...]
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import zlib
from pathlib import Path


def _trajectory(ep: Path):
    """The trajectory records; of an episode still playing, the ones written so far (the gzip may end mid-block)."""
    try:
        for line in gzip.open(ep / "trajectory.jsonl.gz", "rt"):
            yield json.loads(line)
    except (OSError, EOFError, ValueError, zlib.error):
        return


def _positions(ep: Path) -> tuple[list[int], list[list[float]], set[int]]:
    ts, ps, died, prev, tp = [], [], set(), None, -99
    for d in _trajectory(ep):
        if str((d.get("a") or {}).get("chat", "")).startswith("/tp "):
            tp = d["t"]  # a teleport the episode's start state sent, not a death
        if "pos" in d:
            if prev is not None and sum((a - b) ** 2 for a, b in zip(d["pos"], prev)) > 100 and d["t"] - tp > 5:
                died.add(d["t"])  # respawn: a jump of more than 10 blocks
            ts.append(d["t"])
            ps.append(d["pos"])
            prev = d["pos"]
    return ts, ps, died


def _pos_at(ts, ps, t):
    import bisect
    i = bisect.bisect_right(ts, t) - 1
    return ps[max(i, 0)] if ps else [0, 0, 0]


def _cmd_short(c) -> str:
    if not isinstance(c, dict):
        return str(c)[:60]
    typ = c.get("type")
    if typ == "keys":
        cam = c.get("camera") or [0, 0]
        cam = f" cam {cam}" if any(cam) else ""
        return f"keys {'+'.join(c.get('keys') or []) or '-'}{cam} x{c.get('steps')}"
    if typ == "steve":
        return f"steve {c.get('prompt')!r} x{c.get('steps')}"
    if typ in ("craft", "smelt"):
        return f"{typ} {c.get('item')} {c.get('n', 1)}" + (f" fuel {c['fuel']}" if c.get("fuel") else "")
    if typ in ("equip", "place"):
        return f"{typ} {c.get('item')}"
    return json.dumps(c)[:80]


def _effect_short(eff: str) -> str:
    m_hp = re.search(r"health ([\d.]+)->([\d.]+)", eff or "")
    m_inv = re.search(r"inventory change (\{.*?\}|none)", eff or "")
    out = []
    if m_hp and m_hp.group(1) != m_hp.group(2):
        out.append(f"hp {float(m_hp.group(1)):g}->{float(m_hp.group(2)):g}")
    if m_inv and m_inv.group(1) != "none":
        d = json.loads(m_inv.group(1))
        out.append("inv " + ", ".join(f"{k} {v:+d}" for k, v in sorted(d.items())))
    return "; ".join(out)



FAMILIES = ("log", "planks", "wool")  # generic item names: any <kind>_log counts as log (agent/planner.py)


def _thought(t) -> str:
    th = " ".join(str(t.get("thought") or "").split())
    return f'thought: "{th}"' if th else ""


def checkpoints(ep: Path) -> list[int]:
    return sorted(int(p.stem[1:]) for p in (ep / "ckpt").glob("s*.zip")) if (ep / "ckpt").exists() else []


def turns_of(ep: Path, until: int | None = None) -> list:
    """The turns of episode ep that started before step `until` (None: all)."""
    f_ = Path(ep) / "vlm" / "turns.jsonl"
    if not f_.exists():  # 12-25 s56: a rollout that crashed three times before its first turn; the loop died on it
        return []
    out = [json.loads(l) for l in open(f_)]
    return [t for t in out if until is None or t["t0"] < until]


def _hands(ep: Path) -> list:
    """[(step, item in the main hand)] at each change; [] for an episode recorded before the hand was."""
    return [(d["t"], d["hand"]) for d in _trajectory(ep) if "hand" in d]


def _hand(hs: list, t0: int, t1: int) -> str:
    """'hand <item>', or 'hand <first>-><last>' when it changed during steps t0..t1; '' without records."""
    if not hs:
        return ""
    before = [h for s, h in hs if s <= t0]
    seen = ([before[-1]] if before else []) + [h for s, h in hs if t0 < s <= t1]
    if not seen:
        return ""
    return f"hand {seen[0]}" if seen[-1] == seen[0] else f"hand {seen[0]}->{seen[-1]}"


def _env(ep: Path) -> dict:
    """{field: ([steps], [values])} of the fields the game reports where the agent stands besides the position
    (light_level, sun_brightness, ...), each at its changes; {} for an episode recorded before they were."""
    out = {}
    for d in _trajectory(ep):
        for k, v in (d.get("env") or {}).items():
            ts, vs = out.setdefault(k, ([], []))
            ts.append(d["t"])
            vs.append(v)
    return out


def _env_at(series, t):
    """The value of one _env field at step t (its first value before the first record)."""
    import bisect
    ts, vs = series
    return vs[max(bisect.bisect_right(ts, t) - 1, 0)]


def mined_kinds(ep: Path) -> dict | None:
    """{turn: {kind of block: how many of it the agent broke in the turn}}, from the game's count per kind; None for
    an episode recorded before the count was."""
    steps, seen = [], False
    cur = {}
    for d in _trajectory(ep):
        if "mined" in d:
            seen = True
            steps.append((d["t"], dict(d["mined"])))
    if not seen:
        return None
    out = {}
    for t in turns_of(ep):
        got = {}
        for st, ch in steps:
            if t["t0"] < st <= t["t1"]:
                for k, v in ch.items():
                    got[k] = v
        prev = {}
        for st, ch in steps:
            if st <= t["t0"]:
                prev.update(ch)
        out[t["turn"]] = {k: int(v - prev.get(k, 0)) for k, v in got.items() if v - prev.get(k, 0) > 0}
    return out


def _mined(env: dict, t0: int, t1: int):
    """How many blocks the agent broke in the turn, as the game counts them (blocks_mined); None for an episode
    recorded before the count was."""
    if "blocks_mined" not in env:
        return None
    return int(round(_env_at(env["blocks_mined"], t1) - _env_at(env["blocks_mined"], t0)))


def _mined_txt(env: dict, t0: int, t1: int) -> str:
    m = _mined(env, t0, t1)
    return f"blocks broken +{m}" if m else ""


def _light(env: dict, t0: int, t1: int) -> str:
    """'light <level>' where the agent stood (0-15, as the game reports it), 'light <first>-><last>' when the turn
    ended at another level than it began; '' without records."""
    if "light_level" not in env:
        return ""
    a, b = _env_at(env["light_level"], t0), _env_at(env["light_level"], t1)
    return f"light {a:g}" if a == b else f"light {a:g}->{b:g}"


# designer/observe.py answers per turn, written by Domain.save_seen; mock answers kept apart from real ones
SEEN = "seen_mock.json" if os.environ.get("LLM_MOCK") == "1" else "seen.json"


def seen_of(ep: Path) -> dict:
    f = Path(ep) / "vlm" / SEEN
    return {int(k): v for k, v in json.loads(f.read_text()).items()} if f.exists() else {}


def _seen_text(v: dict | None) -> str:
    """'seen: <x> disappeared, <y> appeared' from the camera frames of the turn; '' when nothing changed."""
    if not v:
        return ""
    parts = [f"{v[k]} {k}" for k in ("disappeared", "appeared") if v.get(k) and v[k].lower() not in ("none", "nothing")]
    return "seen: " + ", ".join(parts) if parts else ""


def _rows(ep: Path, turns: list, with_seen: bool = True) -> list:
    """(turn, [turn, steps, height, hand and light, command, how it ended, changes, thought]) per turn; the hand
    and the light are '' for an episode recorded before they were (the row then leaves them out)."""
    ts, ps, died = _positions(ep)
    hs, env = _hands(ep), _env(ep)
    seen = seen_of(ep) if with_seen else {}
    rows = []
    for t in turns:
        p0, p1 = _pos_at(ts, ps, t["t0"]), _pos_at(ts, ps, t["t1"])
        d = [f"T{t['turn']}", f"{t['t0']}-{t['t1']}", f"y {p0[1]:.0f}->{p1[1]:.0f}",
             "; ".join(x for x in (_hand(hs, t["t0"], t["t1"]), _light(env, t["t0"], t["t1"]),
                                   _mined_txt(env, t["t0"], t["t1"])) if x),
             _cmd_short(t["cmd"]), str(t.get("outcome"))]
        ch = _effect_short(t.get("effect", ""))
        mv = ((p1[0] - p0[0]) ** 2 + (p1[2] - p0[2]) ** 2) ** 0.5
        if mv >= 1:
            ch = f"moved {mv:.0f} blocks sideways" + (f"; {ch}" if ch else "")
        if any(t["t0"] < s <= t["t1"] for s in died):
            ch = "DIED (respawned)" + (f"; {ch}" if ch else "")
        sv = _seen_text(seen.get(t["turn"]))
        if sv:
            ch = f"{ch}; {sv}" if ch else sv
        d += [ch, _thought(t)]
        rows.append((t, d))
    return rows


def _gains(t) -> dict:
    """Items the turn added to the inventory: {item: n}."""
    m = re.search(r"inventory change (\{.*?\})", t.get("effect") or "")
    return {k: v for k, v in json.loads(m.group(1)).items() if v > 0} if m else {}


def _is(item_id: str, milestone: str) -> bool:
    return item_id == milestone or (milestone in FAMILIES and item_id.endswith("_" + milestone))


def _held(ep: Path, turns: list) -> list:
    """The inventory {item: n} at the end of each turn, from the trajectory."""
    out, inv, recs = [], {}, iter(_trajectory(ep))
    nxt = next(recs, None)
    for t in turns:
        while nxt is not None and nxt["t"] <= t["t1"]:
            inv = nxt.get("inv", inv)
            nxt = next(recs, None)
        out.append(inv)
    return out


def _has(inv: dict, milestone: tuple) -> bool:
    item, n = milestone
    return sum(v for k, v in inv.items() if _is(k, item)) >= n


def _line(d: list) -> str:
    """A turn row's fields as its line; the hand field (index 3) left out when empty."""
    return " | ".join(x for i, x in enumerate(d) if i != 3 or x)


def _merge(rows, keep: set) -> list[str]:
    """Runs of 3+ turns that changed nothing (same height, no change listed, same command type) -> one line. A turn
    in `keep` (a marker goes before it) starts a new run."""
    out, run = [], []

    def flush():
        if len(run) < 3:
            out.extend(_line(d) for _, d in run)
        else:
            (t0, d0), (t1, _) = run[0], run[-1]
            kinds = sorted({_cmd_short(t["cmd"]).split(" ")[0] for t, _ in run})
            out.append(_line([f"T{t0['turn']}-T{t1['turn']}", f"{t0['t0']}-{t1['t1']}", d0[2], d0[3],
                              f"{len(run)} turns of {'/'.join(kinds)}, e.g. {d0[4]}", "nothing changed"]))
        run.clear()

    for t, d in rows:
        quiet = (not d[6] and d[2].split("->")[0][2:] == d[2].split("->")[1] and "->" not in d[3]
                 and t["turn"] not in keep)
        if quiet and run and _cmd_short(run[-1][0]["cmd"]).split(" ")[0] == _cmd_short(t["cmd"]).split(" ")[0] \
                and run[-1][1][2] == d[2] and run[-1][1][3] == d[3]:
            run.append((t, d))
            continue
        flush()
        if quiet:
            run.append((t, d))
        else:
            out.append(_line(d))
    flush()
    return out


def segments(turns: list, held: list, milestones: list) -> list:
    """The turns cut where each milestone (item, count) is first held, `held` the inventory after each turn:
    [(turns, milestone or None at the timeline end)]."""
    left, segs, cur = list(milestones), [], []
    for t, inv in zip(turns, held):
        cur.append(t)
        got = [m for m in left if _has(inv, m)]
        if got:
            for m in got:
                left.remove(m)
            segs.append((cur, got[-1]))
            cur = []
    if cur:
        segs.append((cur, None))
    return segs


def milestones_reached(parts: list, milestones: list) -> int:
    """How far the turns of the parts [(episode dir, until_step, marker)] got: 1 + the order of the furthest milestone
    gained (a later milestone counts the ones before it as reached), 0 when none."""
    got = [i for ep, until, _ in parts for inv in _held(Path(ep), turns_of(Path(ep), until))
           for i, m in enumerate(milestones) if _has(inv, m)]
    return max(got) + 1 if got else 0


def milestone_held(ep: Path, from_turn: int, milestone: tuple) -> bool:
    """Whether the agent held the milestone (item, count) at the end of turn `from_turn` or a later one."""
    ts = [t for t in turns_of(ep) if t["turn"] >= from_turn]
    return any(_has(inv, milestone) for inv in _held(ep, ts))


def _count(inv: dict, item: str) -> int:
    return sum(v for k, v in inv.items() if _is(k, item))


def count_at(ep: Path, step: int, item: str) -> int:
    """How many of `item` the agent held at step `step` of ep."""
    inv = {}
    for d in _trajectory(Path(ep)):
        if d["t"] > step:
            break
        inv = d.get("inv", inv)
    return _count(inv, item)


def progress(parts: list, milestones: list) -> dict | None:
    """Where the timeline of the parts [(episode dir, until_step, marker)] stands on its milestones ((item, count), in
    order), at its first milestone never held: {"milestone", "held" (how many of its item at the timeline end),
    "segment" (number, first turn, last turn of the segment the timeline ends in; turns None when it is empty),
    "before" ((part index, step) of the first step the previous milestone was held at; None for the first
    milestone)}. None when every milestone was held."""
    rows = []
    for i, (ep, until, _) in enumerate(parts):
        ts = turns_of(Path(ep), until)
        rows += [(i, t, inv) for t, inv in zip(ts, _held(Path(ep), ts))]
    # 12-26 flint_age: sticks came from leaves while log, planks and crafting_table were never held; "the furthest
    # milestone held + 1" put the failure point at wooden_pickaxe and the loop passed over the work that had failed all
    # episode (breaking logs). The failure point is the first milestone never held; one never held counts as passed
    # only when the milestone right after it was held (the agent got that one another way, so this one was not needed
    # for it).
    was = [any(_has(inv, m) for _, _, inv in rows) for m in milestones]
    n = next((j for j in range(len(milestones)) if not was[j] and not (j + 1 < len(milestones) and was[j + 1])),
             len(milestones))
    if n >= len(milestones):
        return None
    item = milestones[n][0]
    segs = segments([t for _, t, _ in rows], [inv for _, _, inv in rows], milestones)
    tail = segs[-1][0] if segs and segs[-1][1] is None else []
    before = None
    prev = next((j for j in range(n - 1, -1, -1) if was[j]), None)  # the last milestone before it that was held
    if prev is not None:
        i, t, _ = next(r for r in rows if _has(r[2], milestones[prev]))
        h = held_from(parts[i][0], milestones[prev], t["t0"])
        before = (i, t["t1"] if h is None else h)
    return {"milestone": milestones[n], "held": _count(rows[-1][2], item) if rows else 0,
            "segment": (len(segs) if tail else len(segs) + 1, tail[0]["turn"] if tail else None,
                        tail[-1]["turn"] if tail else None),
            "before": before}


def held_from(ep: Path, milestone: tuple, step: int) -> int | None:
    """The first step at or after `step` of ep at which the agent held `milestone`; None when the trajectory never
    shows it."""
    inv = {}
    for d in _trajectory(Path(ep)):
        inv = d.get("inv", inv)
        if d["t"] >= step and _has(inv, milestone):
            return d["t"]
    return None


def gains(ep: Path, item: str, until: int | None = None, before: int = 1) -> list:
    """The gains of `item` in the turns of ep that started before `until`: per gain a tuple of the log lines of up to
    `before` turns before it (not reaching back to the previous gain, already listed) and the line of the gain."""
    ts = turns_of(Path(ep), until)
    if not ts:
        return []
    lines = [_line(d) for _, d in _rows(Path(ep), ts)]
    out, prev, last = [], count_at(Path(ep), ts[0]["t0"], item), -1
    for k, inv in enumerate(_held(Path(ep), ts)):
        c = _count(inv, item)
        if c > prev:
            out.append(tuple(lines[max(last + 1, k - before):k]) + (lines[k],))
            last = k
        prev = c
    return out


def render(parts: list, milestones: list | None = None, markers: dict | None = None) -> str:
    """The log of a timeline: `parts` [(episode, until_step or None, marker line or None)], each part's turns before
    until_step, the marker printed where the part starts. `milestones` ((item, count), in order): rows grouped by
    segment under heading lines; None: rows only. `markers` {turn: [lines]}: printed just before that turn."""
    markers = {k: list(v) for k, v in (markers or {}).items()}
    rows, turns, held = [], [], []
    for ep, until, mark in parts:
        ts_ = turns_of(Path(ep), until)
        if mark and ts_:
            markers.setdefault(ts_[0]["turn"], []).insert(0, mark)
        rows += _rows(Path(ep), ts_)
        turns += ts_
        held += _held(Path(ep), ts_) if milestones is not None else []
    by_turn = {t["turn"]: (t, d) for t, d in rows}

    def lines(ts_):
        out, run = [], []
        for t in ts_:
            if t["turn"] in markers:
                out += _merge(run, set())
                run = []
                out += markers[t["turn"]]
            run.append(by_turn[t["turn"]])
        return out + _merge(run, set())

    if milestones is None:
        return "\n".join(lines(turns))
    out = []
    for n, (ts_, m) in enumerate(segments(turns, held, milestones), 1):
        ended = f"ended with milestone {m[0]} {m[1]}" if m else "ended at the timeline end"
        out.append(f"== Segment {n}: T{ts_[0]['turn']}-T{ts_[-1]['turn']}, steps {ts_[0]['t0']}-{ts_[-1]['t1']} "
                   f"({ts_[-1]['t1'] - ts_[0]['t0']} steps), {ended} ==")
        out += lines(ts_)
    return "\n".join(out)


def state_line(ep: Path, step: int, window: int) -> str:
    """The restart point as the Designer is told it: step, the turn before it, the window, height, inventory."""
    ep = Path(ep)
    tt = turns_of(ep)
    before = [t for t in tt if t["t1"] <= step]
    if not before and tt:  # before the first turn: the state the agent first acts in (after any start setup)
        step = max(step, tt[0]["t0"])
    ts, ps, _ = _positions(ep)
    inv = {}
    for d in _trajectory(ep):
        if d["t"] > step:
            break
        inv = d.get("inv", inv)
    inv_s = ", ".join(f"{k} {v}" for k, v in sorted(inv.items()) if v) or "empty"
    after = f"after T{before[-1]['turn']}" if before else "before the first turn"
    env = _env(ep)  # 12-25: where the agent stood, as the game reports it (the fields the turn rows show)
    env_s = "".join(f", {k.replace('_level', '')} {_env_at(env[k], step):g}" for k in ("light_level", "can_see_sky") if k in env)
    return f"step {step} ({after}), window {window} steps, y {_pos_at(ts, ps, step)[1]:.0f}{env_s}, inventory: {inv_s}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("ep")
    ap.add_argument("--milestones", default=None, help="comma list of item[:count]: group the rows by segment")
    a = ap.parse_args()
    ms = [(m.split(":")[0], int(m.split(":")[1]) if ":" in m else 1) for m in a.milestones.split(",")] \
        if a.milestones else None
    print(render([(Path(a.ep), None, None)], ms))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
