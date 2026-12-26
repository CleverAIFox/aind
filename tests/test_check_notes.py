"""지식 저장소의 노트 검사기(scripts/check_notes.py) 시험.

지식 저장소를 실제로 생성하고, 생성된 검사기를 가져와 노트 사례별로 돌린다.
"""

from __future__ import annotations

import importlib.util
import shutil
import subprocess
import sys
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
    sys.modules["check_notes"] = module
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
    write(vault, "10-areas/결정 사본.md", DECISION.replace("# 결정", "# 결정 사본"))
    assert checker.check(vault) == [
        "10-areas/결정 사본.md: type: decision 노트는 40-decisions에 있어야 함"
    ]


def test_missing_front_matter(checker: ModuleType, vault: Path) -> None:
    write(vault, "10-areas/빈 노트.md", "# 빈 노트\n")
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
    write(vault, "10-areas/빈 노트.md", "# 빈 노트\n")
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


SCHEMA_KO = """\
version: 1
scope: [30-concepts, 60-sources]
vocabularies: {}
fields:
  type: {kind: enum, values: [concept, source]}
  created: {kind: date}
  alt_labels: {kind: texts}
  definition: {kind: text}
  broader_generic: {kind: links, target_types: [concept]}
  broader_partitive: {kind: links, target_types: [concept]}
  derives_from: {kind: links, target_types: [source]}
  access: {kind: enum, values: [public, private]}
  url: {kind: url}
common: [type, created]
acyclic: [broader_generic, broader_partitive]
unique_labels: [alt_labels]
types:
  concept:
    folder: 30-concepts
    required: [definition, derives_from]
    optional: [alt_labels, broader_generic, broader_partitive]
    require_link_where:
      derives_from: {access: public}
  source:
    folder: 60-sources
    required: [access]
    optional: [url]
    required_if:
      url: {access: public}
"""


def concept(name: str, broader: str = "", source: str = "공개 자료") -> str:
    """개념 노트 본문을 만든다."""
    up = f'broader_generic: ["[[{broader}]]"]\n' if broader else ""
    return (
        f"---\ntype: concept\ncreated: 2026-12-20\nalt_labels: [{name}약어]\n"
        f'definition: {name}의 정의\n{up}derives_from: ["[[{source}]]"]\n---\n'
        f"# {name}\n"
    )


@pytest.fixture
def ko(tmp_path: Path) -> Path:
    """지식조직 규칙(SKOS식 위계, 공개 근거, 조건부 필수)을 쓰는 작은 볼트."""
    (tmp_path / "schema.yaml").write_text(SCHEMA_KO, encoding="utf-8")
    write(
        tmp_path,
        "60-sources/공개 자료.md",
        "---\ntype: source\ncreated: 2026-12-20\naccess: public\n"
        "url: https://example.org/\n---\n# 공개 자료\n",
    )
    write(
        tmp_path,
        "60-sources/교안.md",
        "---\ntype: source\ncreated: 2026-12-20\naccess: private\n---\n# 교안\n",
    )
    write(tmp_path, "30-concepts/시험.md", concept("시험"))
    write(tmp_path, "30-concepts/단위 시험.md", concept("단위 시험", "시험"))
    return tmp_path


def test_ko_vault_passes(checker: ModuleType, ko: Path) -> None:
    assert checker.check(ko) == []


def test_texts_kind_rejects_non_strings(checker: ModuleType, ko: Path) -> None:
    text = concept("시험").replace("alt_labels: [시험약어]", "alt_labels: [1, 2]")
    write(ko, "30-concepts/시험.md", text)
    assert checker.check(ko) == [
        "30-concepts/시험.md: alt_labels: 글 목록이 아님 ([1, 2])"
    ]


def test_target_types_limits_link_targets(checker: ModuleType, ko: Path) -> None:
    write(ko, "30-concepts/단위 시험.md", concept("단위 시험", "공개 자료"))
    errs = checker.check(ko)
    assert len(errs) == 1, errs
    assert "broader_generic: [[공개 자료]]는 source 노트라 가리킬 수 없음" in errs[0]


def test_required_if_public_source_needs_url(checker: ModuleType, ko: Path) -> None:
    write(
        ko,
        "60-sources/공개 자료.md",
        "---\ntype: source\ncreated: 2026-12-20\naccess: public\n---\n# 공개 자료\n",
    )
    assert checker.check(ko) == ["60-sources/공개 자료.md: url: 필수 필드가 비었음"]


