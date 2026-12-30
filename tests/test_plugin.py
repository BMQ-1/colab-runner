"""Automated test suite for the colab-runner Antigravity plugin."""
from __future__ import annotations

import ast
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import colab_engine  # noqa: E402


def test_manifest() -> None:
    manifest_path = ROOT / "plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key in ("name", "displayName", "description", "logo", "suggestedPrompts"):
        assert key in data and data[key], f"Missing or empty manifest field: {key}"
    assert data["name"] == "colab-runner"
    assert isinstance(data["suggestedPrompts"], list) and 1 <= len(data["suggestedPrompts"]) <= 3
    assert (ROOT / data["logo"]).is_file(), f"Logo file missing: {data['logo']}"

    mcp_cfg = json.loads((ROOT / "mcp_config.json").read_text(encoding="utf-8"))
    assert "colab-runner" in mcp_cfg.get("mcpServers", {}), "Missing colab-runner MCP server entry"
    print("PASS: test_manifest")


def test_repo_maturity_files() -> None:
    for rel in (
        "CHANGELOG.md",
        "CONTRIBUTING.md",
        "LICENSE",
        "README.md",
        "examples/hello_gpu.py",
        "examples/.colab-runner.example.json",
        "scripts/colab_engine.py",
        "scripts/Colab Runner Setup.cmd",
        "mcp/server.py",
        "mcp_config.json",
    ):
        assert (ROOT / rel).is_file(), f"Missing expected repository file: {rel}"
    ast.parse((ROOT / "examples" / "hello_gpu.py").read_text(encoding="utf-8"))
    ast.parse((ROOT / "scripts" / "colab_engine.py").read_text(encoding="utf-8"))
    ast.parse((ROOT / "mcp" / "server.py").read_text(encoding="utf-8"))
    json.loads((ROOT / "examples" / ".colab-runner.example.json").read_text(encoding="utf-8"))
    print("PASS: test_repo_maturity_files")


def test_privacy_scan() -> None:
    bad_patterns = [
        r"C:\\Users\\",
        r"/home/[a-zA-Z0-9_-]+",
        r"@gmail\.com",
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    ]
    hits = []
    for p in ROOT.rglob("*"):
        if not p.is_file():
            continue
        if any(part in {".git", "__pycache__"} for part in p.parts):
            continue
        if p.resolve() == Path(__file__).resolve():
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        for pat in bad_patterns:
            if re.search(pat, text):
                hits.append((str(p.relative_to(ROOT)), pat))
    assert not hits, f"Privacy scan found disallowed patterns: {hits}"
    print("PASS: test_privacy_scan")


def test_secret_upload_guard() -> None:
    blocked_cases = [
        ["upload", ".env", "remote.env"],
        ["upload", "token.json", "remote.json"],
        ["upload", "credentials.json", "creds.json"],
        ["upload", "server.pem", "server.pem"],
        ["run", "my_secret_script.py"],
        ["train", ".env"],
        ["upload", "--file=.env", "remote.env"],
        ["train", "--env", "MY_API_KEY=demo", "script.py"],
        ["train", "--env=CUSTOM=ghp_1234567890", "script.py"],
    ]
    # Test Python engine guard
    for args in blocked_cases:
        try:
            colab_engine.assert_no_secrets(args)
            raise AssertionError(f"colab_engine failed to block {args}")
        except colab_engine.SecretGuardError:
            pass

    # Test symlink target resolution (gracefully skip if OS denies symlink privilege)
    with tempfile.TemporaryDirectory() as td:
        real_env = Path(td) / ".env"
        real_env.write_text("DUMMY=1", encoding="utf-8")
        link_path = Path(td) / "innocent.txt"
        try:
            os.symlink(real_env, link_path)
            try:
                colab_engine.assert_no_secrets(["upload", str(link_path), "remote.txt"])
                raise AssertionError("colab_engine failed to block symlink to .env")
            except colab_engine.SecretGuardError:
                pass
        except OSError:
            pass

    # Test shell / PowerShell bridge guard
    if platform.system() == "Windows":
        ps = shutil.which("powershell") or "powershell"
        bridge = str(ROOT / "scripts" / "colab-bridge.ps1")
        for args in blocked_cases:
            res = subprocess.run(
                [ps, "-ExecutionPolicy", "Bypass", "-File", bridge, *args],
                capture_output=True,
                text=True,
            )
            assert res.returncode == 2, f"Expected exit 2 for {args}, got {res.returncode} (stderr={res.stderr})"
            assert "BLOCKED" in res.stderr, f"Expected BLOCKED message for {args}, got stderr={res.stderr!r}"
    else:
        bridge = str(ROOT / "scripts" / "colab-bridge.sh")
        for args in blocked_cases:
            res = subprocess.run(["bash", bridge, *args], capture_output=True, text=True)
            assert res.returncode == 2, f"Expected exit 2 for {args}, got {res.returncode} (stderr={res.stderr})"
            assert "BLOCKED" in res.stderr, f"Expected BLOCKED message for {args}, got stderr={res.stderr!r}"
    print(f"PASS: test_secret_upload_guard ({len(blocked_cases)} cases + symlink check)")


