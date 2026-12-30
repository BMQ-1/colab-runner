---
name: colab-runner
description: Run Python scripts, notebooks, and GPU/TPU training jobs headlessly on Google Colab from Antigravity using google-colab-cli — 100% native on Windows, macOS, and Linux (with optional WSL2 fallback) and built-in secret-upload protection. Use when the user wants to check Colab GPU quota/sessions, run a training script on a Colab T4/L4/G4/A100/H100 GPU or V5E1/V6E1 TPU, upload/download artifacts, mount Google Drive inside a Colab session, or manage remote Colab runtimes.
---

# Colab Runner

Run headless Google Colab workloads (scripts, notebooks, GPU/TPU training, Drive-mounted jobs) directly from Antigravity via the official `google-colab-cli` — **no WSL required on Windows**.

- **Global CLI shim:** `colab-runner` (installed into `~/.local/bin/`).
- **Direct script paths:**
  - Windows: `%USERPROFILE%\.gemini\config\plugins\colab-runner\scripts\colab-bridge.ps1` (prefers native `colab.exe`, optional WSL2 fallback with `-ForceWsl`).
  - macOS / Linux: `~/.gemini/config/plugins/colab-runner/scripts/colab-bridge.sh`.

Both scripts enforce a **built-in secret-upload guard** blocking `.env`, `*token*.json`, `*credentials*.json`, `*secret*`, `*.pem`, `*.key`, `*.p12`, `*.pfx`, and SSH private keys on `upload`, `run`, and `train` (exits with code `2`).

## Ergonomic Shortcuts (Recommended)

| Shortcut | Equivalent | Purpose |
| :--- | :--- | :--- |
| `colab-runner setup` | guided wizard | Checks install, launches Google sign-in if needed, and prints balance + next step |
| `colab-runner doctor` | `-Check` / `--check` | Reports `BACKEND`, `COLAB_BIN`, `Version:`, `AUTH_STATE`, `BALANCE`, `PATH_READY` |
| `colab-runner login` | `usage` | Triggers/verifies Google OAuth2 sign-in |
| `colab-runner train <script> [args]` | `run --gpu T4 --timeout 0 <script>` | Smart training preset (auto-adds `--gpu T4` & `--timeout 0` unless overridden) |
| `colab-runner cleanup` | `stop --all` | Releases all active remote VMs immediately |

## Mandatory 4-Step Flow (Always Follow)

1. **Silent Doctor First:** Run `colab_doctor` (or `colab-runner doctor`) before asking the user to run anything. Never guess whether the CLI or sign-in is ready.
2. **Friction-Free Sign-In (2 Easy Options):** If `AUTH_STATE` is not `signed_in`:
   - **Option A — Let me do it:** Offer to run `colab_login` (or `colab-runner login`) right here so they just click Allow in their browser.
   - **Option B — Do it yourself:** Tell them to open a **normal Terminal / PowerShell window** and type:
     ```powershell
     colab-runner login
     ```
     *(On Windows, they can also double-click **`Colab Runner Setup.cmd`** inside `%USERPROFILE%\.local\bin`, which stays open with `pause`.)*
   - **Never** tell users to double-click `colab.exe` or `colab-runner.cmd` — command-line tools flash and close immediately with no arguments.
3. **1-Sentence Plain-English Preview & Safe Execution:** Before provisioning any GPU/TPU, explain in one calm sentence what will run, which accelerator (`T4` default), and that the VM will automatically stop when done. Use `colab-runner train` (adds `--gpu T4 --timeout 0` automatically) or `colab_train`.
4. **Confirm Cleanup (`Active Colab VMs: 0`):** After every training or stateful session, verify no VMs remain running and explicitly confirm **`Active Colab VMs: 0`** so the user never worries about wasted compute units.

## Convenient Options to Offer Users

- **Self-service terminal login:** `colab-runner login` in any normal Terminal / PowerShell window.
- **Double-clickable Windows wizard:** `Colab Runner Setup.cmd` (in `%USERPROFILE%\.local\bin`).
- **Safe 15-second first test:** `colab-runner train examples/hello_gpu.py` (great for first-time or nervous users).
- **Repeat-project defaults:** Add a `.colab-runner.json` (from `examples/.colab-runner.example.json`) so they don't have to repeat `--gpu`, `--out`, or `--artifact`.
- **Emergency stop button:** `colab-runner cleanup` immediately stops every active Colab VM.

## Step 1 — Preflight Check

Always run `doctor` before provisioning a GPU VM:

```powershell
colab-runner doctor
```

- If `colab` is missing: run `scripts/install.ps1 -InstallCli` (Windows native via `uv` + isolated Python 3.12) or `scripts/install.sh --install-cli` (macOS/Linux).
- If `AUTH_STATE=not_signed_in`: ask the user to run `colab-runner login` once in their terminal to approve Google's OAuth2 sign-in. Never ask for or print OAuth tokens.

## Step 2 — Run Your Workload

### A. Ephemeral GPU Training (Recommended Default)
Spins up a fresh VM, runs the script with `--timeout 0` (preventing the 30s silent-output kill), streams output, and **automatically releases the VM**:

```powershell
colab-runner train .\train.py
colab-runner train --out .\exports --artifact /content/exports/weights.json .\train.py   # auto-pull + cleanup!
colab-runner train --gpu L4 --keep .\train.py                                           # keep alive, then `colab-runner cleanup`
```

Place an optional `.colab-runner.json` in your repo root (see `examples/.colab-runner.example.json`) to set default `gpu`, `timeout`, `out`, `artifacts`, and `retries`.

### C. Typed MCP Tools (`mcp_config.json`)
When enabled as an MCP server, prefer the typed tools directly: `colab_doctor`, `colab_login`, `colab_usage`, `colab_sessions`, `colab_train`, `colab_upload`, `colab_download`, and `colab_cleanup`.

### B. Stateful Multi-Step Session (Upload → Exec → Download → Cleanup)
1. **Check balance & sessions:** `colab-runner usage` · `colab-runner sessions`
2. **Start a session:** `colab-runner new --gpu T4` (confirm with user before `A100`/`H100`)
3. **Optional — Drive or packages:** `colab-runner drivemount /content/drive` · `colab-runner install torch numpy matplotlib`
4. **Upload & run:** `colab-runner upload ./train.py train.py` · `colab-runner exec -f ./notebook.ipynb`
5. **Download outputs:** `colab-runner download /content/model_weights.json ./data/model_weights.json`
6. **Release VM:** `colab-runner cleanup` (or `colab-runner stop`)

## Supported Accelerators & Useful Flags

- **GPUs:** `T4` (default), `L4`, `G4`, `A100`, `H100`
- **TPUs:** `V5E1`, `V6E1`
- **Flags:** `--timeout 0` (disable 30s silent-output timeout), `--keep`, `--high-mem`, `--env KEY=VALUE`

## Safety & Cost Guardrails

- Prefer `colab-runner train` (ephemeral + `--timeout 0`) or always run `colab-runner cleanup` after stateful work.
- Check `colab-runner usage` before requesting `A100`/`H100`.
- Never bypass the secret-upload guard or upload `.env` files, API tokens, or private keys to a Colab VM.
- Verify downloaded artifacts locally before committing or installing them into a project.
