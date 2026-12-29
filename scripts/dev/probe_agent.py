"""Ask the agent's model about one stored scene with an edited prompt, no game (12-29): does a change of the text the
agent is shown change what it does at that moment? Takes a stored agent call (llm/calls.jsonl of an episode), applies
text edits, and asks n times per variant. Prints thought and command of every answer.

    python scripts/dev/probe_agent.py <episode dir> <turn> <spec.json> [n]

spec.json: {"user": [[old, new], ...]  edits of the turn text (each `old` must occur),
            "variants": {name: text appended to the system prompt}}
"""
import base64
import json
import os
import sys
from pathlib import Path

ROOT = Path(os.environ.get("MM_ROOT") or Path(__file__).resolve().parents[2])
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "experiments"))
import paths  # noqa: E402,F401
import domains  # noqa: E402

ep, turn, spec = Path(sys.argv[1]), int(sys.argv[2]), json.loads(Path(sys.argv[3]).read_text())
n = int(sys.argv[4]) if len(sys.argv) > 4 else 3
dom = domains.load(None)
os.environ.setdefault("LLM_CONFIG", dom.llm_config({"world": "nolava", "save_every": 200}))
ctx = ROOT / "run_data" / "state" / "probe" / "ctx.json"
ctx.parent.mkdir(parents=True, exist_ok=True)
ctx.write_text(json.dumps({"env": "probe", "method": "probe", "chain": "probe", "order_id": "probe", "task": ep.parent.name,
                           "seed": 0, "episode_dir": str(ctx.parent), "run_id": "probe/agent"}))
os.environ["LLM_CTX_FILE"] = str(ctx)
from client import LLMClient  # noqa: E402

call = None
for line in open(ep / "llm" / "calls.jsonl"):
    c = json.loads(line)
    if "vlm_agent" in c.get("caller", "") and any(p.get("type") == "text" and f"Turn {turn}. Next command?" in p["text"]
                                                   for p in c["messages"][1]["content"]):
        call = c
assert call, f"no agent call for turn {turn}"
content = []
for p in call["messages"][1]["content"]:
    if p["type"] == "image":
        b = base64.b64encode((ep / "llm" / "images" / p["file"]).read_bytes()).decode()
        content.append({"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b}"}})
    else:
        t = p["text"]
        for old, new in spec.get("user", []):
            if old in t:
                t = t.replace(old, new)
        content.append({"type": "text", "text": t})
joined = "\n".join(p["text"] for p in content if p["type"] == "text")
for old, new in spec.get("user", []):
    assert new in joined, f"edit not applied: {old[:60]}"
print("STATE:", joined.split("\n")[0][:700])
print("LAST: ", [x for x in joined.split("\n") if "->" in x][-1][:300])
client = LLMClient()
for name, extra in spec["variants"].items():
    msgs = [{"role": "system", "content": call["messages"][0]["content"] + extra}, {"role": "user", "content": content}]
    for i in range(n):
        r = client.chat.completions.create(model="FROM_CONFIG", messages=msgs, max_tokens=call["method_max_tokens"])
        print(f"[{name} {i + 1}] {(r.choices[0].message.content or '').strip()[:900]}")
