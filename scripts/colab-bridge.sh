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
    || [[ "$lower" =~ service[-_]?account.*\.json$ ]] \
    || [[ "$lower" =~ client_secret.*\.json$ ]] \
    || [[ "$lower" == *secret* ]] \
    || [[ "$lower" =~ \.(pem|key|p12|pfx)$ ]] \
    || [[ "$lower" =~ ^id_(rsa|ed25519)(\.pub)?$ ]]; then
    return 0
  fi
  return 1
}

check_env_assignment() {
  local assignment="$1"
  local cmd="$2"
  [[ "$assignment" != *=* ]] && return 0
  local key="${assignment%%=*}"
  local val="${assignment#*=}"
  local key_lower
  key_lower="$(printf '%s' "$key" | tr '[:upper:]' '[:lower:]')"
  if [[ "$key_lower" =~ (secret|token|password|private_key|api_key) ]]; then
    echo "BLOCKED: Refusing to pass sensitive env var '$key' to 'colab $cmd'" >&2
    exit 2
  fi
  if [[ "$val" == ghp_* || "$val" == gho_* || "$val" == github_pat_* || "$val" == AIza* || "$val" == GOCSPX-* || "$val" == sk-* || "$val" == "-----BEGIN"* ]]; then
    echo "BLOCKED: Refusing to pass token-like value in env var '$key' to 'colab $cmd'" >&2
    exit 2
  fi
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
  if [[ "$cmd" != "upload" && "$cmd" != "run" && "$cmd" != "train" && "$cmd" != "exec" && "$cmd" != "install" && "$cmd" != "edit" ]]; then
    return 0
  fi
  local j=$((idx + 1))
  while ((j < ${#args[@]})); do
    local arg="${args[$j]}"
    if [[ "$arg" == "--env" && $((j + 1)) -lt ${#args[@]} ]]; then
      check_env_assignment "${args[$((j + 1))]}" "$cmd"
      j=$((j + 2))
      continue
    fi
    if [[ "$arg" == --env=* ]]; then
      check_env_assignment "${arg#--env=}" "$cmd"
      j=$((j + 1))
      continue
    fi
    if [[ ( "$arg" == "-f" || "$arg" == "--file" || "$arg" == "-r" || "$arg" == "--requirement" ) && $((j + 1)) -lt ${#args[@]} ]]; then
      if is_blocked_secret "${args[$((j + 1))]}"; then
        echo "BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': ${args[$((j + 1))]}" >&2
        exit 2
      fi
      j=$((j + 2))
      continue
    fi
    if [[ "$arg" == -*=* ]]; then
      local val="${arg#*=}"
      if is_blocked_secret "$val"; then
        echo "BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': $val" >&2
        exit 2
      fi
      j=$((j + 1))
      continue
    fi
    if is_blocked_secret "$arg"; then
      echo "BLOCKED: Refusing to pass potential secret/credential file to 'colab $cmd': $arg" >&2
      exit 2
    fi
    j=$((j + 1))
  done
}

COLAB_BIN="$(command -v colab 2>/dev/null || true)"
if [[ -z "$COLAB_BIN" && -x "$HOME/.local/bin/colab" ]]; then
  COLAB_BIN="$HOME/.local/bin/colab"
fi

if [[ "${1:-}" == "--check" || "${1:-}" == "doctor" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [[ -f "$SCRIPT_DIR/colab_engine.py" ]] && command -v python3 >/dev/null 2>&1; then
    exec python3 "$SCRIPT_DIR/colab_engine.py" doctor
  fi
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

if [[ "${1:-}" == "setup" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  if [[ -f "$SCRIPT_DIR/colab_engine.py" ]] && command -v python3 >/dev/null 2>&1; then
    exec python3 "$SCRIPT_DIR/colab_engine.py" setup
  fi
  exec "$COLAB_BIN" usage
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
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE_PY="$SCRIPT_DIR/colab_engine.py"
case "$first_cmd" in
  login|cleanup|train|upload|run|exec|install|edit)
    if [[ -f "$ENGINE_PY" ]] && command -v python3 >/dev/null 2>&1; then
      exec python3 "$ENGINE_PY" "$@"
    fi
    ;;
esac

case "$first_cmd" in
  login)
    shift
    exec "$COLAB_BIN" usage "$@"
    ;;
  cleanup)
    shift
    has_scope=false
    for a in "$@"; do
      if [[ "$a" == "-s" || "$a" == "--session" || "$a" == --session=* || "$a" == "--all" ]]; then
        has_scope=true
      fi
    done
    if [[ "$has_scope" == "false" ]]; then
      echo "Refused unscoped cleanup: pass '-s <session>' to stop one VM, or '--all' to stop every session on your account." >&2
      exit 1
    fi
    exec "$COLAB_BIN" stop "$@"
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
    [[ "$has_timeout" == "false" ]] && extra+=(--timeout 600)
    exec "$COLAB_BIN" run "${extra[@]}" "$@"
    ;;
  *)
    exec "$COLAB_BIN" "$@"
    ;;
esac
