"""The Designer, step 6: from the World Knowledge as judged so far, one rule over a property of the objects in it,
not over the objects themselves, with experiments that change one property at a time. Stored with verdict
Generalized (memory/world_knowledge.py), not tested itself: the agent sees it marked so.
"""
from __future__ import annotations

from llm_json import ask_json

SYSTEM = """You read what experiments in one world found out: hypotheses tested by rollouts, each Supported (the
result followed) or Refuted (it did not), with how often.

Write:
1. objects: the objects and items the Supported situations name.
2. properties: for each, the properties it has that could make the result follow (what it does, what it gives
   off, what it changes around it), several per object.
3. rule: one sentence: <the result, stated for the whole kind of object it was seen on, not the one item> follows
   when <a property, not a named object> holds <where>. Pick the property that the Supported and Refuted items
   together support best; say which items support it.
4. tests: three short experiments, each changing one property only: a different object with the same property,
   the same object without it, the property at another place; each with what the rule predicts.

Answer with JSON only:
{"objects": [...], "properties": {"<object>": ["..."]}, "rule": "...", "supported_by": "...",
 "tests": [{"change": "...", "prediction": "..."}]}"""


def generalize(knowledge_text: str, events: list, attempts: int = 2) -> dict | None:
    """{rule, supported_by, tests} from the knowledge lines; None when no answer is usable."""
    for _ in range(attempts):
        out = ask_json(SYSTEM, f"<knowledge>\n{knowledge_text}\n</knowledge>", events, "generalize")
        if isinstance(out, dict) and isinstance(out.get("rule"), str) and out["rule"].strip():
            return {"rule": out["rule"].strip(), "supported_by": str(out.get("supported_by", "")),
                    "tests": out.get("tests") if isinstance(out.get("tests"), list) else []}
    return None
