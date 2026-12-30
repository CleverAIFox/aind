"""버전 태그 규칙(ADR-0025): 설명 있는 태그, 옮기지 않음, 시험판 형식."""

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TAG = ROOT / "scripts/release_tag.sh"
RELEASE = ROOT / "scripts/release.sh"
NOTES = "## What's Changed\n* feat: 무엇 by @someone in #1"

FAKE_GH = """#!/usr/bin/env bash
# 가짜 gh: generate-notes는 정해진 목록을 주고, release create는 인자를 적어 둔다.
if [[ "$1" == api ]]; then
    printf '%s' "$FAKE_NOTES"
    exit 0
fi
if [[ "$1" == release && "$2" == create ]]; then
    printf '%s\\n' "$@" > "$GH_LOG"
    exit 0
fi
echo "가짜 gh가 모르는 명령: $*" >&2
exit 1
"""


def git(cwd: Path, *args: str) -> str:
    """Git을 돌려 표준 출력을 준다."""
    done = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


@pytest.fixture
def work(tmp_path: Path) -> tuple[Path, Path, dict[str, str]]:
    """커밋 하나와 원격(bare) 하나가 있는 저장소, 가짜 gh를 앞에 둔 PATH."""
    remote = tmp_path / "remote.git"
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    git(repo, "config", "user.email", "t@example.com")
    git(repo, "config", "user.name", "t")
    git(repo, "config", "tag.gpgSign", "false")
    (repo / "a.txt").write_text("a")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "first")
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH)
    gh.chmod(0o755)
    env = {
        **os.environ,
        "PATH": f"{bin_dir}{os.pathsep}{os.environ['PATH']}",
        "FAKE_NOTES": NOTES,
        "GH_LOG": str(tmp_path / "gh.log"),
    }
    return repo, remote, env


def tag_release(repo: Path, env: dict[str, str], version: str):
    """release_tag.sh를 지금 커밋에 돌린다."""
    sha = git(repo, "rev-parse", "HEAD")
    return subprocess.run(
        ["bash", str(TAG), version, sha],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def test_pushes_annotated_tag_with_change_list(work) -> None:
    """원격에 올라간 태그는 설명 있는 태그이고, 설명에 변경 목록이 들어간다."""
    repo, remote, env = work
    done = tag_release(repo, env, "0.9.4")
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(remote, "cat-file", "-t", "v0.9.4") == "tag"
    message = git(remote, "tag", "-l", "--format=%(contents)", "v0.9.4")
    assert "* feat: 무엇" in message
    args = Path(env["GH_LOG"]).read_text().splitlines()
    assert args[:3] == ["release", "create", "v0.9.4"]
    assert "--verify-tag" in args
    assert "--notes-from-tag" in args
    assert "--prerelease" not in args
    assert "--generate-notes" not in args


def test_heading_lines_survive_in_tag(work) -> None:
    """#으로 시작하는 줄(제목 줄)이 주석으로 지워지지 않고 태그 설명에 그대로 남는다."""
    repo, remote, env = work
    done = tag_release(repo, env, "0.9.4")
    assert done.returncode == 0, done.stdout + done.stderr
    message = git(remote, "tag", "-l", "--format=%(contents)", "v0.9.4")
    assert "## What's Changed" in message.splitlines()


def test_existing_tag_is_not_moved(work) -> None:
    """같은 번호를 다시 내면 멈추고, 원격 태그는 처음 커밋을 그대로 가리킨다."""
    repo, remote, env = work
    assert tag_release(repo, env, "0.9.4").returncode == 0
    first = git(remote, "rev-parse", "v0.9.4^{commit}")
    (repo / "a.txt").write_text("b")
    git(repo, "commit", "-q", "-am", "second")
    git(repo, "tag", "-d", "v0.9.4")  # 로컬에 없어도 원격을 보고 멈춰야 한다
    Path(env["GH_LOG"]).unlink()
    again = tag_release(repo, env, "0.9.4")
    assert again.returncode == 1
    assert "옮기거나 지우지 않습니다" in again.stdout
    assert git(remote, "rev-parse", "v0.9.4^{commit}") == first
    assert not Path(env["GH_LOG"]).exists(), "멈춘 뒤에 Release를 만들었다"


def test_release_candidate_is_prerelease(work) -> None:
    """시험판(-rc.번호)은 GitHub에 시험판으로 낸다."""
    repo, remote, env = work
    done = tag_release(repo, env, "0.10.0-rc.1")
    assert done.returncode == 0, done.stdout + done.stderr
    assert git(remote, "cat-file", "-t", "v0.10.0-rc.1") == "tag"
    assert "--prerelease" in Path(env["GH_LOG"]).read_text().splitlines()


@pytest.mark.parametrize(
    "version", ["0.9", "v0.9.4", "0.9.4-beta.1", "0.9.4-rc", "0.9.4-rc.x", "1.2.3.4"]
)
def test_release_rejects_other_version_forms(version: str, tmp_path: Path) -> None:
    """just release는 주.부.수와 주.부.수-rc.번호만 받고, 다른 것은 먼저 멈춘다."""
    done = subprocess.run(
        ["bash", str(RELEASE), version],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 1
    assert "주.부.수-rc.번호" in done.stdout


def test_release_uses_tag_script_and_stops_rc_before_spreading() -> None:
    """release.sh는 태그를 release_tag.sh로만 만들고, 시험판은 Renovate 전에 끝난다."""
    body = RELEASE.read_text("utf-8")
    assert "gh release create" not in body
    tag = body.index('bash scripts/release_tag.sh "$1" "$sha"')
    stop = body.index('if [[ "$1" == *-rc.* ]]; then')
    assert tag < stop < body.index("gh workflow run renovate.yml")
