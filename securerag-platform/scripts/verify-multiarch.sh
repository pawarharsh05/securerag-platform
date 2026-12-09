#!/usr/bin/env bash
# Verifies that an image contains both linux/amd64 and linux/arm64 before you deploy it.
# Usage: scripts/verify-multiarch.sh ghcr.io/<owner>/securerag-platform/rag:<commit-sha>
set -euo pipefail

IMAGE="${1:?usage: verify-multiarch.sh <image-reference>}"
details="$(docker buildx imagetools inspect "${IMAGE}")"

status=0
for platform in linux/amd64 linux/arm64; do
  if grep -q "Platform:.*${platform}" <<<"${details}"; then
    echo "OK       ${platform}"
  else
    echo "MISSING  ${platform}"
    status=1
  fi
done
exit "${status}"
