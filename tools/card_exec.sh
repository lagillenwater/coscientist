#!/usr/bin/env bash
# Run one command for a quick-analysis card inside the analysis container.
#   card_exec.sh <card-dir> [--gpu] -- <command...>
# Only the card folder (/work) and the shared data folder (/data) are mounted: no home directory, no .env,
# no linked repos. The container has network access so the analyst can fetch public data into /data.
# --gpu waits until no other container is running, the Spark's one-GPU-job-at-a-time rule
# (see ~/scratch/rung4_llm_pilot/gpu_queue2.sh), then starts with the GPU.
# --group-add 1001: the image keeps its Python in /opt/conda, readable only by its conda group (gid 1001).
# --oom-score-adj 500 and --memory 96g: if memory runs short, the kernel should take this container first,
# not desktop services or the user's session (2026-10-13).
set -euo pipefail
HERE=/home/gillenlu/coscientist
DATA=/home/gillenlu/coscientist-data
PY="$HERE/.venv/bin/python"
setting() { "$PY" -c "import yaml,sys; a=(yaml.safe_load(open('$HERE/watch.yaml')).get('analyses') or {}); print(a.get('$1', '$2'))"; }

[ $# -ge 1 ] || { echo "usage: card_exec.sh <card-dir> [--gpu] -- <command...>" >&2; exit 2; }
card=$(realpath -e "$1"); shift
case "$card" in "$HERE"/analyses/?*) ;; *) echo "the card folder must be inside $HERE/analyses" >&2; exit 2;; esac
[ -f "$card/card.md" ] || { echo "no card.md in $card" >&2; exit 2; }
gpu=0; if [ "${1:-}" = "--gpu" ]; then gpu=1; shift; fi
if [ "${1:-}" = "--" ]; then shift; fi
[ $# -gt 0 ] || { echo "no command given" >&2; exit 2; }

IMAGE=$(setting image coscientist-analyst:2026-12)
cap=$(setting total_data_cap_gb 500)
mkdir -p "$DATA" "$card/.home"
used=$(du -s --block-size=1G "$DATA" | cut -f1)
[ "$used" -lt "$cap" ] || { echo "$DATA holds ${used} GB, at or over the ${cap} GB cap in watch.yaml" >&2; exit 3; }

gpuflags=()
if [ "$gpu" = 1 ]; then
  while docker ps --no-trunc --format '{{.Command}}' | grep -v 'hf download\|score.py' | grep -q .; do sleep 60; done
  gpuflags=(--gpus all --ipc=host --ulimit memlock=-1 --ulimit stack=67108864)
fi
exec docker run --rm -i --oom-score-adj 500 --memory 96g \
  --user "$(id -u):$(id -g)" --group-add 1001 -e HOME=/work/.home \
  "${gpuflags[@]}" -v "$card":/work -v "$DATA":/data -w /work \
  --label coscientist-card="$(basename "$card")" --entrypoint "" \
  "$IMAGE" "$@"
