"""Frame montages of short episodes (the darkore ladder, L0 ...), to check by eye that a start state is as intended.

Per episode one PNG: the start, every turn that placed a torch, and every turn that mined (drop of the target item
yes / no), each frame captioned with the turn, its last step, the item in hand and the inventory change. Frames are
vlm/frames/<step>.jpg at turn ends (run with OPTIMUS_FRAME_EVERY_TURN=1); a turn without its frame uses the nearest
earlier keyframe. The overview: one row per episode (start, first torch, last mine without drop, first drop).

    python scripts/episode_montage.py --out run_data/state/l0_frames --item iron_ore <episode dir> ...
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import paths  # noqa: E402,F401
import episode_log  # noqa: E402

W, H, CAP = 256, 144, 30


def _inv_change(t) -> dict:
    m = re.search(r"inventory change (\{.*?\})", t.get("effect") or "")
    return json.loads(m.group(1)) if m else {}


def _frame(ep: Path, step: int):
    f = ep / "vlm" / "frames" / f"{step:06d}.jpg"
    if f.exists():
        return Image.open(f).convert("RGB").resize((W, H))
    ks = sorted((int(p.stem), p) for p in (ep / "keyframes").glob("*.jpg")) if (ep / "keyframes").exists() else []
    ks = [p for s, p in ks if s <= step] or [p for _, p in ks[:1]]
    return Image.open(ks[-1]).convert("RGB").resize((W, H)) if ks else Image.new("RGB", (W, H), (40, 40, 40))


def scenes(ep: Path, item: str) -> list:
    """[(kind, turn, frame step, caption)] in turn order."""
    ts = episode_log.turns_of(ep)
    hs = episode_log._hands(ep)
    out = []
    for i, t in enumerate(ts):
        ch = _inv_change(t)
        hand = episode_log._hand(hs, t["t0"], t["t1"]) or "hand ?"
        inv = ", ".join(f"{k} {v:+d}" for k, v in sorted(ch.items())) or "no change"
        cap = f"T{t['turn']} s{t['t1']} | {hand}\n{inv}"
        cmd = t.get("cmd") or {}
        mined = "attack" in (cmd.get("keys") or []) or (cmd.get("type") == "steve" and re.search(r"mine|dig", str(cmd.get("prompt"))))
        if i == 0:  # the frame the first turn starts from
            out.append(("start", {**t, "t1": t["t0"]}, f"before T{t['turn']} s{t['t0']} | {hand.split('->')[0]}\nstart state"))
        if ch.get("torch", 0) < 0:
            out.append(("torch placed", t, cap))
        if mined:
            out.append((f"mine: {item} drop " + ("yes" if ch.get(item, 0) > 0 else "no"), t, cap))
    return out


def panel(ep: Path, kind: str, t: dict, cap: str):
    im = Image.new("RGB", (W, H + CAP + 14), (255, 255, 255))
    im.paste(_frame(ep, t["t1"]), (0, 14))
    d = ImageDraw.Draw(im)
    d.text((3, 1), kind, fill=(180, 0, 0) if "no" in kind.split()[-1:] else (0, 0, 0))
    d.text((3, H + 16), cap, fill=(0, 0, 0))
    return im


def grid(panels: list, cols: int, title: str):
    if not panels:
        panels = [Image.new("RGB", (W, H + CAP + 14), (255, 255, 255))]
    pw, ph = panels[0].size
    rows = (len(panels) + cols - 1) // cols
    im = Image.new("RGB", (cols * pw, rows * ph + 16), (255, 255, 255))
    ImageDraw.Draw(im).text((3, 2), title, fill=(0, 0, 0))
    for k, p in enumerate(panels):
        im.paste(p, ((k % cols) * pw, (k // cols) * ph + 16))
    return im


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("eps", nargs="+")
    ap.add_argument("--out", required=True)
    ap.add_argument("--item", default="iron_ore", help="the item whose drop a mining turn is labelled with")
    ap.add_argument("--max-panels", type=int, default=12)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    rows = []
    for e in a.eps:
        ep = Path(e)
        name = "_".join(ep.parts[-4:-2] + ep.parts[-1:])
        sc = scenes(ep, a.item)
        keep = sc[:1] + [s for s in sc[1:] if not s[0].startswith("mine")] + [s for s in sc if s[0].startswith("mine")]
        keep = sorted(keep[:a.max_panels], key=lambda s: s[1]["turn"])
        grid([panel(ep, *s) for s in keep], 4, name).save(out / f"{name}.png")
        pick = [next((s for s in sc if s[0] == k), None) for k in ("start", "torch placed")]
        pick += [next((s for s in reversed(sc) if s[0].endswith("drop no")), None),
                 next((s for s in sc if s[0].endswith("drop yes")), None)]
        blank = Image.new("RGB", (W, H + CAP + 14), (235, 235, 235))
        rows.append(grid([panel(ep, *s) if s else blank for s in pick], 4, name))
    if rows:
        im = Image.new("RGB", (rows[0].size[0], sum(r.size[1] for r in rows)), (255, 255, 255))
        y = 0
        for r in rows:
            im.paste(r, (0, y))
            y += r.size[1]
        im.save(out / "overview.png")
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
