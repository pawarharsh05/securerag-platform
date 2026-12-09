#!/usr/bin/env bash
# Replaces action version tags with full commit SHAs (protects against tag poisoning).
# Requires pinact: https://github.com/suzuki-shunsuke/pinact
set -euo pipefail

if ! command -v pinact >/dev/null 2>&1; then
  echo "pinact is not installed. Install it first (for example: brew install pinact)." >&2
  exit 1
fi

# A token avoids GitHub API rate limits while resolving SHAs.
export GITHUB_TOKEN="${GITHUB_TOKEN:?Set GITHUB_TOKEN first}"

pinact run
echo "Done. Review the diff with: git --no-pager diff .github/workflows/"