def test_repo_config_and_retry() -> None:
    with tempfile.TemporaryDirectory() as td:
        cfg_file = Path(td) / ".colab-runner.json"
        cfg_file.write_text(json.dumps({"gpu": "L4", "out": "./models", "retries": 3}), encoding="utf-8")
        sub = Path(td) / "nested"
        sub.mkdir()
        parsed = colab_engine.parse_train_args(["train.py"], cwd=sub)
        assert parsed["gpu"] == "L4" and parsed["out"] == "./models" and parsed["retries"] == 3
        overridden = colab_engine.parse_train_args(["--gpu", "A100", "train.py"], cwd=sub)
        assert overridden["gpu"] == "A100"

    # Retry succeeds after transient 503
    attempts = {"n": 0}
    def flaky() -> subprocess.CompletedProcess[str]:
        attempts["n"] += 1
        if attempts["n"] < 3:
            return subprocess.CompletedProcess([], 1, "", "HTTP 503 temporarily unavailable")
        return subprocess.CompletedProcess([], 0, "OK", "")

    res = colab_engine.run_with_retry(flaky, retries=3, backoff_base=0.0, sleep_fn=lambda _: None)
    assert res.returncode == 0 and attempts["n"] == 3

    # Retry NEVER repeats exit code 2 (secret block)
    blocked_attempts = {"n": 0}
    def blocked() -> subprocess.CompletedProcess[str]:
        blocked_attempts["n"] += 1
        return subprocess.CompletedProcess([], 2, "", "BLOCKED")

    res2 = colab_engine.run_with_retry(blocked, retries=3, backoff_base=0.0, sleep_fn=lambda _: None)
    assert res2.returncode == 2 and blocked_attempts["n"] == 1
    print("PASS: test_repo_config_and_retry")


def test_mcp_server_stdio() -> None:
    server = str(ROOT / "mcp" / "server.py")
    requests = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "colab_upload", "arguments": {"local_path": ".env", "remote_path": "remote.env"}},
        },
    ]
    payload = "\n".join(json.dumps(r) for r in requests) + "\n"
    proc = subprocess.run([sys.executable, server], input=payload, capture_output=True, text=True)
    assert proc.returncode == 0, f"MCP server exited {proc.returncode}: {proc.stderr}"
    responses = [json.loads(line) for line in proc.stdout.splitlines() if line.strip()]
    by_id = {r["id"]: r for r in responses if "id" in r}
    assert by_id[1]["result"]["serverInfo"]["name"] == "colab-runner"
    tool_names = {t["name"] for t in by_id[2]["result"]["tools"]}
    expected = {
        "colab_doctor",
        "colab_login",
        "colab_usage",
        "colab_sessions",
        "colab_train",
        "colab_upload",
        "colab_download",
        "colab_cleanup",
    }
    assert expected.issubset(tool_names), f"Missing MCP tools: {expected - tool_names}"
    assert by_id[3]["result"]["isError"] is True
    assert "BLOCKED" in by_id[3]["result"]["content"][0]["text"]
    print(f"PASS: test_mcp_server_stdio ({len(tool_names)} tools + secret guard OK)")


def test_doctor_and_stdio_capture() -> None:
    if platform.system() != "Windows":
        print("SKIP: test_doctor_and_stdio_capture (non-Windows CI runner without colab)")
        return
    native_colab = Path.home() / ".local" / "bin" / "colab.exe"
    if not shutil.which("colab") and not native_colab.exists():
        print("SKIP: test_doctor_and_stdio_capture (colab.exe not installed)")
        return
    ps = shutil.which("powershell") or "powershell"
    bridge = str(ROOT / "scripts" / "colab-bridge.ps1")

    chk = subprocess.run(
        [ps, "-ExecutionPolicy", "Bypass", "-File", bridge, "doctor"],
        capture_output=True,
        text=True,
    )
    assert chk.returncode == 0, f"doctor failed ({chk.returncode}): {chk.stderr}"
    for token in ("BACKEND=native", "COLAB_BIN=", "Version:", "AUTH_STATE=", "PATH_READY="):
        assert token in chk.stdout, f"Expected {token!r} in stdout, got: {chk.stdout!r}"

    ver = subprocess.run(
        [ps, "-ExecutionPolicy", "Bypass", "-File", bridge, "version"],
        capture_output=True,
        text=True,
    )
    assert ver.returncode == 0, f"version failed ({ver.returncode}): {ver.stderr}"
    assert "Version:" in ver.stdout, f"Expected stdout capture of Version:, got: {ver.stdout!r}"
    print("PASS: test_doctor_and_stdio_capture (BACKEND=native, PATH_READY, stdout capture OK)")


def main() -> int:
    test_manifest()
    test_repo_maturity_files()
    test_privacy_scan()
    test_secret_upload_guard()
    test_repo_config_and_retry()
    test_mcp_server_stdio()
    test_doctor_and_stdio_capture()
    print("\nALL COLAB-RUNNER TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
