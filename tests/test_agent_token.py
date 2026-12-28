"""agent_token.py 시험. 키체인은 가짜 ``security``, GitHub API는 로컬 가짜 서버다.

키는 시험마다 openssl로 새로 만든 것이다. 실제 키와 키체인은 건드리지 않는다.
"""

from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/agent_token.py"

FAKE_SECURITY = """#!/usr/bin/env python3
import json, os, sys
store = os.environ["FAKE_KEYCHAIN"]
items = json.load(open(store)) if os.path.exists(store) else {}
a = sys.argv[1:]
with open(store + ".argv", "a") as f:
    f.write(json.dumps(a) + "\\n")
if a == ["-i"]:
    for line in sys.stdin:
        w = line.split()
        if w[:1] == ["add-generic-password"]:
            items[w[w.index("-s") + 1]] = w[w.index("-w") + 1]
    json.dump(items, open(store, "w"))
    sys.exit(0)
if a[:1] == ["find-generic-password"]:
    name = a[a.index("-s") + 1]
    if name not in items:
        sys.exit(44)
    print(items[name])
    sys.exit(0)
sys.exit(2)
"""

TOKEN = "ghs_fake-installation-token"


@pytest.fixture
def key(tmp_path: Path) -> Path:
    """시험용 RSA 키 파일."""
    path = tmp_path / "agent.private-key.pem"
    subprocess.run(
        ["openssl", "genrsa", "-out", str(path), "2048"],
        check=True,
        capture_output=True,
    )
    return path


@pytest.fixture
def api() -> Iterator[tuple[str, list[dict]]]:
    """가짜 GitHub API: 설치 목록과 설치 토큰. (주소, 받은 요청)."""
    seen: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def reply(self, data: object) -> None:
            seen.append(
                {
                    "method": self.command,
                    "path": self.path,
                    "auth": self.headers.get("Authorization", ""),
                }
            )
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            self.reply(
                [
                    {"id": 1, "account": {"login": "someone"}},
                    {"id": 7, "account": {"login": "CleverAIFox"}},
                ]
            )

        def do_POST(self) -> None:
            self.reply({"token": TOKEN})

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}", seen
    server.shutdown()


def run(
    tmp: Path, *args: str, api_url: str = "http://127.0.0.1:9"
) -> subprocess.CompletedProcess[str]:
    """가짜 키체인으로 스크립트를 돌린다."""
    tool = tmp / "bin/security"
    tool.parent.mkdir(exist_ok=True)
    tool.write_text(FAKE_SECURITY, "utf-8")
    tool.chmod(0o755)
    env = {
        **os.environ,
        "AIND_SECURITY": str(tool),
        "FAKE_KEYCHAIN": str(tmp / "keychain.json"),
        "AIND_GITHUB_API": api_url,
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], env=env, capture_output=True, text=True
    )


def test_store_puts_key_in_keychain_and_removes_file(tmp_path: Path, key: Path) -> None:
    """키는 키체인에 base64로 들어가고, 다시 읽어 맞으면 파일을 지운다."""
    data = key.read_bytes()
    res = run(tmp_path, "store", str(key))
    assert res.returncode == 0, res.stderr
    assert not key.exists()
    items = json.loads((tmp_path / "keychain.json").read_text("utf-8"))
    assert base64.b64decode(items["cleverfox-agent-private-key"]) == data
    # 값은 출력에도, security의 명령줄 인자에도 없다.
    line = items["cleverfox-agent-private-key"]
    assert line not in res.stdout + res.stderr
    assert line not in (tmp_path / "keychain.json.argv").read_text("utf-8")
    assert "PRIVATE KEY" not in res.stdout + res.stderr


def test_store_refuses_other_files_and_keeps_them(tmp_path: Path) -> None:
    """비공개 키가 아니면 넣지 않고 파일을 지우지 않는다."""
    other = tmp_path / "notes.txt"
    other.write_text("hello\n", "utf-8")
    res = run(tmp_path, "store", str(other))
    assert res.returncode == 1
    assert other.exists()
    assert "지우지 않았다" in res.stderr


