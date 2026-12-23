"""Shovel family (rule shovel_dig): learned on sand (d0), tested frozen on gravel, clay and glass. Per condition and
task, % of episodes reaching each of the task's own steps (score.py CHAINS), whether a shovel was made, and the score
/100. Evaluation-only.

    python fam_dig_table.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from score import CHAINS, R, episodes, held_max  # noqa: E402

W = "nolava_shoveldig"
CONDS = [("no memory (Baseline)", "baseline_plan/{w}/fam_base_o*/{t}"),
         ("MineEvolve (learned on sand)", "mineevolve_fam_dig_frozen_plan/{w}/fam_me_o*/{t}"),
         ("Optimus-1 memory (learned on sand)", "optimus1_memory_fam_dig_frozen_plan/{w}/fam_o1m_o*/{t}"),
         ("Ours loop, cases only", "ours_fam_dig_cases_plan/{w}/fam_cases_o*/{t}"),
         ("Ours loop (learned on sand)", "ours_fam_dig_frozen_plan/{w}/fam_ours_o*/{t}"),
         ("true rule in the prompt", "ours_oracle_shovel_dig_plan/{w}/fam_oracle_o*/{t}")]
NAMES = {"d1_gravel": ["1 gravel", "2 gravel"], "d2_clay": ["1 clay ball", "4 clay balls"],
         "d3_glass": ["cobblestone", "8 cobblestone", "furnace", "sand", "glass"]}


def main() -> None:
    for t in ("d1_gravel", "d2_clay", "d3_glass"):
        print(f"\n### {t}\n| condition | n | made a shovel | " + " | ".join(NAMES[t]) + " | done | score /100 |")
        print("|---|---|---|" + "---|" * (len(NAMES[t]) + 2))
        for label, g in CONDS:
            es = episodes([g.format(w=W, t=t)])
            if not es:
                print(f"| {label} | 0 |" + " |" * (len(NAMES[t]) + 3))
                continue
            shovel = sum(any(k.endswith("_shovel") and v > 0 for k, v in held_max(R / e["ep"], {}).items()) for e in es)
            cells = [round(100 * sum(e["success"] or e["progress"][i] >= 1 for e in es) / len(es)) for i in range(len(CHAINS[t]))]
            print(f"| {label} | {len(es)} | {round(100 * shovel / len(es))} | " + " | ".join(map(str, cells))
                  + f" | {round(100 * sum(e['success'] for e in es) / len(es))} | {round(sum(e['score'] for e in es) / len(es), 1)} |")


if __name__ == "__main__":
    main()
