# Changelog

All notable changes to **colab-runner** are documented in this file.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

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
