"""Run one chain: a list of tasks, one episode after another, for one condition (a method in a world) on one GPU.

    python experiments/chain.py --method baseline --world standard --order vt0_0 --tasks o1_gold_00,... \
        --gpu 0 --port 29000 [--seed-offset 1]
(experiments/run.py starts the 15 chains of a condition.)

Resumable and crash-safe:
  * an episode whose ``result.json`` has status finished/anomaly is skipped;
  * the method's memory is restored from the snapshot taken after the last
    finished episode before every episode, so a crashed episode leaves no
    trace in memory; a crashed episode is retried up to ``--retries`` times
    and then recorded as ``crashed_final``;
  * after every finished episode the memory is snapshotted to
    ``memory_snapshots/{env}/{chain}/{order}/{idx:02d}_{task}/``;
  * the method's server is (re)started for every episode so it always loads
    memory from disk;
  * watchdog: kill the episode if its heartbeat stalls for ``--stall-min``;
  * stops the whole chain if free disk < 5 GB or the global LLM cap is hit.

Outputs: <runs>/results/<method>/<world>/<order>/<task>/<seed>/ (result.json, trajectory,
llm/calls.jsonl + images, client.log, server.log, vlm/turns.jsonl).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

REPRO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPRO))
import paths  # noqa: E402,F401

import staging  # noqa: E402
from benchmark import MIN_FREE_GB, ORDERS, RESULTS, RUN_DATA, SEEDS, TASKS, disk_free_gb, env_o_group, write_ctx  # noqa: E402

PY = "/opt/conda/envs/mcagent/bin/python"
DONE = {"finished", "anomaly", "crashed_final"}
MINUTE = 1200


def log(msg: str) -> None:
    print(time.strftime("%m-%d %H:%M:%S"), msg, flush=True)


def wait_port(port: int, timeout: float = 300) -> bool:
    import urllib.request
    t = time.time()
    while time.time() - t < timeout:
        for path in ("/status", "/docs"):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=5)
                return True
            except Exception:
                pass
        time.sleep(2)
    return False


def kill_tree(p: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(p.pid), signal.SIGKILL)
    except Exception:
        pass


def free_port(port: int) -> None:
    subprocess.run([PY, str(REPRO / "scripts" / "kill_port.py"), str(port)], capture_output=True)


class Chain:
    def __init__(self, a):
        self.a = a
        from conditions import from_args
        self.cond = from_args(a)
        self.chain_id = self.cond.name
        self.runs = RESULTS / self.chain_id / a.order
        self.state = RUN_DATA / "state" / self.chain_id / a.order
        self.snaps = RUN_DATA / "memory_snapshots" / self.chain_id / a.order
        for d in (self.runs, self.state, self.snaps):
            d.mkdir(parents=True, exist_ok=True)
        self.ctx_file = self.state / "ctx.json"
        # METHOD / ctx "method" = the runtime family the LLM layer's per-episode guards and the mock are keyed on
        self.env_vars = {**os.environ, "LLM_CTX_FILE": str(self.ctx_file), "METHOD": "optimus1"}
        self.task_env = {}
        if a.mock:
            self.env_vars["LLM_MOCK"] = "1"
        self.env_vars.update(self.cond.env_vars(RUN_DATA, REPRO))
        # Optimus-1's working directory: its server and env run from it
        from optimus_workdir import make_workdir
        if self.cond.memory == "empty":
            # 12-21: the whole working directory on the local scratch disk (the server and the env run from it and
            # resolve imgs/..., logs/... against it at every step; on the NAS each lookup waited on the network).
            # Not for 'prebuilt': that run's Optimus-1 memory lives in it and has to stay on the NAS.
            staging.scratch_dir(self.state / "wd")
        self.wd = make_workdir(self.state / "wd", self.cond.memory).resolve()
        staging.scratch_dir(self.wd / "logs")  # the Minecraft server's stdout, a stats line every tick
        # the step image the env writes for the STEVE-1 server at every step: thousands of small files per episode.
        # On the NAS each one waited on the network (12-21: 50 steps a minute instead of about 150); nothing reads them later
        staging.scratch_dir(self.wd / "imgs")
        self.memory = self.wd / "src" / "optimus1" / "memories" / "v1"
        if self.cond.memfix and not (self.state / "memfix_done").exists():  # Optimus-1 reproduction
            from optimus_workdir import fix_memory_typos
            n = fix_memory_typos(self.memory)
            (self.state / "memfix_done").write_text(str(n))
            log(f"memfix: rewrote {n} 'craft chest' steps in this chain's memory")
        self.initial = self.snaps / "00_initial"
        if not self.initial.exists():
            shutil.copytree(self.memory, self.initial, copy_function=self._link_or_copy)

    # ---------------------------------------------------------------- memory
    # Snapshots are deltas against 00_initial (every file whose content differs
    # or that is new), so a 200k-file pre-built memory is not copied per episode.
    # Restore = initial + latest delta, done only when memory may be dirty
    # (an episode started after the last clean snapshot).
    @staticmethod
    def _link_or_copy(src, dst):
        if str(src).endswith(".json"):  # methods rewrite JSON in place: never share inodes
            return shutil.copy2(src, dst)
        return os.link(src, dst)

    def last_snapshot(self) -> Path:
        snaps = sorted(p for p in self.snaps.iterdir() if p.is_dir() and not p.name.startswith("00_initial"))
        return snaps[-1] if snaps else self.initial

    def _clean_marker(self) -> Path:
        return self.state / "memory_clean"

    def restore_memory(self) -> None:
        last = self.last_snapshot()
        m = self._clean_marker()
        if m.exists() and m.read_text() == last.name and self.memory.exists():
            m.unlink()  # memory == last snapshot; it becomes dirty from here on
            return
        if m.exists():
            m.unlink()
        shutil.rmtree(self.memory, ignore_errors=True)
        shutil.copytree(self.initial, self.memory, copy_function=self._link_or_copy)
        if last != self.initial:
            for f in last.rglob("*"):
                if f.is_file():
                    dst = self.memory / f.relative_to(last)
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    if dst.exists():
                        dst.unlink()
                    shutil.copy2(f, dst)

    def snapshot(self, idx: int, task: str) -> Path:
        dst = self.snaps / f"{idx:02d}_{task}"
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        for f in self.memory.rglob("*"):
            if not f.is_file():
                continue
            rel = f.relative_to(self.memory)
            base = self.initial / rel
            if base.exists() and base.stat().st_size == f.stat().st_size and (
                    not str(f).endswith(".json") or base.read_bytes() == f.read_bytes()):
                continue
            (dst / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, dst / rel)
        self._clean_marker().write_text(dst.name)
        return dst

    # ---------------------------------------------------------------- server
    def start_server(self, ep: Path) -> subprocess.Popen:
        free_port(self.a.port)
        cmd = [str(REPRO / "scripts" / "start_optimus_server.sh"), str(self.a.gpu), str(self.a.port),
               str(self.wd), str(self.ctx_file), str(ep / "server.log")]
        p = subprocess.Popen(cmd, env=self.env_vars, start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if not wait_port(self.a.port):
            kill_tree(p)
            raise RuntimeError("server did not come up")
        return p

    # --------------------------------------------------------------- episode
    def run_episode(self, task: str, ep: Path) -> dict:
        seed = (SEEDS[task] + self.a.seed_offset)
        genv = env_o_group(TASKS[task]["group"])
        write_ctx(self.ctx_file, {"env": "O", "method": "optimus1", "condition": self.chain_id, "chain": self.chain_id,
                                  "horizon_steps": int(genv["max_minutes"]) * MINUTE,
                                  "order_id": self.a.order, "task": task, "seed": seed,
                                  "instruction": TASKS[task]["instruction"], "episode_dir": str(ep),
                                  "run_id": f"{self.chain_id}/{self.a.order}/{task}"})
        for k in self.task_env:  # a ladder task's start state and switches (configs/suites/ladder.yaml)
            self.env_vars.pop(k, None)
        self.task_env = dict(TASKS[task].get("env") or {})
        if TASKS[task].get("start"):
            self.task_env["OPTIMUS_START_CMDS"] = str(REPRO / TASKS[task]["start"])
        self.env_vars.update(self.task_env)
        staged = staging.begin(ep)  # plays on scratch; its results come to the NAS at the end
        try:
            return self._run_episode(task, seed, ep)
        finally:
            if staged:
                staging.finish(ep)

    def _run_episode(self, task: str, seed: int, ep: Path) -> dict:
        server = self.start_server(ep)
        cmd = ["xvfb-run", "-a", PY, str(REPRO / "domains" / "minecraft" / "world" / "episode.py"), "--task", task,
               "--seed", str(seed), "--order-id", self.a.order, "--episode-dir", str(ep), "--port", str(self.a.port),
               "--workdir", str(self.wd)]
        t0 = time.time()
        with open(ep / "launcher.log", "a") as lf:
            p = subprocess.Popen(cmd, env=self.env_vars, stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
            reason = None
            while p.poll() is None:
                time.sleep(20)
                hb = ep / "heartbeat"
                last = hb.stat().st_mtime if hb.exists() else t0
                if time.time() - last > self.a.stall_min * 60:
                    reason = f"stalled {self.a.stall_min} min"
                if (ep / "ANOMALY").exists() and time.time() - (ep / "ANOMALY").stat().st_mtime > 120:
                    reason = reason or "anomaly marker (episode did not stop)"
                if reason:
                    log(f"  killing episode: {reason}")
                    kill_tree(p)
                    break
        kill_tree(server)
        free_port(self.a.port)
        for f in (self.wd / "logs").glob("mc_*.log"):  # Minecraft server stdout (stats every tick); nothing reads it
            f.unlink(missing_ok=True)
        res_f = ep / "result.json"
        if res_f.exists():
            return json.loads(res_f.read_text())
        status = "anomaly" if (ep / "ANOMALY").exists() else "crashed"
        return {"status": status, "error": reason or f"launcher exit {p.returncode}"}

    # ------------------------------------------------------------------ main
    def run(self, tasks: list[str]) -> int:
        from client import CFG, ledger_total
        # The episodes run with the condition's LLM config (e.g. llm_g38mon.yaml): check that config's cap,
        # not the default llm.yaml one this process loaded.
        if self.env_vars.get("LLM_CONFIG"):
            import yaml
            CFG = {**CFG, "global_cap_usd": yaml.safe_load(open(self.env_vars["LLM_CONFIG"]))["global_cap_usd"]}
        for idx, task in enumerate(tasks, start=1):
            ep = self.runs / task / str((SEEDS[task] + self.a.seed_offset))
            res_f = ep / "result.json"
            if res_f.exists() and json.loads(res_f.read_text()).get("status") in DONE:
                continue
            if disk_free_gb() < MIN_FREE_GB:
                log(f"STOP: disk free {disk_free_gb():.1f} GB < {MIN_FREE_GB}")
                (RUN_DATA / "STOP_DISK").write_text(time.ctime())
                return 2
            if not self.a.mock and ledger_total() >= CFG["global_cap_usd"]:
                log("STOP: global LLM cap reached")
                return 2
            stop_budget = Path(CFG["log_root"]) / "STOP_BUDGET"  # global, shared by every suite
            if not self.a.mock and stop_budget.exists():
                log("STOP: STOP_BUDGET present (tripwire) -> " + stop_budget.read_text().strip())
                return 2
            for attempt in range(1, self.a.retries + 2):
                self.restore_memory()
                staging.finish(ep)  # a scratch symlink left by a killed run: its results come to the NAS first
                if ep.exists():
                    shutil.move(str(ep), str(ep) + f".crash{int(time.time())}")
                ep.mkdir(parents=True)
                log(f"[{idx}/{len(tasks)}] {self.chain_id}/{self.a.order} {task} attempt {attempt}")
                try:
                    res = self.run_episode(task, ep)
                except Exception as e:
                    res = {"status": "crashed", "error": repr(e)}
                log(f"  -> {res.get('status')} success={res.get('success')} steps={res.get('steps')} "
                    f"calls={res.get('llm_calls')} cost={res.get('cost_usd')} wall={res.get('wall_time_s')}")
                if res.get("status") in DONE:
                    break
            else:
                res = {**res, "status": "crashed_final", "task": task, "condition": self.chain_id,
                       "order_id": self.a.order, "success": False}
                (ep / "result.json").write_text(json.dumps(res, indent=2))
            if res.get("status") in ("finished", "anomaly"):
                self.snapshot(idx, task)
        return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    from conditions import add_args
    add_args(ap)
    ap.add_argument("--order", default="order0")
    ap.add_argument("--tasks", default="", help="comma list; default = the whole order")
    ap.add_argument("--gpu", type=int, required=True)
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--retries", type=int, default=2)
    ap.add_argument("--stall-min", type=float, default=60.0,
                    help="kill an episode whose env took no step for this many wall minutes (infra hang); above the worst-case LLM wait (300 s x 7 attempts)")
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--seed-offset", type=int, default=0, help="extra-seed runs: seed = seeds.yaml + offset")
    a = ap.parse_args()
    if already_running(a):
        log(f"chain {a.method}/{a.world}/{a.order} already running -> exit 4")
        return 4
    tasks = a.tasks.split(",") if a.tasks else ORDERS[a.order]
    return Chain(a).run(tasks)


def already_running(a) -> bool:
    """True if another live chain.py has the same (method, world, save, knowledge, order),
    so a restarted supervisor / watchdog can never launch a duplicate."""
    import psutil
    me = os.getpid()
    want = {"--method": a.method, "--world": a.world, "--save": str(a.save) if a.save else "",
            "--knowledge": a.knowledge or "", "--o1m": a.o1m or "", "--order": a.order}
    for p in psutil.process_iter(["pid", "cmdline"]):
        c = p.info["cmdline"] or []
        # only a python interpreter running chain.py (not wrappers like `timeout`)
        if p.info["pid"] == me or len(c) < 2 or "python" not in os.path.basename(c[0]) \
                or not c[1].endswith("experiments/chain.py"):
            continue
        got = {k: (c[c.index(k) + 1] if k in c and c.index(k) + 1 < len(c) else "") for k in want}
        if got == want:
            return True
    return False


if __name__ == "__main__":
    sys.exit(main())
