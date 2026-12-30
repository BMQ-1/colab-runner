# Colab Runner Plugin Rules

Follow these rules strictly whenever a user asks about Google Colab, remote GPUs/TPUs, or `colab-runner`:

1. **MUST check status silently first:** Always run `colab_doctor` (or `colab-runner doctor`) before asking the user to install anything, sign in, or provision a GPU.
2. **MUST give honest terminal sign-in instructions** when `AUTH_STATE` is not `signed_in`:
   - `google-colab-cli` uses a paste-the-code OAuth2 flow that requires an interactive TTY — **never** pretend an MCP chat tool can complete the browser paste step.
   - Tell the user to open a **normal Terminal / PowerShell window** and run `colab-runner login` — or on Windows, double-click **`Colab Runner Setup.cmd`** inside `%USERPROFILE%\.local\bin` (stays open with `pause`).
   - **NEVER** tell a user to double-click `colab.exe` or `colab-runner.cmd` (CLI executables close immediately when launched without arguments).
3. **MUST preview in 1 plain sentence** before starting any GPU/TPU: state what will run, which accelerator (`T4` default; check `usage` and ask before `A100`/`H100`), the default `600s` idle-output timeout (note it is an idle brake, not a spend cap), and that the VM stops automatically on success.
4. **MUST use safe defaults & scoped cleanup:**
   - Default to ephemeral `colab-runner train` (`--gpu T4 --timeout 600`, `--retries 0` so billed jobs are never blindly re-spawned).
   - When using `--out <dir>`, **always** pass explicit remote file paths with `--artifact <remote_file>` (never directories). If a download fails, the VM is intentionally kept alive so weights are not lost — recover and stop only that session with `colab stop -s <id>`.
   - Prefer scoped `colab_cleanup(session="...")` over `all_sessions: true` so unrelated sessions on the user's account are never killed accidentally.
   - At the end of every run, explicitly report active sessions (`Active assignments: 0` when none remain).
5. **NEVER expose secrets:** Treat the built-in secret guard as a defense-in-depth safety net (not a sandbox). Never read, print, commit, or upload `.env` files, service account JSONs, OAuth2 tokens, API keys, or private credentials to a Colab VM, and never bypass the guard.
6. **Always route commands through the plugin bridge or typed `colab_*` MCP tools:** `scripts/colab-bridge.ps1` (Windows — native-first with optional WSL2 fallback) or `scripts/colab-bridge.sh` (macOS/Linux).
