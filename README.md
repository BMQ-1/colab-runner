# Colab Runner — Antigravity Plugin

[![CI](https://github.com/BMQ-1/colab-runner/actions/workflows/ci.yml/badge.svg)](https://github.com/BMQ-1/colab-runner/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-amber.svg)](LICENSE)

Run Python scripts, Jupyter notebooks, and GPU/TPU training jobs **headlessly on your Google Colab account** directly from Antigravity — powered by the official [`google-colab-cli`](https://github.com/googlecolab/google-colab-cli).

**100% Native Cross-Platform — zero WSL required on Windows!**
- **Windows:** Prefers native `colab.exe` (via `uv` + isolated Python 3.12), with an optional automatic **WSL2 fallback** (`-ForceWsl` to override).
- **macOS / Linux:** Native runner (`scripts/colab-bridge.sh`).

## Features

- **Ergonomic CLI (`colab-runner`):** Clean shortcuts for `doctor`, `login`, `train`, and `cleanup`, plus full passthrough to every `colab` command.
- **Native-First Windows Support:** Instant startup, native relative & absolute paths (`.\train.py`), and full `stdin`/`stdout` piping (`repl`, `exec`, `ssh`, PowerShell output capture).
- **Built-In Secret-Upload Guard:** Blocks passing `.env`, `*token*.json`, `*credentials*.json`, `*secret*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, or SSH private keys to `upload`, `run`, or `train` (exit code `2`).
- **One-Command GPU/TPU Jobs:** Supports `T4`, `L4`, `G4`, `A100`, `H100` GPUs and `V5E1`, `V6E1` TPUs, plus `--high-mem`, `--env KEY=VALUE`, `--keep`, and `--timeout 0`.
- **Cost & Safety Rules:** Always-on plugin rules remind the agent to default to `T4`, check `usage` before `A100`/`H100`, and always release manual sessions.
- **Automated Tests & GitHub Actions CI:** Cross-platform test suite (`windows-latest` + `ubuntu-latest`) and `shellcheck`.

## Quick Start

### Windows (PowerShell — Native, No WSL Needed)

```powershell
# 1. Install plugin, global `colab-runner` shim, and native Windows colab.exe
powershell -ExecutionPolicy Bypass -File ".\scripts\install.ps1" -InstallCli

# 2. Verify backend, version, auth state, and PATH (open a new terminal first)
colab-runner doctor

# 3. One-time OAuth2 sign-in
colab-runner login

# 4. Run the included GPU smoke test (auto-uses T4 + --timeout 0 and releases VM)
colab-runner train .\examples\hello_gpu.py
```

*(Prefer WSL2? Pass `-UseWsl` with `install.ps1 -InstallCli -UseWsl`, or `-ForceWsl` to `colab-bridge.ps1`.)*

### macOS / Linux

```bash
# 1. Install plugin, global `colab-runner` shim, and google-colab-cli
./scripts/install.sh --install-cli

# 2. Verify backend, version, auth state, and PATH
colab-runner doctor

# 3. One-time OAuth2 sign-in
colab-runner login

# 4. Run the included GPU smoke test
colab-runner train ./examples/hello_gpu.py
```

Then enable **Colab Runner** inside Antigravity (**Customizations → Plugins**).

## Command Reference

| Command | Description |
| :--- | :--- |
| `colab-runner doctor` | Report backend (`native`/`wsl2`), CLI path, version, auth state, and `PATH_READY` |
| `colab-runner login` | Trigger or verify Google OAuth2 sign-in (`colab usage`) |
| `colab-runner train <script>` | Run script on a fresh `T4` VM with `--timeout 0` and release automatically |
| `colab-runner cleanup` | Stop and release all active remote VMs (`colab stop --all`) |
| `colab-runner usage` / `sessions` | Show compute-unit balance or list active sessions |
| `colab-runner new --gpu T4` | Start a persistent session |
| `colab-runner drivemount /content/drive` | Mount Google Drive inside the active session |
| `colab-runner upload <local> <remote>` | Upload a file (secret-upload guard enforced) |
| `colab-runner exec -f notebook.ipynb` | Execute a notebook/script inside the active session |
| `colab-runner download <remote> <local>` | Download trained weights/artifacts from the session |
| `colab-runner update` / `logout` | Check for CLI updates or clear cached OAuth2 credentials |

## Repository Structure

```text
colab-runner/
├── .github/workflows/ci.yml
├── plugin.json
├── README.md
├── CHANGELOG.md
├── CONTRIBUTING.md
├── LICENSE
├── assets/
│   └── logo.svg
├── examples/
│   └── hello_gpu.py
├── rules/
│   └── AGENTS.md
├── scripts/
│   ├── colab-bridge.ps1
│   ├── colab-bridge.sh
│   ├── install.ps1
│   └── install.sh
├── skills/
│   └── colab-runner/
│       └── SKILL.md
└── tests/
    └── test_plugin.py
```

## Contributing & Tests

See [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md). Run the suite anytime with:

```bash
python tests/test_plugin.py
```

## Security & Privacy

- OAuth2 authentication is managed entirely by `google-colab-cli` in your local environment.
- Both bridge scripts block accidental secret uploads before calling the CLI.
- No hardcoded paths, user names, emails, or credentials exist anywhere in this repository.

## License

[MIT](LICENSE)
