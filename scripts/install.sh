#!/usr/bin/env bash
set -euo pipefail

# Installs the colab-runner Antigravity plugin on macOS/Linux, creates ~/.local/bin/colab-runner,
# and optionally installs google-colab-cli.

INSTALL_CLI=false
if [[ "${1:-}" == "--install-cli" ]]; then
  INSTALL_CLI=true
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
DEST_DIR="$HOME/.gemini/config/plugins/colab-runner"
LOCAL_BIN="$HOME/.local/bin"

echo "Installing colab-runner plugin to: $DEST_DIR"
mkdir -p "$DEST_DIR" "$LOCAL_BIN"

cp -R "$REPO_ROOT"/plugin.json "$REPO_ROOT"/mcp_config.json "$REPO_ROOT"/README.md "$REPO_ROOT"/LICENSE "$REPO_ROOT"/CHANGELOG.md "$REPO_ROOT"/CONTRIBUTING.md \
  "$REPO_ROOT"/assets "$REPO_ROOT"/examples "$REPO_ROOT"/mcp "$REPO_ROOT"/rules "$REPO_ROOT"/scripts "$REPO_ROOT"/skills "$DEST_DIR"/
chmod +x "$DEST_DIR/scripts/colab-bridge.sh" "$DEST_DIR/scripts/install.sh"

ln -sf "$DEST_DIR/scripts/colab-bridge.sh" "$LOCAL_BIN/colab-runner"

# On macOS/Linux without a `python` -> `python3` symlink, point the installed MCP config at python3
if ! command -v python >/dev/null 2>&1 && command -v python3 >/dev/null 2>&1; then
  sed -i.bak 's/"command": "python"/"command": "python3"/' "$DEST_DIR/mcp_config.json" && rm -f "$DEST_DIR/mcp_config.json.bak"
fi

if [[ "$INSTALL_CLI" == "true" ]]; then
  echo "Installing google-colab-cli..."
  if command -v uv >/dev/null 2>&1; then
    uv tool install --python 3.12 google-colab-cli
  elif [[ -x "$LOCAL_BIN/uv" ]]; then
    "$LOCAL_BIN/uv" tool install --python 3.12 google-colab-cli
  else
    pip3 install --user google-colab-cli
  fi
fi

echo "Installed colab-runner plugin successfully."
echo "  CLI shim : $LOCAL_BIN/colab-runner"
echo "Next steps:"
echo "  1. Enable 'Colab Runner' in Antigravity Customizations / Plugins."
echo "  2. Run: colab-runner doctor"
echo "  3. Sign in once: colab-runner login"
