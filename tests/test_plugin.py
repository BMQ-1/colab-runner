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
    ex_cfg = json.loads((ROOT / "examples" / ".colab-runner.example.json").read_text(encoding="utf-8"))
    assert ex_cfg["timeout"] == 600 and ex_cfg["retries"] == 0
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
        ["upload", "service-account.json", "sa.json"],
        ["upload", "server.pem", "server.pem"],
        ["exec", "-f", ".env"],
        ["exec", "-f=.env"],
        ["install", "-r", ".env"],
        ["run", "my_secret_script.py"],
        ["train", ".env"],
        ["upload", "--file=.env", "remote.env"],
        ["train", "--env", "MY_API_KEY=demo", "script.py"],
        ["train", "--env=CUSTOM=ghp_1234567890", "script.py"],
        ["train", "--env=KEY=GOCSPX-1234567890", "script.py"],
    ]
    for args in blocked_cases:
        try:
            colab_engine.assert_no_secrets(args)
            raise AssertionError(f"colab_engine failed to block {args}")
        except colab_engine.SecretGuardError:
            pass

    # Content scanning inside an innocent-looking .py file
    with tempfile.TemporaryDirectory() as td:
        innocent = Path(td) / "train.py"
        fake_key = "AIza" + ("0" * 35)
        innocent.write_text(f'KEY = "{fake_key}"\nprint("hi")\n', encoding="utf-8")
        try:
            colab_engine.assert_no_secrets(["run", str(innocent)])
            raise AssertionError("colab_engine failed to block file containing API key content")
        except colab_engine.SecretGuardError:
            pass

        # Verify CLI bridge ALSO enforces file-content scan (via colab_engine.py routing)
        if platform.system() == "Windows" and (Path.home() / ".local" / "bin" / "colab.exe").exists():
            ps = shutil.which("powershell") or "powershell"
            bridge = str(ROOT / "scripts" / "colab-bridge.ps1")
            cli_scan = subprocess.run(
                [ps, "-ExecutionPolicy", "Bypass", "-File", bridge, "upload", str(innocent), "remote.py"],
                capture_output=True,
                text=True,
            )
            assert cli_scan.returncode == 2 and "BLOCKED" in cli_scan.stderr, (
                f"Expected CLI bridge to block API key file content, got rc={cli_scan.returncode}, stderr={cli_scan.stderr!r}"
            )
            unscoped = subprocess.run(
                [ps, "-ExecutionPolicy", "Bypass", "-File", bridge, "cleanup"],
                capture_output=True,
                text=True,
            )
            assert unscoped.returncode != 0 and "unscoped" in unscoped.stderr.lower(), (
                f"Expected unscoped cleanup refusal, got rc={unscoped.returncode}, stderr={unscoped.stderr!r}"
            )
            # Regression: ensure PowerShell never intercepts --out as -OutVariable/-OutBuffer
            missing_art = subprocess.run(
                [ps, "-ExecutionPolicy", "Bypass", "-File", bridge, "train", "--out", "./tmp_out", "script.py"],
                capture_output=True,
                text=True,
            )
            assert missing_art.returncode == 1 and "--artifact" in missing_art.stderr, (
                f"Expected --artifact validation from colab_engine, got rc={missing_art.returncode}, stderr={missing_art.stderr!r}"
            )

        # Download path traversal guard
        try:
            colab_engine.assert_safe_download_target("../../outside.txt", base_dir=td)
            raise AssertionError("assert_safe_download_target allowed path traversal")
        except colab_engine.SecretGuardError:
            pass

        # Symlink target check (skip if OS denies symlink privilege)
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

    # Shell / PowerShell bridge guard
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
    print(f"PASS: test_secret_upload_guard ({len(blocked_cases)} cases + content + traversal + symlink)")


def test_repo_config_train_validation_and_retry() -> None:
    with tempfile.TemporaryDirectory() as td:
        cfg_file = Path(td) / ".colab-runner.json"
        cfg_file.write_text(json.dumps({"gpu": "L4", "out": "./models", "retries": 1}), encoding="utf-8")
        sub = Path(td) / "nested"
        sub.mkdir()
        parsed = colab_engine.parse_train_args(["train.py"], cwd=sub)
        assert parsed["gpu"] == "L4" and parsed["out"] == "./models" and parsed["timeout"] == 600 and parsed["retries"] == 1
        overridden = colab_engine.parse_train_args(["--gpu", "A100", "--timeout", "120", "train.py"], cwd=sub)
        assert overridden["gpu"] == "A100" and overridden["timeout"] == "120"

        # --out without --artifact MUST fail fast before allocating any VM
        try:
            colab_engine.run_train(["--out", "./out", "train.py"], cwd=sub)
            raise AssertionError("run_train should require --artifact when --out is set")
        except ValueError as exc:
            assert "--artifact" in str(exc)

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
    print("PASS: test_repo_config_train_validation_and_retry")


def test_mcp_server_stdio_and_framing() -> None:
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
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "colab_download", "arguments": {"remote_path": "/content/a.pt", "local_path": "../../outside.pt"}},
        },
        {
            "jsonrpc": "2.0",
            "id": 5,
            "method": "tools/call",
            "params": {"name": "colab_cleanup", "arguments": {}},
        },
    ]
    # 1) Newline-delimited mode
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
    assert by_id[3]["result"]["isError"] is True and "BLOCKED" in by_id[3]["result"]["content"][0]["text"]
    assert by_id[4]["result"]["isError"] is True and "BLOCKED" in by_id[4]["result"]["content"][0]["text"]
    assert by_id[5]["result"]["isError"] is True and "unscoped" in by_id[5]["result"]["content"][0]["text"].lower()

    # 2) Content-Length framed mode
    init_body = json.dumps({"jsonrpc": "2.0", "id": 10, "method": "initialize", "params": {"protocolVersion": "2024-11-05"}}).encode("utf-8")
    framed_in = f"Content-Length: {len(init_body)}\r\n\r\n".encode("ascii") + init_body
    fproc = subprocess.run([sys.executable, server], input=framed_in, capture_output=True)
    assert fproc.returncode == 0, f"Framed MCP failed: {fproc.stderr}"
    assert fproc.stdout.startswith(b"Content-Length: "), f"Expected Content-Length response header, got: {fproc.stdout[:80]!r}"
    header, body = fproc.stdout.split(b"\r\n\r\n", 1)
    parsed_framed = json.loads(body.decode("utf-8"))
    assert parsed_framed["id"] == 10 and parsed_framed["result"]["serverInfo"]["version"] == "1.3.1"
    print(f"PASS: test_mcp_server_stdio_and_framing ({len(tool_names)} tools, framed + newline OK)")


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
    test_repo_config_train_validation_and_retry()
    test_mcp_server_stdio_and_framing()
    test_doctor_and_stdio_capture()
    print("\nALL COLAB-RUNNER TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
