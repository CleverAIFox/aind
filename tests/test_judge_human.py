"""사람 판정 틀(ADR-0027)과 점수 파일 계열 검사(#195), 로컬 Ollama 판정자 시험.

판정 모델은 모두 가짜다. 진짜 모델은 부르지 않는다(사용자 지시 2026-12-30).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
TASK = Path("judge/tasks/example")
HUMAN = TASK / "human"

# 가짜 판정 모델: 출력이 근거 원문에 그대로 있으면 맞음, 아니면 틀림.
FAKE = """import json, sys
q = json.load(sys.stdin)
text = q["evidence"][0]["text"]
label = "맞음" if q["fields"]["output"] in text else "틀림"
cites = [{"source": q["evidence"][0]["source"], "quote": text[:4]}]
print(json.dumps({"label": label, "citations": cites, "confidence": 0.9}))
"""

# 늘 맞음이라고 하는 가짜(틀린 것을 하나도 못 잡는다).
YES = """import json, sys
q = json.load(sys.stdin)
cites = [{"source": q["evidence"][0]["source"], "quote": q["evidence"][0]["text"][:4]}]
print(json.dumps({"label": "맞음", "citations": cites, "confidence": 0.99}))
"""


@pytest.fixture(scope="module")
def rendered(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """판정 층을 켠 저장소를 한 번 만든다."""
    dst = tmp_path_factory.mktemp("human") / "repo"
    data = {"project_name": "s", "description": "d", "kind": "code", "judge": True}
    run_copy(str(ROOT), dst, data=data, defaults=True, vcs_ref="HEAD", quiet=True)
    return dst


@pytest.fixture
def repo(rendered: Path, tmp_path: Path) -> Path:
    """시험마다 새 사본과 진짜 12개·가짜 6개 자료."""
    dst = tmp_path / "repo"
    shutil.copytree(rendered, dst)
    data = dst / "data"
    data.mkdir()
    real, planted = [], []
    for n in range(12):
        text = f"근거 문장 {n}번은 이렇다"
        # 진짜 가운데 셋(0, 4, 8)은 AI가 틀린 것이다.
        out = f"지어낸 말 {n}" if n % 4 == 0 else f"문장 {n}번"
        real.append(
            {
                "id": f"r{n}",
                "fields": {"output": out},
                "evidence": [{"source": "doc", "text": text}],
            }
        )
    for n in range(6):
        text = f"가짜 근거 {n}은 이렇다"
        planted.append(
            {
                "id": f"p{n}",
                "fields": {"output": f"일부러 틀린 말 {n}"},
                "evidence": [{"source": "doc", "text": text}],
            }
        )
    for name, rows in (("real", real), ("planted", planted)):
        (data / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8"
        )
    return dst


def human(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    """``python3 scripts/judge.py human ...``."""
    return subprocess.run(
        [sys.executable, "scripts/judge.py", "human", *args],
        cwd=repo,
        capture_output=True,
        text=True,
    )


def build(repo: Path, real: int = 9, planted: int = 6) -> None:
    """문제를 만든다."""
    r = human(
        repo, "build", "example", "data/real.jsonl", "data/planted.jsonl",
        "--seed", "7", "--real-n", str(real), "--planted-n", str(planted),
    )  # fmt: skip
    assert r.returncode == 0, r.stderr


def pool(repo: Path) -> list[dict]:
    """만든 문제."""
    lines = (repo / HUMAN / "pool.jsonl").read_text("utf-8").splitlines()
    return [json.loads(x) for x in lines]


def key(repo: Path) -> dict:
    """가짜 표시."""
    return json.loads((repo / HUMAN / "key.json").read_text("utf-8"))["items"]


def honest(item: dict) -> str:
    """사람이 내릴 판정: 출력이 근거에 그대로 있으면 맞음."""
    return "맞음" if item["fields"]["output"] in item["evidence"][0]["text"] else "틀림"


def write_labels(repo: Path, rows: list[tuple[str, str, str]]) -> None:
    """판정 파일을 직접 채운다(화면 시험은 따로 한다)."""
    with (repo / HUMAN / "labels.jsonl").open("a", encoding="utf-8") as f:
        for item_id, label, round_ in rows:
            row = {"id": item_id, "round": round_, "label": label, "at": "t"}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def label_all(repo: Path) -> None:
    """모든 문제를 사람처럼 판정한다."""
    write_labels(repo, [(x["id"], honest(x), "first") for x in pool(repo)])


def config(repo: Path, name: str, code: str, family: str = "fake") -> None:
    """판정 모델 설정과 가짜 명령."""
    (repo / f"{name}.py").write_text(code, "utf-8")
    cfg = {
        "id": name,
        "family": family,
        "model": f"{name}.py",
        "version": "1",
        "prompt_version": "v1",
        "command": ["python3", f"{name}.py"],
    }
    path = repo / HUMAN / f"configs/{name}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cfg), "utf-8")


def criteria(repo: Path, **over) -> None:
    """탐색 기준."""
    c = {
        "max_error_rate": 0.05,
        "max_human_share": 0.9,
        "min_wrong_called_wrong": 0.8,
        "min_right_called_right": 0.8,
        "configs": ["fake", "yes"],
        "thresholds": [0.5, 0.95],
        "rates": [0.0, 0.5],
        "draws": 200,
        "seed": 1,
    } | over
    (repo / HUMAN / "criteria.json").write_text(json.dumps(c), "utf-8")


def ready(repo: Path) -> None:
    """만들고, 판정하고, 나누고, 두 설정에 묻는다."""
    build(repo)
    label_all(repo)
    assert (
        human(repo, "split", "example", "--seed", "3", "--final", "5").returncode == 0
    )
    config(repo, "fake", FAKE)
    config(repo, "yes", YES)
    for name in ("fake", "yes"):
        r = human(repo, "ask", "example", name)
        assert r.returncode == 0, r.stderr


def test_build_mixes_and_hides_origin(repo: Path) -> None:
    """진짜와 가짜를 정한 수만큼 섞고, 문제에는 출처 표시가 없다."""
    build(repo)
    items, k = pool(repo), key(repo)
    assert len(items) == 15
    assert sorted(v["origin"] for v in k.values()).count("planted") == 6
    for x in items:
        assert set(x) == {"id", "fields", "evidence"}
        assert re.fullmatch(r"h\d+", x["id"])
    text = (repo / HUMAN / "pool.jsonl").read_text("utf-8")
    assert "planted" not in text and '"r1"' not in text and '"p1"' not in text
    again = human(
        repo, "build", "example", "data/real.jsonl", "data/planted.jsonl", "--seed", "7"
    )
    assert again.returncode == 1 and "다시 만들지 않는다" in again.stderr


def test_build_is_reproducible(repo: Path, tmp_path: Path) -> None:
    """seed가 같으면 같은 문제, 같은 차례."""
    build(repo)
    first = pool(repo)
    shutil.rmtree(repo / HUMAN)
    build(repo)
    assert pool(repo) == first


def free_port() -> int:
    """비어 있는 포트."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def screen(repo: Path):
    """판정 화면을 띄운다. (주소, 멈추기)."""
    build(repo)
    procs = []

    def start() -> str:
        port = free_port()
        p = subprocess.Popen(
            [
                sys.executable,
                "scripts/judge.py",
                "human",
                "label",
                "example",
                "--port",
                str(port),
            ],
            cwd=repo,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        procs.append(p)
        url = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(url, timeout=1).read()
                return url
            except OSError:
                time.sleep(0.05)
        raise AssertionError(p.stderr.read() if p.stderr else "화면이 뜨지 않았다")

    def stop() -> None:
        for p in procs:
            p.terminate()
            p.wait(timeout=5)
        procs.clear()

    yield start, stop
    stop()


def get(url: str) -> str:
    """화면 한 장(400이어도 본문)."""
    try:
        return urllib.request.urlopen(url, timeout=5).read().decode()
    except urllib.error.HTTPError as e:
        return e.read().decode()


def post(url: str, item_id: str, label: str) -> int:
    """판정 하나를 낸다."""
    data = urllib.parse.urlencode({"id": item_id, "label": label}).encode()
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url + "/label", data=data), timeout=5
        ) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def shown_id(page: str) -> str:
    """화면에 나온 문제 번호."""
    found = re.search(r'name="id" value="([^"]+)"', page)
    assert found, page
    return found.group(1)


