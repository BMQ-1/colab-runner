<p align="center">
  <img src="assets/logo.svg" width="96" height="96" alt="Colab Runner" />
</p>

<h1 align="center">Colab Runner</h1>

<p align="center">
  Run Python scripts, Jupyter notebooks, and GPU/TPU training jobs headlessly on your Google Colab account directly from <strong>Antigravity</strong>.<br/>
  <strong>100% native on Windows, macOS, and Linux</strong> — zero WSL required.
</p>

<p align="center">
  <a href="https://github.com/BMQ-1/colab-runner/actions/workflows/ci.yml">
    <img src="https://github.com/BMQ-1/colab-runner/actions/workflows/ci.yml/badge.svg" alt="CI" />
  </a>
  <a href="https://github.com/BMQ-1/colab-runner/releases/tag/v1.2.1">
    <img src="https://img.shields.io/github/v/release/BMQ-1/colab-runner?color=f59e0b" alt="Release" />
  </a>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" />
  </a>
  <img src="https://img.shields.io/badge/Platforms-Windows%20%7C%20macOS%20%7C%20Linux-0f172a" alt="Platforms" />
</p>

---

## Why Colab Runner?

- **Zero Browser Clicking:** Spin up a Colab `T4`, `L4`, `G4`, `A100`, `H100`, or TPU (`V5E1`, `V6E1`), train, stream logs, download weights, and release the VM — straight from chat or your terminal.
- **Native-First Windows Support:** Powered by the official [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli) via `uv` + isolated Python 3.12. No WSL required, native relative & absolute paths (`.\train.py`), and clean `stdin`/`stdout` piping.
- **Built-In Safety & Cost Guardrails:** Blocks accidental upload of `.env`, OAuth tokens, credentials, and private keys before calling the CLI, and defaults to ephemeral `T4` runs with `--timeout 0`.
- **Works Everywhere:** Ships with identical behavior on Windows (`colab-bridge.ps1`), macOS/Linux (`colab-bridge.sh`), and a global `colab-runner` CLI shim.

---

## How It Works

```mermaid
flowchart LR
  A["Antigravity / Terminal"] --> B["colab-runner shim"]
  B --> C{"Secret-Upload Guard"}
  C -- "Blocked (exit 2)" --> X["Stop & warn"]
  C -- "Clean" --> D["Native colab CLI<br/>(Windows / macOS / Linux)"]
  D --> E["Google Colab VM<br/>(T4 / L4 / G4 / A100 / H100 / TPU)"]
  E -- "Artifacts & logs" --> A
```

---

## Just Say It in Antigravity (No Commands to Memorize)

| What You Type in Chat | What Colab Runner Does Automatically |
| :--- | :--- |
| *"Sign in to my Google Colab account"* | Launches Google's official sign-in flow and confirms your balance |
| *"Check my Colab GPU balance"* | Reports remaining compute units and active VMs (`0` = nothing running) |
| *"Run a quick test on my Colab GPU"* | Runs `examples/hello_gpu.py` on a `T4`, shows GPU speed, and stops the VM |
| *"Train `train.py` on a T4 and save weights to `./data`"* | Trains, auto-downloads outputs to `./data`, and guarantees VM cleanup |
| *"Stop all my Colab VMs"* | Immediately releases every active remote session |

---

## Quick Start

### Windows (PowerShell — Native, No WSL Needed)

```powershell
# 1. Install plugin, global `colab-runner` shim, setup wizard, and native Windows colab.exe
powershell -ExecutionPolicy Bypass -File ".\scripts\install.ps1" -InstallCli

# 2. Run the guided setup wizard (or double-click `Colab Runner Setup.cmd` in %USERPROFILE%\.local\bin)
colab-runner setup

# 3. Try the safe 15-second GPU smoke test (auto-stops VM when done)
colab-runner train .\examples\hello_gpu.py
```

<details>
<summary><strong>Prefer WSL2 on Windows?</strong></summary>

```powershell
# Install google-colab-cli inside WSL2 instead of native Windows
powershell -ExecutionPolicy Bypass -File ".\scripts\install.ps1" -InstallCli -UseWsl

# Force WSL2 backend for any call
powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\.gemini\config\plugins\colab-runner\scripts\colab-bridge.ps1" -ForceWsl doctor
```

</details>

### macOS / Linux

