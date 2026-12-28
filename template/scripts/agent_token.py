#!/usr/bin/env python3
"""에이전트 App(CleverFox-Agent)의 키를 키체인에 두고, 설치 토큰으로 명령을 돌린다.

    python3 scripts/agent_token.py store <키 파일>  # 키체인에 넣고 파일을 지운다
    python3 scripts/agent_token.py check           # 토큰을 만들 수 있는지(값은 안 보임)
    python3 scripts/agent_token.py run <명령...>    # 설치 토큰을 GH_TOKEN으로 넘겨 실행
    python3 scripts/agent_token.py env             # 5단계의 Claude Code env(보기만)

키 값과 토큰은 화면, 파일, 명령줄 인자에 남기지 않는다(ADR-0014, ADR-0017).

- 키는 base64 한 줄로 바꿔 키체인 항목 ``KEY_SERVICE``에 둔다. ``security -i``에 표준
  입력으로 넘기므로 프로세스 목록에 보이지 않는다.
- 토큰을 만들 때 키는 파이프로 ``openssl``에 넘겨 JWT에 서명한다. 임시 파일은
  쓰지 않는다.
- 설치 토큰은 명령 하나를 돌리는 동안만 환경 변수 ``GH_TOKEN``, ``GITHUB_TOKEN``에 둔다.
  git의 자격 증명 도우미 ``gh auth git-credential``도 이 값을 쓰므로 ``git push``도 App
  이름으로 올라간다. 커밋 작성자와 커미터도 App 계정(``BOT_NAME``)으로 둔다.

템플릿의 모든 저장소에 있다(aind#112 5단계 준비). 켜기 전에는 ``just agent``로 부를 때만
쓰인다. 키는 기기 하나에 한 번 넣으면 저장소마다 같은 키체인 항목을 쓴다.

키체인 명령은 환경 변수 AIND_SECURITY로, GitHub API 주소는 AIND_GITHUB_API로 바꿀 수
있다(시험용). 표준 라이브러리와 macOS의 ``security``, ``openssl``만 쓴다.
"""

from __future__ import annotations

import base64
import getpass
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

APP_ID = "6416964"  # CleverFox-Agent(사용자 등록 2026-12-27). 비밀값이 아니다.
OWNER = "CleverAIFox"  # 설치된 계정
KEY_SERVICE = "cleverfox-agent-private-key"
# run으로 만든 커밋의 작성자. 사용자 계정의 커밋으로 보이지 않게 한다(ADR-0017).
# GitHub의 봇 noreply 주소 형식: <사용자 id>+<로그인>@users.noreply.github.com.
BOT_NAME = "cleverfox-agent[bot]"
BOT_EMAIL = "374241119+cleverfox-agent[bot]@users.noreply.github.com"
API = os.environ.get("AIND_GITHUB_API", "https://api.github.com")


# 에이전트 계정 바꾸기(#112 5단계)의 Claude Code 사용자 설정 env.
# 사용자 토큰이 든 gh 설정 대신 빈 폴더를 보게 하고, git 자격 증명 도우미를
# gh 하나로 둔다(빈 값이 앞의 도우미를 지운다).
# AIND_AGENT_ACCOUNT=app은 guard.py의 켠 뒤 검사를 켠다. 값에 비밀은 없다.
AGENT_GH_DIR = "~/.config/aind/agent-gh"
HELPER_KEY = "credential.https://github.com.helper"


def agent_env(home: str | None = None) -> dict[str, str]:
    """5단계에 Claude Code 설정(``env``)에 넣을 값."""
    gh_dir = AGENT_GH_DIR.replace("~", home or str(Path.home()), 1)
    return {
        "AIND_AGENT_ACCOUNT": "app",
        "GH_CONFIG_DIR": gh_dir,
        "GIT_CONFIG_COUNT": "2",
        "GIT_CONFIG_KEY_0": HELPER_KEY,
        "GIT_CONFIG_VALUE_0": "",
        "GIT_CONFIG_KEY_1": HELPER_KEY,
        "GIT_CONFIG_VALUE_1": "!gh auth git-credential",
    }


class Failed(Exception):
    """사람에게 보여 줄 실패. 키 값은 담지 않는다."""


def security() -> str:
    """키체인 명령. 없으면 Failed."""
    tool = os.environ.get("AIND_SECURITY") or shutil.which("security")
    if not tool:
        raise Failed("키체인 명령(security)이 없다. macOS에서 실행한다.")
    return tool


def looks_like_key(data: bytes) -> bool:
    """PEM 비공개 키 모양인가."""
    text = data.decode("ascii", errors="replace")
    return "-----BEGIN" in text and "PRIVATE KEY-----" in text