def test_screen_shows_evidence_and_resumes(repo: Path, screen) -> None:
    """한 문제씩 원문 근거를 옆에 보이고, 고르면 저장되며, 다시 띄우면 이어서 한다."""
    start, stop = screen
    url = start()
    page = get(url)
    first = shown_id(page)
    item = next(x for x in pool(repo) if x["id"] == first)
    assert item["evidence"][0]["text"] in page
    assert item["fields"]["output"] in page
    assert "원문 근거" in page and "0/15" in page
    # 가짜 표시와 원래 번호는 화면에 없다.
    assert "planted" not in page and "real" not in page
    assert key(repo)[first]["source_id"] not in page
    assert post(url, first, "맞음") in (200, 303)
    second = shown_id(get(url))
    assert second != first
    stop()
    url = start()
    page = get(url)
    assert shown_id(page) == second and "1/15" in page
    lines = (repo / HUMAN / "labels.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(x)["id"] for x in lines] == [first]
    assert json.loads(lines[0])["round"] == "first"


def test_screen_skip_and_bad_label(repo: Path, screen) -> None:
    """건너뛴 문제는 뒤로 가고, 모르는 판정은 받지 않는다."""
    start, _ = screen
    url = start()
    first = shown_id(get(url))
    assert shown_id(get(url + f"/?skip={first}")) != first
    assert post(url, first, "아마도") == 400
    assert not (repo / HUMAN / "labels.jsonl").exists()


def test_split_keeps_ratio_and_locks_final(repo: Path) -> None:
    """나누기는 첫 판정 뒤 한 번만, 진짜와 가짜의 비율을 같게, 최종은 잠근다."""
    build(repo)
    r = human(repo, "split", "example", "--seed", "3", "--final", "5")
    assert r.returncode == 1 and "첫 판정이 끝나지 않았다" in r.stderr
    label_all(repo)
    assert (
        human(repo, "split", "example", "--seed", "3", "--final", "5").returncode == 0
    )
    sp = json.loads((repo / HUMAN / "split.json").read_text("utf-8"))
    k = key(repo)
    final = [k[i]["origin"] for i in sp["final"]]
    assert final.count("real") == 3 and final.count("planted") == 2  # 9:6 = 3:2
    assert len(sp["calibration"]) == 10 and not set(sp["calibration"]) & set(
        sp["final"]
    )
    assert len(sp["final_sha256"]) == 64 and sp["seed"] == 3
    again = human(repo, "split", "example", "--seed", "4", "--final", "5")
    assert again.returncode == 1 and "다시 나누지 않는다" in again.stderr


def test_ask_refuses_same_family(repo: Path) -> None:
    """판정 모델이 만든 모델과 같은 계열이면 묻지 않는다(ADR-0018 9번)."""
    build(repo)
    label_all(repo)
    human(repo, "split", "example", "--seed", "3", "--final", "5")
    config(repo, "same", FAKE, family="Anthropic")
    r = human(repo, "ask", "example", "same")
    assert r.returncode == 1 and "만든 모델과 같다" in r.stderr


def test_measure_reports_two_rates_separately(repo: Path) -> None:
    """틀린 것을 틀렸다고 한 비율과 맞는 것을 맞다고 한 비율을 따로 잰다."""
    ready(repo)
    good = human(repo, "measure", "example", "fake").stdout
    assert "틀린 것을 틀렸다고 함: 1.000" in good
    assert "맞는 것을 맞다고 함: 1.000" in good
    yes = human(repo, "measure", "example", "yes").stdout
    assert "틀린 것을 틀렸다고 함: 0.000" in yes  # 늘 맞음인 판정자를 가려낸다
    assert "맞는 것을 맞다고 함: 1.000" in yes


def test_judge_does_not_see_origin(repo: Path) -> None:
    """판정 모델의 입력에 정답과 가짜 표시가 없다."""
    ready(repo)
    spy = (
        "import json, sys, pathlib\n"
        "q = sys.stdin.read()\n"
        f"pathlib.Path({str(repo / 'seen.txt')!r}).open('a').write(q + '\\n')\n"
        "d = json.loads(q)\n"
        "e = d['evidence'][0]\n"
        "c = [{'source': e['source'], 'quote': e['text'][:2]}]\n"
        "print(json.dumps({'label': '맞음', 'citations': c, 'confidence': 1}))\n"
    )
    config(repo, "spy", spy)
    assert human(repo, "ask", "example", "spy").returncode == 0
    seen = (repo / "seen.txt").read_text("utf-8")
    assert "planted" not in seen and "origin" not in seen and "source_id" not in seen
    for row in seen.splitlines():
        assert set(json.loads(row)) == {
            "question",
            "labels",
            "prompt",
            "fields",
            "evidence",
        }


def test_simulate_extremes(repo: Path) -> None:
    """모두 보면 놓치지 않고, 늘 맞음인 판정자만 믿으면 틀린 것을 모두 놓친다."""
    ready(repo)
    allseen = human(
        repo, "simulate", "example", "yes", "--threshold", "0", "--rate", "1"
    )
    assert "놓친 비율 평균 0.0000" in allseen.stdout
    trust = human(repo, "simulate", "example", "yes", "--threshold", "0", "--rate", "0")
    sp = json.loads((repo / HUMAN / "split.json").read_text("utf-8"))
    real = [i for i in sp["calibration"] if key(repo)[i]["origin"] == "real"]
    items = {x["id"]: x for x in pool(repo)}
    wrong = sum(honest(items[i]) == "틀림" for i in real)
    assert f"놓친 비율 평균 {wrong / len(real):.4f}" in trust.stdout
    assert "사람이 볼 양 0.000" in trust.stdout


def test_search_needs_criteria_first_and_locks_it(repo: Path) -> None:
    """기준이 있어야 탐색하고, 기준이 바뀌면 멈추며, 가장 싼 조합을 고른다."""
    ready(repo)
    r = human(repo, "search", "example")
    assert r.returncode == 1 and "criteria.json이 없다" in r.stderr
    criteria(repo)
    r = human(repo, "search", "example")
    assert r.returncode == 0, r.stdout + r.stderr
    found = json.loads((repo / HUMAN / "search.json").read_text("utf-8"))
    chosen = found["chosen"]
    yes = [x for x in found["rows"] if x["config"] == "yes" and x["rate"] == 0]
    assert yes and not any(x["ok"] for x in yes), "늘 맞음인 판정자가 기준을 넘었다"
    assert chosen["config"] == "fake"  # 늘 맞음인 판정자는 기준을 넘지 못한다
    assert chosen["missed_draw_p95"] <= 0.05
    criteria(repo, max_error_rate=0.5)
    r = human(repo, "search", "example")
    assert r.returncode == 1 and "바꾸지 않는다" in r.stderr


def test_final_once_and_writes_score_with_families(repo: Path) -> None:
    """최종 확인은 한 번만, 점수 파일에 두 계열이 있고 score-check를 지난다.

    최종 진짜가 3개뿐이라 하나도 놓치지 않아도 상한이 약 0.63이므로 기준을 넓게 둔다.
    """
    ready(repo)
    criteria(repo, max_error_rate=0.7)
    assert human(repo, "search", "example").returncode == 0
    r = human(repo, "final", "example")
    assert r.returncode == 0, r.stdout + r.stderr
    score = json.loads((repo / HUMAN / "final-result.json").read_text("utf-8"))
    assert score["generation_family"] == "anthropic" and score["judge_family"] == "fake"
    assert score["n"] == 5 and score["n_real"] == 3 and score["pass"] is True
    assert human(repo, "score-check", str(HUMAN / "final-result.json")).returncode == 0
    again = human(repo, "final", "example")
    assert again.returncode == 1 and "한 번만" in again.stderr


def test_final_refuses_changed_final_set(repo: Path) -> None:
    """잠근 뒤 최종 문제의 판정을 바꾸면 최종 확인을 하지 않는다."""
    ready(repo)
    criteria(repo)
    assert human(repo, "search", "example").returncode == 0
    sp = json.loads((repo / HUMAN / "split.json").read_text("utf-8"))
    write_labels(
        repo, [(sp["final"][0], "틀림", "first"), (sp["final"][1], "맞음", "first")]
    )
    r = human(repo, "final", "example")
    assert r.returncode == 1 and "잠근 뒤 바뀌었다" in r.stderr


@pytest.mark.parametrize(
    ("score", "message"),
    [
        ({"generation_family": "anthropic", "judge_family": "Anthropic "}, "같은 계열"),
        ({"generation_family": "anthropic"}, "judge_family"),
        ({"judge_family": "qwen"}, "generation_family"),
        ([], "객체"),
    ],
)
def test_score_check_refuses(repo: Path, score, message: str) -> None:
    """만든 모델과 채점 모델의 계열이 같거나 없는 점수 파일은 거부한다(#195)."""
    (repo / "score.json").write_text(json.dumps(score), "utf-8")
    r = human(repo, "score-check", "score.json")
    assert r.returncode == 1 and message in r.stderr


def test_exam_result_without_families_cannot_open_run(repo: Path) -> None:
    """판정자 시험 결과도 점수 파일이다. 계열이 같거나 없으면 판정하지 않는다(#195)."""
    judge = [sys.executable, "scripts/judge.py"]
    assert (
        subprocess.run([*judge, "exam", "example", "final"], cwd=repo).returncode == 0
    )
    path = repo / TASK / "exam/result-fake-1.json"
    result = json.loads(path.read_text("utf-8"))
    assert (
        result["generation_family"] == "anthropic" and result["judge_family"] == "fake"
    )
    result["judge_family"] = "anthropic"
    path.write_text(json.dumps(result), "utf-8")
    inputs = str(TASK / "exam/practice.jsonl")
    r = subprocess.run(
        [*judge, "run", "example", inputs], cwd=repo, capture_output=True, text=True
    )
    assert r.returncode == 1 and "같은 계열" in r.stderr


def test_recheck_appears_later_without_mark(repo: Path, screen) -> None:
    """다시 묻기는 정한 날 뒤에 표시 없이 나오고, 자기 일치도를 보인다."""
    start, _ = screen
    label_all(repo)
    assert (
        human(
            repo, "recheck", "example", "--seed", "2", "--n", "4", "--days", "3"
        ).returncode
        == 0
    )
    url = start()
    assert "모두 판정했다" in get(url)
    path = repo / HUMAN / "recheck.json"
    r = json.loads(path.read_text("utf-8"))
    r["not_before"] = "2000-01-01"
    path.write_text(json.dumps(r), "utf-8")
    page = get(url)
    item_id = shown_id(page)
    assert item_id in r["ids"]
    assert "다시" not in page and "recheck" not in page
    first = {x["id"]: honest(x) for x in pool(repo)}
    for i in r["ids"]:
        flip = (
            {"맞음": "틀림", "틀림": "맞음"}[first[i]] if i == r["ids"][0] else first[i]
        )
        assert post(url, i, flip) in (200, 303)
    assert "모두 판정했다" in get(url)
    out = human(repo, "report", "example").stdout
    assert "자기 일치도(다시 묻기 4개): 같은 답 0.750" in out
    assert "실제 오류율(진짜 9개)" in out
    assert "사람이 가짜를 틀렸다고 한 비율(6개): 1.000" in out


def test_report_hides_planted_numbers_until_done(repo: Path) -> None:
    """첫 판정이 끝나기 전에는 가짜에 관한 수를 보이지 않는다."""
    build(repo)
    write_labels(repo, [(pool(repo)[0]["id"], "맞음", "first")])
    out = human(repo, "report", "example").stdout
    assert "1/15" in out and "가짜" in out and "실제 오류율" not in out


class FakeOllama(BaseHTTPRequestHandler):
    """가짜 Ollama: 받은 본문을 남기고 정해진 답을 준다."""

    seen: list[dict] = []
    reply: dict = {}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002, D102
        return

    def do_POST(self) -> None:  # noqa: N802, D102
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeOllama.seen.append({"path": self.path, "body": body})
        data = json.dumps(FakeOllama.reply).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)


