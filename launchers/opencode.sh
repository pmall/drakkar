#!/usr/bin/env bash
# Run opencode on this repository as the curation runs it: ./launchers/opencode.sh <model> [opencode arguments]
#
# Starts opencode on <model>, `provider/model` or `provider/model#variant`, a model of
# `opencode models` and the variant its reasoning effort: the session and its subagents,
# those of .opencode/agents/, run on that one model and level. Without AGENTS.md: the
# project's files are left out, and .opencode/, with its settings, agents and skills, is
# given as the configuration directory. On a server of its own, started with this
# environment, never the background service. The environment of the checkout is first on
# the PATH of the session: `drakkar-vh`, its tools, and its `python3`. Sets what the
# author line of a batch names: CURATOR_MODEL, CURATOR_EFFORT and CURATOR_APP, opencode
# with its version.
set -euo pipefail

if [ $# -lt 1 ]; then
    echo "usage: ./launchers/opencode.sh <model> [opencode arguments]" >&2
    exit 2
fi
model=$1
shift

cd "$(dirname "$0")/.."

. launchers/env.sh

CURATOR_MODEL=$model
case $model in
    *'#'*) CURATOR_EFFORT=${model##*#} ;;
    *) CURATOR_EFFORT=default ;;
esac
CURATOR_APP=opencode_$(opencode --version | sed 's/.*v//' | tr . -)
export CURATOR_MODEL CURATOR_EFFORT CURATOR_APP

OPENCODE_DISABLE_PROJECT_CONFIG=1 OPENCODE_DISABLE_CLAUDE_CODE=1 OPENCODE_CONFIG_DIR="$PWD/.opencode" exec opencode --standalone "$@"
