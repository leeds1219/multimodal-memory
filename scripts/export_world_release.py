"""Release form of a custom world config: every java_patch edit [old, new] becomes {lines: [a, b], sha256, new}, where
lines a..b are the whole source lines that hold `old` and `new` is those lines after our edit. The release then carries
no decompiled game text except what our edit lines keep of the lines they change (MCP-Reborn forbids publishing its
generated code; see WORLDS_1216.md "Release form and licences"). build_world.py applies both forms; `--check` builds the
released config and compares the jar's bytes with the authoring config's build.

    python scripts/export_world_release.py configs/worlds/<name>.yaml [--out release/worlds] [--check]
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "setup"))
import build_world  # noqa: E402


def export(cfg: dict) -> dict:
    out = yaml.safe_load(yaml.safe_dump(cfg))
    for r in out.get("rules", []):
        if r["kind"] != "java_patch":
            continue
        text = (build_world.MCP_SRC / f"{r['source']}.java").read_text(encoding="utf-8")
        edits = []
        for old, new in r["edits"]:
            i = text.index(old)
            a = text.count("\n", 0, i) + 1
            b = a + old.count("\n")
            lines = text.split("\n")
            span = "\n".join(lines[a - 1:b])
            edits.append({"lines": [a, b], "sha256": hashlib.sha256(span.encode()).hexdigest(), "new": span.replace(old, new)})
        # later edits must not shift: apply from the bottom (line numbers refer to the original source)
        r["edits"] = sorted(edits, key=lambda e: -e["lines"][0])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--out", default="release/worlds")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    cfg = yaml.safe_load(open(a.config))
    rel = export(cfg)
    dest = Path(a.out) / Path(a.config).name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(yaml.safe_dump(rel, sort_keys=False, allow_unicode=True, width=1000))
    print(dest)
    if a.check:
        with tempfile.TemporaryDirectory() as d:
            h1 = build_world.build(Path(a.config).resolve(), Path(d) / "a.jar")
            h2 = build_world.build(dest.resolve(), Path(d) / "b.jar")
        print({"same_jar": h1 == h2})
        return 0 if h1 == h2 else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
