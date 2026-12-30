---
name: colab-runner
description: Run Python scripts and GPU/TPU training jobs headlessly on Google Colab from Antigravity using official google-colab-cli — with guided setup, explicit file auto-pull, .colab-runner.json defaults, defense-in-depth secret checks, and a dual-framing stdio MCP server. Use when checking Colab balance/sessions, running training scripts on T4/L4/G4/A100/H100 GPUs or V5E1/V6E1 TPUs, transferring files, or managing Colab VMs.
---

# Colab Runner

An opinionated Antigravity wrapper around Google's official [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli) (which also ships its own Antigravity plugin via `agy plugin install https://github.com/googlecolab/google-colab-cli`).

- **Platform note:** `colab-runner` prefers native `colab.exe` on Windows (and works natively on macOS/Linux), with an optional WSL2 fallback (`-ForceWsl`). Note that **Google still documents Windows as officially unsupported** even though `google-colab-cli 0.8.1` runs natively in practice.
- **Secret guard (defense-in-depth, not a sandbox):** Guards `upload`, `run`, `train`, `exec`, `install`, and `edit` against sensitive filenames (`.env`, `*token*.json`, `*credentials*.json`, `service-account*.json`, `client_secret*.json`, `*secret*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, SSH keys), symlinks resolving to them, sensitive `--env` keys/token prefixes, and `<= 2 MB` local files containing private keys / API tokens / service-account JSON. `colab_download` also restricts local writes to the current workspace directory.

## Mandatory 4-Step Flow

1. **Silent Doctor First:** Run `colab_doctor` (or `colab-runner doctor`) before asking the user to run setup commands or provisioning a GPU.
2. **Honest Terminal Sign-In:** If `AUTH_STATE` is not `signed_in`, explain that `google-colab-cli` requires pasting an OAuth code into an interactive TTY (MCP tools cannot accept pasted codes). Tell them to:
   - Open a **normal Terminal / PowerShell window** and run `colab-runner login`, **OR**
   - On Windows, double-click **`Colab Runner Setup.cmd`** inside `%USERPROFILE%\.local\bin` (stays open with `pause`).
   - **Never** tell users to double-click `colab.exe` or `colab-runner.cmd`.
3. **1-Sentence Preview & Safe Execution:** State what will run, the accelerator (`T4` default), the idle-output brake (`--timeout 600` seconds by default — note there is no hard dollar/credit spend cap), and that the VM stops automatically on success.
4. **Scoped Cleanup & Verification:** Prefer `colab_cleanup(session="...")` (only pass `all_sessions: true` if explicitly requested) and confirm **`Active assignments: 0`** when done.

## Ergonomic Shortcuts

| Shortcut | Behavior |
| :--- | :--- |
| `colab-runner setup` | Guided plain-English setup + interactive browser sign-in |
| `colab-runner doctor` | Reports `BACKEND`, `COLAB_BIN`, `Version:`, live `AUTH_STATE`, `BALANCE`, `PATH_READY` |
| `colab-runner login` | Runs `colab usage` interactively to complete Google's paste-the-code OAuth2 flow |
| `colab-runner train <script>` | Runs `colab run --gpu T4 --timeout 600` (`--retries 0` by default to avoid double-billing) |
| `colab-runner train --out <dir> --artifact <remote_file> <script>` | Runs with `--keep`, downloads each explicit remote **file** (directories are not supported by `colab download`), keeps the VM alive on download failure with recovery commands, and stops the VM only when all downloads succeed |
| `colab-runner cleanup` | Stops all sessions (`colab stop --all`) — prefer `colab stop -s <id>` when other sessions exist |

## Typed MCP Tools (`mcp_config.json`)

Dual-framing stdio server (supports both `Content-Length:` framed MCP and newline-delimited JSON-RPC):
- `colab_doctor` — status, live keyring auth check, balance, PATH check
- `colab_login` — checks auth; if signed out, returns interactive terminal instructions
- `colab_usage` / `colab_sessions` — inspect balance and active VMs
- `colab_train` — ephemeral/auto-pull training (`out` requires explicit `artifacts` file paths)
- `colab_upload` / `colab_download` — guarded upload and workspace-scoped download
- `colab_cleanup` — requires either `session` or explicit `all_sessions: true`