@pytest.fixture
def ollama():
    """가짜 Ollama 서버의 주소."""
    server = HTTPServer(("127.0.0.1", 0), FakeOllama)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    FakeOllama.seen = []
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()


def run_ollama(
    repo: Path, host: str, query: dict, *extra: str
) -> subprocess.CompletedProcess[str]:
    """Ollama 판정자를 한 번 부른다."""
    return subprocess.run(
        [
            sys.executable,
            "scripts/judge_ollama.py",
            "--model",
            "m:1",
            "--host",
            host,
            *extra,
        ],
        cwd=repo,
        input=json.dumps(query, ensure_ascii=False),
        capture_output=True,
        text=True,
        env={**os.environ},
    )


QUERY = {
    "question": "맞는가",
    "labels": ["맞음", "틀림"],
    "prompt": "지시서",
    "fields": {"output": "문장"},
    "evidence": [{"source": "doc", "text": "근거 문장"}],
}


def test_ollama_judge_sends_schema_and_maps_usage(repo: Path, ollama: str) -> None:
    """Ollama에 JSON 스키마와 온도 0을 보내고, 답과 토큰 수를 틀의 모양으로 낸다."""
    answer = {
        "label": "틀림",
        "citations": [{"source": "doc", "quote": "근거"}],
        "confidence": 0.7,
    }
    FakeOllama.reply = {
        "message": {
            "role": "assistant",
            "content": json.dumps(answer, ensure_ascii=False),
        },
        "done": True,
        "prompt_eval_count": 31,
        "eval_count": 9,
    }
    r = run_ollama(repo, ollama, QUERY, "--think", "false")
    assert r.returncode == 0, r.stderr
    out = json.loads(r.stdout)
    assert out["label"] == "틀림" and out["confidence"] == 0.7
    assert out["usage"] == {"input_tokens": 31, "output_tokens": 9}
    (sent,) = FakeOllama.seen
    body = sent["body"]
    assert sent["path"] == "/api/chat"
    assert body["model"] == "m:1" and body["stream"] is False and body["think"] is False
    assert body["options"] == {"temperature": 0}
    assert body["format"]["properties"]["label"]["enum"] == ["맞음", "틀림"]
    assert body["messages"][0] == {"role": "system", "content": "지시서"}
    assert "근거 문장" in body["messages"][1]["content"]


