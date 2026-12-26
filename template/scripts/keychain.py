"""비밀값을 키체인에 두고, 실행할 때만 환경 변수로 넘긴다.

이 저장소가 쓰는 비밀값은 secrets.txt에 적는다. 한 줄에 하나, 값은 적지 않는다.

    <이름> | <용도> | <재발급 방법>

이름은 키체인 항목의 서비스 이름이고, 환경 변수 이름은 이름을 대문자로 바꾸고
-를 _로 바꾼 것이다(maat-db-password → MAAT_DB_PASSWORD).

    python3 scripts/keychain.py list           # 목록과 키체인에 있는지(값은 안 보임)
    python3 scripts/keychain.py set <이름>     # 사람이 직접 입력해 키체인에 넣는다
    python3 scripts/keychain.py run <명령...>  # 꺼내서 환경 변수로 넘겨 실행
    python3 scripts/keychain.py check-env      # .env에 비밀값이 있으면 1

값을 자동으로 만들지 않는다. DB·RabbitMQ의 아이디와 비밀번호도 사람이 정해 넣는다.
`set`은 터미널에서만 되고, 값은 macOS `security`가 직접 묻는다(이 스크립트를 거치지
않는다). 키체인 명령은 환경 변수 AIND_SECURITY로 바꿀 수 있다(시험용).
"""

from __future__ import annotations

import getpass
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import NamedTuple

LIST_FILE = Path("secrets.txt")
NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")
SECRET_KEY = re.compile(
    r"(PASSWORD|PASSWD|SECRET|TOKEN|API_?KEY|PRIVATE_?KEY|CREDENTIAL|_KEY$)", re.I
)
SECRET_VALUE = re.compile(
    r"(ghp_|gho_|ghs_|github_pat_|sk-[A-Za-z0-9]|AKIA[0-9A-Z]{16}|xox[abps]-"
    r"|-----BEGIN|eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.)"
)
# .env에 둘 수 있는 참조. 값이 아니라 값이 있는 곳의 이름이다.
REFERENCE = ("keychain:", "arn:aws:secretsmanager:", "arn:aws:ssm:", "op://")
SKIP_DIRS = {".git", "node_modules", ".venv", ".tmp", ".trash"}


class Secret(NamedTuple):
    """secrets.txt의 한 줄."""

    name: str
    purpose: str
    reissue: str

    @property
    def env(self) -> str:
        """넘길 환경 변수 이름."""
        return self.name.upper().replace("-", "_")


def load(path: Path = LIST_FILE) -> list[Secret]:
    """secrets.txt를 읽는다. 없으면 빈 목록.

    Raises:
        ValueError: 칸 수가 틀렸거나 이름이 규칙 밖이거나 겹칠 때.
    """
    if not path.is_file():
        return []
    found: list[Secret] = []
    for no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        cells = [c.strip() for c in line.split("|")]
        if len(cells) != 3 or not all(cells):
            raise ValueError(
                f"{path}:{no}: '<이름> | <용도> | <재발급 방법>' 세 칸이 아님"
            )
        if not NAME.match(cells[0]):
            raise ValueError(f"{path}:{no}: 이름은 영문 소문자, 숫자, -만 쓴다")
        if any(s.name == cells[0] for s in found):
            raise ValueError(f"{path}:{no}: 이름 {cells[0]}이 겹침")
        found.append(Secret(*cells))
    return found


def security() -> str | None:
    """키체인 명령의 경로. 없으면 None."""
    return os.environ.get("AIND_SECURITY") or shutil.which("security")


def read(tool: str, name: str) -> str | None:
    """키체인에서 값 하나를 꺼낸다. 없으면 None. 값은 출력하지 않는다."""
    res = subprocess.run(
        [tool, "find-generic-password", "-s", name, "-w"],
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )
    if res.returncode != 0:
        return None
    return res.stdout.rstrip("\n")


