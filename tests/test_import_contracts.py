"""``just check``의 import 계약 검사(aind#169) 시험. uv는 가짜다."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]

FAKE_UV = """#!/bin/sh
echo "$PWD $*" >> "$UV_LOG"
exit "${UV_EXIT:-0}"
"""

CONTRACTS = """[project]
name = "x"
version = "0"

[tool.importlinter]
root_package = "x"
"""


def make(tmp_path: Path, python_dir: str) -> Path:
    """python 층을 켠 저장소."""
    dst = tmp_path / "repo"
    data = {
        "project_name": "s",
        "description": "d",
        "kind": "code",
        "languages": ["python"],
        "python_dir": python_dir,
    }
    run_copy(str(ROOT), dst, data=data, defaults=True, vcs_ref="HEAD", quiet=True)
    return dst


def run(repo: Path, tmp_path: Path, exit_code: int = 0) -> tuple[int, str, str]:
    """가짜 uv로 스크립트를 돌린다: (끝 코드, 출력, uv 기록)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "uv").write_text(FAKE_UV, "utf-8")
    (bin_dir / "uv").chmod(0o755)
    log = tmp_path / "uv.log"
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "UV_LOG": str(log),
        "UV_EXIT": str(exit_code),
    }
    r = subprocess.run(
        [sys.executable, str(repo / "scripts/import_contracts.py")],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
    )
    return r.returncode, r.stdout + r.stderr, log.read_text() if log.exists() else ""


@pytest.mark.parametrize("python_dir", [".", "backend"])
def test_runs_lint_imports_only_with_contracts(tmp_path: Path, python_dir: str) -> None:
    """계약이 없으면 건너뛰고, 있으면 python 폴더에서 lint-imports를 돌린다."""
    repo = make(tmp_path, python_dir)
    where = repo / python_dir
    where.mkdir(exist_ok=True)
    (where / "pyproject.toml").write_text('[project]\nname = "x"\n', "utf-8")
    code, out, log = run(repo, tmp_path)
    assert code == 0 and "건너뜀" in out and log == ""
    (where / "pyproject.toml").write_text(CONTRACTS, "utf-8")
    code, out, log = run(repo, tmp_path)
    assert code == 0, out
    assert log.strip() == f"{where.resolve()} run lint-imports"


def test_contract_failure_fails_check(tmp_path: Path) -> None:
    """lint-imports가 실패하면 검사도 실패한다. 없는 명령이면 넣는 법을 알린다."""
    repo = make(tmp_path, "backend")
    (repo / "backend").mkdir(exist_ok=True)
    (repo / "backend/pyproject.toml").write_text(CONTRACTS, "utf-8")
    assert run(repo, tmp_path, 1)[0] == 1
    code, out, _ = run(repo, tmp_path, 127)
    assert code == 127 and "개발 의존성" in out


def test_check_recipe_calls_it(tmp_path: Path) -> None:
    """python 층의 just check가 부르고, python 층이 없으면 부르지 않는다."""
    repo = make(tmp_path, "backend")
    check = (repo / "justfile").read_text("utf-8").split("\ncheck:\n", 1)[1]
    check = check.split("\n\n", 1)[0]
    assert "python3 scripts/import_contracts.py" in check
    off = tmp_path / "off"
    data = {"project_name": "s", "description": "d", "kind": "code"}
    run_copy(str(ROOT), off, data=data, defaults=True, vcs_ref="HEAD", quiet=True)
    assert "import_contracts" not in (off / "justfile").read_text("utf-8")
