# Contributing to Colab Runner

Thanks for helping make **colab-runner** better!

## Local Setup

1. Clone the repository.
2. Install the plugin locally:
   - **Windows:** `powershell -ExecutionPolicy Bypass -File ".\scripts\install.ps1" -InstallCli`
   - **macOS / Linux:** `./scripts/install.sh --install-cli`
3. Verify everything works:
   ```bash
   colab-runner doctor
   ```

## Running Tests

Always run the automated test suite before opening a pull request:

```bash
python tests/test_plugin.py
```

On macOS/Linux (or WSL), also lint shell scripts if `shellcheck` is installed:

```bash
shellcheck scripts/*.sh
```

## Privacy & Security Guidelines

- **Never commit** hardcoded machine-specific home directories, personal emails, `.env` files, or OAuth tokens.
- Keep both `scripts/colab-bridge.ps1` and `scripts/colab-bridge.sh` in sync whenever adding shortcuts or security guards.
- Preserve exit code `2` and the `BLOCKED:` stderr prefix for the secret-upload guard.

## Pull Request Checklist

- [ ] Changes tested on Windows and/or Unix.
- [ ] `python tests/test_plugin.py` passes cleanly.
- [ ] `README.md` / `SKILL.md` / `CHANGELOG.md` updated if CLI behavior changed.
