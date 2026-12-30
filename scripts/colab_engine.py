"""Zero-dependency Python core engine for colab-runner.

Provides:
- Per-repo config loading (.colab-runner.json)
- Defense-in-depth secret guard (filenames, symlinks, --flag=value, --env, and <=2MB file contents)
- Safe local download target check (prevents path traversal outside cwd)
- Transient-failure retry / backoff helper (used only on idempotent commands)
- `train --out <dir>` automatic artifact file download with failure-safe VM retention
- Cross-platform native-first backend resolution (optional WSL2 fallback on Windows)
"""
from __future__ import annotations

import json
import os
import platform
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Callable, Sequence

CONFIG_FILENAME = ".colab-runner.json"
DEFAULT_CONFIG: dict[str, Any] = {
    "gpu": "T4",
    "tpu": None,
    "timeout": 600,
    "out": None,
    "artifacts": [],
    "retries": 0,
    "high_mem": False,
}

GUARDED_COMMANDS = {"upload", "run", "train", "exec", "install", "edit"}
MAX_SCAN_BYTES = 2 * 1024 * 1024  # 2 MB

BLOCKED_LEAF_PATTERNS = [
    re.compile(r"^\.env(\..+)?$", re.IGNORECASE),
    re.compile(r"token.*\.json$", re.IGNORECASE),
    re.compile(r"credentials.*\.json$", re.IGNORECASE),
    re.compile(r"service[-_]?account.*\.json$", re.IGNORECASE),
    re.compile(r"client_secret.*\.json$", re.IGNORECASE),
    re.compile(r".*secret.*", re.IGNORECASE),
    re.compile(r"\.(pem|key|p12|pfx)$", re.IGNORECASE),
    re.compile(r"^id_(rsa|ed25519)(\.pub)?$", re.IGNORECASE),
]

BLOCKED_ENV_KEY_RE = re.compile(r"(secret|token|password|private_key|api_key)", re.IGNORECASE)
BLOCKED_VALUE_PREFIXES = ("ghp_", "gho_", "github_pat_", "AIza", "GOCSPX-", "sk-", "-----BEGIN")

BLOCKED_CONTENT_PATTERNS = [
    ("private key header", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_-]{30,}")),
    ("Google OAuth client secret", re.compile(r"GOCSPX-[0-9A-Za-z_-]{10,}")),
    ("GitHub token", re.compile(r"(ghp_|gho_)[0-9A-Za-z]{20,}")),
    ("GitHub fine-grained token", re.compile(r"github_pat_[0-9A-Za-z_]{20,}")),
    ("OpenAI-style API key", re.compile(r"sk-[0-9A-Za-z]{20,}")),
    ("service account JSON", re.compile(r'"type"\s*:\s*"service_account"')),
]

TRANSIENT_ERROR_MARKERS = (
    "429",
    "503",
    "rateLimitExceeded",
    "ConnectionResetError",
    "temporarily unavailable",
    "timed out",
    "disconnected",
)


class SecretGuardError(RuntimeError):
    """Raised when a command attempts to pass a potential secret or credential."""