def test_ollama_judge_fails_on_bad_reply(repo: Path, ollama: str) -> None:
    """답이 JSON이 아니거나 서버가 없으면 1로 끝나고, 틀은 그 판정을 쓰지 않는다."""
    FakeOllama.reply = {"message": {"content": "그냥 글"}}
    assert run_ollama(repo, ollama, QUERY).returncode == 1
    assert run_ollama(repo, f"http://127.0.0.1:{free_port()}", QUERY).returncode == 1


def test_layer_off_has_no_human_files(tmp_path: Path) -> None:
    """판정 층을 끄면 사람 판정과 Ollama 판정자 스크립트도 없다."""
    dst = tmp_path / "off"
    data = {"project_name": "s", "description": "d", "kind": "code"}
    run_copy(str(ROOT), dst, data=data, defaults=True, vcs_ref="HEAD", quiet=True)
    assert not (dst / "scripts/judge_human.py").exists()
    assert not (dst / "scripts/judge_ollama.py").exists()


# 2026-12-30 고침: 늘 같은 답인 판정자, 표본 크기, 키보드와 고치기, 「모르겠음」.

# 늘 틀림이라고 하는 가짜(맞는 것을 하나도 맞다고 하지 않는다).
NO = """import json, sys
q = json.load(sys.stdin)
cites = [{"source": q["evidence"][0]["source"], "quote": q["evidence"][0]["text"][:4]}]
print(json.dumps({"label": "틀림", "citations": cites, "confidence": 0.99}))
"""