def test_private_source_needs_no_url(checker: ModuleType, ko: Path) -> None:
    """비공개 자료는 url 없이도 통과한다(위 고정 장치의 교안)."""
    assert not [e for e in checker.check(ko) if "교안" in e]


def test_concept_needs_public_evidence(checker: ModuleType, ko: Path) -> None:
    write(ko, "30-concepts/시험.md", concept("시험", source="교안"))
    assert checker.check(ko) == [
        "30-concepts/시험.md: derives_from: "
        "조건 {'access': 'public'}에 맞는 대상이 하나 이상 있어야 함"
    ]


def test_hierarchy_cycle_is_rejected(checker: ModuleType, ko: Path) -> None:
    write(ko, "30-concepts/시험.md", concept("시험", "단위 시험"))
    errs = checker.check(ko)
    assert len(errs) == 1, errs
    assert "위계 순환" in errs[0]
    assert "단위 시험 → 시험 → 단위 시험" in errs[0] or (
        "시험 → 단위 시험 → 시험" in errs[0]
    )


def test_cycle_across_relation_kinds(checker: ModuleType, ko: Path) -> None:
    """종류 관계와 부분 관계를 섞은 순환도 잡는다."""
    text = concept("시험").replace(
        "derives_from", 'broader_partitive: ["[[단위 시험]]"]\nderives_from'
    )
    write(ko, "30-concepts/시험.md", text)
    assert any("위계 순환" in e for e in checker.check(ko))


@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("target_types: [source]", "target_types: [book]", "target_types book"),
        (
            "acyclic: [broader_generic",
            "acyclic: [definition",
            "acyclic 필드 definition",
        ),
        ("url: {access: public}", "isbn: {access: public}", "required_if 필드 isbn"),
        ("derives_from: {access", "definition: {access", "require_link_where 필드"),
        (
            "alt_labels: {kind: texts}",
            "alt_labels: {kind: texts, target_types: [concept]}",
            "links가 아닌데 target_types",
        ),
    ],
)
def test_ko_schema_errors(
    checker: ModuleType, ko: Path, old: str, new: str, reason: str
) -> None:
    assert old in SCHEMA_KO
    (ko / "schema.yaml").write_text(SCHEMA_KO.replace(old, new, 1), encoding="utf-8")
    errs = checker.check(ko)
    assert any(reason in e for e in errs), errs
    assert all(e.startswith("schema.yaml: ") for e in errs), errs


def test_alt_label_clashing_with_other_note_name(checker: ModuleType, ko: Path) -> None:
    text = concept("시험").replace("alt_labels: [시험약어]", "alt_labels: [단위-시험]")
    write(ko, "30-concepts/시험.md", text)
    errs = checker.check(ko)
    assert len(errs) == 1, errs
    assert errs[0].startswith("이름 충돌: ")
    assert "30-concepts/단위 시험.md(단위 시험)" in errs[0]
    assert "30-concepts/시험.md(단위-시험)" in errs[0]


def test_shared_alt_label_is_a_clash(checker: ModuleType, ko: Path) -> None:
    """두 개념이 같은 다른 이름을 쓰면 동음이의어다. 괄호 한정어로 나눠야 한다."""
    write(ko, "30-concepts/평가.md", concept("평가").replace("평가약어", "시험약어"))
    errs = checker.check(ko)
    assert any(e.startswith("이름 충돌: ") and "시험약어" in e for e in errs), errs


def test_label_case_is_ignored(checker: ModuleType, ko: Path) -> None:
    write(ko, "30-concepts/API.md", concept("API").replace("API약어", "x"))
    write(
        ko,
        "30-concepts/api 설계.md",
        concept("api 설계").replace("api 설계약어", "Api"),
    )
    assert any("이름 충돌" in e for e in checker.check(ko))


def test_qualified_homonyms_pass(checker: ModuleType, ko: Path) -> None:
    write(ko, "30-concepts/인덱스(데이터베이스).md", concept("인덱스(데이터베이스)"))
    write(ko, "30-concepts/인덱스(배열).md", concept("인덱스(배열)"))
    assert checker.check(ko) == []


def test_unique_labels_must_be_texts(checker: ModuleType, ko: Path) -> None:
    (ko / "schema.yaml").write_text(
        SCHEMA_KO.replace("unique_labels: [alt_labels]", "unique_labels: [definition]"),
        encoding="utf-8",
    )
    assert any("unique_labels 필드 definition" in e for e in checker.check(ko))


# ADR-0011: 검사 종류, 때, YAML 로더, 시간 상한


