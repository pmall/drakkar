#!/usr/bin/env bash
# Run Claude Code on this repository as the curation runs it: ./launchers/claude.sh [claude arguments]
#
# The environment of the checkout is first on the PATH of the session: `drakkar-vh`,
# its tools, and its `python3`. Sets
# what the author line of a batch names: CURATOR_MODEL and CURATOR_EFFORT,
# the model and the effort of the curator agent, read from .claude/agents/curator.md,
# and CURATOR_APP, Claude Code with its version.
set -euo pipefail

cd "$(dirname "$0")/.."

. launchers/env.sh

# setting <key>: the value of one key of the curator agent's frontmatter.
setting() {
    local value
    value=$(sed -n "s/^$1: *//p" .claude/agents/curator.md)
    if [ -z "$value" ]; then
        echo ".claude/agents/curator.md has no $1" >&2
        exit 1
    fi
    echo "$value"
}

CURATOR_MODEL=$(setting model)
CURATOR_EFFORT=$(setting effort)
CURATOR_APP=claude-code_$(claude --version | cut -d' ' -f1 | tr . -)
export CURATOR_MODEL CURATOR_EFFORT CURATOR_APP

exec claude "$@"