def test_jwt_is_signed_with_the_key(tmp_path: Path, key: Path) -> None:
    """JWT 서명이 키의 공개 키로 검증되고, 발급자는 App ID다."""
    sys.path.insert(0, str(ROOT / "template/scripts"))
    import agent_token as at

    token = at.jwt(key.read_bytes(), now=1000)
    head, body, sig = token.split(".")

    def pad(x: str) -> bytes:
        return base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))

    assert json.loads(pad(body)) == {"iat": 940, "exp": 1540, "iss": at.APP_ID}
    pub = tmp_path / "pub.pem"
    subprocess.run(
        ["openssl", "rsa", "-in", str(key), "-pubout", "-out", str(pub)],
        check=True,
        capture_output=True,
    )
    (tmp_path / "msg").write_bytes(f"{head}.{body}".encode())
    (tmp_path / "sig").write_bytes(pad(sig))
    verify = subprocess.run(
        ["openssl", "dgst", "-sha256", "-verify", str(pub), "-signature"]
        + [str(tmp_path / "sig"), str(tmp_path / "msg")],
        capture_output=True,
        text=True,
    )
    assert verify.returncode == 0, verify.stdout + verify.stderr


def test_run_passes_token_only_to_the_command(
    tmp_path: Path, key: Path, api: tuple[str, list[dict]]
) -> None:
    """run은 주인 계정 설치의 토큰을 GH_TOKEN으로 넘기고, 토큰을 출력하지 않는다."""
    url, seen = api
    assert run(tmp_path, "store", str(key)).returncode == 0
    probe = (
        "import os; e = os.environ; "
        "print(len(e['GH_TOKEN']), e['GITHUB_TOKEN'] == e['GH_TOKEN'], "
        "e['GIT_AUTHOR_NAME'], e['GIT_COMMITTER_EMAIL'])"
    )
    res = run(tmp_path, "run", sys.executable, "-c", probe, api_url=url)
    assert res.returncode == 0, res.stderr
    # 커밋도 사용자 계정이 아니라 App 계정 이름으로 남는다.
    assert res.stdout.split() == [
        str(len(TOKEN)),
        "True",
        "cleverfox-agent[bot]",
        "374241119+cleverfox-agent[bot]@users.noreply.github.com",
    ]
    assert TOKEN not in res.stdout + res.stderr
    assert [(r["method"], r["path"]) for r in seen] == [
        ("GET", "/app/installations"),
        ("POST", "/app/installations/7/access_tokens"),
    ]
    assert all(r["auth"].startswith("Bearer ey") for r in seen)


def test_missing_key_says_how_to_store(tmp_path: Path) -> None:
    """키체인에 키가 없으면 넣는 명령을 알려 주고 1로 끝난다."""
    res = run(tmp_path, "check")
    assert res.returncode == 1
    assert "just agent-key" in res.stderr


def test_recipes_exist() -> None:
    """just agent-key, agent-check, agent가 스크립트를 부른다."""
    justfile = (ROOT / "justfile").read_text("utf-8")
    tpl = (ROOT / "template/justfile.jinja").read_text("utf-8")
    for prefix, text in (("template/scripts", justfile), ("scripts", tpl)):
        assert f"\nagent-key path:\n    python3 {prefix}/agent_token.py store" in text
        assert f"\nagent-check:\n    python3 {prefix}/agent_token.py check\n" in text
        assert f"\nagent *cmd:\n    python3 {prefix}/agent_token.py run" in text
    assert not (ROOT / "scripts/agent_token.py").exists()


def test_env_shows_step5_settings_without_secrets(tmp_path: Path) -> None:
    """env는 5단계의 Claude Code 설정 값만 보인다. 키체인과 GitHub는 부르지 않는다."""
    env = {**os.environ, "HOME": str(tmp_path), "AIND_SECURITY": "/nonexistent"}
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "env"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
    )
    assert r.returncode == 0, r.stderr
    got = json.loads(r.stdout)["env"]
    assert got["AIND_AGENT_ACCOUNT"] == "app"
    assert got["GH_CONFIG_DIR"] == f"{tmp_path}/.config/aind/agent-gh"
    helper = "credential.https://github.com.helper"
    assert [got[f"GIT_CONFIG_KEY_{i}"] for i in (0, 1)] == [helper, helper]
    # 빈 값이 앞의 도우미(osxkeychain 등)를 지우고 gh만 남긴다.
    assert [got[f"GIT_CONFIG_VALUE_{i}"] for i in (0, 1)] == [
        "",
        "!gh auth git-credential",
    ]
    assert got["GIT_CONFIG_COUNT"] == "2"
    assert not any("TOKEN" in k for k in got)
