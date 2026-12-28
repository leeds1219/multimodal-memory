"""The one-rule environments of a several-rule environment (12-28): the same environment with all but one of its
hidden rules taken out, so a column "one rule" and a column "several rules" differ in nothing else.

    python setup/one_rule_envs.py dark_wear
    -> configs/worlds/dark_wear_only_<part>.yaml and run_data/memory/wk_handwritten_dark_wear_only_<part>.json

Rules, settings (ore count, light in the observation, start time, game) and each check's own fields are taken from
the several-rule config as it stands; which rule entries, checks and hand-written sentences belong to a part comes
from setup/compose_envs.py."""
import copy, json, sys
from pathlib import Path
import yaml
sys.path.insert(0, str(Path(__file__).resolve().parent))
import compose_envs as C

ROOT = Path(__file__).resolve().parents[1]
W = ROOT / "configs" / "worlds"
SETTINGS = ("ORE", "OBS")  # entries of `rules:` that are settings, not hidden rules


def main(name: str) -> int:
    full = yaml.safe_load((W / f"{name}.yaml").read_text())
    for part in full["parts"]:
        ids = {r["id"] for r in C.RULES[part][0]()}
        cfg = copy.deepcopy(full)
        cfg["name"] = f"{name}_only_{part.lower()}"
        cfg["type"] = f"one rule of {name} ({part}); everything else as in {name}"
        cfg["parts"] = [part]
        cfg["rules"] = [r for r in full["rules"] if r["id"] in ids or r["id"] in SETTINGS]
        truths = [r["truth"] for r in cfg["rules"] if r.get("truth") and r["id"] not in SETTINGS]
        cfg["summary"] = "; ".join(f"({i}) {t}" for i, t in enumerate(dict.fromkeys(truths), 1))
        own = [C.adapt(c, [part]) for c in C.RULES[part][1]]
        keep = full["checks"][:2]  # start, game
        for c in own:  # the several-rule config's version of the check when it has one (fields added by hand)
            m = [x for x in full["checks"][2:] if all(x.get(k) == v for k, v in c.items())]
            keep.append(m[0] if m else c)
        cfg["checks"] = keep
        (W / f"{cfg['name']}.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False, width=200, allow_unicode=True))
        wk = [{"statement": s, "situation": "", "action": "", "result": "", "verdict": "Supported", "k": 3, "n": 3,
               "source": f"hand-written (rules of environment {cfg['name']})"} for s in C.statements([part])]
        (ROOT / "run_data" / "memory" / f"wk_handwritten_{cfg['name']}.json").write_text(json.dumps(wk, indent=1))
        print(f"{cfg['name']}: rules {[r['id'] for r in cfg['rules']]}, {len(keep)} checks ({sum(1 for c in keep[2:] if c in full['checks'])} from {name}), {len(wk)} hand-written sentences")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
