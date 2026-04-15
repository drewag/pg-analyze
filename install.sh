#!/usr/bin/env bash
# Install pga CLI + Claude Code skill for the current user.
#
# Usage:
#   curl -LsSf https://raw.githubusercontent.com/drewag/pg-analyze/main/install.sh | bash
#
# Or from a local clone:
#   ./install.sh
set -euo pipefail

REPO_RAW="${PGA_REPO_RAW:-https://raw.githubusercontent.com/drewag/pg-analyze/main}"
BIN_DIR="${PGA_BIN_DIR:-$HOME/.local/bin}"
SKILL_DIR="${PGA_SKILL_DIR:-$HOME/.claude/skills/pganalyze}"

say() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m!!\033[0m %s\n' "$*" >&2; }
die() { printf '\033[1;31mxx\033[0m %s\n' "$*" >&2; exit 1; }

command -v uv >/dev/null 2>&1 || die "uv is required. Install: brew install uv  (or) curl -LsSf https://astral.sh/uv/install.sh | sh"
command -v curl >/dev/null 2>&1 || die "curl is required."

fetch() {
  # fetch <remote-path> <local-path>
  local src="$1" dst="$2"
  if [[ -f "$SCRIPT_DIR/$src" ]]; then
    install -m 0644 "$SCRIPT_DIR/$src" "$dst"
  else
    curl -LsSf "$REPO_RAW/$src" -o "$dst"
  fi
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd || echo)"

say "Installing pga CLI to $BIN_DIR/pga"
mkdir -p "$BIN_DIR"
fetch "pga.py" "$BIN_DIR/pga"
chmod +x "$BIN_DIR/pga"

say "Installing Claude Code skill to $SKILL_DIR"
mkdir -p "$SKILL_DIR"
fetch ".claude/skills/pganalyze/SKILL.md" "$SKILL_DIR/SKILL.md"
fetch ".claude/skills/pganalyze/reference.md" "$SKILL_DIR/reference.md"

case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) warn "$BIN_DIR is not on PATH. Add it to your shell rc, e.g.: export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac

say "Done. Next: run \`pga setup\` to configure API key, org, and default server/database."
