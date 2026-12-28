"""The Designer, step 6: from the World Knowledge as judged so far, one rule over a property of the objects in it,
not over the objects themselves, with experiments that change one property at a time. With loop.generalize_tests set
(12-28) it is kept on the item it was drawn from and not shown to the agent; the loop runs the tests that change the
object only and writes what they showed into that item's rule (experiments/ours_loop.py generalization_tests). Without
that setting, as before: stored with verdict Generalized (memory/world_knowledge.py), shown to the agent marked untested.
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
   when <a property, not a named object> holds <where>. The kind is the widest one the lines give no counter-example
   for (every thing that is worked on in the same way to give its item), with the tested thing named as the example
   in brackets; a rule that still names only the tested thing and its item is not a generalization. Leave out what
   the tested situation happened to have and no line measured (where it was, the time of day): the rule keeps the
   measured condition alone, so that it can be brought about in another place by another means. Pick the property that the Supported and Refuted items
   together support best; say which items support it. When <failures> is given, the rule must also explain it:
   a property that held in a failure turn where the action was done and the result did not follow cannot be
   what the result depends on. The rule widens the condition, not the work: what a Supported line says the work was
   done with (the tool in the hand, what the command was given) stays in the rule as a requirement of the work ("…
   with a pickaxe in hand follows when …"), since doing the work without it was not tested.
4. tests: three short experiments, each changing one property only: a different object with the same property,
   the same object without it, the property at another place; each with what the rule predicts.

Answer with JSON only:
{"objects": [...], "properties": {"<object>": ["..."]}, "rule": "...", "supported_by": "...",
 "tests": [{"change": "...", "prediction": "..."}]}"""


def generalize(knowledge_text: str, events: list, attempts: int = 2, failures: str = "") -> dict | None:
    """{rule, supported_by, tests} from the knowledge lines and, when given, the turn rows of failed attempts;
    None when no answer is usable."""
    user = f"<knowledge>\n{knowledge_text}\n</knowledge>" + (f"\n\n<failures>\n{failures}\n</failures>" if failures else "")
    for _ in range(attempts):
        out = ask_json(SYSTEM, user, events, "generalize")
        if isinstance(out, dict) and isinstance(out.get("rule"), str) and out["rule"].strip():
            return {"rule": out["rule"].strip(), "supported_by": str(out.get("supported_by", "")),
                    "tests": out.get("tests") if isinstance(out.get("tests"), list) else []}
    return None
