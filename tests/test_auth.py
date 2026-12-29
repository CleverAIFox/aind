"""인증 스타터(aind#78): copier 질문, 생성되는 파일, 실제 빌드.

실제 Gradle 빌드와 시험(Docker로 PostgreSQL·Redis)은 오래 걸려
`AIND_AUTH_BUILD=1`일 때만 돈다.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
AUTH_JAVA = "src/main/java/app/auth"


def render(dst: Path, **data: object) -> Path:
    """템플릿을 dst에 생성한다."""
    answers = {
        "project_name": "demo",
        "description": "시험용 저장소",
        "kind": "code",
        **data,
    }
    run_copy(str(ROOT), dst, data=answers, defaults=True, vcs_ref="HEAD", quiet=True)
    return dst


@pytest.fixture(scope="module")
def rendered(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return render(
        tmp_path_factory.mktemp("auth") / "demo",
        languages=["java", "node"],
        auth=True,
    )


def test_off_by_default(tmp_path: Path) -> None:
    dst = render(tmp_path / "plain", languages=["java", "node"])
    assert not (dst / AUTH_JAVA).exists()
    assert not (dst / "src/auth").exists()
    assert not (dst / "docs/guides/auth.md").exists()
    assert not (dst / "examples").exists()
    just = (dst / "justfile").read_text()
    assert "auth *args" not in just
    assert '"$@"\n\n# 예: just close' in just  # 끈 칸이 앞뒤 줄을 붙이지 않는다
    assert "jwt-private-key" not in (dst / "secrets.txt").read_text()
    assert "services:" not in (dst / ".github/workflows/java.yml").read_text()


@pytest.mark.parametrize("languages", [["java"], ["node"], ["python"]])
def test_refuses_without_java_and_node(tmp_path: Path, languages: list[str]) -> None:
    with pytest.raises(ValueError, match="java·node"):
        render(tmp_path / "x", languages=languages, auth=True)


def test_on_renders_server_screen_and_guide(rendered: Path) -> None:
    for name in [
        "SecurityConfig",
        "AllowlistUsers",
        "SessionLimits",
        "TermsGate",
        "ServiceTokens",
        "AuthCli",
        "LoginLimits",
        "EventRetention",
        "AccountLock",
        "ProxyTrust",
    ]:
        assert (rendered / AUTH_JAVA / f"{name}.java").is_file()
    assert (rendered / "src/main/resources/auth/db/V1__auth.sql").is_file()
    assert (rendered / "src/test/java/app/auth/AuthFlowTests.java").is_file()
    assert (rendered / "src/test/java/app/auth/AuthAttackTests.java").is_file()
    for name in [
        "AuthGate.tsx",
        "ProviderButtons.tsx",
        "LoginHistory.tsx",
        "api.ts",
        "providers.css",
    ]:
        assert (rendered / "src/auth" / name).is_file()
    assert (rendered / "docs/guides/auth.md").is_file()
    assert (rendered / "src/fox-theme.ts").is_file()
    assert 'import "../fox-theme";' in (rendered / "src/auth/AuthGate.tsx").read_text()
    assert "## 인증" in (rendered / "AGENTS.md").read_text()
    assert os.access(rendered / "gradlew", os.X_OK)


def test_settings_use_project_names_and_no_secret_values(rendered: Path) -> None:
    yaml = (rendered / "src/main/resources/application.yaml").read_text()
    assert "${DEMO_DB_PASSWORD}" in yaml
    assert "${DEMO_JWT_PRIVATE_KEY}" in yaml
    assert "${DEMO_KAKAO_CLIENT_SECRET}" in yaml
    assert "idle-timeout: 30m" in yaml
    assert "absolute-timeout: 8h" in yaml
    assert "strategy: none" in yaml  # 앞단 프록시의 주소 헤더를 기본으로 믿지 않는다
    assert "account-failures: 10" in yaml and "account-lock-max: 15m" in yaml
    assert "jinja" not in yaml and "{{" not in yaml
    secrets = (rendered / "secrets.txt").read_text()
    for name in [
        "db-password",
        "google-client-secret",
        "kakao-client-secret",
        "jwt-private-key",
    ]:
        assert f"\ndemo-{name} |" in secrets


def test_cookie_flags_live_in_code(rendered: Path) -> None:
    config = (rendered / AUTH_JAVA / "SecurityConfig.java").read_text()
    for call in [
        "setUseHttpOnlyCookie(true)",
        "setUseSecureCookie(true)",
        'setSameSite("Lax")',
    ]:
        assert call in config
    assert "withPkce()" in config
    # ASVS V3.3.1: __Host- 접두어(Safari의 http://localhost 제약은 안내에 적는다)
    assert 'COOKIE = "__Host-SESSION"' in config


def test_ci_brings_database_and_redis(rendered: Path) -> None:
    ci = (rendered / ".github/workflows/java.yml").read_text()
    assert "postgres:" in ci and "redis:" in ci
    assert "AUTH_TEST_DB_URL" in ci


def test_auth_button_reads_keychain_from_root(rendered: Path) -> None:
    just = (rendered / "justfile").read_text()
    assert "auth *args:" in just
    assert "python3 scripts/keychain.py run ./gradlew -q authCli" in just


def test_subfolders_point_build_at_screen(tmp_path: Path) -> None:
    dst = render(
        tmp_path / "split",
        languages=["java", "node"],
        java_dir="apps/web",
        node_dir="ui",
        auth=True,
    )
    build = (dst / "apps/web/build.gradle.kts").read_text()
    assert 'from("../../ui/dist")' in build
    assert (dst / "ui/src/auth/AuthGate.tsx").is_file()
    assert "./apps/web/gradlew -p apps/web" in (dst / "justfile").read_text()


def run_fastapi_example(rendered: Path, **env: str) -> subprocess.CompletedProcess[str]:
    """생성된 저장소의 FastAPI 예제 시험을 aind의 Python으로 돌린다."""
    return subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "."],
        cwd=rendered / "examples/auth-fastapi",
        capture_output=True,
        text=True,
        timeout=300,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", **env},
    )


def test_fastapi_example_verifies_rotation_and_rejects_bad_tokens(
    rendered: Path,
) -> None:
    """받는 서비스 예제: 키 교체 중 두 키가 통하고, 알고리즘 바꿔치기·만료를 막는다."""
    example = rendered / "examples/auth-fastapi"
    assert (example / "uv.lock").is_file()
    done = run_fastapi_example(rendered)
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
    assert "15 passed" in done.stdout, done.stdout[-2000:]


def test_owned_files_are_not_overwritten_on_update() -> None:
    skip = yaml.safe_load((ROOT / "copier.yml").read_text())["_skip_if_exists"]
    for name in ["build.gradle.kts", "application.yaml", "Application.java"]:
        assert any(entry.endswith(name) for entry in skip), name


@pytest.mark.skipif(
    os.environ.get("AIND_AUTH_BUILD") != "1",
    reason="AIND_AUTH_BUILD=1일 때만 빌드한다(CI의 auth 워크플로, just release)",
)
def test_generated_project_builds_and_passes(rendered: Path) -> None:
    # 값을 켰는데 Docker가 없으면 건너뛰지 않고 실패한다.
    # 건너뛰면 빌드하지 않고 통과한 것처럼 보인다.
    assert shutil.which("docker"), "Docker가 없어 PostgreSQL·Redis를 못 띄운다"
    done = subprocess.run(
        ["./gradlew", "spotlessCheck", "build", "--console=plain"],
        cwd=rendered,
        capture_output=True,
        text=True,
        timeout=1800,
    )
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
    # Spring이 만든 서버 간 JWT를 FastAPI 예제가 받는지 본다(두 쪽의 약속).
    contract = rendered / "build/auth-contract.json"
    assert contract.is_file(), "Java 시험이 토큰을 남기지 않았다"
    done = run_fastapi_example(rendered, AUTH_CONTRACT=str(contract))
    assert done.returncode == 0, done.stdout[-4000:] + done.stderr[-4000:]
    assert " 1 skipped" not in done.stdout, "Spring 토큰 시험이 건너뛰어졌다"


def test_release_builds_starter_before_tag() -> None:
    """릴리스는 태그를 붙이기 전에 인증 스타터를 실제로 빌드한다(aind#78 검토)."""
    release = (ROOT / "scripts/release.sh").read_text()
    build = release.index("AIND_AUTH_BUILD=1 uv run pytest")
    assert build < release.index("scripts/release_tag.sh")
    assert "|| true" not in release[build:].splitlines()[0]
