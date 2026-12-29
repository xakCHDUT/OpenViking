# Explicit local context adapter for OpenViking

This small example serves agent runtimes that cannot install lifecycle hooks or need explicit, auditable retrieval. It uses the official Python SDK instead of parsing the human-facing CLI, whose JSON stdout issue was reproduced in OpenViking 0.6.0 (upstream issue #10156).

## What it does

- Explicitly imports **one approved, staged UTF-8 Markdown/text file**, with a 2 MiB limit, using `vectors_only`.
- Content-addresses imports, verifies exact text and at least one corresponding L2 retrieval hit before recording a provenance entry, and makes repeated imports idempotent. An orphaned resource is excluded from normal reads/searches until reconciled.
- Limits lookup to the approved resource subtree; returns actual matching text, source name and SHA-256, rather than treating a similarity score as truth.
- Provides single-JSON stdout for successful SDK calls; refuses traversal, symlinks, out-of-scope URIs and obvious credential markers. No history capture, external model endpoint, filesystem scan, or hook is installed.
- The optional launcher starts localhost services on demand and terminates them afterward; it does not expose a remote port.

The approval flag and staging boundary are application-level guardrails, not authentication or a security sandbox. Review what enters the staging directory; never index credentials, unrelated sessions, regulated/private records or data without authorization. Only use loopback on a trusted single-user machine. For multi-user deployments, configure OpenViking authentication and ACLs according to official documentation; this example does not implement a public service.

## Run against a local service

Tested on Linux, Python 3.13, OpenViking 0.6.0, openviking-sdk 0.1.26. Install these packages in a dedicated environment and start a locally configured OpenViking server on 127.0.0.1:1933. The CLI adapter uses the SDK:

```sh
mkdir -m 700 approved-inbox
# Copy a reviewed, approved text file into approved-inbox yourself.
python context_tool.py index example.md --approved --source "Example source label"
python context_tool.py find "a related query" --limit 3
# Use the exact URI returned from find/index.
python context_tool.py read viking://resources/approved/EXACT_URI_FROM_OUTPUT/example.md
python -m unittest test_guards.py -v
```

For local-only models, use the OpenViking [configuration guide](https://docs.openviking.ai/en/reference/config/server). In the tested setup, the local embedder was BGE-small-zh-v1.5 GGUF (512 dimensions), and Qwen3-0.6B Q4_K_M served on 127.0.0.1:1934 as the configured text model. No paid API was used. The current server still requires a valid VLM configuration at startup, even when only vectors are requested. This example does not enable semantic summaries or automatic memory extraction.

## Reproducible local bootstrap

For Linux x86_64 with Python 3.13 and uv installed, `bash bootstrap-local.sh` provisions the pinned OpenViking/SDK and CPU runtime, downloads only the two named GGUF files, validates SHA-256 and keeps existing configuration files intact. It starts no service and imports no user files. This recovery procedure was executed from an empty workspace and verified with a synthetic retrieval afterward.

## Optional on-demand launcher

The included launcher is suitable for the isolated local configuration using the following layout: `.venv/bin/openviking-server`, `.venv/bin/python`, models/Qwen3-0.6B-Q4_K_M.gguf, home/.openviking/ov.conf, home/.openviking/ovcli.conf, and models/bge-small-zh-v1.5-f16.gguf. Configure absolute model/storage paths and bind both services to localhost. Set memory extraction and ingest disabled; no external service credentials. Use the official setup docs to provision models, including `llama-cpp-python[server]` for the optional local text model.

```sh
chmod +x contextctl run-local.sh
./contextctl find "my topic"
```

The launcher validates the arguments before startup and serializes concurrent adapter commands via a local lock. Startup logs go to local files; health output goes to stderr, retrieved data to stdout. No logs, registry, documents, weights, or credentials belong in Git.

## Test scope

Synthetic documents only: direct SDK search, exact read-back, fresh staged import, duplicate import, content-addressed interrupted-import reconciliation, unregistered resource rejection, and post-import vector retrieval. Similarity is not proof of truth. This is an explicit adapter, not a native integration into any proprietary agent runtime and not a claim of automatic conversation memory.
