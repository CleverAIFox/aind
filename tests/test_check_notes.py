"""지식 저장소의 노트 검사기(scripts/check_notes.py) 시험.

지식 저장소를 실제로 생성하고, 생성된 검사기를 가져와 노트 사례별로 돌린다.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
from pathlib import Path
from types import ModuleType

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]

SCHEMA = """\
version: 1
scope: [10-areas, 40-decisions, 60-sources]
vocabularies:
  area: [design, testing]
  tags: [company/google]
fields:
  type: {kind: enum, values: [area, decision, source]}
  created: {kind: date}
  area: {kind: list, vocabulary: area}
  tags: {kind: list, vocabulary: tags}
  derives_from: {kind: links}
  status: {kind: enum}
  url: {kind: url}
  claim: {kind: text}
  checked: {kind: date}
common: [type, created, area, tags]
types:
  area:
    folder: 10-areas
    optional: [derives_from]
  decision:
    folder: 40-decisions
    required: [status]
    optional: [derives_from]
    status: [proposed, accepted]
  source:
    folder: 60-sources
    required: [url, claim, checked]
"""

SOURCE = """\
---
type: source
created: 2026-12-19
area: [design]
tags: [company/google]
url: https://schema.org/
claim: 공통 어휘
checked: 2026-12-19
---
# 자료
"""

DECISION = """\
---
type: decision
created: 2026-12-19
area: [design]
tags: []
status: accepted
derives_from: ["[[자료]]", "https://example.com/x"]
---
# 결정
"""


@pytest.fixture(scope="module")
def generated(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """지식 저장소 하나를 생성한다."""
    dst = tmp_path_factory.mktemp("knowledge") / "repo"
    run_copy(
        str(ROOT),
        dst,
        data={"project_name": "sample", "description": "시험", "kind": "knowledge"},
        defaults=True,
        vcs_ref="HEAD",
        quiet=True,
    )
    return dst


@pytest.fixture(scope="module")
def checker(generated: Path) -> ModuleType:
    """생성된 검사기를 모듈로 가져온다."""
    path = generated / "scripts" / "check_notes.py"
    spec = importlib.util.spec_from_file_location("check_notes", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def vault(tmp_path: Path) -> Path:
    """통과해야 하는 작은 볼트."""
    (tmp_path / "schema.yaml").write_text(SCHEMA, encoding="utf-8")
    for folder, name, text in [
        ("60-sources", "자료", SOURCE),
        ("40-decisions", "결정", DECISION),
    ]:
        (tmp_path / folder).mkdir()
        (tmp_path / folder / f"{name}.md").write_text(text, encoding="utf-8")
    return tmp_path


def write(vault: Path, rel: str, text: str) -> None:
    """볼트에 노트 하나를 쓴다."""
    path = vault / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_valid_vault_passes(checker: ModuleType, vault: Path) -> None:
    assert checker.check(vault) == []


def test_starter_schema_passes(checker: ModuleType, generated: Path) -> None:
    """갓 생성한 저장소의 기본 스키마는 스스로 모순이 없다."""
    assert checker.check(generated) == []


def test_starter_note_passes(
    checker: ModuleType, generated: Path, tmp_path: Path
) -> None:
    """기본 스키마에 맞춘 첫 노트가 통과한다."""
    shutil.copy(generated / "schema.yaml", tmp_path / "schema.yaml")
    write(
        tmp_path,
        "10-notes/첫 노트.md",
        "---\ntype: note\ncreated: 2026-12-19\ntags: []\n---\n# 첫 노트\n",
    )
    assert checker.check(tmp_path) == []


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("status: accepted", "status: 승인", "status: '승인'는 허용 값"),
        ("area: [design]", "area: [devops]", "area: 어휘 area 밖의 값"),
        ("tags: []", "tags: [company/openai]", "tags: 어휘 tags 밖의 값"),
        ("created: 2026-12-19", "created: 어제", "created: YYYY-MM-DD 날짜가 아님"),
        ("status: accepted\n", "", "status: 필수 필드가 비었음"),
        ("tags: []", "tags: []\nsource: x", "source: decision 유형에 없는 필드"),
        ('"[[자료]]"', '"[[없는 노트]]"', "derives_from: 없는 노트를 가리킴"),
        ('"[[자료]]"', '"자료"', "derives_from: [[노트]]나 https 주소가 아님"),
        ("type: decision", "type: memo", "type: 알 수 없는 유형"),
    ],
)
def test_decision_errors(
    checker: ModuleType, vault: Path, old: str, new: str, reason: str
) -> None:
    assert old in DECISION
    write(vault, "40-decisions/결정.md", DECISION.replace(old, new))
    errs = checker.check(vault)
    assert len(errs) == 1, errs
    assert errs[0].startswith("40-decisions/결정.md: " + reason), errs


def test_source_url_must_be_https(checker: ModuleType, vault: Path) -> None:
    write(
        vault, "60-sources/자료.md", SOURCE.replace("https://schema", "http://schema")
    )
    assert checker.check(vault) == [
        "60-sources/자료.md: url: https 주소가 아님 ('http://schema.org/')"
    ]


def test_note_in_wrong_folder(checker: ModuleType, vault: Path) -> None:
    write(vault, "10-areas/결정 사본.md", DECISION)
    assert checker.check(vault) == [
        "10-areas/결정 사본.md: type: decision 노트는 40-decisions에 있어야 함"
    ]


def test_missing_front_matter(checker: ModuleType, vault: Path) -> None:
    write(vault, "10-areas/빈 노트.md", "# 머리 정보 없음\n")
    assert checker.check(vault) == ["10-areas/빈 노트.md: 머리 정보(--- 블록) 없음"]


def test_wikilink_alias_and_heading(checker: ModuleType, vault: Path) -> None:
    """[[노트|별칭]]과 [[노트#제목]]도 노트 이름으로 찾는다."""
    write(
        vault,
        "40-decisions/결정.md",
        DECISION.replace('"[[자료]]"', '"[[자료|별칭]]", "[[자료#제목]]"'),
    )
    assert checker.check(vault) == []


def test_notes_outside_scope_ignored(checker: ModuleType, vault: Path) -> None:
    write(vault, "90-templates/decision.md", "---\ntype: {{title}}\n---\n")
    write(vault, "00-map.md", "# 지도\n")
    assert checker.check(vault) == []


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("  checked: {kind: date}\n", "", "필드 checked이 fields에 없음"),
        (
            "    status: [proposed, accepted]\n",
            "",
            "decision의 status 값 목록 없음",
        ),
        (
            "folder: 60-sources",
            "folder: 70-projects",
            "source의 폴더가 scope에 없음",
        ),
        ("values: [area, decision, source]", "values: [area]", "fields.type.values"),
        ("{kind: date}", "{kind: datetime}", "필드 created의 kind가"),
    ],
)
def test_schema_errors(
    checker: ModuleType, vault: Path, old: str, new: str, reason: str
) -> None:
    """스키마 자체가 모순이면 노트를 보기 전에 멈춘다."""
    assert old in SCHEMA
    (vault / "schema.yaml").write_text(SCHEMA.replace(old, new, 1), encoding="utf-8")
    errs = checker.check(vault)
    assert any(reason in e for e in errs), errs
    assert all(e.startswith("schema.yaml: ") for e in errs), errs


def test_missing_schema(checker: ModuleType, tmp_path: Path) -> None:
    assert checker.check(tmp_path) == ["schema.yaml: 파일 없음"]


def test_cli_exit_code(generated: Path, vault: Path) -> None:
    script = generated / "scripts" / "check_notes.py"
    ok = subprocess.run(["python", script, vault], capture_output=True, text=True)
    assert ok.returncode == 0, ok.stdout
    write(vault, "10-areas/빈 노트.md", "# 없음\n")
    bad = subprocess.run(["python", script, vault], capture_output=True, text=True)
    assert bad.returncode == 1
    assert "노트 검사 실패 1건" in bad.stdout


def test_script_lints(generated: Path) -> None:
    """생성된 검사기가 aind의 ruff·pyright 규칙을 통과한다."""
    script = generated / "scripts" / "check_notes.py"
    config = ["--config", str(ROOT / "ruff.toml")]
    subprocess.run(["ruff", "check", *config, script], check=True)
    subprocess.run(["ruff", "format", "--check", *config, script], check=True)
    subprocess.run(["pyright", script], cwd=ROOT, check=True)
