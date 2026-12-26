"""repos.txt에 저장소를 더하는 일(scripts/repos.py add, `just new`가 부른다) 시험."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/repos.py"
_spec = importlib.util.spec_from_file_location("aind_repos", SCRIPT)
assert _spec and _spec.loader
repos = importlib.util.module_from_spec(_spec)
sys.modules["aind_repos"] = repos
_spec.loader.exec_module(repos)

HEADER = "# 목록\nCleverAIFox/vault ~/dev/vault\n"


def test_add_appends_and_keeps_comments(tmp_path: Path) -> None:
    """끝에 한 줄을 더하고, 주석과 기존 줄은 그대로 둔다. 홈 아래 경로는 ~/로."""
    path = tmp_path / "repos.txt"
    path.write_text(HEADER, "utf-8")
    assert repos.add("tester/fresh", Path.home() / "dev/fresh", path)
    assert path.read_text("utf-8") == HEADER + "tester/fresh ~/dev/fresh\n"
    assert [r.name for r in repos.load(path)] == ["CleverAIFox/vault", "tester/fresh"]


def test_add_skips_duplicate(tmp_path: Path) -> None:
    """같은 GitHub 이름(대소문자 무관)이 있으면 더하지 않는다. 경로가 달라도 같다."""
    path = tmp_path / "repos.txt"
    path.write_text(HEADER, "utf-8")
    assert not repos.add("CleverAIFox/vault", tmp_path / "other", path)
    assert not repos.add("cleveraifox/VAULT", None, path)
    assert path.read_text("utf-8") == HEADER


def test_add_handles_missing_newline_and_file(tmp_path: Path) -> None:
    """끝 줄바꿈이 없으면 붙이고, 파일이 없으면 만든다. 홈 밖 경로는 그대로."""
    path = tmp_path / "repos.txt"
    path.write_text("a/b", "utf-8")
    assert repos.add("c/d", None, path)
    assert path.read_text("utf-8") == "a/b\nc/d\n"
    new = tmp_path / "none.txt"
    assert repos.add("e/f", Path("/opt/f"), new)
    assert new.read_text("utf-8") == "e/f /opt/f\n"


def test_add_rejects_bad_name(tmp_path: Path) -> None:
    """<owner>/<name>이 아니면 거절한다(목록이 깨지지 않게)."""
    path = tmp_path / "repos.txt"
    for bad in ("fresh", "a/b c"):
        try:
            repos.add(bad, None, path)
        except ValueError:
            continue
        raise AssertionError(bad)
    assert not path.exists()


def test_cli_uses_aind_repos(tmp_path: Path) -> None:
    """명령줄은 AIND_REPOS의 파일을 고치고, 두 번째는 '이미 있음'만 알린다."""
    path = tmp_path / "repos.txt"
    path.write_text(HEADER, "utf-8")
    env = {**os.environ, "AIND_REPOS": str(path)}
    cmd = [sys.executable, str(SCRIPT), "add", "tester/fresh", str(tmp_path / "f")]
    first = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    second = subprocess.run(cmd, env=env, capture_output=True, text=True, check=True)
    assert "더함: tester/fresh" in first.stdout
    assert "이미 있음: tester/fresh" in second.stdout
    assert path.read_text("utf-8").count("tester/fresh") == 1
    bad = subprocess.run([sys.executable, str(SCRIPT)], env=env, capture_output=True)
    assert bad.returncode == 2
