#!/bin/bash
set -e

# Smoke-test the built agent images: verify the CLI is on PATH.
#
# Usage:
#   ./test.sh                  # test all
#   ./test.sh mini opencode    # test a subset

ALL_AGENTS=(mini opencode openhands)

if [ "$#" -eq 0 ]; then
    TARGETS=("${ALL_AGENTS[@]}")
else
    TARGETS=("$@")
fi

declare -A CHECKS=(
    [mini]="mini --version"
    [opencode]="opencode --version"
    [openhands]="openhands --version"
)

for tag in "${TARGETS[@]}"; do
    image="agent-benchmarking:${tag}"
    if ! docker image inspect "${image}" > /dev/null 2>&1; then
        echo "ERROR: image ${image} not found; run ./build.sh ${tag} first" >&2
        exit 1
    fi
    echo "=== ${image} ==="
    docker run --rm "${image}" bash -c "${CHECKS[$tag]}" | head -3
done

echo "All smoke tests passed."
