"""출처 낡음 검사(scripts/check_sources.py) 시험.

지식 저장소를 생성하고 생성된 스크립트를 작은 볼트에서 돌린다. 네트워크는 쓰지 않는다:
주소마다 미리 정한 응답(AIND_FETCH_FIXTURES 또는 가짜 fetch)을 준다.
"""

from __future__ import annotations

import datetime
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from types import ModuleType

import pytest
import yaml
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
DAY = datetime.date(2026, 12, 26)

SCHEMA = """\
version: 1
scope: [30-concepts, 40-decisions, 60-sources]
vocabularies: {}
fields:
  type: {kind: enum, values: [concept, decision, source]}
  created: {kind: date}
  url: {kind: url}
  checked: {kind: date}
  derives_from: {kind: links}
  status: {kind: enum}
common: [type, created]
types:
  concept:
    folder: 30-concepts
    optional: [derives_from]
  decision:
    folder: 40-decisions
    required: [status]
    optional: [derives_from]
    status: [accepted]
  source:
    folder: 60-sources
    optional: [url, checked]
"""


def source(name: str, url: str, checked: str = "2026-06-01") -> tuple[str, str]:
    """출처 노트 (경로, 글)."""
    meta = f"type: source\ncreated: 2026-01-01\nurl: {url}\n"
    meta += f"checked: {checked}\n" if checked else ""
    return f"60-sources/{name}.md", f"---\n{meta}---\n# {name}\n"


def leaning(folder: str, kind: str, name: str, target: str) -> tuple[str, str]:
    """target 출처에 기댄 노트 (경로, 글)."""
    extra = "status: accepted\n" if kind == "decision" else ""
    meta = f'type: {kind}\ncreated: 2026-01-01\n{extra}derives_from: ["[[{target}]]"]\n'
    return f"{folder}/{name}.md", f"---\n{meta}---\n# {name}\n"


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """지식 저장소 하나를 생성한다."""
    dst = tmp_path_factory.mktemp("knowledge") / "repo"
    run_copy(
        str(ROOT),
        dst,
        data={"project_name": "s", "description": "시험", "kind": "knowledge"},
        defaults=True,
        vcs_ref="HEAD",
        quiet=True,
    )
    return dst


