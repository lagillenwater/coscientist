#!/usr/bin/env bash
# Install the co-scientist into ~/.claude so /coscientist works from any repo.
# Safe to re-run. It links files, never copies, so edits here take effect at once.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"

# 1. Python environment for the MCP servers
if [ ! -x "$HERE/.venv/bin/python" ]; then
  python3 -m venv "$HERE/.venv"
fi
"$HERE/.venv/bin/pip" install -q -r "$HERE/requirements.txt"

# 2. Agents and skill, linked into the user-level config
mkdir -p "$CLAUDE_DIR/agents" "$CLAUDE_DIR/skills"
for f in "$HERE"/agents/cs-*.md; do
  ln -sfn "$f" "$CLAUDE_DIR/agents/$(basename "$f")"
done
ln -sfn "$HERE/skills/coscientist" "$CLAUDE_DIR/skills/coscientist"

# 3. MCP servers, registered at user scope
for name in literature evidence repos; do
  claude mcp remove --scope user "$name" >/dev/null 2>&1 || true
  claude mcp add --scope user "$name" -- \
    "$HERE/.venv/bin/python" "$HERE/mcp/${name}_server.py"
done

echo "Installed. Restart Claude Code, then run: /coscientist <research goal>"