def read_key() -> bytes:
    """키체인의 키(PEM). 없으면 Failed."""
    res = subprocess.run(
        [security(), "find-generic-password", "-s", KEY_SERVICE, "-w"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if res.returncode != 0:
        raise Failed(
            f"키체인에 {KEY_SERVICE}가 없다. just agent-key <키 파일>로 넣는다."
        )
    try:
        return base64.b64decode(res.stdout.strip(), validate=True)
    except ValueError as e:
        raise Failed(f"키체인의 {KEY_SERVICE}가 base64가 아니다.") from e


def store(path: Path) -> None:
    """키 파일을 키체인에 넣고, 다시 읽어 같으면 파일을 지운다."""
    try:
        data = path.read_bytes()
    except OSError as e:
        raise Failed(f"키 파일을 읽지 못했다: {path} ({e.strerror})") from e
    if not looks_like_key(data):
        raise Failed(f"비공개 키 파일이 아니다: {path}. 파일은 지우지 않았다.")
    line = base64.b64encode(data).decode("ascii")
    user = getpass.getuser()
    # -U: 이미 있으면 바꾼다. 값은 표준 입력으로만 넘긴다.
    res = subprocess.run(
        [security(), "-i"],
        input=f"add-generic-password -U -s {KEY_SERVICE} -a {user} -w {line}\n",
        capture_output=True,
        text=True,
    )
    if res.returncode != 0:
        raise Failed("키체인에 넣지 못했다. 파일은 지우지 않았다.")
    if read_key() != data:
        raise Failed("키체인에서 다시 읽은 값이 파일과 다르다. 파일은 지우지 않았다.")
    path.unlink()


def b64url(data: bytes) -> str:
    """JWT용 base64url(끝의 = 없음)."""
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def sign(message: bytes, key: bytes) -> bytes:
    """RS256 서명. 키는 파이프로 openssl에 넘긴다."""
    tool = shutil.which("openssl")
    if not tool:
        raise Failed("openssl이 없다.")
    r, w = os.pipe()
    try:
        os.write(w, key)
    finally:
        os.close(w)
    try:
        res = subprocess.run(
            [tool, "dgst", "-sha256", "-sign", f"/dev/fd/{r}"],
            input=message,
            capture_output=True,
            pass_fds=(r,),
        )
    finally:
        os.close(r)
    if res.returncode != 0:
        raise Failed("JWT 서명에 실패했다(키가 맞는지 본다).")
    return res.stdout


def jwt(key: bytes, now: int | None = None) -> str:
    """App으로 인증하는 10분짜리 JWT. 시계 차이를 생각해 1분 앞에서 시작한다."""
    now = int(time.time()) if now is None else now
    head = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}).encode())
    body = b64url(
        json.dumps({"iat": now - 60, "exp": now + 540, "iss": APP_ID}).encode()
    )
    signing = f"{head}.{body}".encode()
    return f"{head}.{body}.{b64url(sign(signing, key))}"


def call(method: str, path: str, bearer: str) -> object:
    """GitHub API를 부른다. 실패하면 상태 코드만 담은 Failed."""
    req = urllib.request.Request(
        f"{API}{path}",
        method=method,
        headers={
            "Authorization": f"Bearer {bearer}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "aind-agent-token",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as res:
            return json.load(res)
    except urllib.error.HTTPError as e:
        raise Failed(f"GitHub API {method} {path}: HTTP {e.code}") from e
    except urllib.error.URLError as e:
        raise Failed(f"GitHub API {method} {path}: {e.reason}") from e


def token() -> str:
    """OWNER 계정 설치의 한 시간짜리 토큰."""
    app = jwt(read_key())
    installs = call("GET", "/app/installations", app)
    if not isinstance(installs, list):
        raise Failed("설치 목록이 목록이 아니다.")
    match = [i for i in installs if (i.get("account") or {}).get("login") == OWNER]
    if not match:
        raise Failed(f"{OWNER}에 CleverFox-Agent가 설치되어 있지 않다.")
    got = call("POST", f"/app/installations/{match[0]['id']}/access_tokens", app)
    if not isinstance(got, dict) or "token" not in got:
        raise Failed("설치 토큰을 받지 못했다.")
    return got["token"]


def main(argv: list[str]) -> int:
    """하위 명령 하나. 성공 0, 실패 1(이유만 출력)."""
    try:
        if len(argv) == 2 and argv[0] == "store":
            store(Path(argv[1]).expanduser())
            print(f"키를 키체인({KEY_SERVICE})에 넣고 키 파일을 지웠다.")
            return 0
        if argv == ["env"]:
            # 보이기만 한다. 켜는 일(dotfiles의 Claude Code 설정에 넣기)은 사람이 한다.
            print(json.dumps({"env": agent_env()}, indent=2, ensure_ascii=False))
            return 0
        if argv == ["check"]:
            token()
            print("키가 키체인에 있고, CleverFox-Agent 설치 토큰을 만들 수 있다.")
            return 0
        if len(argv) >= 2 and argv[0] == "run":
            env = {**os.environ, "GH_TOKEN": token()}
            env["GITHUB_TOKEN"] = env["GH_TOKEN"]
            for who in ("AUTHOR", "COMMITTER"):
                env[f"GIT_{who}_NAME"], env[f"GIT_{who}_EMAIL"] = BOT_NAME, BOT_EMAIL
            return subprocess.run(argv[1:], env=env).returncode
    except Failed as e:
        print(f"실패: {e}", file=sys.stderr)
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
