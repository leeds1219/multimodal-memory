"""Per row of a table: episodes finished, successes, and which rules of the world blocked an action in each episode
(the evaluation-only rule log rule_hits.jsonl a world built with rule_log writes; never read by the agent or a method).

    python scripts/rule_hits.py "Label=results/<method dir>/<world>/<order glob>" ...
Prints one markdown row per label: n, successes, per rule the number of episodes that hit it (and of the failed ones),
mean steps of the successful episodes, and per episode the first rule hit.
"""
from __future__ import annotations

import glob
import json
import sys
from collections import Counter
from pathlib import Path


def episodes(pat: str) -> list:
    out = []
    for d in sorted(glob.glob(pat + "/*/*")):
        p = Path(d)
        if "." in p.name or "." in p.parts[-3] or not (p / "result.json").exists():
            continue
        out.append(p)
    return out


def hits(ep: Path) -> list:
    f = ep / "rule_hits.jsonl"
    rows = []
    for line in f.read_text().splitlines() if f.exists() else []:
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def main() -> int:
    print("| row | n | success | episodes that hit each rule (failed ones) | mean steps of successes | per episode: task, success, hits by rule |")
    print("|---|---|---|---|---|---|")
    for arg in sys.argv[1:]:
        label, pat = arg.split("=", 1)
        eps = episodes(pat)
        per, by, by_fail, steps = [], Counter(), Counter(), []
        for ep in eps:
            res = json.loads((ep / "result.json").read_text())
            c = Counter(h["rule"] for h in hits(ep))
            ok = bool(res.get("success"))
            for r in c:
                by[r] += 1
                by_fail[r] += not ok
            if ok:
                steps.append(res.get("steps") or 0)
            per.append(f"{ep.parts[-2][3:]} {'ok' if ok else 'fail'} " + (" ".join(f"{r}:{n}" for r, n in sorted(c.items())) or "none"))
        rules = ", ".join(f"{r} {by[r]} ({by_fail[r]})" for r in sorted(by)) or "none"
        ms = round(sum(steps) / len(steps)) if steps else "-"
        print(f"| {label} | {len(eps)} | {sum(' ok ' in x + ' ' for x in per)} | {rules} | {ms} | {'; '.join(per)} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
