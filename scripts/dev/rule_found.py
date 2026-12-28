"""Did a store find a given rule? Read by the program, not by a person or an LLM (12-28, pass rule of the one-rule
environments: "a Supported item whose condition is on the field the environment's rule uses, in its direction").

    python scripts/dev/rule_found.py <wk_store.json> --field light --op ">="            # a condition on a recorded field
    python scripts/dev/rule_found.py <wk_store.json> --command fuel=coal,fuel=charcoal   # an argument of a helper command

Prints one JSON line: {"found": bool, "by": [...items that count...], "supported": n, "items": n, "kinds": {...}}.
"found" counts only conditions the hypothesis itself named (rule.conditions); a field that only "also differed"
is listed under "also" and does not count. The same file's experiments list (<store>.experiments.json), when there,
gives "kinds": how many hypotheses were about which kind of condition (see --kinds)."""
import argparse, json, collections
from pathlib import Path

def kind_of(rule, kinds):
    cs = [c["field"] for c in (rule or {}).get("conditions") or [] if c.get("named", True)]
    for f in cs:
        for k, pre in kinds:
            if any(f == p or f.startswith(p) for p in pre):
                return k
    if (rule or {}).get("command"):
        return "argument of a command"
    return "no recorded field (text only)"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("store"); ap.add_argument("--field"); ap.add_argument("--op"); ap.add_argument("--command", default="")
    ap.add_argument("--kinds", default="property of the place=light,sky,can_see_sky,height,sun,is_raining;state of the tool=hand_,held",
                    help="kind=field prefixes;... for the count of hypotheses per kind")
    a = ap.parse_args()
    p = Path(a.store)
    items = json.loads(p.read_text()) if p.exists() else []
    sup = [e for e in items if e.get("verdict") == "Supported"]
    by, also = [], []
    for e in sup:
        r = e.get("rule") or {}
        if a.field:
            if any(c.get("field") == a.field and c.get("op") == a.op and c.get("named", True) for c in r.get("conditions") or []):
                by.append({"from": e.get("from") or e.get("source"), "rule": {k: r.get(k) for k in ("action", "object", "effect", "conditions")}})
            elif any(c.get("field") == a.field for c in r.get("also") or []):
                also.append(e.get("from") or e.get("source"))
        if a.command and any(x in str(r.get("command", "")) for x in a.command.split(",")):
            by.append({"from": e.get("from") or e.get("source"), "command": r.get("command"), "effect": r.get("effect")})
    kinds = [(x.split("=")[0], x.split("=")[1].split(",")) for x in a.kinds.split(";")]
    xp = p.with_name(p.stem + ".experiments.json")
    tally = collections.Counter()
    for e in (json.loads(xp.read_text()) if xp.exists() else []):
        tally[(kind_of(e.get("rule"), kinds), e.get("verdict"))] += 1
    print(json.dumps({"found": bool(by), "by": by, "also_only": also, "supported": len(sup), "items": len(items),
                      "kinds": {f"{k} | {v}": n for (k, v), n in sorted(tally.items())}}))

if __name__ == "__main__":
    main()
