#!/usr/bin/env bash
# Run Mistral Vibe on this repository as the curation runs it: ./vibe.sh <model> [vibe arguments]
#
# Writes the subagents of the curation, .vibe/agents/<agent>.toml, each with the
# prompt of its skill as its instructions, then starts Vibe on <model>, a model
# alias of Vibe, with thinking high and without AGENTS.md: the session and its
# subagents run on that one model and level.
set -euo pipefail

if [ $# -lt 1 ]; then
    echo "usage: ./vibe.sh <model> [vibe arguments]" >&2
    exit 2
fi
model=$1
shift

cd "$(dirname "$0")"
mkdir -p .vibe/agents

# agent <name> <skill> <tools> <description>: one subagent file, its
# instructions the skill's prompt without its frontmatter.
agent() {
    local name=$1 skill=$2 tools=$3 description=$4
    local prompt=curation/skills/$skill/SKILL.md
    if grep -q "'''" "$prompt"; then
        echo "$prompt holds ''', which ends the TOML string of its agent file" >&2
        exit 1
    fi
    {
        echo 'agent_type = "subagent"'
        echo "description = \"$description\""
        echo "enabled_tools = [$tools]"
        echo "instructions = '''"
        awk 'NR == 1 && /^---$/ { front = 1; next } front && /^---$/ { front = 0; next } !front' "$prompt"
        echo "'''"
    } > ".vibe/agents/$name.toml"
}

agent precurator precurate-one '"read_file", "write_file", "edit"' \
    "Pre-curates one batch of publications, from its input and output files. Run by the precurate skill, one per batch."
agent curator curate-one '"bash", "read_file", "grep", "web_search", "web_fetch"' \
    "Curates one publication, from its directory and PMID. Run by the curate skill, one per publication."
agent reviewer review-one '"bash", "read_file", "grep"' \
    "Reviews one curated publication, from its directory and PMID. Run by the curate and review skills, one per publication."

VIBE_INCLUDE_PROJECT_CONTEXT=false exec vibe --model "$model" --thinking high "$@"