def big(repo: Path) -> None:
    """진짜 200개(틀린 것 6개)와 가짜 100개를 판정하고 최종 100개로 나눈다."""
    data = repo / "data"
    real, planted = [], []
    for n in range(200):
        text = f"근거 문장 {n}번은 이렇다"
        out = f"지어낸 말 {n}" if n in (3, 40, 77, 101, 150, 199) else f"문장 {n}번"
        ev = [{"source": "doc", "text": text}]
        real.append({"id": f"r{n}", "fields": {"output": out}, "evidence": ev})
    for n in range(100):
        ev = [{"source": "doc", "text": f"가짜 근거 {n}은 이렇다"}]
        out = f"일부러 틀린 말 {n}"
        planted.append({"id": f"p{n}", "fields": {"output": out}, "evidence": ev})
    for name, rows in (("real_big", real), ("planted_big", planted)):
        (data / f"{name}.jsonl").write_text(
            "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8"
        )
    r = human(
        repo, "build", "example", "data/real_big.jsonl", "data/planted_big.jsonl",
        "--seed", "11",
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
    label_all(repo)
    assert human(repo, "split", "example", "--seed", "5").returncode == 0
    for name, code in (("fake", FAKE), ("yes", YES), ("no", NO)):
        config(repo, name, code)
        assert human(repo, "ask", "example", name).returncode == 0


def big_criteria(repo: Path, configs: list[str], **over) -> None:
    """재현 기준: max_error_rate 0.05, 두 비율의 최저값."""
    base = {
        "configs": configs,
        "max_error_rate": 0.05,
        "max_human_share": 1.0,
        "thresholds": [0.5],
        "rates": [0.0],
        "min_wrong_called_wrong": 0.8,
        "min_right_called_right": 0.8,
    }
    criteria(repo, **(base | over))


@pytest.mark.parametrize("name", ["yes", "no"])
def test_always_same_judge_fails_search(repo: Path, name: str) -> None:
    """늘 맞음(틀린 것 0% 잡음)과 늘 틀림(맞는 것 0%)은 search에서 떨어진다."""
    big(repo)
    big_criteria(repo, [name])
    r = human(repo, "search", "example")
    assert r.returncode == 1, r.stdout
    found = json.loads((repo / HUMAN / "search.json").read_text("utf-8"))
    assert found["chosen"] is None


def test_criteria_needs_two_rate_floors(repo: Path) -> None:
    """두 비율의 최저값이 없는 기준으로는 탐색하지 않는다."""
    big(repo)
    criteria(repo, configs=["fake"])
    c = json.loads((repo / HUMAN / "criteria.json").read_text("utf-8"))
    c.pop("min_wrong_called_wrong")
    (repo / HUMAN / "criteria.json").write_text(json.dumps(c), "utf-8")
    r = human(repo, "search", "example")
    assert r.returncode == 1 and "min_wrong_called_wrong" in r.stderr


def test_final_checks_rate_floors_too(repo: Path) -> None:
    """고른 조합이라도 최종 문제의 두 비율이 최저값 아래면 final에서 떨어진다."""
    big(repo)
    big_criteria(repo, ["fake"])
    assert human(repo, "search", "example").returncode == 0
    # 고른 설정의 명령만 늘 맞음으로 바꾼다(판은 그대로라 judged는 통과한다).
    (repo / "fake.py").write_text(YES, "utf-8")
    r = human(repo, "final", "example")
    assert r.returncode == 1
    score = json.loads((repo / HUMAN / "final-result.json").read_text("utf-8"))
    assert score["pass"] is False
    assert score["judge_rates"]["wrong_called_wrong"] == 0
    assert "틀린 것을 틀렸다고 함" in r.stdout


def test_wrong_caught_reported_for_planted_and_real(repo: Path) -> None:
    """틀린 것을 잡은 비율을 가짜와 진짜로 나눠서도 적는다."""
    big(repo)
    out = human(repo, "measure", "example", "fake").stdout
    assert "가짜" in out and "진짜의 틀린 것" in out
    big_criteria(repo, ["fake"])
    assert human(repo, "search", "example").returncode == 0
    row = json.loads((repo / HUMAN / "search.json").read_text("utf-8"))["rows"][0]
    rates = row["judge_rates"]
    assert {"wrong_called_wrong_planted", "wrong_called_wrong_real"} <= set(rates)


def test_draw_spread_is_named_as_such(repo: Path) -> None:
    """흉내의 95% 값은 무작위로 뽑는 차례의 흔들림만 담는다고 이름과 설명이 말한다."""
    big(repo)
    big_criteria(repo, ["fake"])
    assert human(repo, "search", "example").returncode == 0
    row = json.loads((repo / HUMAN / "search.json").read_text("utf-8"))["rows"][0]
    assert "missed_p95" not in row and "missed_draw_p95" in row
    text = (repo / "scripts/judge_human.py").read_text("utf-8")
    assert "문제 수가 적어서 생기는 불확실함은 담지 않는다" in text


def test_final_uses_exact_binomial_upper_bound(repo: Path) -> None:
    """final은 놓친 비율의 95% 한쪽 상한(정확 이항)이 기준 이하일 때만 통과한다.

    진짜 67개에서 하나도 놓치지 않아도 상한은 1 - 0.05^(1/67) ≈ 0.0437이다.
    """
    big(repo)
    big_criteria(repo, ["fake"], max_error_rate=0.04)
    assert human(repo, "search", "example").returncode == 0
    r = human(repo, "final", "example")
    score = json.loads((repo / HUMAN / "final-result.json").read_text("utf-8"))
    assert score["n_real"] == 67
    assert score["missed_count"] == 0
    assert abs(score["missed_upper_95"] - (1 - 0.05 ** (1 / 67))) < 1e-6
    assert score["pass"] is False and r.returncode == 1


def test_upper_bound_scales_with_random_review(repo: Path) -> None:
    """무작위로 보는 몫 r만큼 놓칠 확률이 줄어든다: 상한 × (1 - r)."""
    sys.path.insert(0, str(repo / "scripts"))
    try:
        import judge_human as jh  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)
    assert abs(jh.binomial_upper(0, 67) - (1 - 0.05 ** (1 / 67))) < 1e-9
    one = jh.binomial_upper(1, 67)
    assert 0.06 < one < 0.075  # 정확 이항 상한(k=1, n=67)은 약 0.069
    assert abs(jh.missed_upper(1, 67, 0.5) - one * 0.5) < 1e-12


