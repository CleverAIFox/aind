"""``just release-check`` 시험. 안 쓰는 스크립트 찾기와 크기 표시를 본다."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import release_check as rc  # noqa: E402


def test_unused_finds_scripts_no_file_calls(tmp_path: Path) -> None:
    """다른 파일이 이름을 부르지 않는 스크립트만 나온다. tests/의 언급은 세지 않는다."""
    files = {
        "justfile": "run:\n    python3 scripts/used.py\n",
        "scripts/used.py": "print(1)\n",
        "scripts/lonely.py": "print(2)\n",
        "template/scripts/{% if kind == 'x' %}cond.py{% endif %}": "x\n",
        "template/justfile.jinja": "python3 scripts/cond.py\n",
        "tests/test_lonely.py": "import lonely\nscripts/lonely.py\n",
    }
    for rel, text in files.items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, "utf-8")
    assert rc.unused(tmp_path, list(files)) == ["scripts/lonely.py"]


def test_plain_name_drops_jinja() -> None:
    """Jinja 조건과 .jinja를 뗀 이름으로 찾는다."""
    assert rc.plain_name("t/{% if a %}x.py{% endif %}") == "x.py"
    assert rc.plain_name("t/github-settings.sh.jinja") == "github-settings.sh"


def test_aind_has_no_unused_scripts() -> None:
    """지금 aind에는 안 쓰는 스크립트가 없다."""
    assert rc.unused(ROOT, list(rc.tracked(ROOT))) == []


def test_release_runs_check_first_without_blocking() -> None:
    """just release-check가 있고, just release가 먼저 부르되 막지 않는다."""
    justfile = (ROOT / "justfile").read_text("utf-8")
    assert "\nrelease-check:\n    python3 scripts/release_check.py\n" in justfile
    assert '\nrelease version:\n    bash scripts/release.sh "$@"\n' in justfile
    release = (ROOT / "scripts/release.sh").read_text("utf-8")
    assert "python3 scripts/release_check.py || true" in release.split("pending=")[0]


def test_change_shows_sign() -> None:
    """크기 변화는 부호를 붙여 보여 준다."""
    assert rc.change(3, 5) == "3 → 5 (+2)"
    assert rc.change(5, 3) == "5 → 3 (-2)"