def load_checker(generated: Path, name: str) -> ModuleType:
    """생성된 검사기를 새 이름으로 다시 불러온다."""
    path = generated / "scripts" / "check_notes.py"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_at_most_five_check_kinds(checker: ModuleType) -> None:
    """검사 종류는 다섯까지이고, 때마다 도는 검사는 그 안에서 고른다."""
    assert len(checker.CHECKS) <= 5
    for kinds in checker.WHEN.values():
        assert set(kinds) <= set(checker.CHECKS)
    assert checker.WHEN["ship"] == ("머리 정보",)
    assert checker.WHEN["write"] == ("머리 정보", "제목", "링크")
    assert checker.WHEN["daily"] == ("링크", "이름 중복", "용어")


def test_uses_csafeloader_when_available(checker: ModuleType) -> None:
    """LibYAML이 있으면 CSafeLoader를 쓴다."""
    import yaml

    expected = getattr(yaml, "CSafeLoader", yaml.SafeLoader)
    assert checker.LOADER is expected


def test_same_result_without_libyaml(
    generated: Path, ko: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CSafeLoader가 없는 환경(가짜로 지움)에서도 SafeLoader로 같은 결과를 낸다."""
    import yaml

    write(ko, "30-concepts/시험.md", concept("시험").replace("2026-12-20", "어제"))
    with_c = load_checker(generated, "check_notes_c").check(ko)
    monkeypatch.delattr(yaml, "CSafeLoader", raising=False)
    plain = load_checker(generated, "check_notes_plain")
    assert plain.LOADER is yaml.SafeLoader
    assert plain.check(ko) == with_c
    assert any("YYYY-MM-DD" in e for e in with_c)


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        ("# 다른 제목\n", "제목: '# 다른 제목'가 파일 이름 '시험'과 다름"),
        ("본문만\n", "제목: 본문에 '# 시험' 제목이 없음"),
        ("```\n# 시험\n```\n", "제목: 본문에 '# 시험' 제목이 없음"),
    ],
)
def test_title_must_match_file_name(
    checker: ModuleType, ko: Path, body: str, reason: str
) -> None:
    """본문 첫 '# 제목'이 파일 이름과 같아야 한다(코드 안의 #은 제목이 아니다)."""
    write(ko, "30-concepts/시험.md", concept("시험").replace("# 시험\n", body))
    assert checker.check(ko) == [f"30-concepts/시험.md: {reason}"]


def test_body_links(checker: ModuleType, ko: Path) -> None:
    """없는 노트는 링크, 다른 이름(alt_labels)은 용어. 그림 넣기와 코드 안은 뺀다."""
    body = (
        "# 시험\n[[단위 시험]] [[단위 시험|별칭]] [[단위 시험#절]] ![[그림.png]]\n"
        "`[[코드 안]]`\n[[없는 노트]] [[단위 시험약어]]\n"
    )
    write(ko, "30-concepts/시험.md", concept("시험").replace("# 시험\n", body))
    assert checker.check(ko) == [
        "30-concepts/시험.md: 링크: 없는 노트를 가리킴 [[없는 노트]]",
        "30-concepts/시험.md: 용어: [[단위 시험약어]]는 단위 시험의 다른 이름. "
        "[[단위 시험]]로 쓴다",
    ]
    write_kinds = checker.WHEN["write"]
    assert checker.check(ko, write_kinds) == [
        "30-concepts/시험.md: 링크: 없는 노트를 가리킴 [[없는 노트]]"
    ]


def run_cli(generated: Path, cwd: Path, *args: str) -> subprocess.CompletedProcess:
    """생성된 검사기를 명령줄로 돌린다."""
    script = generated / "scripts" / "check_notes.py"
    return subprocess.run(
        [sys.executable, str(script), *args], cwd=cwd, capture_output=True, text=True
    )


def test_changed_mode_checks_only_changed_front_matter(
    generated: Path, ko: Path
) -> None:
    """ship: 바뀐 노트의 머리 정보만 막는다.

    다른 노트의 문제와 본문 링크는 보지 않는다.
    """
    write(ko, "30-concepts/깨진.md", "---\ntype: concept\n---\n# 깨진\n[[없음]]\n")
    write(ko, "30-concepts/시험.md", concept("시험") + "[[없는 노트]]\n")
    ok = run_cli(generated, ko, "--changed", "30-concepts/시험.md", "README.md")
    assert ok.returncode == 0, ok.stdout
    bad = run_cli(generated, ko, "--changed", "30-concepts/깨진.md")
    assert bad.returncode == 1
    assert "30-concepts/깨진.md: definition: 필수 필드가 비었음" in bad.stdout
    assert "링크" not in bad.stdout
    schema = run_cli(generated, ko, "--changed", "schema.yaml")
    assert schema.returncode == 1
    assert "깨진.md" in schema.stdout


def test_note_mode_only_tells(generated: Path, ko: Path) -> None:
    """쓸 때: 그 노트 하나의 머리 정보·제목·링크를 알려 주고 늘 0으로 끝난다."""
    write(ko, "30-concepts/새 노트.md", "---\ntype: concept\n---\n# 새\n[[없음]]\n")
    write(ko, "30-concepts/다른.md", "---\ntype: concept\n---\n# 다른\n")
    res = run_cli(generated, ko, "--note", "30-concepts/새 노트.md")
    assert res.returncode == 0
    assert "새 노트.md: definition: 필수 필드가 비었음" in res.stdout
    assert "새 노트.md: 제목: '# 새'가 파일 이름 '새 노트'과 다름" in res.stdout
    assert "새 노트.md: 링크: 없는 노트를 가리킴 [[없음]]" in res.stdout
    assert "다른.md" not in res.stdout


def test_daily_mode_writes_report(generated: Path, ko: Path, tmp_path: Path) -> None:
    """하루 한 번: 링크·이름 중복·용어를 보고서로 쓴다. 머리 정보는 보지 않는다."""
    out = tmp_path / "report.md"
    clean = run_cli(generated, ko, "--daily", "--report", str(out))
    assert clean.returncode == 0
    assert out.read_text("utf-8") == "노트 배경 검사: 문제 없음.\n"
    write(ko, "30-concepts/시험.md", concept("시험") + "[[없는 노트]]\n")
    write(ko, "30-concepts/깨진.md", "---\ntype: concept\n---\n# 깨진\n")
    bad = run_cli(generated, ko, "--daily", "--report", str(out))
    assert bad.returncode == 1
    text = out.read_text("utf-8")
    assert "- 30-concepts/시험.md: 링크: 없는 노트를 가리킴 [[없는 노트]]" in text
    assert "깨진.md" not in text


def test_usage(generated: Path, ko: Path) -> None:
    """모르는 방식은 쓰는 법을 내고 2."""
    assert run_cli(generated, ko, "--nope").returncode == 2
    assert run_cli(generated, ko, "--note").returncode == 2


def test_slow_warning(checker: ModuleType) -> None:
    """상한을 넘으면 실패가 아니라 경고 한 줄(쓸 때 1초, CI 10초)."""
    assert checker.slow_warning("write", 0.5) is None
    assert "상한 1초" in checker.slow_warning("write", 1.5)
    assert "상한 10초" in checker.slow_warning("ship", 11)
    assert checker.slow_warning("daily", 99) is None


def test_write_check_is_fast(generated: Path, ko: Path) -> None:
    """노트 1000개에서도 쓸 때 검사가 1초 상한 경고 없이 끝난다."""
    for i in range(1000):
        write(ko, f"30-concepts/개념 {i}.md", concept(f"개념 {i}", "시험"))
    res = run_cli(generated, ko, "--note", "30-concepts/개념 1.md")
    assert res.returncode == 0
    assert "경고" not in res.stdout, res.stdout


def test_hook_and_daily_workflow(generated: Path) -> None:
    """훅은 바뀐 파일만 넘기고, 하루 한 번 워크플로가 이슈 하나를 갱신한다."""
    import yaml

    config = yaml.safe_load((generated / ".pre-commit-config.yaml").read_text())
    hook = next(
        h for r in config["repos"] for h in r["hooks"] if h["id"] == "check-notes"
    )
    assert hook["entry"] == "python scripts/check_notes.py --changed"
    assert hook.get("pass_filenames", True) is True
    wf_path = generated / ".github/workflows/notes-daily.yml"
    wf = yaml.safe_load(wf_path.read_text("utf-8"))
    assert wf[True]["schedule"] and "workflow_dispatch" in wf[True]
    assert wf["permissions"] == {
        "contents": "read",
        "issues": "write",
        "actions": "read",
    }
    text = wf_path.read_text("utf-8")
    assert "check_notes.py --daily --report report.md" in text
    assert '"$last" == "$GITHUB_SHA"' in text
    for cmd in ("gh issue close", "gh issue edit", "gh issue create"):
        assert cmd in text
