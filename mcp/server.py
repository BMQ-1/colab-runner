"""Minimal zero-dependency stdio MCP server for colab-runner.

Supports both Content-Length framed MCP stdio messages and newline-delimited JSON-RPC.
Exposes 8 typed tools backed by scripts/colab_engine.py:
- colab_doctor
- colab_login
- colab_usage
- colab_sessions
- colab_train
- colab_upload
- colab_download
- colab_cleanup
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PLUGIN_ROOT / "scripts"))

import colab_engine  # noqa: E402

PROTOCOL_VERSION = "2024-11-05"

TOOLS: list[dict[str, Any]] = [
    {
        "name": "colab_doctor",
        "description": "Check Colab CLI backend (native/wsl2), binary path, version, live auth state, balance, and PATH readiness.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "colab_login",
        "description": "Verify Google Colab sign-in status. Because google-colab-cli's OAuth flow requires pasting an authorization code into a TTY, if not signed in this tool returns exact terminal instructions (`colab-runner login` or `Colab Runner Setup.cmd`).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "colab_usage",
        "description": "Show Google Colab compute-unit balance and usage rate.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "colab_sessions",
        "description": "List all active Google Colab sessions.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "colab_train",
        "description": "Run a Python script on a fresh Colab GPU/TPU VM (defaults to T4 + --timeout 600). When `out` is set, `artifacts` must list one or more remote file paths; failed downloads keep the VM alive and return isError=true.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Local path to the Python script to run."},
                "gpu": {"type": "string", "description": "GPU variant: T4, L4, G4, A100, H100."},
                "tpu": {"type": "string", "description": "TPU variant: V5E1, V6E1."},
                "timeout": {"type": "number", "description": "Idle timeout seconds without output (default 600; 0 disables idle limit)."},
                "out": {"type": "string", "description": "Local directory to auto-pull exported artifact files into."},
                "artifacts": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Remote file paths (not directories) to download into `out`.",
                },
                "keep": {"type": "boolean", "description": "Keep the VM running after completion."},
                "high_mem": {"type": "boolean", "description": "Request high-RAM machine shape."},
                "retries": {"type": "integer", "description": "Retries for transient errors (default 0 for run/train)."},
                "env": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Non-secret KEY=VALUE environment variables.",
                },
            },
            "required": ["script"],
            "additionalProperties": False,
        },
    },
    {
        "name": "colab_upload",
        "description": "Upload a local file to an active Colab session (defense-in-depth filename + content secret guard enforced).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "local_path": {"type": "string"},
                "remote_path": {"type": "string"},
                "session": {"type": "string"},
            },
            "required": ["local_path", "remote_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "colab_download",
        "description": "Download a remote file from an active Colab session to a safe local path inside the current workspace.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "remote_path": {"type": "string"},
                "local_path": {"type": "string"},
                "session": {"type": "string"},
            },
            "required": ["remote_path", "local_path"],
            "additionalProperties": False,
        },
    },
    {
        "name": "colab_cleanup",
        "description": "Stop a specific Colab session (`session`) or explicitly stop ALL sessions (`all_sessions: true`). Refuses unscoped mass-stop.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "session": {"type": "string", "description": "Specific session ID/name to stop."},
                "all_sessions": {"type": "boolean", "description": "Must be explicitly true to stop every session on the account."},
            },
            "additionalProperties": False,
        },
    },
]


def _text_result(text: str, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        if name == "colab_doctor":
            return _text_result(json.dumps(colab_engine.get_doctor_info(), indent=2))
        if name == "colab_login":
            info = colab_engine.get_doctor_info()
            if info.get("auth_state") == "signed_in":
                bal = f" (Balance: {info['balance']})" if info.get("balance") else ""
                return _text_result(f"Already signed in to Google Colab{bal}.")
            return _text_result(
                "Interactive Google OAuth2 sign-in requires a real terminal because google-colab-cli prompts you to paste an authorization code.\n"
                "To sign in:\n"
                "  - Terminal / PowerShell: run `colab-runner login`\n"
                "  - Windows Explorer: double-click `Colab Runner Setup.cmd` in `%USERPROFILE%\\.local\\bin`",
                is_error=True,
            )
        if name == "colab_usage":
            res = colab_engine.invoke_colab(["usage"], retries=2, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_sessions":
            res = colab_engine.invoke_colab(["sessions"], retries=2, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_cleanup":
            session = args.get("session")
            all_sessions = bool(args.get("all_sessions", False))
            if session:
                cmd = ["stop", "-s", str(session)]
            elif all_sessions:
                cmd = ["stop", "--all"]
            else:
                return _text_result(
                    "Refused unscoped cleanup: pass either `session` (recommended) or `all_sessions: true` to stop every session on your account.",
                    is_error=True,
                )
            res = colab_engine.invoke_colab(cmd, retries=1, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip() or f"Stopped {'all sessions' if all_sessions else session}.", is_error=res.returncode != 0)
        if name == "colab_upload":
            cmd = ["upload"]
            if args.get("session"):
                cmd += ["-s", str(args["session"])]
            cmd += [str(args["local_path"]), str(args["remote_path"])]
            res = colab_engine.invoke_colab(cmd, retries=0, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_download":
            safe_dest = colab_engine.assert_safe_download_target(str(args["local_path"]))
            cmd = ["download"]
            if args.get("session"):
                cmd += ["-s", str(args["session"])]
            cmd += [str(args["remote_path"]), str(safe_dest)]
            res = colab_engine.invoke_colab(cmd, retries=2, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_train":
            argv: list[str] = []
            if args.get("gpu"):
                argv += ["--gpu", str(args["gpu"])]
            if args.get("tpu"):
                argv += ["--tpu", str(args["tpu"])]
            if args.get("timeout") is not None:
                argv += ["--timeout", str(args["timeout"])]
            if args.get("out"):
                argv += ["--out", str(args["out"])]
            for art in args.get("artifacts") or []:
                argv += ["--artifact", str(art)]
            if args.get("retries") is not None:
                argv += ["--retries", str(args["retries"])]
            if args.get("high_mem"):
                argv.append("--high-mem")
            if args.get("keep"):
                argv.append("--keep")
            for ev in args.get("env") or []:
                argv += ["--env", str(ev)]
            argv.append(str(args["script"]))
            outcome = colab_engine.run_train(argv, capture_output=True)
            return _text_result(json.dumps(outcome, indent=2), is_error=not outcome["ok"])
        return _text_result(f"Unknown tool: {name}", is_error=True)
    except colab_engine.SecretGuardError as exc:
        return _text_result(str(exc), is_error=True)
    except Exception as exc:
        return _text_result(f"ERROR: {exc}", is_error=True)


def _send(msg: dict[str, Any], framed: bool) -> None:
    body = json.dumps(msg).encode("utf-8")
    if framed:
        header = f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
        sys.stdout.buffer.write(header + body)
    else:
        sys.stdout.buffer.write(body + b"\n")
    sys.stdout.buffer.flush()


def _read_message() -> tuple[dict[str, Any] | None, bool]:
    """Read either a Content-Length framed JSON-RPC message or a newline JSON line."""
    while True:
        line_bytes = sys.stdin.buffer.readline()
        if not line_bytes:
            return None, False
        stripped = line_bytes.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(b"content-length:"):
            length = int(stripped.split(b":", 1)[1].strip())
            # Consume remaining headers until blank line
            while True:
                h = sys.stdin.buffer.readline()
                if not h or h in (b"\r\n", b"\n"):
                    break
            body = sys.stdin.buffer.read(length)
            return json.loads(body.decode("utf-8")), True
        return json.loads(stripped.decode("utf-8")), False


def main() -> int:
    while True:
        try:
            req, framed = _read_message()
        except (ValueError, json.JSONDecodeError):
            continue
        if req is None:
            break
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "colab-runner", "version": "1.3.1"},
                    },
                },
                framed,
            )
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {}}, framed)
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}, framed)
        elif method == "tools/call":
            name = str(params.get("name", ""))
            tool_args = params.get("arguments") or {}
            _send({"jsonrpc": "2.0", "id": req_id, "result": _call_tool(name, tool_args)}, framed)
        elif req_id is not None:
            _send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": f"Method not found: {method}"},
                },
                framed,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