def test_screen_keys_without_modifier_and_no_accesskey(repo: Path, screen) -> None:
    """1, 2, 3을 그냥 눌러 고른다(accesskey는 다른 키를 함께 눌러야 해 쓰지 않는다)."""
    start, _ = screen
    page = get(start())
    assert "accesskey" not in page
    assert "keydown" in page
    for k, label in (("1", "맞음"), ("2", "틀림"), ("3", "모르겠음")):
        assert f'"{k}": "{label}"' in page


def test_screen_can_go_back_and_fix_with_record(repo: Path, screen) -> None:
    """앞 문제로 돌아가 고칠 수 있고, 고친 기록이 남는다. 나눈 뒤에는 고치지 않는다."""
    start, _ = screen
    url = start()
    first = shown_id(get(url))
    assert post(url, first, "맞음") in (200, 303)
    second = shown_id(get(url))
    page = get(url + f"/edit?id={first}")
    assert shown_id(page) == first and "지금 판정: 맞음" in page
    assert post(url, first, "틀림") in (200, 303)
    assert shown_id(get(url)) == second, "고친 뒤에는 하던 곳으로 돌아간다"
    rows = [
        json.loads(x)
        for x in (repo / HUMAN / "labels.jsonl").read_text("utf-8").splitlines()
    ]
    assert rows[-1]["id"] == first and rows[-1]["label"] == "틀림"
    assert rows[-1]["changed_from"] == "맞음"
    assert len(rows) == 2, "앞 기록은 지우지 않는다"
    assert "앞 문제" in get(url)


