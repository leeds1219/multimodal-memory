#!/bin/bash
# game processes started from my batches whose episode (python ancestor) is gone; live batches are skipped by the ancestor test
n=0
for p in $(pgrep -f 'mcprec-6.13.jar'); do
  b=$(tr '\0' '\n' < /proc/$p/environ 2>/dev/null | grep -m1 '^MM_HYPERPARAMS=' | grep -o 'batches/[^/]*')
  [ -z "$b" ] && continue
  q=$p; alive=n
  for i in 1 2 3 4 5 6 7 8; do q=$(awk '{print $4}' /proc/$q/stat 2>/dev/null); [ -z "$q" ] && break; [ "$q" = 1 ] && break; grep -qa 'python' /proc/$q/cmdline 2>/dev/null && { alive=y; break; }; done
  [ "$alive" = n ] && kill -KILL $p 2>/dev/null && n=$((n+1))
done
echo killed $n
