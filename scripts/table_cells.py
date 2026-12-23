"""One table cell per row from episode results: success rate with a 95% Wilson interval, mean stage score, cost.

    python scripts/table_cells.py "No memory=results/baseline_plan/cw_dark_stone/q21_b_*" "Ours=results/..." [--md]

Each argument is <row name>=<glob of order dirs>, as for scripts/stage_scores.py (which reads the episodes).
"""
import json, math, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (0.0, 0.0)
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    with tempfile.NamedTemporaryFile(suffix=".json") as t:
        subprocess.run([sys.executable, str(ROOT / "scripts" / "stage_scores.py"), *args, "--json", t.name], cwd=ROOT,
                       stdout=subprocess.DEVNULL, check=True)
        data = json.load(open(t.name))
    print("| row | n | success % (95% CI) | stage score | mining turns without a gain | cost $ |\n|---|---|---|---|---|---|")
    for name, eps in data.items():
        n, k = len(eps), sum(bool(e["success"]) for e in eps)
        lo, hi = wilson(k, n)
        sc = sum(e["score"] for e in eps) / max(n, 1)
        print(f"| {name} | {n} | {100 * k / max(n, 1):.0f} ({100 * lo:.0f}-{100 * hi:.0f}) | {sc:.0f} | "
              f"{sum(e.get('mining_no_gain', 0) for e in eps)} | {sum(e.get('cost', 0) for e in eps):.2f} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
