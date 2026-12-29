#!/bin/bash
set -euo pipefail
root="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$root"
export HOME="$root/home"
export PATH="$root/.venv/bin:/usr/bin:/bin"
export LANG=C.UTF-8
export OPENVIKING_CONFIG_FILE="$root/home/.openviking/ov.conf"
export OPENVIKING_CLI_CONFIG_FILE="$root/home/.openviking/ovcli.conf"
# No external API credentials or proxy settings passed to either service.
common=(env -i HOME="$HOME" PATH="$PATH" LANG="$LANG" OPENVIKING_CONFIG_FILE="$OPENVIKING_CONFIG_FILE" OPENVIKING_CLI_CONFIG_FILE="$OPENVIKING_CLI_CONFIG_FILE" LITELLM_LOCAL_MODEL_COST_MAP=True OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=2)
"${common[@]}" python -m llama_cpp.server --model "$root/models/Qwen3-0.6B-Q4_K_M.gguf" --model_alias qwen3-0.6b-local --host 127.0.0.1 --port 1934 --n_ctx 4096 --n_threads 2 --n_threads_batch 2 --n_gpu_layers 0 > "$root/model.log" 2>&1 &
model_pid=$!
ov_pid=
cleanup(){ if [[ -n "$ov_pid" ]]; then kill "$ov_pid" 2>/dev/null || true; wait "$ov_pid" 2>/dev/null || true; fi; kill "$model_pid" 2>/dev/null || true; wait "$model_pid" 2>/dev/null || true; }
trap cleanup EXIT INT TERM
for i in $(seq 1 100); do if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:1934/v1/models >/dev/null 2>&1; then break; fi; if ! kill -0 "$model_pid" 2>/dev/null; then echo "Local model startup failed" >&2; tail -25 "$root/model.log" >&2; exit 1; fi; sleep 1; done
curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:1934/v1/models > "$root/model-health.json"
"${common[@]}" openviking-server --config "$OPENVIKING_CONFIG_FILE" > "$root/server.log" 2>&1 &
ov_pid=$!
for i in $(seq 1 100); do if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:1933/health >/dev/null 2>&1; then break; fi; if ! kill -0 "$ov_pid" 2>/dev/null; then echo "OpenViking startup failed" >&2; tail -25 "$root/server.log" >&2; exit 1; fi; sleep 1; done
curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:1933/health >&2
echo >&2
if [[ $# -gt 0 ]]; then "${common[@]}" "$@"; else echo "Local services running; Ctrl-C stops both."; wait "$ov_pid"; fi
