#!/bin/bash
# Action servers (uvicorn app:app, a GPU model each) started from my batches whose episode is gone: the parent is init
# and no live process names the port or the run the server's working folder belongs to. Stopped runs leave them
# (3-5 GB of GPU memory each); 12-29: 45 of them filled GPUs 4-7 and new episodes died at start with CUDA out of memory.
# "list" prints, "kill" stops them.
mode=${1:-list}; n=0
ps -eo args= | grep -v 'uvicorn\|grep\|kill_orphan_servers' > /tmp/.ps_servers.$$
for p in $(pgrep -f 'uvicorn app:app'); do
  pp=$(awk '{print $4}' /proc/$p/stat 2>/dev/null)
  [ "$pp" = 1 ] || grep -qa 'sleep' /proc/$pp/cmdline 2>/dev/null || continue
  b=$(tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -m1 '^MM_HYPERPARAMS=' | grep -o 'batches/[^/]*\|run_main')
  [ -z "$b" ] && continue
  port=$(tr '\0' ' ' < /proc/$p/cmdline | grep -o 'port [0-9]*' | awk '{print $2}')
  wd=$(readlink /proc/$p/cwd); name=$(basename "$(dirname "$wd")")
  grep -q -- "--port $port\b" /tmp/.ps_servers.$$ && continue
  [ -n "$name" ] && grep -qF -- "$name" /tmp/.ps_servers.$$ && continue
  echo "stale $p port $port $b $name"
  [ "$mode" = kill ] && kill -TERM $p 2>/dev/null && n=$((n+1))
done
rm -f /tmp/.ps_servers.$$
echo "stale servers stopped: $n"
