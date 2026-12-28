"""``just sync``가 부르는 upstream.py 시험.

임시 폴더에 원격과 저장소 셋을 만든다. GitHub는 가짜 ``gh``다. 실제 원격과 이슈는
건드리지 않는다.
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
from pathlib import Path
from types import ModuleType
from urllib.parse import quote

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/upstream.py"
NOTE = "60-sources/좋은 자료(저자).md"
MOVED = "60-sources/좋은 자료(저자, 2판).md"
TEXT = "처음\n" + "길게 이어지는 본문\n" * 20

# 이슈 하나를 파일로 흉내 낸다. 받은 명령은 log에 남긴다.
FAKE_GH = """#!/usr/bin/env python3
import json, os, pathlib, sys
box = pathlib.Path(os.environ["FAKE_GH"])
if (box / "down").exists():
    sys.exit("연결 실패")
a = sys.argv[1:]
issue = box / "issue.json"
now = json.loads(issue.read_text()) if issue.exists() else None
if a[1] == "list":
    print(json.dumps([now] if now else []))
    sys.exit()
with (box / "log").open("a") as f:
    f.write(a[1] + "\\n")
if a[1] == "create":
    title = a[a.index("--title") + 1]
    new = {"number": 7, "title": title, "body": sys.stdin.read()}
    issue.write_text(json.dumps(new))
    print("https://github.com/x/y/issues/7")
elif a[1] == "edit":
    issue.write_text(json.dumps(now | {"body": sys.stdin.read()}))
elif a[1] == "close":
    issue.unlink()
