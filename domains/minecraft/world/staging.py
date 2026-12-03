"""Episodes play on the local scratch disk (paths.SCRATCH) and only their results move to the NAS.

While an episode plays, its results folder <ep> is a symlink to <SCRATCH>/<ep relative to the repo>, so every reader
of <ep> (the Ours loop's watcher, a monitor) sees it live. At its end the folder, without the world copy (MCP-Reborn)
and the Minecraft server's stdout logs, is copied to <ep>.incoming and renamed to <ep>; the scratch folder is
deleted. A symlink left by a killed run is settled the same way before the folder is renamed to .crash<ts>.
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from paths import ROOT, SCRATCH

MIN_FREE_GB = 20.0  # below this, an episode plays on the NAS as before
SKIP = shutil.ignore_patterns("MCP-Reborn", "mc_*.log")


def scratch_of(ep: Path) -> Path | None:
    if SCRATCH is None:
        return None
    ep = Path(ep).absolute()
    try:
        return SCRATCH / ep.relative_to(ROOT)
    except ValueError:
        return SCRATCH / "other" / ep.relative_to(ep.anchor)


def free_gb() -> float:
    return shutil.disk_usage(SCRATCH).free / 1e9


def begin(ep: Path) -> bool:
    """Make <ep> a symlink to a new scratch folder; False (nothing changed) when there is no scratch or too little
    room on it. <ep> must be missing or an empty folder. A scratch folder left by a killed run is kept as
    <ep>.orphan<ts> on the NAS first."""
    ep = Path(ep)
    s = scratch_of(ep)
    if s is None:
        return False
    s.parent.mkdir(parents=True, exist_ok=True)
    if free_gb() < MIN_FREE_GB:
        print(f"[staging] scratch free {free_gb():.0f} GB < {MIN_FREE_GB}: {ep.name} plays on the NAS", flush=True)
        return False
    if s.exists():
        _persist(s, ep.with_name(f"{ep.name}.orphan{int(time.time())}"))
    if ep.is_symlink():
        ep.unlink()
    elif ep.exists():
        ep.rmdir()  # empty by contract; raises otherwise
    s.mkdir()
    ep.symlink_to(s, target_is_directory=True)
    return True


def finish(ep: Path) -> None:
    """Move the results of an episode played on scratch to the NAS: <ep> becomes a real folder."""
    ep = Path(ep)
    if not ep.is_symlink():
        return
    s = Path(ep.readlink())
    ep.unlink()
    if s.exists():
        _persist(s, ep)
    else:
        ep.mkdir()


def _persist(s: Path, dst: Path) -> None:
    tmp = dst.with_name(dst.name + ".incoming")
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(s, tmp, ignore=SKIP, symlinks=True)
    tmp.rename(dst)
    shutil.rmtree(s, ignore_errors=True)


def scratch_dir(link: Path) -> None:
    """Make the folder <link> (a work dir's logs) a symlink to <SCRATCH>/<link relative to the repo>; what it held
    moves along."""
    link = Path(link)
    s = scratch_of(link)
    if s is None or link.is_symlink():
        return
    s.mkdir(parents=True, exist_ok=True)
    if link.exists():
        shutil.copytree(link, s, dirs_exist_ok=True, symlinks=True)
        shutil.rmtree(link)
    link.symlink_to(s, target_is_directory=True)
