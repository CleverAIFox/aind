"""하위 저장소 깨우기 스크립트 시험. GitHub 호출은 가짜로 바꾼다."""

from __future__ import annotations

import base64
import importlib.util
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = "CleverAIFox/aind"
BOARD = "\n".join(
    [
        "This issue lists Renovate updates.",
        "## Detected Dependencies",
        "---",
        " - [ ] <!-- manual job -->Check this box to trigger a request for Renovate"
        " to run again on this repository",
    ]
)


@pytest.fixture(scope="module")
def wake() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "wake_downstream", ROOT / "scripts/wake_downstream.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["wake_downstream"] = module
    spec.loader.exec_module(module)
    return module


def answers(commit: str, src: str = "https://github.com/CleverAIFox/aind.git") -> dict:
    text = f"_commit: {commit}\n_src_path: {src}\nkind: knowledge\n"
    return {"content": base64.b64encode(text.encode()).decode()}


class Fake:
    """저장소 상태를 사전으로 들고 있는 가짜 GitHub."""

    def __init__(
        self, repos: dict[str, dict[str, Any]], latest: str = "v0.5.0"
    ) -> None:
        self.repos = repos
        self.latest = latest
        self.patched: list[tuple[str, dict]] = []

    def get(self, path: str) -> Any:
        if path == f"/repos/{TEMPLATE}/releases/latest":
            return {"tag_name": self.latest}
        if path.startswith("/installation/repositories"):
            names = [TEMPLATE, *self.repos]
            return {"repositories": [{"full_name": n} for n in names]}
        repo = "/".join(path.split("/")[2:4])
        state = self.repos[repo]
        if path.endswith("/contents/.copier-answers.yml"):
            return state.get("answers")
        if "/pulls?" in path:
            return state.get("pulls", [])
        if "/issues?" in path:
            return state.get("issues", [])
        raise AssertionError(path)

    def patch(self, path: str, body: dict[str, Any]) -> Any:
        self.patched.append((path, body))
        return {}


def board(body: str = BOARD) -> list[dict]:
    return [{"number": 10, "title": "Dependency Dashboard", "body": body}]


def test_behind_repo_is_woken(wake: ModuleType) -> None:
    fake = Fake({"o/vault": {"answers": answers("v0.4.0"), "issues": board()}})
    assert wake.wake(fake, TEMPLATE) == ["o/vault: 깨움(v0.4.0 → v0.5.0)"]
    path, body = fake.patched[0]
    assert path == "/repos/o/vault/issues/10"
    assert "- [x] <!-- manual job -->" in body["body"]
    assert "- [ ]" not in body["body"]


def test_up_to_date_repo_is_left_alone(wake: ModuleType) -> None:
    fake = Fake({"o/vault": {"answers": answers("v0.5.0"), "issues": board()}})
    assert wake.wake(fake, TEMPLATE) == ["o/vault: 최신(v0.5.0)"]
    assert fake.patched == []


def test_already_ticked_is_not_ticked_again(wake: ModuleType) -> None:
    ticked = BOARD.replace("- [ ]", "- [x]")
    fake = Fake({"o/vault": {"answers": answers("v0.4.0"), "issues": board(ticked)}})
    assert wake.wake(fake, TEMPLATE) == ["o/vault: 이미 깨움(Renovate 작업 대기)"]
    assert fake.patched == []


def test_open_update_pr_means_nothing_to_do(wake: ModuleType) -> None:
    pr = {
        "number": 21,
        "user": {"login": "renovate[bot]"},
        "title": "chore(deps): update dependency "
        "https://github.com/cleveraifox/aind.git to v0.5.0",
    }
    fake = Fake(
        {"o/maat": {"answers": answers("v0.4.0"), "pulls": [pr], "issues": board()}}
    )
    assert wake.wake(fake, TEMPLATE) == ["o/maat: 갱신 PR #21 열려 있음"]
    assert fake.patched == []


def test_other_template_and_no_answers_are_skipped(wake: ModuleType) -> None:
    fake = Fake(
        {
            "o/other": {"answers": answers("v1.0.0", "https://github.com/x/tpl.git")},
            "o/plain": {"answers": None},
        }
    )
    assert wake.wake(fake, TEMPLATE) == [
        "o/other: 건너뜀(다른 템플릿)",
        "o/plain: 건너뜀(copier 답변 파일 없음)",
    ]


def test_missing_dashboard_is_a_warning(wake: ModuleType) -> None:
    fake = Fake({"o/vault": {"answers": answers("v0.4.0"), "issues": []}})
    assert wake.wake(fake, TEMPLATE) == ["o/vault: 경고: 의존성 대시보드 이슈 없음"]


def test_src_path_variants(wake: ModuleType) -> None:
    assert wake.points_to("https://github.com/cleveraifox/aind.git", TEMPLATE)
    assert wake.points_to("https://github.com/CleverAIFox/aind/", TEMPLATE)
    assert not wake.points_to("https://github.com/CleverAIFox/aind2.git", TEMPLATE)
