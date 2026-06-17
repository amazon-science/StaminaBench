#!/bin/bash
set -e

# Build one or all agent-benchmarking Docker images.
#
# Usage:
#   ./build.sh                    # build all
#   ./build.sh mini               # build one
#   ./build.sh mini opencode      # build a subset
#
# Image naming: agent-benchmarking:<name>
# Build context is this directory (agents/docker/) — images no longer
# depend on anything outside the repo.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
IMAGE_NAME="agent-benchmarking"

# Agents with a Dockerfile.<name> in this directory
ALL_AGENTS=(mini opencode openhands)

if [ "$#" -eq 0 ]; then
    TARGETS=("${ALL_AGENTS[@]}")
else
    TARGETS=("$@")
fi

for tag in "${TARGETS[@]}"; do
    dockerfile="${SCRIPT_DIR}/Dockerfile.${tag}"
    if [ ! -f "${dockerfile}" ]; then
        echo "ERROR: ${dockerfile} not found" >&2
        exit 1
    fi
    echo "=== Building ${IMAGE_NAME}:${tag} ==="
    docker build -t "${IMAGE_NAME}:${tag}" -f "${dockerfile}" "${SCRIPT_DIR}"
done

echo "Done."
