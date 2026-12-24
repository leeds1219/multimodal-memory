#!/bin/bash
# One experiment batch in its own frozen copy of the code (12-23).
#
# A batch must not see edits made after it started: episodes start one after another for hours, and each loads the
# code, the environment config and the jar as they are at that moment. So a batch runs from a git worktree of a tag,
# with its own copies of the jars of its environments and of the memory stores it reads.
#
#   scripts/batch.sh make  <tag> <environment> [<environment> ...]   tag HEAD as batch-<tag>, make the folder
#   scripts/batch.sh run   <tag> <jobs.json> <environment> <port> [slots]   start one row (scripts/table_runs.py) in it
#   scripts/batch.sh where <tag>                                     print the folder
#
# Folder: $MM_BATCHES/<tag> (default /home/rag/scratch/mm_work/batches/<tag>): code at the tag, env.yaml,
# run_data/infra/worlds/<environment>.{jar,json,helper} copied, the other jars linked, run_data/memory/wk_handwritten_*
# copied, results/ and run_data/ of its own. `make` refuses when the working tree has uncommitted changes.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BATCHES="${MM_BATCHES:-/home/rag/scratch/mm_work/batches}"
PY="${MM_PYTHON:-/opt/conda/envs/mcagent/bin/python}"
cmd="$1"; tag="$2"; dir="$BATCHES/$tag"

case "$cmd" in
make)
  shift 2
  cd "$ROOT"
  if [ -n "$(git status --porcelain --untracked-files=no)" ]; then echo "uncommitted changes: commit first" >&2; exit 1; fi
  if [ -e "$dir" ]; then echo "$dir exists" >&2; exit 1; fi
  git tag "batch-$tag"
  git worktree add --detach "$dir" "batch-$tag" >/dev/null
  cp "$ROOT/env.yaml" "$dir/env.yaml"
  mkdir -p "$dir/run_data/infra/worlds" "$dir/run_data/memory" "$dir/run_data/logs" "$dir/run_data/state" "$dir/results"
  infra="$(readlink -f "$ROOT/run_data/infra")"
  for f in "$infra"/*; do [ "$(basename "$f")" = worlds ] || ln -s "$f" "$dir/run_data/infra/$(basename "$f")"; done
  for w in "$@"; do
    # the jar is built here, from the tagged config, and its hash is written next to it
    (cd "$dir" && MM_DATA=/home/rag/data MM_SCRATCH=off "$PY" setup/build_world.py "configs/worlds/$w.yaml" | tail -n 1)
    [ -f "$ROOT/run_data/memory/wk_handwritten_$w.json" ] && cp "$ROOT/run_data/memory/wk_handwritten_$w.json" "$dir/run_data/memory/"
  done
  git -C "$dir" rev-parse HEAD > "$dir/run_data/state/commit.txt"
  (cd "$dir/run_data/infra/worlds" && sha256sum ./*.jar) > "$dir/run_data/state/jars.sha256"
  echo "$dir"
  ;;
run)
  jobs="$3"; env="$4"; port="$5"; slots="${6:-4}"
  gpus=""; for i in $(seq 0 $((slots - 1))); do gpus="$gpus,$((4 + i % 4))"; done
  cp "$jobs" "$dir/run_data/state/"
  cd "$dir"
  name="$(basename "$jobs" .json)"
  # the world's own time limit (configs/worlds/<env>.yaml time_limit_times, default 1 = the paper's minutes); MM_TIME_SCALE overrides it for a measuring run
  MM_TIME_SCALE="${MM_TIME_SCALE:-$("$PY" -c "import yaml,sys; print(yaml.safe_load(open(sys.argv[1])).get('time_limit_times', 1))" "configs/worlds/$env.yaml")}"
  echo "MM_TIME_SCALE=${MM_TIME_SCALE:-1} $name" >> run_data/state/time_scale.txt
  MM_TIME_SCALE="${MM_TIME_SCALE:-1}" MM_DATA=/home/rag/data MM_SCRATCH=off MM_PYTHON="$PY" nohup setsid "$PY" scripts/table_runs.py "run_data/state/$name.json" \
    --world "cw_$env" --gpus "${gpus#,}" --port "$port" --stagger 60 > "run_data/logs/$name.runner.log" 2>&1 &
  echo "started $name in $dir (pid $!)"
  ;;
where) echo "$dir" ;;
*) echo "usage: batch.sh make|run|where ..." >&2; exit 1 ;;
esac
