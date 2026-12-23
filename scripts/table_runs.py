"""Run a list of single-episode chain.py jobs for the tables (run_data/state/TABLES_1221.md), a few at a time.

    python scripts/table_runs.py jobs.json [more.json ...] --gpus 4,5,6,7,4,5,6,7 --port 42000 [--stagger 45]

jobs.json: [{"order": ..., "task": ..., "offset": 1, "args": ["--method", "baseline"], "env": {"OPTIMUS_VLM_LIGHT": "1"}}, ...]
Each job is `experiments/chain.py <args> --world <world> --plan --order <order> --tasks <task> --seed-offset <offset>`
under xvfb-run; slot i uses gpu gpus[i] and port + 60 i. A job whose log already ends in "finished" is skipped.
Log: run_data/logs/exp_1221_<order>.log (never committed).

--local DIR (12-21: the shared disk wrote 0.7 MB/s and an episode step took 7 s): the order's result folder is made under
DIR on the local disk with a link from results/<condition>/<world>/<order>; when the episode ends, everything but the
Minecraft folder is copied to the shared disk and the link is replaced by the copy.
"""
import argparse, json, os, shutil, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import paths  # noqa: E402
PY = paths.PYTHON


def done(log: Path) -> bool:
    return log.exists() and "-> finished" in log.read_text(errors="ignore")[-4000:]


def condition(args: list) -> str:
    """results/<this>/<world>/<order>, as experiments/conditions.py names it (asked from it, not rebuilt here)."""
    sys.path.insert(0, str(ROOT / "experiments"))
    import conditions
    ap = argparse.ArgumentParser()
    for f in ("--method", "--knowledge", "--o1m", "--store"):
        ap.add_argument(f, default=None)
    ap.add_argument("--frozen", action="store_true")
    a = ap.parse_args(args)
    c = conditions.Condition(a.method, "standard", plan=True, **{k: v for k, v in
                             (("knowledge", a.knowledge), ("o1m", a.o1m), ("store", a.store)) if v}, frozen=a.frozen)
    return c.name.split("/")[0]


def link_local(order_dir: Path, local: Path) -> Path:
    dst = local / order_dir.relative_to(ROOT)
    if not order_dir.exists() and not order_dir.is_symlink():
        dst.mkdir(parents=True, exist_ok=True)
        order_dir.parent.mkdir(parents=True, exist_ok=True)
        order_dir.symlink_to(dst)
    return dst


def copy_back(order_dir: Path):
    if not order_dir.is_symlink():
        return
    src, tmp = order_dir.resolve(), order_dir.with_name(order_dir.name + ".copying")
    shutil.copytree(src, tmp, ignore=shutil.ignore_patterns("MCP-Reborn"), dirs_exist_ok=True)
    order_dir.unlink()
    tmp.rename(order_dir)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("jobs", nargs="+", help="job files, played in this order")
    ap.add_argument("--gpus", required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--world", default="cw_dark_stone")
    ap.add_argument("--stagger", type=int, default=45)
    ap.add_argument("--local", default="")
    a = ap.parse_args()
    jobs = [j for f in a.jobs for j in json.load(open(f))]
    gpus = a.gpus.split(",")
    lock, start_lock = threading.Lock(), threading.Lock()
    last = [0.0]

    def worker(i: int):
        while True:
            with lock:
                if not jobs:
                    return
                j = jobs.pop(0)
            log = ROOT / "run_data" / "logs" / f"exp_1221_{j['order']}.log"
            if done(log):
                continue
            with start_lock:  # MineRL starts are spread out: many at once crash at step 3
                wait = last[0] + a.stagger - time.time()
                if wait > 0:
                    time.sleep(wait)
                last[0] = time.time()
            od = ROOT / "results" / condition(j["args"]) / a.world / j["order"]
            if a.local:
                link_local(od, Path(a.local))
            cmd = ["xvfb-run", "-a", PY, "experiments/chain.py", *j["args"], "--world", a.world, "--plan", "--order", j["order"],
                   "--tasks", j["task"], "--gpu", gpus[i], "--port", str(a.port + 60 * i), "--seed-offset", str(j["offset"])]
            with open(log, "a") as f:
                subprocess.run(cmd, cwd=ROOT, env={**os.environ, **j.get("env", {})}, stdout=f, stderr=subprocess.STDOUT)
            if a.local:
                threading.Thread(target=copy_back, args=(od,)).start()  # the slot goes on; non-daemon, so the run waits for it
            print(json.dumps({"t": time.strftime("%m-%d %H:%M"), "order": j["order"], "finished": done(log)}), flush=True)

    ts = [threading.Thread(target=worker, args=(i,)) for i in range(len(gpus))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return 0


if __name__ == "__main__":
    sys.exit(main())
