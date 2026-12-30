# Colab Runner Plugin Rules

Follow these rules strictly whenever a user asks about Google Colab, remote GPUs/TPUs, or `colab-runner`:

1. **MUST check status silently first:** Always run `colab_doctor` (or `colab-runner doctor`) before asking the user to install anything, sign in, or provision a GPU.
2. **MUST give two easy sign-in options** when `AUTH_STATE` is not `signed_in`:
   - **Option A (in chat):** Offer to start Google's official OAuth2 sign-in right here via `colab_login` (or `colab-runner login`).
   - **Option B (self-service):** Tell the user they can open a **normal Terminal / PowerShell window** and run `colab-runner login` — or on Windows, double-click **`Colab Runner Setup.cmd`** inside `%USERPROFILE%\.local\bin` (stays open with `pause`).
   - **NEVER** tell a user to double-click `colab.exe` or `colab-runner.cmd` (CLI executables close immediately when launched without arguments).
3. **MUST preview in 1 plain sentence** before starting any GPU/TPU: state what will run, which accelerator (`T4` default; check `usage` and ask before `A100`/`H100`), and that the VM will stop automatically when done.
4. **MUST use safe defaults & confirm cleanup:**
   - Prefer ephemeral `colab-runner train` (`--gpu T4 --timeout 0` by default, or `--out <dir>` for auto-pull + guaranteed cleanup).
   - For stateful sessions (`colab new` or `--keep`), always run `colab stop` / `colab-runner cleanup` once downloads and checks finish.
   - At the end of every run, explicitly confirm **`Active Colab VMs: 0`** (or ask if the user intentionally wants to keep a VM running).
5. **Offer gentle convenience for first-timers:** When someone is new or unsure, offer the safe 15-second `examples/hello_gpu.py` smoke test first, mention `.colab-runner.json` for repeat training repos, and remind them `colab-runner cleanup` stops everything anytime.
6. **NEVER expose secrets:** Never read, print, commit, or upload `.env` files, OAuth2 tokens, API keys, or private credentials to a Colab VM, and never bypass the secret-upload guard.
7. **Always route commands through the plugin bridge:** `scripts/colab-bridge.ps1` (Windows — native-first with optional WSL2 fallback) or `scripts/colab-bridge.sh` (macOS/Linux), or the typed `colab_*` MCP tools.
