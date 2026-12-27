"""``repos.txt``(하위 저장소 목록)와 결과표를 다루는 공용 도구.

``just release``(release_relay.py)와 ``just status``(status.py)가 같이 쓴다.
저장소 이름은 코드에 적지 않고 ``repos.txt``에서만 읽는다. 표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIMEOUT = float(os.environ.get("AIND_GH_TIMEOUT", "60"))


class Failed(Exception):
    """명령이 실패했거나 답이 없었다. 메시지가 이유다."""


@dataclass
class Repo:
    """하위 저장소 하나."""

    name: str
    path: Path | None


def load(path: Path | None = None) -> list[Repo]:
    """목록 파일을 읽는다. 기본은 저장소 루트의 repos.txt, AIND_REPOS로 바꾼다."""
    path = path or list_path()
    repos = []
    for raw in path.read_text("utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        name, *rest = line.split()
        local = Path(os.path.expanduser(rest[0])) if rest else None
        repos.append(Repo(name, local))
    return repos


def run(
    cmd: list[str],
    cwd: Path | None = None,
    timeout: float | None = None,
    env: dict[str, str] | None = None,
) -> str:
    """명령을 돌려 표준 출력을 돌려준다. 실패나 시간 초과는 Failed(까닭 한 줄)."""
    try:
        res = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=timeout or TIMEOUT,
            stdin=subprocess.DEVNULL,
            env=env,
        )
    except subprocess.TimeoutExpired as e:
        raise Failed(f"{' '.join(cmd[:2])}: {e.timeout:g}초 안에 답이 없음") from e
    except FileNotFoundError as e:
        raise Failed(f"{cmd[0]}: 명령이 없음") from e
    if res.returncode != 0:
        raise Failed(error_line(res.stderr, res.stdout, res.returncode))
    return res.stdout


def error_line(stderr: str, stdout: str, code: int) -> str:
    """실패한 명령의 까닭 한 줄.

    표준 오류의 마지막 줄을 먼저 쓴다. 표준 출력을 뒤에 붙여 고르면 git의 진행 문구
    (예: "Your branch is up to date")가 진짜 오류를 가린다. just가 덧붙이는
    "error: Recipe ... failed" 줄은 까닭이 아니라서 건너뛴다.
    """
    recipe = re.compile(r"^error: [Rr]ecipe `[^`]*` failed")
    errors = [x.strip() for x in stderr.splitlines() if x.strip()]
    causes = [x for x in errors if not recipe.match(x)]
    outputs = [x.strip() for x in stdout.splitlines() if x.strip()]
    pick = causes or errors or outputs
    return pick[-1] if pick else f"종료 코드 {code}"


def table(header: list[str], rows: list[list[str]]) -> str:
    """마크다운 표. 칸 안의 |와 줄바꿈은 바꿔 쓴다."""

    def cell(x: str) -> str:
        return x.replace("|", "\\|").replace("\n", " ")

    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    lines += ["| " + " | ".join(cell(c) for c in row) + " |" for row in rows]
    return "\n".join(lines)


def list_path() -> Path:
    """목록 파일 경로. 기본은 저장소 루트의 repos.txt, AIND_REPOS로 바꾼다."""
    return Path(os.environ.get("AIND_REPOS", ROOT / "repos.txt"))


def add(name: str, local: Path | None = None, path: Path | None = None) -> bool:
    """목록 끝에 저장소 한 줄을 더한다. 같은 GitHub 이름이 있으면 더하지 않고 False.

    이름은 대소문자를 가리지 않고 비교한다(GitHub가 가리지 않는다). 로컬 경로가
    홈 아래면 ``~/``로 줄여 적는다. 파일이 없으면 만든다.
    """
    path = path or list_path()
    if "/" not in name or len(name.split()) != 1:
        raise ValueError(f"<owner>/<name> 형식이 아님: {name}")
    if path.exists() and any(r.name.lower() == name.lower() for r in load(path)):
        return False
    line = name
    if local is not None:
        local = local.expanduser().resolve()
        home = Path.home().resolve()
        shown = f"~/{local.relative_to(home)}" if local.is_relative_to(home) else local
        line += f" {shown}"
    text = path.read_text("utf-8") if path.exists() else ""
    if text and not text.endswith("\n"):
        text += "\n"
    path.write_text(text + line + "\n", "utf-8")
    return True


def main(argv: list[str]) -> int:
    """``repos.py add <owner/name> [로컬 경로]``. ``just new``가 부른다."""
    if len(argv) not in (2, 3) or argv[0] != "add":
        print("쓰는 법: repos.py add <owner/name> [로컬 경로]")
        return 2
    local = Path(argv[2]) if len(argv) == 3 else None
    path = list_path()
    if add(argv[1], local, path):
        print(f"{path.name}에 더함: {argv[1]}. just ship으로 올린다.")
    else:
        print(f"{path.name}에 이미 있음: {argv[1]}")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main(sys.argv[1:]))
