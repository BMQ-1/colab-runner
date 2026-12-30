# Colab Runner Plugin Rules

- Prefer ephemeral `colab run` jobs (with `--timeout 0` or `flush=True` for long/quiet training runs) so remote GPUs are released automatically after execution.
- When using a stateful session (`colab new` or `colab run --keep`), always run `colab stop` (or confirm the user wants to keep it running) as soon as downloads and checks complete.
- Check `colab usage` before provisioning expensive accelerators (`A100`, `H100`) and default to `T4` unless more VRAM or compute is clearly required.
- Never read, print, commit, or upload OAuth2 tokens, `.env` files, API keys, or private credentials to a Colab VM, and never bypass the bridge secret-upload guard.
- Always route commands through `scripts/colab-bridge.ps1` (Windows — native-first with optional WSL2 fallback) or `scripts/colab-bridge.sh` (macOS/Linux).
