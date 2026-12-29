#!/bin/bash
# SPDX-License-Identifier: AGPL-3.0-or-later
# Recreate the local-only demo; does not import or modify user documents.
set -euo pipefail
root="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
cd "$root"
umask 077
mkdir -p models home/.openviking data approved-inbox cache
export UV_CACHE_DIR="$root/cache" UV_LINK_MODE=hardlink UV_CONCURRENT_DOWNLOADS=6 UV_CONCURRENT_INSTALLS=2
if [[ ! -x .venv/bin/python ]]; then uv venv --python /usr/bin/python3.13 .venv; fi
uv pip install --python .venv/bin/python 'openviking==0.6.0' 'openviking-sdk==0.1.26'
uv pip install --python .venv/bin/python --only-binary :all: --no-deps --index https://abetlen.github.io/llama-cpp-python/whl/cpu 'llama-cpp-python==0.3.38'
uv pip install --python .venv/bin/python 'numpy>=1.20' 'diskcache>=5.6.1' 'sse-starlette>=1.6.1' 'starlette-context>=0.3.6,<0.4' 'pydantic-settings>=2.0.1'
uv pip check --python .venv/bin/python
python - <<'PY'
import urllib.request,hashlib,pathlib,json,os
p=pathlib.Path.cwd()
files=[
('bge-small-zh-v1.5-f16.gguf','https://huggingface.co/CompendiumLabs/bge-small-zh-v1.5-gguf/resolve/main/bge-small-zh-v1.5-f16.gguf?download=true','ab9b81d9cd329c712eee379cf0068eabe6a5e2a01d0def61535eba9384085e2c',47886240),
('Qwen3-0.6B-Q4_K_M.gguf','https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/resolve/8e42d41f70cb6c571f58c3f31bd9287b372d97cc/Qwen3-0.6B-Q4_K_M.gguf','b0638f08417a2d3c8652760462eb5407c6e30173cf9608ad0820757a281eea0e',396704416)]
for name,url,sha,size in files:
 target=p/'models'/name
 if target.exists():
  if target.stat().st_size==size and hashlib.sha256(target.read_bytes()).hexdigest()==sha:print(name,'already verified');continue
  raise RuntimeError('Existing model hash differs; refusing to overwrite')
 tmp=target.with_suffix('.part')
 h=hashlib.sha256()
 try:
  with urllib.request.urlopen(url,timeout=90) as r,tmp.open('wb') as f:
   while b:=r.read(1<<20):f.write(b);h.update(b)
  assert tmp.stat().st_size==size and h.hexdigest()==sha
  tmp.replace(target);print(name,'verified')
 finally:
  if tmp.exists():tmp.unlink()
config={"storage":{"workspace":str(p/"data"),"agfs":{"backend":"local"},"vectordb":{"backend":"local"}},"server":{"host":"127.0.0.1","port":1933,"usage_reporter":{"enabled":False}},"embedding":{"dense":{"provider":"local","model":"bge-small-zh-v1.5-f16","dimension":512,"model_path":str(p/"models/bge-small-zh-v1.5-f16.gguf")},"max_concurrent":2},"vlm":{"provider":"openai","model":"qwen3-0.6b-local","api_base":"http://127.0.0.1:1934/v1","api_key":"local-only-placeholder","max_concurrent":1,"max_retries":0,"timeout":100,"max_tokens":256},"ingest":{"enabled":False},"memory":{"extraction_enabled":False},"telemetry":{"tracer":{"enabled":False}}}
for name,obj in (('ov.conf',config),('ovcli.conf',{"url":"http://127.0.0.1:1933","api_key":"","plugin":{"autoCapture":False}})):
 target=p/'home/.openviking'/name
 if not target.exists():target.write_text(json.dumps(obj,indent=2))
 else:print('Preserving existing',name)
PY
chmod 700 contextctl run-local.sh
uv cache clean
