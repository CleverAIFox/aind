"""강제 종료 시험 틀(aind#182, ADR-0022).

일부러 넣은 결함을 잡고, 바른 판은 통과시키는지 본다.
"""

from __future__ import annotations

import importlib.util
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/{% if external_writes %}crash_test.py{% endif %}"
EXAMPLE = Path(__file__).with_name("crash_example") / "backup.py"

loader = SourceFileLoader("crash_test", str(SCRIPT))
spec = importlib.util.spec_from_loader("crash_test", loader)
assert spec is not None
crash_test = importlib.util.module_from_spec(spec)
sys.modules["crash_test"] = crash_test
loader.exec_module(crash_test)


def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: str) -> list[str]:
    monkeypatch.setenv("DEFECT", defect)
    return crash_test.check(EXAMPLE, work=tmp_path)


def test_correct_example_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert run(tmp_path, monkeypatch, "") == []


@pytest.mark.parametrize(
    ("defect", "sign"),
    [
        ("volatile_record", "비워지는 폴더를 지움"),
        ("unknown_is_failure", ".store"),
        ("believe_deleted", "원본 폴더에 남음: ['.DS_Store', '._a.txt']"),
        ("ledger", "올라가지 않음"),
        ("delete_first", "다시 켜도 끝나지 않음"),
    ],
)
def test_planted_defect_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, defect: str, sign: str
) -> None:
    problems = run(tmp_path, monkeypatch, defect)
    assert problems, f"{defect}을 잡지 못했다"
    assert any(sign in p for p in problems), problems


def test_volatile_record_passes_until_folder_is_wiped(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """비워지는 폴더를 지우는 경우를 따로 보지 않으면 원인 1을 놓친다."""
    problems = run(tmp_path, monkeypatch, "volatile_record")
    assert problems and all("비워지는 폴더를 지움" in p for p in problems), problems


def test_scenario_without_points_fails(tmp_path: Path) -> None:
    bare = tmp_path / "bare.py"
    bare.write_text(
        "def setup(root): pass\n"
        "def run(root): (root / 'x').write_text('1')\n"
        "def recover(root): pass\n"
        "def state(root): return {}\n"
    )
    assert any("지점이 하나도 없다" in p for p in crash_test.check(bare, work=tmp_path))


def test_temporary_files_stay_in_given_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    run(tmp_path, monkeypatch, "")
    assert list(tmp_path.iterdir()) == [], "시험이 끝나면 임시 폴더를 지운다"


LATE = Path(__file__).with_name("crash_example") / "late_commit.py"


def test_late_commit_example_passes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """거절 뒤 한 번 더 물으면 뒤늦게 도착한 커밋을 성공으로 이어 간다."""
    monkeypatch.setenv("DEFECT", "")
    assert crash_test.check(LATE, work=tmp_path) == []


def test_believing_first_absent_is_caught(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """처음 물은 「없다」를 믿고 거절로 끝내면 올린 곡을 지운다(ptah#71)."""
    monkeypatch.setenv("DEFECT", "believe_absent")
    problems = crash_test.check(LATE, work=tmp_path)
    assert any("커밋 보낸 뒤, 답 받기 앞" in p for p in problems), problems
    assert any("DB에는 있는데 올린 곡이 지워짐" in p for p in problems), problems
