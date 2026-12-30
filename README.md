<p align="center">
  <img src="assets/logo.svg" width="96" height="96" alt="Colab Runner" />
</p>

<h1 align="center">Colab Runner</h1>

<p align="center">
  An opinionated Antigravity wrapper around Google's official <a href="https://github.com/googlecolab/google-colab-cli"><code>google-colab-cli</code></a>.<br/>
  Guided setup, explicit artifact auto-pull, defense-in-depth secret checks, and a dual-framing stdio MCP server.
</p>

<p align="center">
  <a href="https://github.com/BMQ-1/colab-runner/actions/workflows/ci.yml">
    <img src="https://github.com/BMQ-1/colab-runner/actions/workflows/ci.yml/badge.svg" alt="CI" />
  </a>
  <a href="https://github.com/BMQ-1/colab-runner/releases/tag/v1.3.0">
    <img src="https://img.shields.io/github/v/release/BMQ-1/colab-runner?color=f59e0b" alt="Release" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" />
  </a>
  <img src="https://img.shields.io/badge/Platforms-Windows%20(unoff.)%20%7C%20macOS%20%7C%20Linux-0f172a" alt="Platforms" />
</p>

---

## Relationship to Official `google-colab-cli`

Google ships the official CLI and its own Antigravity plugin:
```bash
agy plugin install https://github.com/googlecolab/google-colab-cli
```
**`colab-runner`** wraps `google-colab-cli` to add:
- A guided **`colab-runner setup`** wizard + double-clickable **`Colab Runner Setup.cmd`** on Windows (stays open with `pause`).
- **`colab-runner train --out <dir> --artifact <remote_file>`** — downloads explicit remote files and **keeps the VM alive with recovery commands if a download fails** (so trained weights are never silently lost).
- **`.colab-runner.json`** per-repo defaults (`gpu`, `tpu`, `timeout`, `out`, `artifacts`, `retries`, `high_mem`).
- **Defense-in-depth secret checks** (filenames, symlinks, `--env` keys/prefixes, and `<= 2 MB` file content scan) plus workspace-scoped MCP downloads.
- **Scoped cleanup** (`colab_cleanup` refuses unscoped mass-stop unless `all_sessions: true` is passed).
- **Dual-framing stdio MCP server** (supports both `Content-Length:` headers and newline JSON-RPC).

> **Windows Support Note:** `colab-runner` prefers native `colab.exe` (via `uv` + isolated Python 3.12) and falls back to WSL2 (`-ForceWsl`). Note that **Google still documents Windows as officially unsupported**, even though `google-colab-cli 0.8.1` runs natively in practice.

---

## Quick Start

### Windows (PowerShell)

```powershell
# 1. Install plugin, global `colab-runner` shim, setup wizard, and google-colab-cli
powershell -ExecutionPolicy Bypass -File ".\scripts\install.ps1" -InstallCli

# 2. Run the guided setup wizard in a real terminal (or double-click `Colab Runner Setup.cmd` in %USERPROFILE%\.local\bin)
colab-runner setup

# 3. Run the 15-second GPU smoke test (uses T4 + --timeout 600 idle brake)
colab-runner train .\examples\hello_gpu.py
```

<details>
<summary><strong>Prefer WSL2 on Windows?</strong></summary>

```powershell
powershell -ExecutionPolicy Bypass -File ".\scripts\install.ps1" -InstallCli -UseWsl
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.gemini\config\plugins\colab-runner\scripts\colab-bridge.ps1" -ForceWsl doctor
```

</details>

### macOS / Linux

```bash
./scripts/install.sh --install-cli
colab-runner setup
colab-runner train ./examples/hello_gpu.py
```

> **Interactive OAuth Sign-In:** `google-colab-cli` uses a paste-the-code OAuth2 flow that requires an interactive terminal. Always run **`colab-runner login`** (or **`Colab Runner Setup.cmd`**) in a real terminal window — MCP `colab_login` checks auth status and returns these instructions rather than hanging.

---

## Command Reference

| Command | Behavior |
| :--- | :--- |
| `colab-runner setup` | Plain-English setup check + interactive terminal sign-in |
| `colab-runner doctor` | Reports `BACKEND`, `COLAB_BIN`, `Version:`, live `AUTH_STATE`, `BALANCE`, `PATH_READY` |
| `colab-runner login` | Runs `colab usage` interactively to complete Google's paste-the-code OAuth flow |
| `colab-runner train <script>` | Runs `colab run --gpu T4 --timeout 600` (`--retries 0` by default to prevent double-billing) |
| `colab-runner train --out <dir> --artifact <file> <script>` | Downloads explicit remote **files** (`colab download` rejects directories); keeps VM alive on download error |
| `colab-runner usage` / `sessions` | Check compute-unit balance or active VMs |
| `colab-runner cleanup` | Stops all sessions (`colab stop --all`) — prefer `colab stop -s <id>` if other sessions exist |

---

## Limitations & Honest Safety Notes

- **Secret guard is defense-in-depth, not a sandbox:** It blocks common secret filenames (`upload`, `run`, `train`, `exec`, `install`, `edit`), symlink targets, sensitive `--env` names/prefixes, and `<= 2 MB` local files matching known key/token patterns. It cannot stop obfuscated or dynamically generated secrets.
- **`--timeout 600` is an idle-output brake, not a spend cap:** It stops jobs silent for 10 minutes (`0` disables it). Colab billing/quotas remain governed by your Google account.
- **Single-script `colab run`:** Multi-file projects and notebooks should use a stateful session (`new` → `upload` → `exec` → `download` → `stop -s <id>`).
- **CI vs. Live GPU testing:** GitHub Actions verifies manifests, framing, secret guards, and failure safety without a live Google account. Run `colab-runner train examples/hello_gpu.py` locally to verify end-to-end GPU execution.

---

## Running Tests

```bash
python tests/test_plugin.py
```

## License

[MIT](LICENSE)
