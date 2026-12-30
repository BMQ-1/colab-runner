"""Minimal zero-dependency stdio MCP server for colab-runner.

Exposes 7 typed tools backed by scripts/colab_engine.py:
- colab_doctor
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
        "description": "Check Colab CLI backend (native/wsl2), binary path, version, auth state, and PATH readiness.",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "colab_login",
        "description": "Launch Google Colab's official OAuth2 browser sign-in flow (or verify existing sign-in and show compute-unit balance).",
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
        "description": "Run a Python script on a fresh Colab GPU/TPU VM (defaults to T4 + --timeout 0), optionally auto-downloading artifacts to `out`, and automatically stopping the VM.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "script": {"type": "string", "description": "Local path to the Python script to run."},
                "gpu": {"type": "string", "description": "GPU variant: T4, L4, G4, A100, H100."},
                "tpu": {"type": "string", "description": "TPU variant: V5E1, V6E1."},
                "timeout": {"type": "number", "description": "Idle timeout seconds (0 for no limit)."},
                "out": {"type": "string", "description": "Local directory to auto-pull exported artifacts into."},
                "artifacts": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Remote file/dir paths to download into `out`.",
                },
                "keep": {"type": "boolean", "description": "Keep the VM running after completion."},
                "high_mem": {"type": "boolean", "description": "Request high-RAM machine shape."},
                "retries": {"type": "integer", "description": "Retries for transient network/rate-limit errors."},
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
        "description": "Upload a local file to an active Colab session (protected by secret-upload guard).",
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
        "description": "Download a file from an active Colab session to a local path.",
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
        "description": "Stop and release all active Google Colab sessions (`colab stop --all`).",
        "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
]


def _text_result(text: str, is_error: bool = False) -> dict[str, Any]:
    return {"content": [{"type": "text", "text": text}], "isError": is_error}


def _call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        if name == "colab_doctor":
            return _text_result(json.dumps(colab_engine.get_doctor_info(), indent=2))
        if name == "colab_login":
            res = colab_engine.invoke_colab(["usage"], retries=0, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_usage":
            res = colab_engine.invoke_colab(["usage"], retries=2, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_sessions":
            res = colab_engine.invoke_colab(["sessions"], retries=2, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_cleanup":
            res = colab_engine.invoke_colab(["stop", "--all"], retries=1, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip() or "Stopped all active sessions.", is_error=res.returncode != 0)
        if name == "colab_upload":
            cmd = ["upload"]
            if args.get("session"):
                cmd += ["-s", str(args["session"])]
            cmd += [str(args["local_path"]), str(args["remote_path"])]
            res = colab_engine.invoke_colab(cmd, retries=2, capture_output=True)
            out = (res.stdout or "") + (res.stderr or "")
            return _text_result(out.strip(), is_error=res.returncode != 0)
        if name == "colab_download":
            cmd = ["download"]
            if args.get("session"):
                cmd += ["-s", str(args["session"])]
            cmd += [str(args["remote_path"]), str(args["local_path"])]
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


def _send(msg: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "colab-runner", "version": "1.2.0"},
                },
            })
        elif method == "notifications/initialized":
            continue
        elif method == "ping":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {}})
        elif method == "tools/list":
            _send({"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
        elif method == "tools/call":
            name = str(params.get("name", ""))
            tool_args = params.get("arguments") or {}
            _send({"jsonrpc": "2.0", "id": req_id, "result": _call_tool(name, tool_args)})
        elif req_id is not None:
            _send({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32601, "message": f"Method not found: {method}"},
            })
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
