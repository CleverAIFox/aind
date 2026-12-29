"""개선 제안함(proposals.py), 안 쓰는 것(unused.py), 스킬 시험(skill_trial.py) 시험.

GitHub는 건드리지 않는다. 함수에 가짜 자료를 넣어 본다(aind#115).
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "template/scripts"))

import proposals  # noqa: E402
import skill_trial  # noqa: E402
import unused  # noqa: E402


def now(days_ago: int = 0) -> str:
    """GitHub 모양의 시각."""
    t = datetime.now(UTC) - timedelta(days=days_ago)
    return t.isoformat().replace("+00:00", "Z")


@pytest.fixture
def fake_gh(monkeypatch: pytest.MonkeyPatch):
    """gh_json을 가짜 답으로 바꾼다. 답은 (인자에 들어갈 글, 답) 목록."""
    answers: list[tuple[str, object]] = []

    def gh_json(*args: str) -> object:
        joined = " ".join(args)
        for needle, answer in answers:
            if needle in joined:
                return answer
        return []

    monkeypatch.setattr(proposals, "gh_json", gh_json)
    return answers


def test_only_threes_count_and_owner_only(
    fake_gh, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """세 번 넘은 것만 후보다. 주인이 아닌 사람의 실행은 세지 않는다."""
    monkeypatch.setattr(proposals, "PREVENTED", tmp_path / "none.json")
    reopen = [
        {
            "event": "reopened",
            "actor": {"login": "github-actions[bot]"},
            "created_at": now(1),
            "issue": {"html_url": f"https://x/issues/{n}"},
        }
        for n in range(3)
    ]
    reopen.append(
        {
            "event": "reopened",
            "actor": {"login": "someone"},
            "created_at": now(1),
            "issue": {"html_url": "https://x/issues/99"},
        }
    )
    prs = [
        {
            "title": "fix(guard): a",
            "url": f"https://x/pull/{n}",
            "mergedAt": now(1),
            "author": {"login": "CleverAIFox"},
        }
        for n in range(2)
    ]
    prs.append(
        {
            "title": "fix(guard): b",
            "url": "https://x/pull/9",
            "mergedAt": now(1),
            "author": {"login": "stranger"},
        }
    )
    runs = {
        "workflow_runs": [
            {
                "id": n,
                "name": "ci",
                "html_url": f"https://x/runs/{n}",
                "actor": {"login": "app/cleverfox-agent" if n else "stranger"},
            }
            for n in range(4)
        ]
    }
    jobs = {
        "jobs": [
            {
                "name": "check",
                "conclusion": "failure",
                "steps": [{"name": "ruff", "conclusion": "failure"}],
            }
        ]
    }
    fake_gh += [
        ("issues/events", reopen),
        ("/jobs", jobs),
        ("actions/runs?", runs),
        ("pr list", prs),
    ]
    got = {s.key: s.count for s in proposals.collect(["o/r"], 7)}
    assert got == {"issue-reopened": 3, "ci:ci / check / ruff": 3}


def test_choose_limits_dedupes_and_never_loosens() -> None:
    """이미 낸 것과 느슨하게 하자는 것을 빼고, 많은 것부터 3개."""
    s = [proposals.Signal(f"k{n}", "t", "w", count=n) for n in range(3, 9)]
    s.append(proposals.Signal("bad", "t", "w", count=99, ask="가드를 끄자"))
    picked = proposals.choose(s, {"k8"})
    assert [x.key for x in picked] == ["k7", "k6", "k5"]


def test_body_has_cases_marker_and_waits_for_user() -> None:
    """본문에 사례, 자리 정하기, 사용자 결정 칸, 열쇠 표시가 있다."""
    s = proposals.Signal("ci:x", "제목", "무엇", links=["https://x/1"], count=3)
    text = proposals.body(s)
    assert "- https://x/1" in text
    assert "- [ ] 사용자 결정" in text
    assert "아무것도 바꾸지 않는다" in text
    assert "<!-- 제안: ci:x -->" in text


def test_dry_run_posts_nothing(monkeypatch: pytest.MonkeyPatch, capsys) -> None:
    """--post가 없으면 gh issue create를 부르지 않는다."""
    calls: list[list[str]] = []
    monkeypatch.setattr(
        proposals.repos, "run", lambda cmd, **_: calls.append(cmd) or ""
    )
    monkeypatch.setattr(proposals.repos, "load", lambda: [])
    monkeypatch.setattr(
        proposals,
        "collect",
        lambda names, days: [proposals.Signal("k", "t", "w", ["u"] * 3, 3)],
    )
    monkeypatch.setattr(proposals, "unused_signal", lambda: None)
    monkeypatch.setattr(proposals, "already", lambda keys: set())
    assert proposals.main([]) == 0
    assert not [c for c in calls if "create" in c]
    assert "보기만 했다" in capsys.readouterr().out
    assert proposals.main(["--post"]) == 0
    assert [c for c in calls if "create" in c]


def entry(command: str = "", result: str = "", days_ago: int = 1) -> str:
    """대화 기록 한 줄."""
    content = []
    if command:
        content.append(
            {"type": "tool_use", "name": "Bash", "input": {"command": command}}
        )
    if result:
        content.append({"type": "tool_result", "content": result})
    return json.dumps({"timestamp": now(days_ago), "message": {"content": content}})


def test_transcript_counts_commands_and_hooks(tmp_path: Path) -> None:
    """명령 자리의 just만 세고, 훅의 Passed/Failed를 센다. 창 밖은 뺀다."""
    log = tmp_path / "p" / "s.jsonl"
    log.parent.mkdir()
    lines = [
        entry("cd x && just check && SHIP_BODY_FILE=a just ship 'm'"),
        entry("cat > b <<'EOF'\n본문의 just release는 세지 않는다\nEOF"),
        entry(result="ruff check........Passed\ntrim trailing whitespace....Failed"),
        entry(result="ruff check........Passed"),
        entry("just clean", days_ago=90),
    ]
    log.write_text("\n".join(lines) + "\n", "utf-8")
    start = datetime.now(UTC) - timedelta(days=60)
    used, hooks, first = unused.read_log([log], start)
    assert set(used) == {"check", "ship"}
    assert (hooks["ruff check"]["Passed"], hooks["ruff check"]["Failed"]) == (2, 0)
    assert hooks["trim trailing whitespace"]["Failed"] == 1
    assert first is not None


def long_log(tmp_path: Path, lines: list[str]) -> None:
    """61일 전부터의 대화 기록(기록이 60일보다 길다)."""
    log = tmp_path / "p" / "s.jsonl"
    log.parent.mkdir(exist_ok=True)
    old = entry("just check", days_ago=61)
    log.write_text("\n".join([old, *lines]) + "\n", "utf-8")


OLD = datetime.now(UTC) - timedelta(days=200)


def source(justfile: str, scripts: dict[str, str] | None = None, born=None):
    """가짜 저장소: 모든 줄이 ``born``(기본 200일 전)에 생겼다."""
    n = justfile.count("\n") + 2
    return unused.Source(justfile, {k: born or OLD for k in range(1, n)}, scripts or {})


def no_skills(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(unused, "skills_without_trials", lambda repo: [])


def test_unused_list_skips_safety(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """안 쓴 버튼, 안 걸린 훅, 시험 없는 스킬이 나오고, 안전장치는 나오지 않는다."""
    long_log(
        tmp_path,
        [
            entry("just check"),
            entry(result="ruff check....Passed\nDetect hardcoded secrets....Passed"),
        ],
    )
    monkeypatch.setenv("AIND_TRANSCRIPTS", str(tmp_path))
    monkeypatch.setattr(unused, "KEEP", tmp_path / "keep.txt")
    jf = "set x\ncheck:\n    a\nrelease:\n    b\nsecret:\n    c\n"
    monkeypatch.setattr(unused, "fetch", lambda repo: source(jf))
    monkeypatch.setattr(unused, "skills_without_trials", lambda repo: ["helper"])
    monkeypatch.setattr(unused, "skill_born", lambda repo, skill: OLD)
    found = unused.find(60, ["o/r"])
    text = "\n".join(found.items)
    assert "`just release`" in text and "`just check`" not in text
    assert "`just set`" not in unused.markdown(found)  # 지시어는 레시피가 아니다
    assert "`just secret`" not in text  # 안전장치
    assert "hardcoded secrets" not in text
    assert "스킬 `helper`(r)" in text
    assert not any("일치뿐이다" in n for n in found.notes)


def test_short_log_proposes_no_buttons_or_hooks(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """기록이 60일보다 짧으면 버튼과 훅은 제안하지 않는다(aind#177)."""
    log = tmp_path / "p" / "s.jsonl"
    log.parent.mkdir()
    log.write_text(entry(result="ruff check....Passed", days_ago=5) + "\n", "utf-8")
    monkeypatch.setenv("AIND_TRANSCRIPTS", str(tmp_path))
    monkeypatch.setattr(unused, "fetch", lambda repo: source("release:\n    b\n"))
    no_skills(monkeypatch)
    found = unused.find(60, ["o/r"])
    assert found.items == []
    assert any("버튼과 훅은 제안하지 않았다" in n for n in found.notes)


def test_called_buttons_count_as_used(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """스크립트나 다른 레시피가 부르는 버튼, 같은 스크립트를 부르는 버튼은 쓴 것이다."""
    long_log(tmp_path, [])
    monkeypatch.setenv("AIND_TRANSCRIPTS", str(tmp_path))
    monkeypatch.setattr(unused, "KEEP", tmp_path / "keep.txt")
    jf = (
        "setup:\n    a\n"
        "release-check:\n    python3 scripts/release_check.py\n"
        "prep:\n    b\n"
        "all: prep\n    just lint\n"
        "lint:\n    c\n"
        "lonely:\n    python3 scripts/lonely.py\n"
    )
    scripts = {
        "new_repo.sh": "just setup\n",
        "release.sh": "python3 scripts/release_check.py || true\n",
    }
    monkeypatch.setattr(unused, "fetch", lambda repo: source(jf, scripts))
    no_skills(monkeypatch)
    text = "\n".join(unused.find(60, ["o/r"]).items)
    for name in ("setup", "release-check", "prep", "lint"):
        assert f"`just {name}`" not in text, name
    assert "`just lonely`" in text and "`just all`" in text


def test_young_and_kept_are_not_proposed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """생긴 지 60일 안 된 버튼·스킬·훅과, 까닭을 적어 둔 버튼은 제안하지 않는다."""
    long_log(tmp_path, [entry(result="new hook....Passed", days_ago=3)])
    monkeypatch.setenv("AIND_TRANSCRIPTS", str(tmp_path))
    keep = tmp_path / "keep.txt"
    keep.write_text("# 주석\nagent-key 키를 바꿀 때만 쓴다\n", "utf-8")
    monkeypatch.setattr(unused, "KEEP", keep)
    young = datetime.now(UTC) - timedelta(days=3)
    jf = "agent-key:\n    a\nfresh:\n    b\nstale:\n    c\n"
    src = source(jf)
    src.born[3] = young  # fresh의 머리 줄
    monkeypatch.setattr(unused, "fetch", lambda repo: src)
    monkeypatch.setattr(unused, "skills_without_trials", lambda repo: ["new"])
    monkeypatch.setattr(unused, "skill_born", lambda repo, skill: young)
    found = unused.find(60, ["o/r"])
    text = "\n".join(found.items)
    assert "`just stale`" in text
    assert "`just agent-key`" not in text and "`just fresh`" not in text
    assert "new hook" not in text and "스킬 `new`" not in text
    assert unused.keep() == {"agent-key": "키를 바꿀 때만 쓴다"}


def reopen_events(days_ago: int, n: int = 3) -> list[dict]:
    """issue-checklist가 다시 연 이벤트 n개."""
    return [
        {
            "event": "reopened",
            "actor": {"login": "github-actions[bot]"},
            "created_at": now(days_ago),
            "issue": {"html_url": f"https://x/issues/{days_ago}-{k}"},
        }
        for k in range(n)
    ]


def test_prevented_mistake_counts_only_after_guard(
    fake_gh, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """막는 장치가 들어온 뒤에 다시 난 것만 센다. 장치가 없는 저장소는 갱신 대기다."""
    reg = tmp_path / "prevented.json"
    reg.write_text(
        json.dumps(
            [
                {
                    "key": "issue-reopened",
                    "by": ["x#1"],
                    "merged": now(10),
                    "paths": ["scripts/closes.py"],
                }
            ]
        ),
        "utf-8",
    )
    monkeypatch.setattr(proposals, "PREVENTED", reg)
    monkeypatch.setattr(proposals, "WAITING", [])
    guarded = [{"commit": {"committer": {"date": now(4)}}}]
    fake_gh += [
        ("repos/o/a/commits?path=", guarded),
        ("repos/o/a/issues/events", reopen_events(6) + reopen_events(2, 2)),
        ("repos/o/b/issues/events", reopen_events(1, 5)),
    ]
    got = {s.key: s.count for s in proposals.collect(["o/a", "o/b"], 30)}
    assert "issue-reopened" not in got  # 장치 뒤로는 2건뿐, b는 장치가 없다
    assert proposals.WAITING == [
        "o/b: issue-reopened를 막는 장치가 아직 없다(갱신 대기)"
    ]
    fake_gh.insert(0, ("repos/o/a/issues/events", reopen_events(2, 3)))
    got = {s.key: s.count for s in proposals.collect(["o/a"], 30)}
    assert got.get("issue-reopened") == 3


def pr(n: int, title: str, cause: str | None) -> dict:
    """병합된 PR. ``cause``가 있으면 「계기가 된 실패」 칸에 실패 기록을 링크한다."""
    note = (
        f"[실패](https://github.com/CleverAIFox/vault/blob/main/50-incidents/{cause}.md)"
        if cause
        else "없음: 새 기능"
    )
    return {
        "title": title,
        "url": f"https://x/pull/{n}",
        "mergedAt": now(1),
        "author": {"login": "CleverAIFox"},
        "body": f"## 근거\n\nx\n\n## 계기가 된 실패\n\n{note}\n\n## 다음\n\n없음",
    }


def test_fixes_group_by_cause_not_scope(
    fake_gh, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """같은 범위라도 원인이 다르면 묶지 않고, 원인이 같으면 범위가 달라도 묶는다."""
    monkeypatch.setattr(proposals, "PREVENTED", tmp_path / "none.json")
    prs = [
        pr(1, "fix(api): 답이 사라짐", None),
        pr(2, "fix(api): 진행 표시", "a"),
        pr(3, "fix(api): 오류 원문", "b"),
        pr(4, "fix(ui): x", "c"),
        pr(5, "fix: y", "c"),
        pr(6, "fix(db)!: z", "c"),
        pr(7, "feat(ui): 기능", "c"),
    ]
    fake_gh += [("pr list", prs)]
    got = {s.key: s.count for s in proposals.collect(["o/r"], 7)}
    assert got == {"cause:50-incidents/c.md": 3}


def test_recipe_parse_skips_keywords() -> None:
    """justfile의 레시피 이름을 읽고, set 같은 지시어는 뺀다."""
    text = (
        "set positional-arguments\n\n# x\n[group('a')]\ncheck:\n    a\n"
        'ship msg evidence="":\n    b\n'
    )
    assert set(unused.RECIPE.findall(text)) - unused.KEYWORDS == {"check", "ship"}


FAKE_AGENT = """import os, pathlib, sys
sys.stdin.read()
on = pathlib.Path(".agents/skills/s/SKILL.md").exists()
pathlib.Path("out.txt").write_text("ok" if on else "no")
"""


def make_repo(tmp_path: Path, tasks: list[dict], agent: str = FAKE_AGENT) -> Path:
    """스킬 하나와 과제가 든 git 저장소."""
    repo = tmp_path / "repo"
    skill = repo / ".agents/skills/s"
    (skill / "trials").mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: s\n---\n", "utf-8")
    (repo / "agent.py").write_text(agent, "utf-8")
    spec = {"runner": [sys.executable, "agent.py"], "tasks": tasks}
    (skill / "trials/tasks.json").write_text(json.dumps(spec), "utf-8")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"],
        cwd=repo,
        check=True,
    )
    return repo


CHECK_OK = [
    sys.executable,
    "-c",
    "import pathlib,sys; sys.exit(pathlib.Path('out.txt').read_text()!='ok')",
]


def test_trial_merges_only_when_better(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """스킬이 있어야 되는 과제면 합친다. 기록에 모델과 수가 남는다."""
    repo = make_repo(
        tmp_path, [{"id": f"t{n}", "prompt": "p", "check": CHECK_OK} for n in range(3)]
    )
    monkeypatch.setattr(skill_trial, "ROOT", repo)
    monkeypatch.setattr(skill_trial, "WORK", tmp_path / "work")
    assert skill_trial.run("s", "m1") == 0
    rec = json.loads((repo / ".agents/skills/s/trials.json").read_text())
    assert rec["decision"] == "합친다" and rec["model"] == "m1"
    assert rec["results"]["t0"] == {"off": 0, "on": 3}
    assert skill_trial.check("s", "m1") == 0
    assert skill_trial.check("s", "m2") == 1  # 모델이 바뀌면 다시 시험


def test_trial_discards_when_not_better(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """스킬 없이도 되면 버리고 까닭을 남긴다. 과제가 3개가 아니면 멈춘다."""
    always = [sys.executable, "-c", "pass"]
    repo = make_repo(
        tmp_path, [{"id": f"t{n}", "prompt": "p", "check": always} for n in range(3)]
    )
    monkeypatch.setattr(skill_trial, "ROOT", repo)
    monkeypatch.setattr(skill_trial, "WORK", tmp_path / "work")
    assert skill_trial.run("s", "m1") == 1
    rec = json.loads((repo / ".agents/skills/s/trials.json").read_text())
    assert rec["decision"] == "버린다" and "나아지지 않았다" in rec["why"]
    spec = repo / ".agents/skills/s/trials/tasks.json"
    spec.write_text(json.dumps({"tasks": []}))
    with pytest.raises(skill_trial.Refused, match="3개"):
        skill_trial.load_tasks("s")


def test_verdict_worse_on_one_task() -> None:
    """한 과제라도 나빠지면 버린다."""
    got = skill_trial.verdict({"a": {"off": 0, "on": 3}, "b": {"off": 2, "on": 1}})
    assert got[0] == "버린다" and "b" in got[1]


def test_bundle_has_prompt_and_all_signals(tmp_path: Path) -> None:
    """비교 묶음에 지시문과 신호 전부가 들어간다. 지시문은 느슨하게 하지 말라고 한다."""
    sig = [proposals.Signal(f"k{n}", "t", "w", ["u"], 3) for n in range(5)]
    path = tmp_path / "b.json"
    proposals.bundle(sig, path, 7)
    data = json.loads(path.read_text("utf-8"))
    assert len(data["signals"]) == 5 and data["days"] == 7
    assert "느슨하게 하자는 제안은 하지 않는다" in data["prompt"]


def test_blind_compare_hides_then_reveals(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """비교지에는 누가 썼는지가 없고, 고른 뒤에 열쇠로 밝힌다."""
    import blind_compare

    monkeypatch.setattr(blind_compare, "OUT", tmp_path / "c")
    a, b = tmp_path / "a.md", tmp_path / "b.md"
    a.write_text("클로드의 제안", "utf-8")
    b.write_text("헤르메스의 제안", "utf-8")
    assert blind_compare.make(a, b) == 0
    sheet = (tmp_path / "c/sheet.md").read_text("utf-8")
    assert "Claude" not in sheet and "Hermes" not in sheet
    assert "클로드의 제안" in sheet and "헤르메스의 제안" in sheet
    key = json.loads((tmp_path / "c/key.json").read_text("utf-8"))
    assert sorted(key.values()) == ["Claude", "Hermes"]
    assert blind_compare.reveal("가") == 0
    result = json.loads((tmp_path / "c/result.json").read_text("utf-8"))
    assert result["author"] == key["가"]


def test_cause_reads_incident_link_only_in_its_section() -> None:
    """원인은 「계기가 된 실패」 칸의 실패 기록 링크뿐이다. 다른 칸은 보지 않는다."""
    link = "https://github.com/o/notes/blob/main/50-incidents/a b.md"
    body = f"## 근거\n\n[x]({link})\n\n## 계기가 된 실패\n\n없음: 새 기능\n"
    assert proposals.cause(body) is None
    body = f"## 계기가 된 실패\n\n[실패]({link.replace(' ', '%20')})\n\n## 다음\n"
    assert proposals.cause(body) == "50-incidents/a%20b.md"