def cmd_list(secrets: list[Secret]) -> int:
    """목록과 키체인에 있는지 보여 준다."""
    if not secrets:
        print("secrets.txt에 적힌 비밀값이 없다.")
        return 0
    tool = security()
    print("| 이름 | 환경 변수 | 키체인 | 용도 | 재발급 |")
    print("| --- | --- | --- | --- | --- |")
    for s in secrets:
        if tool is None:
            state = "확인 못 함(키체인 명령 없음)"
        else:
            state = "있음" if read(tool, s.name) is not None else "없음"
        print(f"| {s.name} | {s.env} | {state} | {s.purpose} | {s.reissue} |")
    return 0


def cmd_set(secrets: list[Secret], name: str) -> int:
    """사람이 터미널에서 직접 입력해 키체인에 넣는다."""
    if name not in {s.name for s in secrets}:
        print(f"{name}은 secrets.txt에 없다. 이름, 용도, 재발급 방법을 먼저 적는다.")
        return 1
    if not sys.stdin.isatty():
        print("비밀값은 사람이 터미널에서 직접 입력한다. 파이프나 파일로 넣지 않는다.")
        return 1
    tool = security()
    if tool is None:
        print("키체인 명령(security)이 없다. macOS에서 실행한다.")
        return 1
    # -w를 맨 끝에 두면 security가 값을 직접 묻는다. 값이 이 프로세스를 거치지 않는다.
    cmd = [tool, "add-generic-password", "-U", "-a", getpass.getuser(), "-s", name]
    return subprocess.run([*cmd, "-w"]).returncode


def cmd_run(secrets: list[Secret], command: list[str]) -> int:
    """키체인에서 꺼낸 값을 환경 변수로 넘겨 명령을 실행한다."""
    if not command:
        print("쓰는 법: keychain.py run <명령...>")
        return 2
    tool = security()
    if tool is None and secrets:
        print("키체인 명령(security)이 없다. macOS에서 실행한다.")
        return 1
    env = dict(os.environ)
    missing = []
    for s in secrets:
        value = read(tool, s.name) if tool else None
        if value is None:
            missing.append(s.name)
        else:
            env[s.env] = value
    if missing:
        for name in missing:
            print(f"키체인에 없음: {name}. just secret set {name}")
        return 1
    return subprocess.run(command, env=env).returncode


def env_files(root: Path) -> list[Path]:
    """검사할 .env 파일. .env.example은 git이 추적하므로 gitleaks가 본다."""
    found = []
    for path in sorted(root.rglob(".env*")):
        if SKIP_DIRS & set(path.relative_to(root).parts) or not path.is_file():
            continue
        if path.name == ".env" or (
            path.name.startswith(".env.") and path.name != ".env.example"
        ):
            found.append(path)
    return found


def check_env(root: Path, secrets: list[Secret]) -> list[str]:
    """.env에서 비밀값처럼 보이는 값을 찾는다. 값 자체는 결과에 넣지 않는다."""
    listed = {s.env for s in secrets}
    errs = []
    for path in env_files(root):
        rel = path.relative_to(root).as_posix()
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        for no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            key = key.strip().removeprefix("export ").strip()
            value = value.strip().strip("'\"")
            if not value or value.startswith(REFERENCE):
                continue
            if key in listed:
                why = "secrets.txt의 비밀값"
            elif SECRET_KEY.search(key):
                why = "이름이 비밀값처럼 보임"
            elif SECRET_VALUE.search(value):
                why = "값이 토큰처럼 보임"
            else:
                continue
            errs.append(
                f"{rel}:{no} {key}: {why}. 값은 키체인에 두고 just secret run으로 "
                "넘기거나, 참조(keychain:<이름> 등)만 적는다"
            )
    return errs


def main(argv: list[str]) -> int:
    """명령줄 진입점."""
    try:
        secrets = load()
    except ValueError as exc:
        print(exc)
        return 1
    cmd, args = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    if cmd == "list" and not args:
        return cmd_list(secrets)
    if cmd == "set" and len(args) == 1:
        return cmd_set(secrets, args[0])
    if cmd == "run":
        return cmd_run(secrets, args[1:] if args[:1] == ["--"] else args)
    if cmd == "check-env" and not args:
        errs = check_env(Path(), secrets)
        for e in errs:
            print(e)
        return 1 if errs else 0
    print("쓰는 법: keychain.py list | set <이름> | run <명령...> | check-env")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