```bash
# 1. Install plugin, global `colab-runner` shim, and google-colab-cli
./scripts/install.sh --install-cli

# 2. Verify backend, CLI version, auth state, and PATH
colab-runner doctor

# 3. One-time Google OAuth2 sign-in
colab-runner login

# 4. Run the included GPU smoke test
colab-runner train ./examples/hello_gpu.py
```

Then enable **Colab Runner** inside Antigravity (**Customizations → Plugins**).

---

## Command Reference

| Command | Equivalent | Description |
| :--- | :--- | :--- |
| `colab-runner setup` | guided wizard | Plain-English setup check + interactive sign-in if needed |
| `colab-runner doctor` | `-Check` / `--check` | Report backend (`native`/`wsl2`), CLI path, version, live auth state, balance, and `PATH_READY` |
| `colab-runner login` | `colab usage` | Trigger or verify Google OAuth2 sign-in |
| `colab-runner train <script>` | `run --gpu T4 --timeout 0` | Ephemeral training preset (auto-adds `T4` & `--timeout 0` unless overridden) |
| `colab-runner cleanup` | `colab stop --all` | Stop and release all active remote VMs |
| `colab-runner usage` / `sessions` | passthrough | Show compute-unit balance or list active sessions |
| `colab-runner new --gpu T4` | passthrough | Start a persistent session |
| `colab-runner drivemount /content/drive` | passthrough | Mount Google Drive inside the active session |
| `colab-runner upload <local> <remote>` | guarded passthrough | Upload a file (secret-upload guard enforced) |
| `colab-runner exec -f notebook.ipynb` | passthrough | Execute a notebook or script in the active session |
| `colab-runner download <remote> <local>` | passthrough | Download trained weights or artifacts |
| `colab-runner update` / `logout` | passthrough | Check for CLI updates or clear cached OAuth2 credentials |

---

## Built-In Secret Guard

Before invoking `colab upload`, `colab run`, or `colab train`, both bridge scripts inspect file arguments and refuse (exit code `2`, `BLOCKED:` on stderr) any filename matching:

- `.env` / `.env.*` (`.env.example` is allowed)
- `token*.json` / `credentials*.json`
- `*secret*`
- `*.pem`, `*.key`, `*.p12`, `*.pfx`
- `id_rsa`, `id_ed25519` (and `.pub`)

---

## Roadmap

- [x] **Typed MCP Server (`mcp_config.json`)** — exposes `colab_doctor`, `colab_login`, `colab_usage`, `colab_sessions`, `colab_train`, `colab_upload`, `colab_download`, and `colab_cleanup` as structured Antigravity tools.
- [x] **Artifact Auto-Pull on `train --out <dir>`** — automatically downloads exported weights/metrics into `<dir>` and tears down the VM in one command.
- [x] **Config File Support (`.colab-runner.json`)** — save per-repo defaults for GPU, timeout, artifacts, retries, and output directory (see [examples/.colab-runner.example.json](examples/.colab-runner.example.json)).
- [x] **Expanded Secret Guard** — inspects positional paths, symlink targets, `--env` keys/token prefixes, and flag-attached paths (`--file=.env`) across Python, PowerShell, and Bash.
- [x] **Retry / Reconnect Helper** — exponential backoff on transient Colab disconnects and rate limits (`429`, `503`, `ConnectionResetError`, timeouts).

---

## Repository Structure

```text
colab-runner/
├── .github/workflows/ci.yml   # Windows + Ubuntu tests + shellcheck
├── .gitattributes             # Consistent LF/CRLF line endings
├── plugin.json                # Antigravity plugin manifest
├── README.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE                    # MIT
├── assets/
│   └── logo.svg
├── examples/
│   └── hello_gpu.py           # Self-contained GPU smoke test
├── rules/
│   └── AGENTS.md              # Always-on cost & safety rules
├── mcp_config.json            # Typed Antigravity MCP server config
├── mcp/
│   └── server.py              # Zero-dependency stdio MCP server (8 tools)
├── scripts/
│   ├── colab_engine.py        # Config, secret guard, retries, train --out auto-pull
│   ├── colab-bridge.ps1       # Native-first Windows + WSL2 fallback
│   ├── colab-bridge.sh        # Native macOS / Linux runner
│   ├── install.ps1            # Windows installer + PATH shim
│   └── install.sh             # Unix installer + PATH shim
├── skills/
│   └── colab-runner/
│       └── SKILL.md
└── tests/
    └── test_plugin.py
```

---

## Contributing & Tests

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md). Run the automated suite anytime:

```bash
python tests/test_plugin.py
```

## License

[MIT](LICENSE)