"""


@pytest.fixture(scope="module")
def up() -> ModuleType:
    spec = importlib.util.spec_from_file_location("upstream", SCRIPT)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def commit(repo: Path, day: int, message: str = "docs: 고침") -> None:
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "GIT_COMMITTER_DATE": f"2026-01-{day:02} 00:00 +0000",
    }
    subprocess.run(["git", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", message], cwd=repo, check=True, env=env)


class World:
    """원격 둘, 그 클론, 하위 저장소 하나, 가짜 GitHub."""

    def __init__(self, tmp: Path) -> None:
        self.root = tmp / "dev"
        self.here = self.root / "ptah"
        self.vault = tmp / "remote/vault"
        self.aind = tmp / "remote/aind"
        self.gh = tmp / "gh"
        self.gh.mkdir()
        for repo in (self.vault, self.aind, self.here):
            subprocess.run(["git", "init", "-qb", "main", repo], check=True)
        self.write(self.vault, NOTE, TEXT, 1)
        self.write(self.aind, "a", "1", 1)
        self.tag("v0.9.0")
        for repo in (self.vault, self.aind):
            clone = ["git", "clone", "-q", repo, self.root / repo.name]
            subprocess.run(clone, check=True)
        answers = "_commit: v0.9.0\n"
        (self.here / ".copier-answers.yml").write_text(answers, encoding="utf-8")
        self.link(NOTE, 5)

    def write(self, repo: Path, name: str, text: str, day: int, msg: str = "x") -> None:
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
        commit(repo, day, msg)

    def tag(self, name: str) -> None:
        subprocess.run(["git", "tag", name], cwd=self.aind, check=True)

    def link(self, note: str, day: int) -> None:
        url = "https://github.com/CleverAIFox/vault/blob/main/" + quote(note)
        self.write(self.here, "docs/adr/0001-결정.md", f"[자료]({url})", day)

    def rename(self, old: str, new: str, day: int) -> None:
        (self.vault / old).rename(self.vault / new)
        commit(self.vault, day)

    @property
    def issue(self) -> dict[str, str] | None:
        path = self.gh / "issue.json"
        return json.loads(path.read_text()) if path.exists() else None

    @property
    def log(self) -> list[str]:
        path = self.gh / "log"
        return path.read_text().split() if path.exists() else []


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    w = World(tmp_path)
    tool = tmp_path / "bin/gh"
    tool.parent.mkdir()
    tool.write_text(FAKE_GH, encoding="utf-8")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tool.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_GH", str(w.gh))
    monkeypatch.chdir(w.here)
    return w


def test_nothing_new(up, world, capsys):
    assert up.main([]) == 0
    assert "새로 볼 것이 없다" in capsys.readouterr().out
    assert world.issue is None


def test_changed_note_is_listed_without_issue(up, world, capsys):
    world.write(world.vault, NOTE, TEXT + "정정", 9, "docs: 수치 정정")
    assert up.main([]) == 0
    out = capsys.readouterr().out
    assert "수치 정정" in out and "새로 볼 것이 없다" not in out
    assert world.issue is None


def test_looking_again_clears_the_list(up, world, capsys):
    world.write(world.vault, NOTE, TEXT + "정정", 9)
    doc = world.here / "docs/adr/0001-결정.md"
    text = doc.read_text(encoding="utf-8") + "\n다시 봄"
    world.write(world.here, "docs/adr/0001-결정.md", text, 10)
    up.main([])
    assert "새로 볼 것이 없다" in capsys.readouterr().out


def test_broken_link_opens_one_issue_with_new_name(up, world):
    world.rename(NOTE, MOVED, 9)
    up.main([])
    assert world.issue is not None
    assert "docs/adr/0001-결정.md" in world.issue["body"]
    assert f"지금 이름: `{MOVED}`" in world.issue["body"]
    up.main([])
    assert world.log == ["create"]  # 같은 내용이면 다시 만들지도 고치지도 않는다


def test_new_name_is_followed_through_two_renames(up, world):
    world.rename(NOTE, "60-sources/중간.md", 9)
    world.rename("60-sources/중간.md", MOVED, 10)
    up.main([])
    assert world.issue is not None and MOVED in world.issue["body"]


def test_removed_note(up, world):
    (world.vault / NOTE).unlink()
    commit(world.vault, 9)
    up.main([])
    assert world.issue is not None and "찾지 못함" in world.issue["body"]


def test_issue_is_edited_then_closed(up, world):
    world.rename(NOTE, MOVED, 9)
    up.main([])
    world.write(world.here, "b.md", _url("30-concepts/없는 노트.md"), 10)
    up.main([])
    assert world.issue is not None and "없는 노트" in world.issue["body"]
    world.write(world.here, "b.md", "고침", 11)
    world.link(MOVED, 11)
    up.main([])
    assert world.issue is None
    assert world.log == ["create", "edit", "close"]


def _url(note: str) -> str:
    return "<https://github.com/CleverAIFox/vault/blob/main/" + quote(note) + ">"


def test_dry_run_leaves_issue_alone(up, world, capsys):
    world.rename(NOTE, MOVED, 9)
    assert up.main(["--dry-run"]) == 0
    assert "깨진 vault 링크" in capsys.readouterr().out
    assert world.issue is None


def test_unseen_vault_does_not_close_issue(up, world, capsys):
    world.rename(NOTE, MOVED, 9)
    up.main([])
    world.vault.rename(world.vault.with_name("끊김"))
    world.link("60-sources/다른.md", 11)
    assert up.main([]) == 0
    assert "보지 못했다" in capsys.readouterr().out
    assert world.log == ["create"]


def test_new_template(up, world, capsys):
    world.write(world.aind, "a", "2", 9)
    world.tag("v0.10.0")
    up.main([])
    assert "v0.10.0" in capsys.readouterr().out


def test_missing_folder_is_told(up, world, capsys):
    (world.root / "aind").rename(world.root / "옮김")
    assert up.main([]) == 0
    out = capsys.readouterr().out
    assert "aind 폴더가 없어" in out and "새로 볼 것이 없다" not in out


def test_github_failure_never_blocks(up, world, capsys):
    world.rename(NOTE, MOVED, 9)
    (world.gh / "down").touch()
    assert up.main([]) == 0
    assert "연결 실패" in capsys.readouterr().out


def test_missing_answers_file_never_blocks(up, world, capsys):
    (world.here / ".copier-answers.yml").unlink()
    assert up.main([]) == 0
    out = capsys.readouterr().out
    assert "aind 저장소를 보지 못했다" in out and "새로 볼 것이 없다" not in out


def test_sync_calls_it_before_the_last_loop():
    text = (ROOT / "template/justfile.jinja").read_text(encoding="utf-8")
    sync = text[text.index("\nsync:") :]
    assert sync.index("python3 scripts/sync.py") < sync.index("for b in $(git")
    script = (ROOT / "template/scripts/sync.py").read_text(encoding="utf-8")
    body = script.split("def main()")[1]
    assert body.index('"upstream.py"') < body.index("gone_branches()")