@pytest.fixture(scope="module")
def cs(generated: Path) -> ModuleType:
    """생성된 check_sources.py를 모듈로 가져온다."""
    path = generated / "scripts" / "check_sources.py"
    spec = importlib.util.spec_from_file_location("check_sources", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_sources"] = module
    spec.loader.exec_module(module)
    return module


def make_vault(root: Path, notes: list[tuple[str, str]], generated: Path) -> Path:
    """스키마, 스크립트, 노트를 둔 볼트."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "schema.yaml").write_text(SCHEMA, encoding="utf-8")
    shutil.copytree(generated / "scripts", root / "scripts")
    for rel, text in notes:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    return root


def responder(table: Mapping[str, tuple[int, dict[str, str], str]]):
    """주소 → 응답 표로 가짜 fetch를 만든다. 부른 주소는 calls에 남는다."""
    calls: list[str] = []

    def get(url: str):
        calls.append(url)
        status, headers, body = table[url]
        return sys.modules["check_sources"].Response(status, headers, body)

    get.calls = calls  # type: ignore[attr-defined]
    return get


def arxiv_feed(version: str, updated: str, comment: str = "10 pages") -> str:
    """arXiv API 응답 모양(2026-12-26 실제 응답에서 필요한 칸만)."""
    return (
        "<feed><id>https://arxiv.org/api/x</id><updated>2026-12-26</updated><entry>"
        f"<id>http://arxiv.org/abs/2401.00001{version}</id><updated>{updated}</updated>"
        f"<arxiv:comment>{comment}</arxiv:comment></entry></feed>"
    )


def crossref(*updates: tuple[str, tuple[int, int, int]]) -> str:
    """Crossref works 응답 모양(updated-by만)."""
    items = [
        {"type": t, "DOI": "10.1/x", "updated": {"date-parts": [list(d)]}}
        for t, d in updates
    ]
    return json.dumps({"message": {"updated-by": items}})


ARXIV_API = "https://export.arxiv.org/api/query?id_list=2401.00001"
CROSSREF = "https://api.crossref.org/works/10.1/abc"
HTTP_DATE = "Sat, 26 Dec 2026 01:00:00 GMT"


AX1 = "https://arxiv.org/abs/2401.00001v1"
WEB = "https://ex.org/a"
DOI_URL = "https://doi.org/10.1/abc"
SEP = "Tue, 01 Sep 2026 00:00:00 GMT"
MAR = "Mon, 01 Mar 2026 00:00:00 GMT"
WITHDRAWN = "This paper has been withdrawn"
META = '<meta property="article:modified_time" content="2026-07-02T00:00:00Z">'


def feed(*args: str) -> dict:
    """arXiv API 응답 하나만 있는 표."""
    return {ARXIV_API: (200, {}, arxiv_feed(*args))}


def ref(*updates: tuple[str, tuple[int, int, int]]) -> dict:
    """Crossref 응답 하나만 있는 표."""
    return {CROSSREF: (200, {}, crossref(*updates))}


def web(status: int = 200, body: str = "", **headers: str) -> dict:
    """웹 응답 하나만 있는 표."""
    return {WEB: (status, {k.replace("_", "-"): v for k, v in headers.items()}, body)}


DOI_ELSEWHERE = {CROSSREF: (404, {}, ""), DOI_URL: (200, {"last-modified": SEP}, "")}


@pytest.mark.parametrize(
    ("url", "table", "problem", "unknown"),
    [
        # arXiv: 인용한 판보다 새 판, 철회, 판 없이 인용했는데 확인 뒤 갱신, 그대로
        (AX1, feed("v3", "2026-09-01"), "arXiv 새 판 v3(인용 v1)", None),
        (AX1, feed("v2", "2026-09-01", WITHDRAWN), "arXiv 철회(v2)", None),
        (
            "https://arxiv.org/pdf/2401.00001",
            feed("v2", "2026-09-01"),
            "arXiv 새 판 v2(2026-09-01 갱신)",
            None,
        ),
        ("https://arxiv.org/abs/2401.00001v2", feed("v2", "2026-01-01"), None, None),
        # DOI: 확인 뒤의 철회와 정정만, Crossref에 없으면 웹으로
        (DOI_URL, ref(("retraction", (2026, 7, 1))), "DOI 철회(retraction", None),
        (
            DOI_URL,
            ref(("correction", (2026, 8, 1)), ("retraction", (2020, 1, 1))),
            "DOI 정정·새 판(correction, 2026-08-01)",
            None,
        ),
        (DOI_URL, DOI_ELSEWHERE, "문서 수정일 2026-09-01", None),
        # 웹: 수정일, 문서 안 날짜, 오래전 수정, 동적(모름 → 180일), 없어짐, 봇 차단
        (WEB, web(last_modified=SEP, date=HTTP_DATE), "문서 수정일 2026-09-01이", None),
        (WEB, web(body=META), "문서 수정일 2026-07-02", None),
        (WEB, web(last_modified=MAR), None, None),
        (WEB, web(last_modified=HTTP_DATE, date=HTTP_DATE), "수정일 모름", None),
        (WEB, web(404), "주소가 응답 404(없어짐)", None),
        (WEB, web(403), None, "확인 못 함: 응답 403"),
    ],
)
def test_check_one(cs: ModuleType, url, table, problem, unknown) -> None:
    """출처 종류마다 새 판·철회·수정일을 확인 날짜(2026-06-01)와 비교한다."""
    meta = {"url": url, "checked": datetime.date(2026, 6, 1)}
    got, why = cs.check_one(meta, cs.Settings(), DAY, responder(table))
    assert (got is None) == (problem is None) and (problem or "") in (got or "")
    assert why == unknown


def test_unknown_date_falls_back_to_180_days(cs: ModuleType) -> None:
    """수정일을 모르면 확인 날짜가 180일 지난 것만 올린다."""
    dynamic = {
        "https://ex.org/a": (200, {"last-modified": HTTP_DATE, "date": HTTP_DATE}, "")
    }
    old = {"url": "https://ex.org/a", "checked": DAY - datetime.timedelta(days=181)}
    got, _ = cs.check_one(old, cs.Settings(), DAY, responder(dynamic))
    assert got == f"수정일 모름, 확인 날짜 {old['checked']}에서 181일 지남"
    fresh = {**old, "checked": DAY - datetime.timedelta(days=180)}
    assert cs.check_one(fresh, cs.Settings(), DAY, responder(dynamic)) == (None, None)


def test_rotation_by_date(cs: ModuleType) -> None:
    """이름순으로 다섯씩 돌아간다. 상태 없이 날짜만으로, 연속한 날이 전부를 덮는다."""
    names = [f"n{i:02d}" for i in range(12)]
    first = cs.todays(names, DAY)
    assert len(first) == 5 and first == cs.todays(names, DAY)
    seen = set()
    for i in range(3):
        day = cs.todays(names, DAY + datetime.timedelta(days=i))
        assert day == sorted(
            day, key=lambda n: (names.index(n) - names.index(day[0])) % 12
        )
        seen |= set(day)
    assert seen == set(names)
    assert cs.todays(names[:4], DAY) == names[:4]


def test_candidates_skip_judgments(
    cs: ModuleType, generated: Path, tmp_path: Path
) -> None:
    """판결(주소, 이름), 확인 날짜 없는 것, schema의 skip_urls는 보지 않는다."""
    notes = [
        source("가 문서", "https://ex.org/a"),
        source("대법원 2011두6264 판결", "https://ex.org/case"),
        source("판례 원문", "https://www.law.go.kr/LSW/precInfoP.do?precSeq=1"),
        source("대법원 문서", "https://www.scourt.go.kr/sjudge/1.pdf"),
        source("확인 안 함", "https://ex.org/b", checked=""),
        source("내부", "https://intra.ex.org/c"),
    ]
    root = make_vault(tmp_path, notes, generated)
    with (root / "schema.yaml").open("a", encoding="utf-8") as f:
        f.write('freshness:\n  skip_urls: ["intra\\\\.ex\\\\.org"]\n')
    cn = cs.check_notes
    schema, errs = cn.load_schema(root)
    assert errs == []
    found = cs.candidates(cn.load_notes(root, schema["scope"]), cs.settings(schema))
    assert found == ["가 문서"]


def notes_for_report() -> list[tuple[str, str]]:
    """결정 노트가 기댄 출처 하나, 개념 노트만 기댄 출처 하나, 깨끗한 출처 하나."""
    return [
        source("가 결정 근거", "https://ex.org/a"),
        source("나 개념 근거", "https://ex.org/b"),
        source("다 깨끗함", "https://ex.org/c"),
        leaning("40-decisions", "decision", "어떤 결정", "가 결정 근거"),
        leaning("30-concepts", "concept", "어떤 개념", "가 결정 근거"),
        leaning("30-concepts", "concept", "다른 개념", "나 개념 근거"),
    ]


CHANGED = (200, {"last-modified": "Tue, 01 Sep 2026 00:00:00 GMT"}, "")
SAME = (200, {"last-modified": "Mon, 01 Mar 2026 00:00:00 GMT"}, "")


def test_report_order_and_dependents(
    cs: ModuleType, generated: Path, tmp_path: Path
) -> None:
    """결정 노트가 기댄 출처를 위에, 기댄 노트를 모두(결정 먼저). 개수 제한 없음."""
    root = make_vault(tmp_path, notes_for_report(), generated)
    os.chdir(root)
    get = responder(
        {
            "https://ex.org/a": CHANGED,
            "https://ex.org/b": CHANGED,
            "https://ex.org/c": SAME,
        }
    )
    body, count = cs.run(root, DAY, "", get)
    assert count == 2
    top, rest = body.split("## decision 노트가 기댄 출처")[1].split("## 그 밖의 출처")
    assert "`60-sources/가 결정 근거.md`: 문서 수정일 2026-09-01" in top
    assert top.index("40-decisions/어떤 결정.md") < top.index(
        "30-concepts/어떤 개념.md"
    )
    assert "`60-sources/나 개념 근거.md`" in rest.split("## 오늘 본 출처")[0]
    assert "다른 개념.md" in rest
    assert "다 깨끗함" not in body.split("## 오늘 본 출처")[0]


def test_carry_over_and_resolution(
    cs: ModuleType, generated: Path, tmp_path: Path
) -> None:
    """전날 찾은 미해결은 오늘 안 봐도 남고, 다시 확인했거나 고쳐졌으면 빠진다."""
    many = [source(f"출처 {i:02d}", f"https://ex.org/{i}") for i in range(12)]
    root = make_vault(tmp_path, many, generated)
    table = {f"https://ex.org/{i}": CHANGED for i in range(12)}
    body1, n1 = cs.run(root, DAY, "", responder(table))
    assert n1 == 5
    day1 = set(cs.previous_state(body1))
    # 다음 날: 다른 다섯을 본다. 어제 것은 남는다.
    body2, n2 = cs.run(root, DAY + datetime.timedelta(days=1), body1, responder(table))
    state2 = cs.previous_state(body2)
    assert day1 <= set(state2) and n2 == 10
    assert all(state2[n]["found"] == str(DAY) for n in day1)
    # 사람이 하나를 다시 확인(checked 갱신), 하나는 노트를 지움
    keep, rechecked, removed = sorted(day1)[:3]
    again = str(DAY + datetime.timedelta(days=1))
    url = f"https://ex.org/{int(rechecked.split()[1])}"
    rel, text = source(rechecked, url, checked=again)
    (root / rel).write_text(text, encoding="utf-8")
    (root / f"60-sources/{removed}.md").unlink()
    body3, _ = cs.run(root, DAY + datetime.timedelta(days=2), body2, responder(table))
    state3 = cs.previous_state(body3)
    assert keep in state3 and rechecked not in state3 and removed not in state3
    # 다시 본 날 문제가 없어졌으면 빠진다
    clean = {u: SAME for u in table}
    looked = cs.todays(
        cs.candidates(*_notes(cs, root)), DAY + datetime.timedelta(days=3)
    )
    body4, _ = cs.run(root, DAY + datetime.timedelta(days=3), body3, responder(clean))
    assert not set(looked) & set(cs.previous_state(body4))


def _notes(cs: ModuleType, root: Path):
    cn = cs.check_notes
    schema, _ = cn.load_schema(root)
    return cn.load_notes(root, schema["scope"]), cs.settings(schema)


def tree_hash(root: Path) -> str:
    """노트와 스키마의 해시."""
    h = hashlib.sha256()
    notes = [p for p in root.rglob("*.md") if p.parts[-2][:2].isdigit()]
    for p in sorted(notes) + [root / "schema.yaml"]:
        h.update(p.read_bytes())
    return h.hexdigest()


def test_cli_exit_codes_and_no_note_changes(generated: Path, tmp_path: Path) -> None:
    """미해결 있으면 1, 없으면 0, 검사기 오류는 3. 노트는 고치지 않는다."""
    root = make_vault(tmp_path / "v", notes_for_report(), generated)
    fixtures = tmp_path / "fixtures.json"
    resp = {
        "status": 200,
        "headers": {"last-modified": "Tue, 01 Sep 2026 00:00:00 GMT"},
    }
    fixtures.write_text(
        json.dumps({f"https://ex.org/{c}": resp for c in "abc"}), "utf-8"
    )
    env = {**os.environ, "AIND_FETCH_FIXTURES": str(fixtures)}
    before = tree_hash(root)

    def run(*args: str) -> subprocess.CompletedProcess:
        cmd = [sys.executable, "scripts/check_sources.py", "--report", "r.md", *args]
        return subprocess.run(cmd, cwd=root, env=env, capture_output=True, text=True)

    res = run("--date", str(DAY))
    assert res.returncode == 1, res.stdout
    assert "미해결 3건" in (root / "r.md").read_text("utf-8")
    assert tree_hash(root) == before
    old = {"status": 200, "headers": {"last-modified": MAR}}
    fixtures.write_text(
        json.dumps({f"https://ex.org/{c}": old for c in "abc"}), "utf-8"
    )
    later = str(DAY + datetime.timedelta(days=1))
    (root / "prev.md").write_text((root / "r.md").read_text("utf-8"), "utf-8")
    res = run("--previous", "prev.md", "--date", later)
    assert res.returncode == 0, res.stdout
    (root / "schema.yaml").write_text("version: 1\n", encoding="utf-8")
    assert run().returncode == 3
    bad = subprocess.run(
        [sys.executable, "scripts/check_sources.py"], cwd=root, capture_output=True
    )
    assert bad.returncode == 2


def test_separate_workflow(generated: Path) -> None:
    """notes-daily와 따로 돈다. 이슈 하나를 이어받아 갱신하고, 오류면 두고 실패."""
    wf_dir = generated / ".github/workflows"
    sources = (wf_dir / "notes-sources.yml").read_text("utf-8")
    daily = (wf_dir / "notes-daily.yml").read_text("utf-8")
    assert "check_sources.py" not in daily and "check_notes.py --daily" not in sources
    wf = yaml.safe_load(sources)
    assert wf[True]["schedule"] != yaml.safe_load(daily)[True]["schedule"]
    assert wf["permissions"] == {"contents": "read", "issues": "write"}
    assert "--previous previous.md" in sources
    assert 'if [[ $rc -gt 1 ]]; then exit "$rc"; fi' in sources
    for cmd in ("gh issue close", "gh issue edit", "gh issue create", "gh issue view"):
        assert cmd in sources


def test_link_check_kind_not_added(generated: Path) -> None:
    """출처 낡음은 링크 검사에 든다. 검사 종류는 그대로 다섯이다."""
    text = (generated / "scripts/check_notes.py").read_text("utf-8")
    assert '"sources": ("링크",),' in text
    assert "출처가 낡지 않았다" in text


def test_script_lints(generated: Path) -> None:
    """생성된 스크립트가 aind의 ruff·pyright 규칙을 통과한다."""
    script = generated / "scripts" / "check_sources.py"
    config = ["--config", str(ROOT / "ruff.toml")]
    subprocess.run(["ruff", "check", *config, script], check=True)
    subprocess.run(["ruff", "format", "--check", *config, script], check=True)
    subprocess.run(["pyright", script], cwd=ROOT, check=True)
