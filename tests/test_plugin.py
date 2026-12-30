"""Automated test suite for the colab-runner Antigravity plugin."""
from __future__ import annotations

import ast
import json
import platform
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_manifest() -> None:
    manifest_path = ROOT / "plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    for key in ("name", "displayName", "description", "logo", "suggestedPrompts"):
        assert key in data and data[key], f"Missing or empty manifest field: {key}"
    assert data["name"] == "colab-runner"
    assert isinstance(data["suggestedPrompts"], list) and 1 <= len(data["suggestedPrompts"]) <= 3
    logo = ROOT / data["logo"]
    assert logo.is_file(), f"Logo file missing: {logo}"
    print("PASS: test_manifest")


def test_repo_maturity_files() -> None:
    for rel in ("CHANGELOG.md", "CONTRIBUTING.md", "LICENSE", "README.md", "examples/hello_gpu.py"):
        assert (ROOT / rel).is_file(), f"Missing expected repository file: {rel}"
    ast.parse((ROOT / "examples" / "hello_gpu.py").read_text(encoding="utf-8"))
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
    ]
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
    print(f"PASS: test_secret_upload_guard ({len(blocked_cases)} cases)")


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
    test_doctor_and_stdio_capture()
    print("\nALL COLAB-RUNNER TESTS PASSED!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
