#!/usr/bin/env bash
# Points the Helm chart at the commit SHA that CI built and signed.
# Usage: scripts/bump-image-tag.sh <40-char-commit-sha>
# Then open a pull request with the change; Argo CD deploys it after the merge.
set -euo pipefail

SHA="${1:?usage: bump-image-tag.sh <commit-sha>}"
if ! [[ "${SHA}" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Expected a full 40-character lowercase commit SHA." >&2
  exit 1
fi

perl -pi -e "s/^(\s*tag:\s*).*/\${1}\"${SHA}\"/" charts/securerag/values.yaml
grep -n "tag:" charts/securerag/values.yaml
