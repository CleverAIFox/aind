"""``template/scripts/just_lint.py``(justfile 틀어짐 검사 넷) 시험(aind#114)."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINT = ROOT / "template/scripts/just_lint.py"

GOOD = """set positional-arguments

# 명령 목록
default:
    @just --list

# 준비
[group('가끔')]
setup:
    pre-commit install

# 검사
check:
    pre-commit run --all-files

# 올리기
ship msg evidence="":
    bash scripts/ship.sh "$@"

# 정리
sync:
    python3 scripts/sync.py

# 지우기
clean *args:
    python3 scripts/clean.py "$@"

name := "값"

import? 'project.just'
"""


def lint(tmp_path: Path, *texts: str) -> subprocess.CompletedProcess[str]:
    """justfile 여럿을 만들어 검사를 돌린다."""
    paths = []
    for i, text in enumerate(texts):
        p = tmp_path / f"j{i}" / "justfile"
        p.parent.mkdir()
        p.write_text(text, "utf-8")
        paths.append(str(p))
    return subprocess.run(
        [sys.executable, str(LINT), *paths], capture_output=True, text=True
    )


def test_good_justfile_passes(tmp_path: Path) -> None:
    """네 검사를 모두 지키면 통과한다. 변수와 import 줄은 레시피가 아니다."""
    r = lint(tmp_path, GOOD)
    assert r.returncode == 0, r.stdout


def test_duplicate_code_is_caught_across_files(tmp_path: Path) -> None:
    """1번: 같은 세 줄이 두 파일의 레시피에 있으면 막는다."""
    shared = "    git switch main\n    git pull --ff-only\n    git fetch --prune\n"
    a = GOOD + f"\n# 하나\none:\n{shared}"
    b = GOOD + f"\n# 둘\ntwo:\n    echo 다른 줄\n{shared}"
    r = lint(tmp_path, a, b)
    assert r.returncode == 1
    assert "같은 코드가 있다(git switch main" in r.stdout


def test_boilerplate_lines_are_not_duplicates(tmp_path: Path) -> None:
    """1번: bash 첫 두 줄(셔뱅, set -euo pipefail)만 같은 것은 막지 않는다."""
    head = "    #!/usr/bin/env bash\n    set -euo pipefail\n"
    text = GOOD + f"\n# 하나\none:\n{head}    echo 1\n\n# 둘\ntwo:\n{head}    echo 2\n"
    assert lint(tmp_path, text).returncode == 0


def test_long_recipe_is_caught(tmp_path: Path) -> None:
    """2번: 빈 줄과 주석을 뺀 본문이 10줄을 넘으면 막는다. 10줄은 통과한다."""
    ten = "".join(f"    echo {i}\n    # 주석\n\n" for i in range(10))
    assert lint(tmp_path, GOOD + f"\n# 열 줄\nten:\n{ten}").returncode == 0
    eleven = ten + "    echo 10\n"
    b = tmp_path / "b"
    b.mkdir()
    r = lint(b, GOOD + f"\n# 열한 줄\neleven:\n{eleven}")
    assert r.returncode == 1
    assert "eleven: 11줄이다(10줄 넘음)" in r.stdout


def test_recipe_without_description_is_caught(tmp_path: Path) -> None:
    """3번: 바로 위가 주석이 아닌 레시피를 막는다. 속성 줄은 건너뛰고 본다."""
    r = lint(tmp_path, GOOD + "\n[group('매일')]\nbare:\n    echo x\n")
    assert r.returncode == 1
    assert "bare: 설명이 없다" in r.stdout


def test_missing_common_button_is_caught(tmp_path: Path) -> None:
    """4번: 준 파일 가운데 하나라도 공통 버튼이 빠지면 막는다."""
    renamed = GOOD.replace("\nsync:\n", "\nupdate:\n")
    r = lint(tmp_path, GOOD, renamed)
    assert r.returncode == 1
    assert "공통 버튼이 없다: sync" in r.stdout


def test_jinja_tags_are_ignored(tmp_path: Path) -> None:
    """.jinja는 태그를 지우고 읽는다. 태그 줄이 설명과 레시피 사이에 끼어도 된다."""
    p = tmp_path / "justfile.jinja"
    p.write_text(
        GOOD + "{%- if x %}\n\n# 조건부\nmaybe:{% if y %} dep{% endif %}\n"
        "    echo x\n{%- endif %}\n",
        "utf-8",
    )
    r = subprocess.run(
        [sys.executable, str(LINT), str(p)], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout


@pytest.mark.parametrize("files", [["justfile", "template/justfile.jinja"]])
def test_aind_justfiles_pass(files: list[str]) -> None:
    """aind와 템플릿의 justfile이 지금 네 검사를 통과한다."""
    r = subprocess.run(
        [sys.executable, str(LINT), *files], cwd=ROOT, capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout


def test_check_runs_the_lint() -> None:
    """aind와 템플릿의 just check가 이 검사를 부른다."""
    aind = (ROOT / "justfile").read_text("utf-8").split("\ncheck:\n", 1)[1]
    tpl = (ROOT / "template/justfile.jinja").read_text("utf-8").split("\ncheck:\n")[1]
    line = "python3 template/scripts/just_lint.py justfile template/justfile.jinja"
    assert line in aind.split("\n\n")[0]
    assert "python3 scripts/just_lint.py justfile" in tpl.split("\n\n")[0]


def test_shared_scripts_replace_copies() -> None:
    """ship, sync, milestone은 aind와 템플릿이 같은 스크립트를 부른다."""
    aind = (ROOT / "justfile").read_text("utf-8")
    tpl = (ROOT / "template/justfile.jinja").read_text("utf-8")
    for script in ("ship.sh", "sync.py", "milestone.py"):
        assert f"template/scripts/{script}" in aind
        assert f"scripts/{script}" in tpl
    # 병합 대기는 파이썬 파일 하나에 있다.
    assert "wait_pr.py" in (ROOT / "template/scripts/ship.sh").read_text("utf-8")
    assert "wait_pr.py --release" in (ROOT / "scripts/release.sh").read_text("utf-8")
    assert "gh pr checks" not in aind + tpl
