#!/usr/bin/env bash
# Pulls the models the platform uses. Ollama runs on the host so it can use the Apple GPU.
set -euo pipefail

if ! command -v ollama >/dev/null 2>&1; then
  echo "Install Ollama first: https://ollama.com/download" >&2
  exit 1
fi

ollama pull nomic-embed-text   # embeddings, 768 dimensions
ollama pull llama3.2:3b        # small chat model that fits in 8 GB of RAM

cat <<'MSG'

Containers and the kind cluster reach Ollama through host.docker.internal, so Ollama must
listen on all interfaces. Quit the Ollama app, then start it with:

  OLLAMA_HOST=0.0.0.0:11434 ollama serve

(or set the variable with launchctl setenv OLLAMA_HOST 0.0.0.0:11434 and restart the app).
MSG
