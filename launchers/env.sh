# Sourced by each launcher, from the root of its checkout.
#
# The environment of this checkout, brought up to date, then first on the PATH of this
# session only: `drakkar-vh`, its tools, and `python3`, with the packages the agents use
# to read files and figures, are the checkout's, never the machine's.
uv sync --quiet
PATH="$PWD/.venv/bin:$PATH"
export PATH
