"""판정 틀(``judge`` 층, ADR-0019)의 가장 작은 판 시험. 판정자는 모두 가짜다.

진짜 모델 시험은 vault#36의 정답이 쌓인 뒤에 한다(사용자 지시 2026-12-28).
"""

from __future__ import annotations

import hashlib
import json
import os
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


def judge(
    repo: Path, *args: str, env: dict | None = None
) -> subprocess.CompletedProcess[str]:
    """``python3 scripts/judge.py``를 저장소 루트에서 돌린다."""
    return subprocess.run(
        [sys.executable, "scripts/judge.py", *args],
        cwd=repo,
        capture_output=True,
        text=True,
        env={**os.environ, **(env or {})},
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
    assert not (dst / ".github/workflows/judge-nightly.yml").exists()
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


# 2026-12-28 #29 칸 채우기: 입력 계약, 출력 스키마, 격리, 집계, 보정, 비용, 야간 실행.

SPY = """import json, os, sys
q = json.load(sys.stdin)
with open(os.environ["SPY"], "a", encoding="utf-8") as f:
    seen = {"cwd": os.getcwd(), "files": os.listdir("."), "query": q}
    f.write(json.dumps(seen) + "\\n")
cites = [{"source": e["source"], "quote": e["text"]} for e in q["evidence"][:1]]
print(json.dumps({"label": "같다", "citations": cites, "confidence": 0.9,
                  "usage": {"input_tokens": 100, "output_tokens": 10}}))
"""

# 근거가 둘보다 많을 때(검색을 넓힌 뒤)만 확신한다.
WIDER = """import json, sys
q = json.load(sys.stdin)
cites = [{"source": e["source"], "quote": e["text"]} for e in q["evidence"][:1]]
sure = len(q["evidence"]) > 2
print(json.dumps({"label": "같다", "citations": cites,
                  "confidence": 0.9 if sure else 0.1}))
"""

# 카드 질문에 따라 다른 답을 낸다(판정 카드끼리 갈림).
SPLIT = """import json, sys
q = json.load(sys.stdin)
cites = [{"source": e["source"], "quote": e["text"]} for e in q["evidence"][:1]]
label = "같다" if "같은 개념" in q["question"] else "다르다"
print(json.dumps({"label": label, "citations": cites, "confidence": 0.9}))
"""

BAD_CONFIDENCE = """import json, sys
q = json.load(sys.stdin)
cites = [{"source": e["source"], "quote": e["text"]} for e in q["evidence"][:1]]
print(json.dumps({"label": "같다", "citations": cites, "confidence": 7}))
"""


def passed(repo: Path) -> None:
    """예시 판정자로 최종 시험에 통과해 둔다(명령만 바꾸면 판이 같아 문이 열린다)."""
    assert judge(repo, "exam", "example", "final").returncode == 0


def write_items(repo: Path, items: list[dict]) -> str:
    """입력 파일 하나."""
    path = repo / "in.jsonl"
    path.write_text("".join(json.dumps(i, ensure_ascii=False) + "\n" for i in items))
    return str(path)


def item(n: str, **more: object) -> dict:
    """판정 카드만 발동하는 사례. 번호마다 글이 달라 캐시가 섞이지 않는다."""
    a, b = f"가 나 다 {n}", f"가 나 라 {n}"
    ev = [{"source": "a", "text": a}, {"source": "b", "text": b}]
    return {
        "id": n,
        "fields": {"def_a": a, "def_b": b},
        "evidence": ev,
        **more,
    }


@pytest.mark.parametrize(
    ("bad", "message"),
    [
        ({"fields": {}, "evidence": [{"source": "a", "text": "x"}]}, "id가 없다"),
        ({"id": "x", "fields": [], "evidence": []}, "fields가 객체가 아니다"),
        ({"id": "x", "fields": {}, "evidence": []}, "evidence가 비었거나"),
        ({"id": "x", "fields": {}, "evidence": [{"source": "a"}]}, "source와 text"),
        (
            {
                "id": "x",
                "fields": {},
                "evidence": [{"source": "a", "text": "t"}],
                "more_evidence": "더",
            },
            "more_evidence가 비었거나",
        ),
    ],
)
def test_input_contract(repo: Path, bad: dict, message: str) -> None:
    """입력 계약에 어긋나면 줄 번호와 까닭을 보이고 돌지 않는다."""
    passed(repo)
    r = judge(repo, "run", "example", write_items(repo, [item("ok"), bad]))
    assert r.returncode == 1
    assert "in.jsonl:2 입력 계약" in r.stderr and message in r.stderr


def test_record_pins_input_file(repo: Path) -> None:
    """기록에 입력 파일과 그 지문이 남는다."""
    passed(repo)
    path = write_items(repo, [item("x")])
    assert judge(repo, "run", "example", path).returncode == 0
    got = records(repo)[0]["prov"]["input"]
    assert got["file"] == path
    assert got["sha256"] == hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_output_schema_confidence(repo: Path) -> None:
    """확신도가 0~1이 아니면 그 판정은 쓰지 않는다."""
    passed(repo)
    use_judge(repo, BAD_CONFIDENCE)
    assert judge(repo, "run", "example", write_items(repo, [item("x")])).returncode == 0
    card = [c for c in records(repo)[0]["cards"] if c["card"] == "same-concept"][0]
    assert records(repo)[0]["conclusion"] == "보류"
    assert "confidence는 0~1" in card["why"]


def test_judge_is_isolated(repo: Path, tmp_path: Path) -> None:
    """판정자는 새 빈 폴더에서 돌고, 질문에 정답이나 다른 결과가 없다."""
    passed(repo)
    use_judge(repo, SPY)
    spy = tmp_path / "spy.jsonl"
    path = write_items(repo, [item("x", answer="같다"), item("y", answer="다르다")])
    assert judge(repo, "run", "example", path, env={"SPY": str(spy)}).returncode == 0
    seen = [json.loads(line) for line in spy.read_text("utf-8").splitlines()]
    assert len(seen) == 2
    assert seen[0]["cwd"] != seen[1]["cwd"]
    for s in seen:
        assert s["files"] == []
        assert Path(s["cwd"]).resolve() != repo.resolve()
        assert set(s["query"]) == {"question", "labels", "prompt", "fields", "evidence"}
        assert "같다" not in json.dumps(s["query"]["fields"], ensure_ascii=False)


def test_unsure_widens_evidence_then_abstains(repo: Path) -> None:
    """불확실하면 more_evidence를 더해 다시 묻고, 그래도 불확실하면 보류한다."""
    passed(repo)
    use_judge(repo, WIDER)
    more = [{"source": "c", "text": "다른 자료"}]
    path = write_items(repo, [item("wide", more_evidence=more), item("narrow")])
    assert judge(repo, "run", "example", path).returncode == 0
    wide, narrow = records(repo)
    assert wide["conclusion"] == "같다" and wide["expanded"] is True
    assert narrow["conclusion"] == "보류" and narrow["why"] == "불확실"
    assert "expanded" not in narrow


def test_split_judge_cards_abstain(repo: Path) -> None:
    """판정 카드끼리 답이 갈리면 근거를 넓혀도 갈리는 한 보류한다."""
    passed(repo)
    use_judge(repo, SPLIT)

    def add_card(cards: list) -> None:
        cards.append(dict(cards[1], id="same-thing", question="둘이 같은 대상인가?"))

    edit(repo, "cards.json", add_card)
    passed_again = judge(repo, "check", "example")
    assert passed_again.returncode == 0
    more = [{"source": "c", "text": "다른 자료"}]
    path = write_items(repo, [item("x", more_evidence=more)])
    assert judge(repo, "run", "example", path).returncode == 0
    rec = records(repo)[0]
    assert rec["conclusion"] == "보류"
    assert rec["why"] == "판정 카드끼리 갈림 (근거를 넓힌 뒤에도)"


def test_token_cap_and_budget_alert(repo: Path) -> None:
    """판정자가 낸 토큰을 세고, 경보 비율에 닿으면 알리고, 상한을 넘으면 보류한다."""
    passed(repo)
    use_judge(repo, SPY)
    edit(repo, "task.json", lambda t: t.update(max_tokens=200, alert_at=0.5))
    path = write_items(repo, [item(str(n)) for n in range(4)])
    r = judge(repo, "run", "example", path, env={"SPY": os.devnull})
    assert r.returncode == 0, r.stderr
    assert "예산 경보: 토큰 110/200" in r.stderr
    assert "판정자 호출 2번, 토큰 220" in r.stdout
    capped = [
        c for x in records(repo) for c in x["cards"] if c.get("why") == "비용 상한"
    ]
    assert len(capped) == 2


def test_exam_shows_alpha_and_regression(repo: Path) -> None:
    """시험은 코드별 α를 보이고, 직전에 맞힌 사례를 틀리면 회귀로 알린다."""
    first = judge(repo, "exam", "example", "practice")
    assert "코드별 α(판정자와 정답): 같다 1.000, 다르다 1.000" in first.stdout
    assert "회귀" not in first.stdout
    use_judge(repo, ALWAYS_SAME)
    shutil.rmtree(repo / TASK / "cache")
    second = judge(repo, "exam", "example", "practice")
    assert "회귀: p2 (직전 시험에서 맞혔는데 이번에 틀림)" in second.stdout
    last = json.loads((repo / TASK / "exam/last-practice-fake-1.json").read_text())
    assert last["right"]["p2"] is False


def test_alpha_values() -> None:
    """명목 척도 α: 완전 일치 1, 우연 수준 0 근처, 한 값뿐이면 정할 수 없음."""
    from importlib.machinery import SourceFileLoader
    from importlib.util import module_from_spec, spec_from_loader

    path = ROOT / "template/scripts/{% if judge %}judge.py{% endif %}"
    loader = SourceFileLoader("judge_mod", str(path))
    spec = spec_from_loader("judge_mod", loader)
    assert spec is not None
    mod = module_from_spec(spec)
    loader.exec_module(mod)
    assert mod.alpha([("a", "a"), ("b", "b")]) == 1.0
    assert mod.alpha([("a", "a"), ("a", "a")]) is None
    # Krippendorff(2011) 2평정자 명목 예: 일치 8/10 → α = 1 - (4/20)/(2*10*10/(20*19)).
    pairs = [("a", "a")] * 4 + [("b", "b")] * 4 + [("a", "b"), ("b", "a")]
    assert abs(mod.alpha(pairs) - (1 - 0.2 / (200 / 380))) < 1e-9


def test_nightly(repo: Path) -> None:
    """야간 입력이 없으면 아무것도 하지 않고, 있으면 돌려 보고를 쓴다. 멈추면 1."""
    report = repo / "report.md"
    none = judge(repo, "nightly", "--report", str(report))
    assert none.returncode == 0 and not report.exists()
    edit(repo, "task.json", lambda t: t.update(nightly="exam/practice.jsonl"))
    stopped = judge(repo, "nightly", "--report", str(report))
    assert stopped.returncode == 1
    assert "**example**: 멈춤: 판정자 fake-1의 시험 결과가 없다" in report.read_text()
    passed(repo)
    ok = judge(repo, "nightly", "--report", str(report))
    assert ok.returncode == 0, ok.stderr
    text = report.read_text("utf-8")
    assert "**example**: 다르다 1, 같다 2 (호출" in text or "같다 2, 다르다 1" in text


def test_nightly_workflow(rendered: Path) -> None:
    """켜면 야간 워크플로가 생긴다. main이 그대로면 건너뛰고, 이슈 하나를 갱신한다."""
    wf = (rendered / ".github/workflows/judge-nightly.yml").read_text("utf-8")
    assert "python3 scripts/judge.py nightly --report report.md" in wf
    assert '"$last" == "$GITHUB_SHA"' in wf
    assert "TITLE: 판정 야간 실행" in wf
    assert "gh issue edit" in wf and "gh issue create" in wf
