#!/usr/bin/env bash
# Run Mistral Vibe on this repository as the curation runs it: ./vibe.sh <datadir> <model> [vibe arguments]
#
# Starts Vibe on <model>, a model alias of Vibe, with thinking high and without
# AGENTS.md: the session and its subagents, those of .vibe/agents/, run on that
# one model and level. Smart approve is on, and <datadir>, the data directory, is
# added to the session so that it works there too. The folder is trusted for the
# run, so that Vibe reads the settings of the repository, .vibe/config.toml. The
# environment of the checkout is first on the PATH of the session: `drakkar-vh`, its
# tools, and its `python3`. Sets
# what the author line of a batch names: CURATOR_MODEL, CURATOR_EFFORT and
# CURATOR_APP, Vibe with its version.
set -euo pipefail

if [ $# -lt 2 ]; then
    echo "usage: ./vibe.sh <datadir> <model> [vibe arguments]" >&2
    exit 2
fi
if ! datadir=$(realpath -e "$1") || [ ! -d "$datadir" ]; then
    echo "$1 is not a directory" >&2
    exit 2
fi
model=$2
shift 2

cd "$(dirname "$0")"

# The environment of this checkout, brought up to date, then first on the PATH of this
# session only: `drakkar-vh`, its tools, and `python3`, with the packages the agents use
# to read files and figures, are the checkout's, never the machine's.
uv sync --quiet
PATH="$PWD/.venv/bin:$PATH"
export PATH

CURATOR_MODEL=$model
CURATOR_EFFORT=high
CURATOR_APP=vibe_$(vibe --version | cut -d' ' -f2 | tr . -)
export CURATOR_MODEL CURATOR_EFFORT CURATOR_APP

VIBE_INCLUDE_PROJECT_CONTEXT=false exec vibe --model "$model" --thinking "$CURATOR_EFFORT" --smart-approve --trust --add-dir "$datadir" "$@"
