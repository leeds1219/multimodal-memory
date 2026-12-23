"""What the agent's camera showed change during each turn, as short text for the log (any domain with a camera).

Per turn, the frame at its start and the frame at its end go to a vision model with the turn's row; it answers what
disappeared and what appeared in view. Turns go in batches of `batch` per call. The answers are cached per episode
by the domain (Domain.seen / Domain.save_seen), so each turn is looked at once.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
from pathlib import Path

SYSTEM = """You see what an agent's camera showed at the start and at the end of a few turns, each turn with what the
agent did and the changes the environment reported.

For each turn, compare its start image with its end image and write, in a few words each:
- disappeared: an object or surface in view at the start and gone at the end ("" when none)
- appeared: an object or surface not in view at the start and there at the end ("" when none)
Write what the images show, not what the row says. Ignore text overlays and the agent's own hand
and tool.

Answer with JSON only:
{"turns": [{"turn": <n>, "disappeared": "...", "appeared": "..."}]}"""


VERSION = hashlib.sha1(SYSTEM.encode()).hexdigest()[:8]  # answers are kept per prompt version


def _img(p: Path) -> dict:
    return {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(p.read_bytes()).decode()}}


def look(pairs: list, events: list, batch: int = 6, workers: int = 4) -> dict:
    """pairs [(turn, the turn's row without the thought, start frame path, end frame path)] -> {turn: {"disappeared", "appeared"}}.
    The batches are asked `workers` at a time (12-19: a 165-turn episode took 19 minutes one call after another)."""
    from concurrent.futures import ThreadPoolExecutor
    from client import LLMClient

    def one(part):
        content = []
        for turn, row, f0, f1 in part:
            content += [{"type": "text", "text": row}, {"type": "text", "text": f"T{turn} start"}, _img(f0),
                        {"type": "text", "text": f"T{turn} end"}, _img(f1)]
        try:
            r = LLMClient().chat.completions.create(model="FROM_CONFIG", max_tokens=2000, json=True,
                                                    messages=[{"role": "system", "content": SYSTEM},
                                                              {"role": "user", "content": content}])
            txt = r.choices[0].message.content or ""
            m = re.search(r"\{.*\}", txt, re.S)
            return part, (json.loads(m.group(0)) if m else {}), None
        except Exception as e:
            return part, None, repr(e)[:300]

    out = {}
    with ThreadPoolExecutor(max(1, workers)) as pool:
        for part, ans, err in pool.map(one, [pairs[i:i + batch] for i in range(0, len(pairs), batch)]):
            if err is not None:
                events.append({"ev": "observe_llm_error", "error": err})
                continue
            for x in ans.get("turns", []) if isinstance(ans, dict) else []:
                if isinstance(x, dict) and isinstance(x.get("turn"), int):
                    out[x["turn"]] = {k: str(x.get(k) or "").strip() for k in ("disappeared", "appeared")}
            events.append({"ev": "observe", "turns": [p[0] for p in part], "answer": ans})
    return out
