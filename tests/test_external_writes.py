"""밖에 쓰고 지우는 일(aind#182, ADR-0022).

선택 항목, 임시 폴더 도구, 캐시·Finder 파일 검사를 본다.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = Path(__file__).with_name("crash_example") / "backup.py"


def render(dst: Path, **data: object) -> Path:
    """템플릿을 dst에 생성한다."""
    answers = {"project_name": "demo", "description": "시험용 저장소", **data}
    run_copy(str(ROOT), dst, data=answers, defaults=True, vcs_ref="HEAD", quiet=True)
    return dst


@pytest.fixture(scope="module")
def on(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return render(
        tmp_path_factory.mktemp("ext") / "on",
        kind="code",
        languages=["python"],
        external_writes=True,
    )


@pytest.mark.parametrize("kind", ["code", "knowledge"])
def test_off_adds_only_common_tools(tmp_path: Path, kind: str) -> None:
    """끄면 시험 틀과 안내가 없다. 임시 폴더 도구와 캐시 검사는 모든 저장소에 있다."""
    dst = render(tmp_path / kind, kind=kind, languages=[])
    assert not (dst / "scripts/crash_test.py").exists()
    assert not (dst / "docs/guides/external-writes.md").exists()
    assert "## 밖에 쓰고 지우기" not in (dst / "AGENTS.md").read_text()
    assert not (dst / ".github/workflows/crash.yml").exists()
    assert "check-crash" not in (dst / "justfile").read_text()
    assert (dst / "scripts/scratch.py").is_file()
    assert "no-cache-or-finder-files" in (dst / ".pre-commit-config.yaml").read_text()
    assert "._*" in (dst / ".gitignore").read_text().splitlines()
    pr = (dst / ".github/PULL_REQUEST_TEMPLATE.md").read_text()
    assert "꺼지면 무엇이 남나" in pr


def test_on_adds_harness_guide_and_ci(on: Path) -> None:
    assert (on / "scripts/crash_test.py").is_file()
    assert (on / "docs/guides/external-writes.md").is_file()
    agents = (on / "AGENTS.md").read_text()
    assert "## 밖에 쓰고 지우기" in agents
    assert "한 번 더 묻는다" in agents
    guide = (on / "docs/guides/external-writes.md").read_text()
    assert "「없다」는 답도 그 순간의 답이다" in guide
    assert "### 뒤늦게 도착한 커밋" in guide
    ci = yaml.safe_load((on / ".github/workflows/crash.yml").read_text())
    assert "crash_test.py --all tests/crash" in str(ci)
    just = (on / "justfile").read_text()
    assert re.search(r"^test:.* check-crash$", just, re.M)
    done = subprocess.run(
        ["python3", "scripts/just_lint.py", "justfile"], cwd=on, capture_output=True
    )
    assert done.returncode == 0, done.stdout


def test_check_crash_runs_scenarios_in_generated_repo(on: Path) -> None:
    """시나리오가 없으면 알리고 통과, 바른 예제는 통과, 결함 예제는 실패."""
    empty = subprocess.run(
        ["just", "check-crash"], cwd=on, capture_output=True, text=True
    )
    assert empty.returncode == 0 and "시나리오가 없다" in empty.stdout
    (on / "tests/crash").mkdir(parents=True, exist_ok=True)
    shutil.copy(EXAMPLE, on / "tests/crash/backup.py")
    good = subprocess.run(
        ["just", "check-crash"], cwd=on, capture_output=True, text=True
    )
    assert good.returncode == 0, good.stdout + good.stderr
    assert "통과: tests/crash/backup.py" in good.stdout
    assert not any((on / ".tmp").glob("crash-*")), "시험 폴더를 남겼다"
    bad = subprocess.run(
        ["just", "check-crash"],
        cwd=on,
        capture_output=True,
        text=True,
        env={**__import__("os").environ, "DEFECT": "unknown_is_failure"},
    )
    assert bad.returncode == 1 and "실패: tests/crash/backup.py" in bad.stdout


def hook_pattern(config: str) -> re.Pattern[str]:
    hooks = [h for r in yaml.safe_load(config)["repos"] for h in r["hooks"]]
    hook = next(h for h in hooks if h["id"] == "no-cache-or-finder-files")
    assert hook["language"] == "fail"
    return re.compile(hook["files"])


@pytest.mark.parametrize(
    ("path", "blocked"),
    [
        ("src/__pycache__/a.cpython-314.pyc", True),
        ("a.pyc", True),
        (".DS_Store", True),
        ("music/.DS_Store", True),
        ("._a.mp3", True),
        ("music/._앨범", True),
        ("docs/pycache.md", False),
        ("a._b.txt", False),
        (".github/workflows/ci.yml", False),
        ("src/__init__.py", False),
        ("DS_Store.md", False),
    ],
)
def test_hook_blocks_cache_and_finder_files_only(
    on: Path, path: str, blocked: bool
) -> None:
    pattern = hook_pattern((on / ".pre-commit-config.yaml").read_text())
    assert bool(pattern.search(path)) is blocked


def test_aind_uses_same_hook_pattern(on: Path) -> None:
    mine = hook_pattern((ROOT / ".pre-commit-config.yaml").read_text())
    theirs = hook_pattern((on / ".pre-commit-config.yaml").read_text())
    assert mine.pattern == theirs.pattern


def test_scratch_folder_is_new_locked_and_removed(tmp_path: Path) -> None:
    import importlib.util
    import sys

    spec = importlib.util.spec_from_file_location(
        "scratch", ROOT / "template/scripts/scratch.py"
    )
    assert spec and spec.loader
    scratch = importlib.util.module_from_spec(spec)
    sys.modules["scratch"] = scratch
    spec.loader.exec_module(scratch)
    with (
        scratch.folder("job", root=tmp_path) as a,
        scratch.folder("job", root=tmp_path) as b,
    ):
        assert a != b, "두 일이 한 폴더를 함께 쓴다"
        assert scratch.locked(a) and scratch.locked(b)
    assert not a.exists() and not b.exists(), "끝난 폴더를 지우지 않았다"
    with pytest.raises(RuntimeError), scratch.folder("job", root=tmp_path) as c:
        raise RuntimeError("실패")
    assert c.exists() and not scratch.locked(c), "실패한 폴더는 남기고 잠금을 푼다"
    with pytest.raises(ValueError), scratch.folder("../밖", root=tmp_path):
        pass
