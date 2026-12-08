#!/usr/bin/env bash
# Replaces the owner placeholders in the GitOps manifests and the Helm values.
# Usage: scripts/configure.sh <github-username>
set -euo pipefail

OWNER="${1:?usage: configure.sh <github-username>}"
OWNER_LC="$(echo "${OWNER}" | tr '[:upper:]' '[:lower:]')"

files="$(grep -rl "__GITHUB_OWNER" gitops charts || true)"
if [ -z "${files}" ]; then
  echo "No placeholders found; already configured."
  exit 0
fi

# perl -pi works the same on macOS and Linux (BSD and GNU sed differ for -i).
# shellcheck disable=SC2086
perl -pi -e "s/__GITHUB_OWNER_LC__/${OWNER_LC}/g; s/__GITHUB_OWNER__/${OWNER}/g" ${files}
echo "Configured for ${OWNER} (image path uses ${OWNER_LC})."
