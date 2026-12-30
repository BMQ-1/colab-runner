#!/usr/bin/env bash
set -euo pipefail

# Native macOS/Linux runner for google-colab-cli with ergonomic shortcuts and secret-upload guard.

is_blocked_secret() {
  local candidate="$1"
  [[ -z "$candidate" || "$candidate" == -* ]] && return 1
  local leaf
  leaf="$(basename "$candidate")"
  [[ "$leaf" == ".env.example" ]] && return 1
  local lower
  lower="$(printf '%s' "$leaf" | tr '[:upper:]' '[:lower:]')"
  if [[ "$lower" =~ ^\.env(\..+)?$ ]] \
    || [[ "$lower" =~ token.*\.json$ ]] \
    || [[ "$lower" =~ credentials.*\.json$ ]] \
    || [[ "$lower" == *secret* ]] \
    || [[ "$lower" =~ \.(pem|key|p12|pfx)$ ]] \
    || [[ "$lower" =~ ^id_(rsa|ed25519)(\.pub)?$ ]]; then
    return 0
  fi
  return 1
}

check_secret_upload() {
  local cmd=""
  local idx=0
  local args=("$@")
  for i in "${!args[@]}"; do
    if [[ "${args[$i]}" != -* ]]; then
      cmd="$(printf '%s' "${args[$i]}" | tr '[:upper:]' '[:lower:]')"
      idx="$i"
      break
    fi
  done
  if [[ "$cmd" != "upload" && "$cmd" != "run" && "$cmd" != "train" ]]; then
    return 0
  fi
  for ((j = idx + 1; j < ${#args[@]}; j++)); do
    if is_blocked_secret "${args[$j]}"; then
      echo "BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': ${args[$j]}" >&2
      exit 2
    fi
  done
}

COLAB_BIN="$(command -v colab 2>/dev/null || true)"
if [[ -z "$COLAB_BIN" && -x "$HOME/.local/bin/colab" ]]; then
  COLAB_BIN="$HOME/.local/bin/colab"
fi

if [[ "${1:-}" == "--check" || "${1:-}" == "doctor" ]]; then
  if [[ -z "$COLAB_BIN" ]]; then
    echo "ERROR: colab CLI not found. Install it with: uv tool install --python 3.12 google-colab-cli" >&2
    exit 127
  fi
  echo "BACKEND=native"
  echo "COLAB_BIN=$COLAB_BIN"
  "$COLAB_BIN" version
  if [[ -d "$HOME/.config/colab-cli" ]] && find "$HOME/.config/colab-cli" -maxdepth 1 -type f \( -iname '*token*' -o -iname '*cred*' \) -print -quit 2>/dev/null | grep -q .; then
    echo "AUTH_STATE=configured"
  elif [[ -f "$HOME/.colab-cli-token.json" ]]; then
    echo "AUTH_STATE=configured"
  else
    echo "AUTH_STATE=not_signed_in"
  fi
  if command -v colab >/dev/null 2>&1; then
    echo "PATH_READY=true"
  else
    echo "PATH_READY=false"
  fi
  exit 0
fi

check_secret_upload "$@"

if [[ -z "$COLAB_BIN" ]]; then
  echo "ERROR: colab CLI not found. Install it with: uv tool install --python 3.12 google-colab-cli" >&2
  exit 127
fi

if [[ $# -eq 0 ]]; then
  exec "$COLAB_BIN" --help
fi

first_cmd="$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')"
case "$first_cmd" in
  login)
    shift
    exec "$COLAB_BIN" usage "$@"
    ;;
  cleanup)
    shift
    exec "$COLAB_BIN" stop --all "$@"
    ;;
  train)
    shift
    has_timeout=false
    has_accel=false
    for a in "$@"; do
      [[ "$a" == "--timeout" || "$a" == --timeout=* ]] && has_timeout=true
      [[ "$a" == "--gpu" || "$a" == "--tpu" || "$a" == --gpu=* || "$a" == --tpu=* ]] && has_accel=true
    done
    extra=()
    [[ "$has_accel" == "false" ]] && extra+=(--gpu T4)
    [[ "$has_timeout" == "false" ]] && extra+=(--timeout 0)
    exec "$COLAB_BIN" run "${extra[@]}" "$@"
    ;;
  *)
    exec "$COLAB_BIN" "$@"
    ;;
esac
