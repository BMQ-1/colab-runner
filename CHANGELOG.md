# Changelog

All notable changes to **colab-runner** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.3.1] - 2026-12-31

### Fixed
- **Single source of truth for CLI guards & config:** Both `colab-bridge.ps1` and `colab-bridge.sh` now route `doctor`, `setup`, `login`, `train`, `cleanup`, `upload`, `run`, `exec`, `install`, and `edit` through `scripts/colab_engine.py` whenever Python is present — ensuring file-content secret scanning, symlink resolution, and upward `.colab-runner.json` discovery apply consistently everywhere (including subdirectories).
- **Scoped CLI `cleanup`:** `colab-runner cleanup` now requires either `-s <session>` or `--all`, matching MCP `colab_cleanup`.
- **Short-flag & `GOCSPX-` parity:** Caught `-f=.env` / `-r=.env` in `colab_engine.py` and both shell fallbacks; added `GOCSPX-` to shell fallbacks; upgraded Windows WSL2 `doctor` fallback to probe live auth via `colab usage </dev/null`.
- **Clean plugin install & Unix MCP config:** `install.ps1` excludes `tests/` and `__pycache__/` when copying to the installed plugin directory; `install.sh` rewrites `"command": "python"` to `"python3"` if `python` is missing.

## [1.3.0] - 2026-12-31

### Fixed
- **MCP `colab_login` honesty:** No longer attempts non-interactive paste-the-code OAuth inside captured MCP stdout; reports signed-in balance or returns exact terminal instructions (`colab-runner login` / `Colab Runner Setup.cmd`).
- **`train --out` artifact safety:** Requires explicit `--artifact <remote_file>` paths (since `colab download` rejects directories), tracks failed downloads, returns `ok: false` / non-zero exit on failure, and **keeps the VM alive** with recovery commands instead of deleting outputs.
- **Default `--timeout 600` & `--retries 0` on `run`/`train`:** Replaces `--timeout 0` with a 10-minute silent-output idle brake and stops blindly re-spawning billed GPU jobs on disconnect (retries remain enabled only on idempotent read/download commands).
- **Standard MCP stdio framing:** `mcp/server.py` now supports both `Content-Length:` framed JSON-RPC (spec MCP) and newline-delimited JSON-RPC.
- **Scoped `colab_cleanup`:** Requires either `session` or explicit `all_sessions: true` so unrelated sessions are never silently stopped.
- **Windows `doctor` WSL fallback:** Only routes `doctor` to `colab_engine.py` when native `colab.exe` exists, allowing WSL-only installs to be detected properly.

### Improved
- **Defense-in-depth secret guard:** Covers `upload`, `run`, `train`, `exec`, `install`, and `edit`; adds `service-account*.json` / `client_secret*.json`; scans `<= 2 MB` local file contents for private keys, API keys, tokens, and service-account JSON; restricts MCP `colab_download` targets inside `cwd`.
- **Honest documentation:** Documents Google's official `google-colab-cli` / Antigravity plugin, Google's official Windows status, secret-guard limits, and timeout vs. spend-cap distinction.

## [1.2.1] - 2026-12-30

### Changed
- **Stricter always-on agent rules (`rules/AGENTS.md`):** Clear numbered `MUST` / `NEVER` rules ensuring every model runs `doctor` silently first, offers both in-chat and normal-terminal (`colab-runner login`) sign-in options, previews GPU runs in 1 plain sentence, and explicitly confirms `Active Colab VMs: 0`.
- **Structured 4-step flow (`skills/colab-runner/SKILL.md`):** Added explicit **"Mandatory 4-Step Flow"** and **"Convenient Options to Offer Users"** checklist.

## [1.2.0] - 2026-12-30

### Added
- **Interactive `colab-runner setup` wizard:** Plain-English guided setup checking CLI installation, sign-in status, balance, and PATH.
- **Double-clickable `Colab Runner Setup.cmd`:** Stays open with `pause` so Windows users who double-click it in Explorer get guided setup instead of a flashing window.
- **Accurate keyring auth check in `doctor`:** Probes `colab usage` (with `stdin=DEVNULL`) so tokens stored in Windows Credential Manager / macOS Keychain / Linux Secret Service report `AUTH_STATE=signed_in` + live `BALANCE=`.
- **Friction-free UX guidelines** in `SKILL.md` and plain-English "Just Say It in Antigravity" table in `README.md`.

## [1.1.1] - 2026-12-30

### Added
- **`colab_login` MCP tool** in `mcp/server.py` (8 typed tools total) to launch Google Colab's official OAuth2 browser sign-in flow or verify existing auth.
- **Plugin-tab sign-in prompt:** Added `"Sign in to my Google Colab account"` as the #1 starter prompt in `plugin.json`.

## [1.1.0] - 2026-12-30

### Added
- **Typed MCP Server (`mcp_config.json` + `mcp/server.py`):** Zero-dependency stdio JSON-RPC 2.0 server exposing `colab_doctor`, `colab_usage`, `colab_sessions`, `colab_train`, `colab_upload`, `colab_download`, and `colab_cleanup`.
- **`train --out <dir>` Auto-Pull:** Runs training with `--keep`, automatically downloads `--artifact <remote>` outputs (default `/content/exports`) into `<dir>`, and guarantees `stop` cleanup in a `finally:` block.
- **Per-Repo Config (`.colab-runner.json`):** Automatic upward discovery for default `gpu`, `tpu`, `timeout`, `out`, `artifacts`, `retries`, and `high_mem` (see `examples/.colab-runner.example.json`).
- **Expanded Secret-Upload Guard:** Now inspects symlink targets, `--flag=<value>` attached paths (`--file=.env`), and `--env` secret keys/token prefixes (`ghp_`, `gho_`, `github_pat_`, `AIza`, `sk-`, `-----BEGIN`).
- **Transient Retry / Reconnect Helper:** Exponential backoff on transient failures (`429`, `503`, `rateLimitExceeded`, `ConnectionResetError`, timeouts) without retrying secret blocks or auth errors.

## [1.0.0] - 2026-12-30

### Added
- **Native-first Windows support** via `uv` + isolated Python 3.12 (`google-colab-cli`), with zero WSL required and an optional WSL2 fallback (`-ForceWsl`).
- **Ergonomic CLI shortcuts** on both Windows (`colab-runner.cmd`) and macOS/Linux (`colab-runner`):
  - `doctor` — reports backend, binary path, CLI version, auth state, and `PATH_READY`.
  - `login` — opens/verifies Google OAuth2 sign-in via `colab usage`.
  - `train <script>` — smart `colab run` preset defaulting to `--gpu T4 --timeout 0`.
  - `cleanup` — releases all active remote VMs (`colab stop --all`).
- **Built-in secret-upload guard** blocking `.env`, `*token*.json`, `*credentials*.json`, `*secret*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, and SSH private keys on `upload`, `run`, and `train` (exit code `2`).
- **Global CLI shim** installed into `~/.local/bin/` (and added idempotently to User `PATH` on Windows).
- **`examples/hello_gpu.py`** self-contained GPU smoke test.
- **Automated test suite** (`tests/test_plugin.py`) and **GitHub Actions CI** (`.github/workflows/ci.yml`) covering `windows-latest` and `ubuntu-latest` plus `shellcheck`.
