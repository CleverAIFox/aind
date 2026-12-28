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


def test_only_threes_count_and_owner_only(fake_gh) -> None:
    """세 번 넘은 것만 후보다. 주인이 아닌 사람의 실행은 세지 않는다."""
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
    assert hooks["ruff check"] == {"Passed": 2, "Failed": 0}
    assert hooks["trim trailing whitespace"]["Failed"] == 1
    assert first is not None


def test_unused_list_skips_safety(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """안 쓴 버튼, 안 걸린 훅, 시험 없는 스킬이 나오고, 안전장치는 나오지 않는다."""
    log = tmp_path / "p" / "s.jsonl"
    log.parent.mkdir()
    log.write_text(
        "\n".join(
            [
                entry("just check"),
                entry(
                    result="ruff check....Passed\nDetect hardcoded secrets....Passed"
                ),
            ]
        )
        + "\n",
        "utf-8",
    )
    monkeypatch.setenv("AIND_TRANSCRIPTS", str(tmp_path))
    monkeypatch.setattr(
        unused, "recipes", lambda repo: {"check", "release", "set", "secret"}
    )
    monkeypatch.setattr(unused, "skills_without_trials", lambda repo: ["helper"])
    found = unused.find(60, ["o/r"])
    text = "\n".join(found.items)
    assert "`just release`" in text and "`just check`" not in text
    assert "`just set`" not in unused.markdown(found)  # 지시어는 레시피가 아니다
    assert "`just secret`" not in text  # 안전장치
    assert "`ruff check`" in text and "hardcoded secrets" not in text
    assert "스킬 `helper`(r)" in text
    assert any("일치뿐이다" in n for n in found.notes)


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