def test_cannot_fix_after_split(repo: Path, screen) -> None:
    """나눈 뒤에는 고치지 않는다(조정용의 정답과 최종 잠금이 흔들린다)."""
    start, _ = screen
    label_all(repo)
    assert (
        human(repo, "split", "example", "--seed", "3", "--final", "5").returncode == 0
    )
    url = start()
    item = pool(repo)[0]["id"]
    assert "나눈 뒤에는 고치지 않는다" in get(url + f"/edit?id={item}")
    assert post(url, item, "틀림") == 400


def test_unknown_label_is_counted_not_used(repo: Path) -> None:
    """「모르겠음」은 정답으로 쓰지 않고 개수만 보고한다. 가짜의 정답은 그대로 틀림."""
    big(repo)
    items, k = pool(repo), key(repo)
    real = [x["id"] for x in items if k[x["id"]]["origin"] == "real"][:4]
    fake = [x["id"] for x in items if k[x["id"]]["origin"] == "planted"][:2]
    shutil.rmtree(repo / HUMAN)
    build_big_again(repo)
    rows = []
    for x in pool(repo):
        unknown = x["id"] in real or x["id"] in fake
        rows.append((x["id"], "모르겠음" if unknown else honest(x), "first"))
    write_labels(repo, rows)
    r = human(repo, "split", "example", "--seed", "5")
    assert r.returncode == 0, r.stderr
    assert "모르겠음" in r.stdout
    for name, code in (("fake", FAKE),):
        config(repo, name, code)
        assert human(repo, "ask", "example", name).returncode == 0
    m = human(repo, "measure", "example", "fake").stdout
    assert "모르겠음으로 뺀 진짜" in m
    rep = human(repo, "report", "example").stdout
    assert "모르겠음 6개" in rep
    sys.path.insert(0, str(repo / "scripts"))
    try:
        import judge_human as jh  # type: ignore[import-not-found]
    finally:
        sys.path.pop(0)
    cwd = os.getcwd()
    os.chdir(repo)
    try:
        truth = jh.Human("example").truth()
    finally:
        os.chdir(cwd)
    for i in real:
        assert i not in truth
    for i in fake:
        assert truth[i] == "틀림"


def build_big_again(repo: Path) -> None:
    """같은 seed로 큰 문제를 다시 만든다(판정 없이)."""
    r = human(
        repo, "build", "example", "data/real_big.jsonl", "data/planted_big.jsonl",
        "--seed", "11",
    )  # fmt: skip
    assert r.returncode == 0, r.stderr
