"""Going back to look (12-27, user: "기록만으로는 … 성공했던 상황을 replay 하면서 발견해야겠는걸", "꼭 실패지점만 replay할
필요없다"): what the records of a turn hold is a part of the world at that turn. What they do not hold (what stands
next to the place of the work, what is above it, a light two blocks away) is found by returning to the saved moment
and looking again.

Two saved moments of the same work are reopened, one just before the work gave the item and one just before the same
work gave nothing; in both the agent only looks around. `compare` gets the frames and state lines of the two looks
and lists what differs between them. Any domain with saves and a camera.
"""
from __future__ import annotations

import base64
import json
import re
from pathlib import Path

LOOK = {"start": "now, from the first turn",
        "do": ("Do not do the work and do not walk away: only look, one command per turn, no movement keys. "
               "Turn the camera 90 degrees to the right in each of four turns (a full circle), then look down at the "
               "ground in front of you, then up at what is above you, then at the place where the work is done "
               "({work}). Seven turns."),
        "stop": "those seven turns are done; give no other command"}
PLAN = "Only looking: the frames and the state lines of these turns are compared with those of another saved moment."

SYSTEM = """You get two looks at one world, each a few camera images with the state line of that moment. In both the agent stood still and only turned its view.
- Look A was taken at a saved moment just before a piece of work gave its item.
- Look B was taken at a saved moment just before the same work gave nothing.
<work> names the work and the item.

List what differs between A and B: anything present, near, lit, open, closed, above, below or held in one look and not in the other, and any value of the state lines that differs. Write only what the images and the lines show, in the words of what is seen; do not explain and do not pick a cause. A thing that is the same in both looks is not listed. Each difference names the images it was read from.

Answer with JSON only:
{"differences": [{"in_A": "...", "in_B": "...", "read_from": "A3, B2"}]}"""


def _img(p: Path) -> dict:
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(Path(p).read_bytes()).decode()}}


def compare(work: str, a: list, b: list, events: list) -> list:
    """a, b: [(row text with the state values, frame path)] of the look before the gain and of the look before the
    failed work -> [{"in_A", "in_B", "read_from"}]."""
    from client import LLMClient
    content = [{"type": "text", "text": f"<work>{work}</work>"}]
    for name, xs in (("A", a), ("B", b)):
        for i, (row, f) in enumerate(xs, 1):
            content += [{"type": "text", "text": f"{name}{i}: {row}"}, _img(f)]
    try:
        r = LLMClient().chat.completions.create(model="FROM_CONFIG", max_tokens=3000, json=True,
                                                messages=[{"role": "system", "content": SYSTEM},
                                                          {"role": "user", "content": content}])
        m = re.search(r"\{.*\}", r.choices[0].message.content or "", re.S)
        ans = json.loads(m.group(0)) if m else {}
    except Exception as e:
        events.append({"ev": "lookback_llm_error", "error": repr(e)[:300]})
        return []
    out = [d for d in ans.get("differences", []) if isinstance(d, dict) and (d.get("in_A") or d.get("in_B"))]
    events.append({"ev": "lookback", "images": [len(a), len(b)], "differences": out})
    return out