def load_repo_config(cwd: str | Path | None = None) -> dict[str, Any]:
    """Walk upward from cwd to locate .colab-runner.json and merge with defaults."""
    start = Path(cwd or os.getcwd()).resolve()
    cfg = dict(DEFAULT_CONFIG)
    for directory in (start, *start.parents):
        candidate = directory / CONFIG_FILENAME
        if candidate.is_file():
            loaded = json.loads(candidate.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                for key in DEFAULT_CONFIG:
                    if key in loaded and loaded[key] is not None:
                        cfg[key] = loaded[key]
                cfg["_config_path"] = str(candidate)
            break
    return cfg


def _is_blocked_leaf(name: str) -> bool:
    if not name:
        return False
    if name.lower() == ".env.example":
        return False
    return any(pat.search(name) for pat in BLOCKED_LEAF_PATTERNS)


def _scan_file_contents(path: Path, cmd: str, raw: str) -> None:
    try:
        if not path.is_file():
            return
        if path.stat().st_size > MAX_SCAN_BYTES:
            return
        text = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return
    for label, pattern in BLOCKED_CONTENT_PATTERNS:
        if pattern.search(text):
            raise SecretGuardError(
                f"BLOCKED: File '{raw}' appears to contain a {label}; refusing 'colab {cmd}'."
            )


def _check_path_candidate(raw: str, cmd: str) -> None:
    if not raw or raw == "-":
        return
    leaf = os.path.basename(raw.replace("\\", "/"))
    if _is_blocked_leaf(leaf):
        raise SecretGuardError(
            f"BLOCKED: Refusing to pass potential secret/credential file to 'colab {cmd}': {raw}"
        )
    # Resolve symlink target and scan contents if the file exists locally
    try:
        p = Path(raw)
        if p.exists() or p.is_symlink():
            real_path = Path(os.path.realpath(str(p)))
            real_leaf = os.path.basename(str(real_path).replace("\\", "/"))
            if _is_blocked_leaf(real_leaf):
                raise SecretGuardError(
                    f"BLOCKED: Symlink '{raw}' resolves to protected file '{real_leaf}' for 'colab {cmd}'"
                )
            _scan_file_contents(real_path, cmd, raw)
    except SecretGuardError:
        raise
    except OSError:
        pass


def _check_env_assignment(assignment: str, cmd: str) -> None:
    if "=" not in assignment:
        return
    key, value = assignment.split("=", 1)
    if BLOCKED_ENV_KEY_RE.search(key.strip()):
        raise SecretGuardError(
            f"BLOCKED: Refusing to pass sensitive env var '{key.strip()}' to 'colab {cmd}'"
        )
    val_s = value.strip()
    if any(val_s.startswith(prefix) for prefix in BLOCKED_VALUE_PREFIXES):
        raise SecretGuardError(
            f"BLOCKED: Refusing to pass token-like value in env var '{key.strip()}' to 'colab {cmd}'"
        )


def assert_no_secrets(args: Sequence[str]) -> None:
    """Inspect command arguments and raise SecretGuardError if any secret is detected."""
    if not args:
        return

    cmd: str | None = None
    cmd_idx = -1
    for i, arg in enumerate(args):
        if not arg.startswith("-"):
            cmd = arg.lower()
            cmd_idx = i
            break

    if cmd not in GUARDED_COMMANDS:
        return

    i = cmd_idx + 1
    while i < len(args):
        arg = args[i]
        if arg == "--env" and i + 1 < len(args):
            _check_env_assignment(args[i + 1], cmd)
            i += 2
            continue
        if arg.startswith("--env="):
            _check_env_assignment(arg.split("=", 1)[1], cmd)
            i += 1
            continue
        if arg in ("-f", "--file", "-r", "--requirement") and i + 1 < len(args):
            _check_path_candidate(args[i + 1], cmd)
            i += 2
            continue
        if arg.startswith("-") and "=" in arg:
            _, val = arg.split("=", 1)
            _check_path_candidate(val, cmd)
            i += 1
            continue
        if not arg.startswith("-"):
            _check_path_candidate(arg, cmd)
        i += 1


def assert_safe_download_target(local_path: str | Path, base_dir: str | Path | None = None) -> Path:
    """Ensure MCP downloads write only inside the current working directory."""
    root = Path(base_dir or os.getcwd()).resolve()
    target = Path(local_path)
    resolved = target.resolve() if target.is_absolute() else (root / target).resolve()
    try:
        resolved.relative_to(root)
    except ValueError as exc:
        raise SecretGuardError(
            f"BLOCKED: Refusing to write downloaded file outside workspace '{root}': {local_path}"
        ) from exc
    return resolved


def find_colab_binary() -> str | None:
    found = shutil.which("colab")
    if found:
        return found
    home = Path.home()
    candidates = [
        home / ".local" / "bin" / ("colab.exe" if platform.system() == "Windows" else "colab"),
        home / ".local" / "bin" / "colab",
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def _is_transient_failure(returncode: int, stdout: str, stderr: str) -> bool:
    if returncode in (0, 2):
        return False
    combined = f"{stdout}\n{stderr}"
    if "auth" in combined.lower() and ("login" in combined.lower() or "credential" in combined.lower()):
        return False
    return any(marker.lower() in combined.lower() for marker in TRANSIENT_ERROR_MARKERS)


def run_with_retry(
    runner: Callable[[], subprocess.CompletedProcess[str]],
    retries: int = 2,
    backoff_base: float = 2.0,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> subprocess.CompletedProcess[str]:
    """Run a subprocess call with exponential backoff on transient failures only."""
    attempt = 0
    while True:
        result = runner()
        if attempt >= retries or not _is_transient_failure(result.returncode, result.stdout or "", result.stderr or ""):
            return result
        delay = backoff_base * (2**attempt)
        attempt += 1
        sleep_fn(delay)


def invoke_colab(
    args: Sequence[str],
    retries: int = 0,
    capture_output: bool = True,
) -> subprocess.CompletedProcess[str]:
    assert_no_secrets(args)
    binary = find_colab_binary()
    if not binary:
        raise FileNotFoundError(
            "colab CLI not found. Install with scripts/install.ps1 -InstallCli (Windows) or scripts/install.sh --install-cli (macOS/Linux)."
        )
    cmd = [binary, *args]

    def _exec() -> subprocess.CompletedProcess[str]:
        return subprocess.run(cmd, capture_output=capture_output, text=True)

    return run_with_retry(_exec, retries=retries)


def get_doctor_info() -> dict[str, Any]:
    binary = find_colab_binary()
    path_ready = shutil.which("colab") is not None
    info: dict[str, Any] = {
        "backend": "native" if binary else "missing",
        "colab_bin": binary,
        "version": None,
        "auth_state": "not_signed_in",
        "balance": None,
        "path_ready": path_ready,
    }
    if not binary:
        return info
    ver = subprocess.run([binary, "version"], capture_output=True, text=True)
    if ver.returncode == 0:
        info["version"] = ver.stdout.strip()
    # Probe live auth via `colab usage` with stdin closed so keyring-stored tokens
    # (Windows Credential Manager / macOS Keychain / Linux Secret Service) are detected accurately.
    try:
        usage = subprocess.run(
            [binary, "usage"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=10,
        )
        out = (usage.stdout or "") + "\n" + (usage.stderr or "")
        if usage.returncode == 0 and "Current balance:" in out:
            info["auth_state"] = "signed_in"
            m = re.search(r"Current balance:\s*([^\r\n]+)", out)
            if m:
                info["balance"] = m.group(1).strip()
            return info
    except Exception:
        pass
    # Fallback file check if offline or timed out
    config_dirs = [
        Path.home() / ".config" / "colab-cli",
        Path(os.environ.get("APPDATA", "")) / "colab-cli" if os.environ.get("APPDATA") else None,
        Path(os.environ.get("LOCALAPPDATA", "")) / "colab-cli" if os.environ.get("LOCALAPPDATA") else None,
    ]
    for d in config_dirs:
        if d and d.is_dir():
            for f in d.iterdir():
                if f.is_file() and re.search(r"(token|cred)", f.name, re.IGNORECASE):
                    info["auth_state"] = "configured"
                    return info
    if (Path.home() / ".colab-cli-token.json").is_file():
        info["auth_state"] = "configured"
    return info


def run_setup_wizard() -> int:
    print("=== Colab Runner Setup Wizard ===", flush=True)
    print("", flush=True)
    info = get_doctor_info()
    if info["backend"] == "missing":
        print("[ACTION NEEDED] google-colab-cli is not installed yet.", flush=True)
        print("  Run scripts/install.ps1 -InstallCli (Windows) or scripts/install.sh --install-cli (macOS/Linux).", flush=True)
        return 127

    print(f"[OK] Colab CLI found ({info['backend']}): {info['colab_bin']}", flush=True)
    if info["version"]:
        print(f"[OK] {info['version']}", flush=True)

    if info["auth_state"] == "signed_in":
        bal = f" (Balance: {info['balance']})" if info["balance"] else ""
        print(f"[OK] Signed in to Google Colab{bal}", flush=True)
    else:
        print("", flush=True)
        print("[STEP 2] Let's connect your Google Colab account (one-time browser sign-in).", flush=True)
        print("  Open the link below, click Allow, then paste the code Google gives you.", flush=True)
        print("", flush=True)
        rc = subprocess.run([info["colab_bin"], "usage"]).returncode
        if rc != 0:
            print("[ACTION NEEDED] Sign-in did not complete. Run `colab-runner setup` anytime to retry.", flush=True)
            return rc
        info = get_doctor_info()
        if info["auth_state"] == "signed_in":
            bal = f" (Balance: {info['balance']})" if info["balance"] else ""
            print(f"[OK] Connected to Google Colab{bal}", flush=True)

    print("", flush=True)
    if not info["path_ready"]:
        print("[NOTE] Open a new terminal window so `colab` and `colab-runner` are picked up on PATH.", flush=True)
    print("You're all set! In Antigravity chat, just say:", flush=True)
    print('  "Run a quick test on my Google Colab GPU"', flush=True)
    print("Colab Runner will automatically start a T4 GPU, run it, and stop the VM when done.", flush=True)
    return 0


def parse_train_args(argv: Sequence[str], cwd: str | Path | None = None) -> dict[str, Any]:
    cfg = load_repo_config(cwd)
    parsed: dict[str, Any] = {
        "script": None,
        "script_args": [],
        "gpu": cfg.get("gpu"),
        "tpu": cfg.get("tpu"),
        "timeout": cfg.get("timeout", 600),
        "out": cfg.get("out"),
        "artifacts": list(cfg.get("artifacts") or []),
        "retries": int(cfg.get("retries", 0)),
        "high_mem": bool(cfg.get("high_mem", False)),
        "keep": False,
        "env": [],
        "session": None,
    }
    i = 0
    seen_script = False
    while i < len(argv):
        a = argv[i]
        if seen_script:
            parsed["script_args"].append(a)
        elif a == "--gpu" and i + 1 < len(argv):
            parsed["gpu"] = argv[i + 1]; parsed["tpu"] = None; i += 1
        elif a.startswith("--gpu="):
            parsed["gpu"] = a.split("=", 1)[1]; parsed["tpu"] = None
        elif a == "--tpu" and i + 1 < len(argv):
            parsed["tpu"] = argv[i + 1]; parsed["gpu"] = None; i += 1
        elif a.startswith("--tpu="):
            parsed["tpu"] = a.split("=", 1)[1]; parsed["gpu"] = None
        elif a == "--timeout" and i + 1 < len(argv):
            parsed["timeout"] = argv[i + 1]; i += 1
        elif a.startswith("--timeout="):
            parsed["timeout"] = a.split("=", 1)[1]
        elif a == "--out" and i + 1 < len(argv):
            parsed["out"] = argv[i + 1]; i += 1
        elif a.startswith("--out="):
            parsed["out"] = a.split("=", 1)[1]
        elif a == "--artifact" and i + 1 < len(argv):
            parsed["artifacts"].append(argv[i + 1]); i += 1
        elif a.startswith("--artifact="):
            parsed["artifacts"].append(a.split("=", 1)[1])
        elif a == "--retries" and i + 1 < len(argv):
            parsed["retries"] = int(argv[i + 1]); i += 1
        elif a.startswith("--retries="):
            parsed["retries"] = int(a.split("=", 1)[1])
        elif a == "--session" and i + 1 < len(argv):
            parsed["session"] = argv[i + 1]; i += 1
        elif a.startswith("--session="):
            parsed["session"] = a.split("=", 1)[1]
        elif a == "--env" and i + 1 < len(argv):
            parsed["env"].append(argv[i + 1]); i += 1
        elif a.startswith("--env="):
            parsed["env"].append(a.split("=", 1)[1])
        elif a == "--high-mem":
            parsed["high_mem"] = True
        elif a == "--keep":
            parsed["keep"] = True
        elif not a.startswith("-"):
            parsed["script"] = a
            seen_script = True
        i += 1
    return parsed


def run_train(argv: Sequence[str], cwd: str | Path | None = None, capture_output: bool = False) -> dict[str, Any]:
    assert_no_secrets(["train", *argv])
    opts = parse_train_args(argv, cwd=cwd)
    if not opts["script"]:
        raise ValueError("Missing script path for `train`. Usage: colab-runner train <script.py> [--out <dir> --artifact <remote_file>]")

    use_autopull = bool(opts["out"])
    if use_autopull and not opts["artifacts"]:
        raise ValueError(
            "When using --out, specify one or more remote file paths via --artifact <remote_file> "
            "(google-colab-cli's `download` only supports individual files, not directories)."
        )

    run_args: list[str] = ["run"]
    session_id = opts["session"]
    if use_autopull and not session_id:
        session_id = f"cr-{int(time.time())}"
    if session_id:
        run_args += ["--session", session_id]
    if opts["tpu"]:
        run_args += ["--tpu", str(opts["tpu"])]
    elif opts["gpu"]:
        run_args += ["--gpu", str(opts["gpu"])]
    if opts["high_mem"]:
        run_args.append("--high-mem")
    run_args += ["--timeout", str(opts["timeout"])]
    for ev in opts["env"]:
        run_args += ["--env", ev]
    if use_autopull or opts["keep"]:
        run_args.append("--keep")
    run_args.append(opts["script"])
    run_args.extend(opts["script_args"])

    downloaded: list[str] = []
    failed_artifacts: list[dict[str, str]] = []
    keep_vm_on_exit = bool(opts["keep"])
    try:
        res = invoke_colab(run_args, retries=opts["retries"], capture_output=capture_output)
        if res.returncode != 0:
            return {
                "ok": False,
                "returncode": res.returncode,
                "stdout": res.stdout or "",
                "stderr": res.stderr or "",
                "session": session_id,
                "downloaded": downloaded,
                "failed_artifacts": failed_artifacts,
            }
        if use_autopull:
            out_dir = Path(opts["out"])
            out_dir.mkdir(parents=True, exist_ok=True)
            for remote in opts["artifacts"]:
                dest = out_dir / os.path.basename(remote.rstrip("/"))
                dl_args = ["download"]
                if session_id:
                    dl_args += ["-s", session_id]
                dl_args += [remote, str(dest)]
                dl_res = invoke_colab(dl_args, retries=max(2, opts["retries"]), capture_output=True)
                if dl_res.returncode == 0:
                    downloaded.append(str(dest))
                else:
                    err_txt = ((dl_res.stderr or "") + " " + (dl_res.stdout or "")).strip()
                    failed_artifacts.append({"remote": remote, "dest": str(dest), "error": err_txt})

            if failed_artifacts:
                keep_vm_on_exit = True
                recovery_lines = [
                    f"ERROR: Failed to download {len(failed_artifacts)} artifact(s); keeping session '{session_id}' alive so outputs are not lost.",
                ]
                for fa in failed_artifacts:
                    recovery_lines.append(f"  - {fa['remote']} -> {fa['dest']}: {fa['error']}")
                recovery_lines.append(f"Retry download: colab download -s {session_id} <remote_file> <local_file>")
                recovery_lines.append(f"When done:      colab stop -s {session_id}")
                msg = "\n".join(recovery_lines)
                if not capture_output:
                    print(msg, file=sys.stderr)
                return {
                    "ok": False,
                    "returncode": 1,
                    "stdout": res.stdout or "",
                    "stderr": msg,
                    "session": session_id,
                    "downloaded": downloaded,
                    "failed_artifacts": failed_artifacts,
                }
        return {
            "ok": True,
            "returncode": 0,
            "stdout": res.stdout or "",
            "stderr": res.stderr or "",
            "session": session_id,
            "downloaded": downloaded,
            "failed_artifacts": failed_artifacts,
        }
    finally:
        if use_autopull and session_id and not keep_vm_on_exit:
            try:
                invoke_colab(["stop", "-s", session_id], retries=1, capture_output=True)
            except Exception:
                pass


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("Usage: colab_engine.py <doctor|setup|train|...> [args...]", file=sys.stderr)
        return 1
    cmd = args[0].lower()
    rest = args[1:]
    try:
        if cmd in ("doctor", "--check"):
            info = get_doctor_info()
            print(f"BACKEND={info['backend']}")
            print(f"COLAB_BIN={info['colab_bin'] or 'missing'}")
            if info["version"]:
                print(info["version"])
            print(f"AUTH_STATE={info['auth_state']}")
            if info.get("balance"):
                print(f"BALANCE={info['balance']}")
            print(f"PATH_READY={'true' if info['path_ready'] else 'false'}")
            return 0 if info["backend"] != "missing" else 127
        if cmd == "setup":
            return run_setup_wizard()
        if cmd == "login":
            res = invoke_colab(["usage"], retries=0, capture_output=False)
            return int(res.returncode)
        if cmd == "cleanup":
            has_session = any(a in ("-s", "--session") or a.startswith("--session=") for a in rest)
            has_all = "--all" in rest
            if not has_session and not has_all:
                print(
                    "Refused unscoped cleanup: pass `-s <session>` to stop one VM, or `--all` to stop every session on your account.",
                    file=sys.stderr,
                )
                return 1
            res = invoke_colab(["stop", *rest], retries=0, capture_output=False)
            return int(res.returncode)
        if cmd == "train":
            outcome = run_train(rest, capture_output=False)
            return int(outcome["returncode"])
        idempotent = cmd in ("usage", "sessions", "status", "ls", "version", "download")
        res = invoke_colab(args, retries=2 if idempotent else 0, capture_output=False)
        return int(res.returncode)
    except SecretGuardError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    except (ValueError, FileNotFoundError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
