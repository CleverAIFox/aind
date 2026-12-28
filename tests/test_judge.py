"""판정 틀(``judge`` 층, ADR-0019)의 가장 작은 판 시험. 판정자는 모두 가짜다.

진짜 모델 시험은 vault#36의 정답이 쌓인 뒤에 한다(사용자 지시 2026-12-28).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
TASK = Path("judge/tasks/example")

ALWAYS_SAME = """import json, sys
q = json.load(sys.stdin)
cites = [{"source": e["source"], "quote": e["text"][:3]} for e in q["evidence"]]
print(json.dumps({"label": "같다", "citations": cites, "confidence": 0.9}))
"""

BAD_QUOTE = """import json, sys
json.load(sys.stdin)
cites = [{"source": "a", "quote": "원문에 없는 말"}]
print(json.dumps({"label": "같다", "citations": cites, "confidence": 0.9}))
"""


@pytest.fixture(scope="module")
def rendered(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """판정 층을 켠 저장소를 한 번 만든다."""
    dst = tmp_path_factory.mktemp("judge") / "repo"
    data = {"project_name": "s", "description": "d", "kind": "code", "judge": True}
    run_copy(str(ROOT), dst, data=data, defaults=True, vcs_ref="HEAD", quiet=True)
    return dst


@pytest.fixture
def repo(rendered: Path, tmp_path: Path) -> Path:
    """시험마다 새 사본."""
    dst = tmp_path / "repo"
    shutil.copytree(rendered, dst)
    return dst


def judge(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """``python3 scripts/judge.py``를 저장소 루트에서 돌린다."""
    return subprocess.run(
        [sys.executable, "scripts/judge.py", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def edit(repo: Path, rel: str, change) -> None:
    """JSON 파일 하나를 고친다."""
    p = repo / TASK / rel
    data = json.loads(p.read_text("utf-8"))
    change(data)
    p.write_text(json.dumps(data, ensure_ascii=False), "utf-8")


def use_judge(repo: Path, code: str) -> None:
    """명부의 판정자를 다른 가짜로 바꾼다."""
    (repo / "other_judge.py").write_text(code, "utf-8")
    edit(
        repo,
        "roster.json",
        lambda r: r["judges"][0].update(command=["python3", "other_judge.py"]),
    )


def records(repo: Path) -> list[dict]:
    """마지막 실행의 기록."""
    files = (repo / TASK / "records").glob("*.jsonl")
    last = max(files, key=lambda f: f.stat().st_mtime_ns)
    return [json.loads(line) for line in last.read_text("utf-8").splitlines()]


def test_layer_is_off_by_default(tmp_path: Path) -> None:
    """기본은 끔: 판정 파일과 버튼이 없다."""
    dst = tmp_path / "off"
    data = {"project_name": "s", "description": "d", "kind": "code"}
    run_copy(str(ROOT), dst, data=data, defaults=True, vcs_ref="HEAD", quiet=True)
    assert not (dst / "judge").exists()
    assert not (dst / "scripts/judge.py").exists()
    assert "judge *args" not in (dst / "justfile").read_text("utf-8")


def test_layer_on_has_button_and_bundle(rendered: Path) -> None:
    """켜면 버튼과 예시 묶음이 생기고, 묶음 검사가 통과한다."""
    assert '\njudge *args:\n    python3 scripts/judge.py "$@"' in (
        rendered / "justfile"
    ).read_text("utf-8")
    assert judge(rendered, "check", "example").returncode == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda r: r["judges"].append(dict(r["judges"][0], id="b")), "하나로 시작"),
        (lambda r: r["judges"][0].update(family="anthropic"), "같은 계열"),
        (lambda r: r["judges"][0].pop("exam"), "exam가 없다"),
    ],
)
def test_check_refuses_bad_roster(repo: Path, change, message: str) -> None:
    """명부가 둘이거나, 생성 모델과 같은 계열이거나, 시험 결과 칸이 없으면 멈춘다."""
    edit(repo, "roster.json", change)
    r = judge(repo, "check", "example")
    assert r.returncode == 1
    assert message in r.stderr


def test_check_refuses_missing_file_and_abstain(repo: Path) -> None:
    """필수 파일이 없거나 라벨에 보류가 없으면 멈춘다."""
    (repo / TASK / "prompt.txt").unlink()
    edit(repo, "task.json", lambda t: t["labels"].remove("보류"))
    r = judge(repo, "check", "example")
    assert r.returncode == 1
    assert "prompt.txt가 없다" in r.stderr
    assert "보류가 없다" in r.stderr


def test_run_needs_passed_final_exam(repo: Path) -> None:
    """시험 전에는 판정하지 않고, 최종 시험에 통과하면 판정하고 기록을 남긴다."""
    inputs = str(TASK / "exam/practice.jsonl")
    before = judge(repo, "run", "example", inputs)
    assert before.returncode == 1
    assert "시험 결과가 없다" in before.stderr
    assert judge(repo, "exam", "example", "final").returncode == 0
    after = judge(repo, "run", "example", inputs)
    assert after.returncode == 0, after.stderr
    rec = records(repo)
    assert [r["conclusion"] for r in rec] == ["같다", "다르다", "같다"]
    first = rec[0]
    assert first["prov"]["agent"]["judge"] == "fake-1"
    assert len(first["prov"]["used"]) == 64
    unfired = {c["card"]: c["why"] for c in first["cards"] if not c["fired"]}
    assert unfired["same-source"] == "ref_a가 없다"
    # p3는 규칙 카드가 정한다(결론 논리: 규칙 먼저).
    by_rule = [c for c in rec[2]["cards"] if c["card"] == "same-source"][0]
    assert by_rule["label"] == "같다"


def test_cache_is_ignored_and_records_are_tracked(repo: Path) -> None:
    """판정 캐시는 git에서 빠지고 기록은 추적된다(사용자 결정 2026-12-28)."""
    assert judge(repo, "exam", "example", "final").returncode == 0
    inputs = str(TASK / "exam/practice.jsonl")
    assert judge(repo, "run", "example", inputs).returncode == 0
    task = repo / TASK
    cache = next((task / "cache").iterdir())
    record = next((task / "records").iterdir())
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    ignored = subprocess.run(
        ["git", "check-ignore", "-q", str(cache)], cwd=repo, check=False
    )
    assert ignored.returncode == 0
    tracked = subprocess.run(
        ["git", "check-ignore", "-q", str(record)], cwd=repo, check=False
    )
    assert tracked.returncode == 1


def test_final_exam_is_locked_and_used_once(repo: Path) -> None:
    """잠근 뒤 바뀐 최종 문제는 쓰지 않고, 최종 문제는 한 번만 쓴다."""
    final = repo / TASK / "exam/final.jsonl"
    original = final.read_text("utf-8")
    final.write_text(original.replace("다르다", "같다", 1), "utf-8")
    changed = judge(repo, "exam", "example", "final")
    assert changed.returncode == 1 and "잠근 뒤 바뀜" in changed.stderr
    final.write_text(original, "utf-8")
    assert judge(repo, "exam", "example", "final").returncode == 0
    again = judge(repo, "exam", "example", "final")
    assert again.returncode == 1 and "한 번만 쓴다" in again.stderr
    # 연습 문제는 몇 번이고 돈다.
    assert judge(repo, "exam", "example", "practice").returncode == 0
    assert judge(repo, "exam", "example", "practice").returncode == 0


def test_failed_judge_cannot_run(repo: Path) -> None:
    """늘 같은 답만 하는 판정자는 비교 대상을 넘지 못해 떨어지고, 판정하지 못한다."""
    use_judge(repo, ALWAYS_SAME)
    exam = judge(repo, "exam", "example", "final")
    assert exam.returncode == 1
    assert "떨어짐" in exam.stdout
    result = json.loads((repo / TASK / "exam/result-fake-1.json").read_text("utf-8"))
    assert result["pass"] is False
    r = judge(repo, "run", "example", str(TASK / "exam/practice.jsonl"))
    assert r.returncode == 1 and "통과하지 않았다" in r.stderr


def test_version_change_needs_new_exam(repo: Path) -> None:
    """통과한 뒤 지시서 판이나 코드북 판이 바뀌면 다시 시험 본다."""
    assert judge(repo, "exam", "example", "final").returncode == 0
    edit(repo, "roster.json", lambda r: r["judges"][0].update(prompt_version="v2"))
    r = judge(repo, "run", "example", str(TASK / "exam/practice.jsonl"))
    assert r.returncode == 1 and "다시 시험 본다: prompt_version" in r.stderr
    edit(repo, "roster.json", lambda r: r["judges"][0].update(prompt_version="v1"))
    edit(repo, "task.json", lambda t: t.update(codebook="v2"))
    r = judge(repo, "run", "example", str(TASK / "exam/practice.jsonl"))
    assert r.returncode == 1 and "codebook" in r.stderr


def test_citation_not_in_evidence_is_not_used(repo: Path) -> None:
    """인용이 근거 원문에 없으면 그 판정을 쓰지 않고 보류한다."""
    assert judge(repo, "exam", "example", "final").returncode == 0
    use_judge(repo, BAD_QUOTE)
    assert (
        judge(repo, "run", "example", str(TASK / "exam/practice.jsonl")).returncode == 0
    )
    rec = records(repo)
    p1 = [c for c in rec[0]["cards"] if c["card"] == "same-concept"][0]
    assert rec[0]["conclusion"] == "보류"
    assert p1["why"] == "인용이 근거 원문에 없음"


def test_cache_and_call_cap(repo: Path) -> None:
    """같은 입력은 다시 부르지 않고, 호출 상한을 넘으면 나머지는 보류한다."""
    assert judge(repo, "exam", "example", "final").returncode == 0
    shutil.rmtree(repo / TASK / "cache")
    edit(repo, "task.json", lambda t: t.update(max_calls=1))
    first = judge(repo, "run", "example", str(TASK / "exam/practice.jsonl"))
    assert "판정자 호출 1번" in first.stdout
    rec = records(repo)
    capped = [c for r in rec for c in r["cards"] if c.get("why") == "비용 상한"]
    assert len(capped) == 2
    again = judge(repo, "run", "example", str(TASK / "exam/practice.jsonl"))
    assert "판정자 호출 1번" in again.stdout
    hits = [c for r in records(repo) for c in r["cards"] if c.get("how") == "캐시"]
    assert len(hits) == 1
