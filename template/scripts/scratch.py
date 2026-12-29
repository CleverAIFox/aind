#!/usr/bin/env python3
"""임시 폴더 도구(aind#182, ADR-0022): 일마다 새 ``.tmp/`` 하위 폴더를 잠가 쓰고 지운다.

- 일마다 새 폴더(``.tmp/<이름>-<때>-<무작위>/``)를 만든다. 폴더를 나눠 쓰지 않는다.
- 쓰는 동안 그 폴더의 ``.lock``에 ``flock``을 건다. 프로세스가 죽으면 잠금이 풀린다.
  ``just clean``은 잠긴 폴더를 지우지 않고 알린다.
- 일이 끝나면 폴더를 지운다. 실패하면 남겨 두고 경로를 알린다. 잠금이 풀렸으니 다음
  ``just clean``이 지운다.
- 다시 만들 수 없는 것(진행 기록, 원본)은 여기에 두지 않는다. 이 폴더는 지워진다.

쓰는 법:
    python3 scripts/scratch.py run <이름> -- <명령>...  # 명령에 SCRATCH=<폴더>
    python3 scripts/scratch.py locked <폴더>             # 잠겼으면 0, 아니면 1

파이썬에서:
    with scratch.folder("판정") as work:
        ...

표준 라이브러리만 쓴다.
"""

from __future__ import annotations

import contextlib
import errno
import fcntl
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterator
from pathlib import Path

LOCK = ".lock"
NAME = re.compile(r"[\w.-]{1,40}")


def _root() -> Path:
    """저장소의 ``.tmp/``. 저장소 밖에 임시 폴더를 만들지 않는다(AGENTS.md)."""
    try:
        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        top = os.getcwd()
    return Path(top) / ".tmp"


def locked(path: Path) -> bool:
    """누가 이 폴더를 잠그고 있다. 잠금 파일이 없으면 잠기지 않은 것이다."""
    lock = path / LOCK
    if not lock.is_file():
        return False
    try:
        fd = os.open(lock, os.O_RDONLY)
    except OSError:
        return False
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as e:
        if e.errno in (errno.EWOULDBLOCK, errno.EAGAIN):
            return True
        raise
    finally:
        os.close(fd)  # 닫으면 방금 건 잠금도 풀린다
    return False


@contextlib.contextmanager
def folder(name: str, root: Path | None = None) -> Iterator[Path]:
    """새 폴더를 잠가 내준다. 잘 끝나면 지우고, 예외가 나면 남겨 둔다."""
    if not NAME.fullmatch(name):
        raise ValueError(f"이름은 글자, 숫자, -, _, . 으로 40자까지: {name!r}")
    base = root or _root()
    base.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    # 같은 초에 같은 프로세스가 둘을 열어도 겹치지 않게 뒤에 무작위 글자를 붙인다(0700).
    path = Path(tempfile.mkdtemp(prefix=f"{name}-{stamp}-", dir=base))
    fd = os.open(path / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    ok = False
    try:
        yield path
        ok = True
    finally:
        if ok:
            shutil.rmtree(path, ignore_errors=True)
        os.close(fd)
        if not ok:
            print(f"실패해서 남겨 둠(just clean이 지운다): {path}", file=sys.stderr)


def main(argv: list[str]) -> int:
    """``run``은 명령을 새 폴더에서 돌리고, ``locked``는 잠겼는지 답한다."""
    if len(argv) >= 2 and argv[0] == "locked":
        return 0 if locked(Path(argv[1])) else 1
    if len(argv) >= 4 and argv[0] == "run" and argv[2] == "--":
        with folder(argv[1]) as path:
            env = {**os.environ, "SCRATCH": str(path)}
            code = subprocess.run(argv[3:], env=env, check=False).returncode
            if code:
                raise SystemExit(code)  # 실패하면 폴더를 남긴다
        return 0
    usage = (__doc__ or "").split("쓰는 법:")[1].split("파이썬에서:")[0].rstrip()
    print(usage, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
