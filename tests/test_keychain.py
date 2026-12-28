"""비밀값 목록·주입·.env 검사(scripts/keychain.py, `just secret`) 시험.

키체인은 가짜 security(AIND_SECURITY)로 바꾼다. 진짜 키체인은 건드리지 않는다.
"""

from __future__ import annotations

import json
import os
import pty
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "template/scripts/keychain.py"
SENTINEL = "s3ntinel-값-9f2c"

FAKE_SECURITY = """#!/usr/bin/env python3
import json, os, sys
store = os.environ["FAKE_KEYCHAIN"]
data = json.load(open(store)) if os.path.exists(store) else {}
args = sys.argv[1:]
with open(store + ".log", "a") as log:
    log.write(json.dumps(args) + "\\n")
name = args[args.index("-s") + 1]
if args[0] == "find-generic-password":
    if name not in data:
        sys.exit(44)
    print(data[name])
elif args[0] == "add-generic-password":
    sys.exit(0)
"""

LIST = """\
# 주석
app-db-password | 로컬 DB 비밀번호 | 사람이 새로 정해 just secret set app-db-password
law-oc | 법제처 OC 키 | open.law.go.kr에서 다시 받는다
"""


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """secrets.txt와 가짜 키체인이 있는 폴더."""
    (tmp_path / "secrets.txt").write_text(LIST, encoding="utf-8")
    fake = tmp_path / "security"
    fake.write_text(FAKE_SECURITY, encoding="utf-8")
    fake.chmod(0o755)
    return tmp_path


def env_for(repo: Path, store: dict[str, str] | None = None) -> dict[str, str]:
    """가짜 키체인을 쓰는 환경."""
    path = repo / "keychain.json"
    if store is not None:
        path.write_text(json.dumps(store), encoding="utf-8")
    return {
        **os.environ,
        "AIND_SECURITY": str(repo / "security"),
        "FAKE_KEYCHAIN": str(path),
    }


def run(repo: Path, *args: str, env: dict[str, str] | None = None):
    """keychain.py를 그 폴더에서 돌린다."""
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=repo,
        env=env or env_for(repo),
        capture_output=True,
        text=True,
        stdin=subprocess.DEVNULL,
    )


def test_list_shows_names_not_values(repo: Path) -> None:
    """목록은 이름, 환경 변수, 키체인에 있는지, 용도, 재발급만 보인다."""
    res = run(repo, "list", env=env_for(repo, {"law-oc": SENTINEL}))
    assert res.returncode == 0
    assert "| law-oc | LAW_OC | 있음 | 법제처 OC 키 |" in res.stdout
    assert "| app-db-password | APP_DB_PASSWORD | 없음 |" in res.stdout
    assert SENTINEL not in res.stdout


@pytest.mark.parametrize(
    ("line", "said"),
    [
        ("a | b", "세 칸이 아님"),
        ("a |  | c", "세 칸이 아님"),
        ("DB_PASS | b | c", "영문 소문자"),
        ("law-oc | b | c", "겹침"),
    ],
)
def test_bad_list_lines(repo: Path, line: str, said: str) -> None:
    """목록 줄이 틀리면 아무것도 하지 않고 1."""
    (repo / "secrets.txt").write_text(LIST + line + "\n", encoding="utf-8")
    res = run(repo, "list")
    assert res.returncode == 1
    assert said in res.stdout


def test_run_passes_values_only_as_env(repo: Path) -> None:
    """run은 키체인 값을 환경 변수로만 넘긴다. 출력과 파일에 값이 남지 않는다."""
    env = env_for(repo, {"law-oc": SENTINEL, "app-db-password": "pw-1"})
    probe = (
        "import os;print(os.environ['LAW_OC'] == '%s', 'APP_DB_PASSWORD' in os.environ)"
    )
    res = run(repo, "run", "--", sys.executable, "-c", probe % SENTINEL, env=env)
    assert res.returncode == 0, res.stdout
    assert res.stdout.strip() == "True True"
    leftovers = [
        p
        for p in repo.rglob("*")
        if p.is_file()
        and p.name != "keychain.json"
        and SENTINEL in p.read_text("utf-8", errors="replace")
    ]
    assert leftovers == []


def test_run_stops_when_missing(repo: Path) -> None:
    """키체인에 없는 비밀값이 있으면 명령을 돌리지 않고 넣는 법을 알린다."""
    marker = repo / "ran"
    env = env_for(repo, {"law-oc": SENTINEL})
    res = run(repo, "run", sys.executable, "-c", f"open({str(marker)!r}, 'w')", env=env)
    assert res.returncode == 1
    assert (
        "키체인에 없음: app-db-password. just secret set app-db-password" in res.stdout
    )
    assert not marker.exists()


def test_set_refuses_without_terminal(repo: Path) -> None:
    """set은 파이프·파일 입력을 거절한다. 사람이 터미널에서 직접 넣는다."""
    res = run(repo, "set", "law-oc")
    assert res.returncode == 1
    assert "사람이 터미널에서 직접 입력한다" in res.stdout
    assert not (repo / "keychain.json.log").exists()


def test_set_lets_security_ask_for_the_value(repo: Path) -> None:
    """터미널에서는 security가 값을 직접 묻는다(-w가 맨 끝, 값이 인자에 없다)."""
    env = env_for(repo, {})
    pid, fd = pty.fork()
    if pid == 0:  # 자식: 터미널이 붙은 채로 실행
        os.chdir(repo)
        os.execve(sys.executable, [sys.executable, str(SCRIPT), "set", "law-oc"], env)
    while True:
        try:
            if not os.read(fd, 1024):
                break
        except OSError:
            break
    _, status = os.waitpid(pid, 0)
    assert os.waitstatus_to_exitcode(status) == 0
    (args,) = [
        json.loads(x) for x in (repo / "keychain.json.log").read_text().splitlines()
    ]
    assert args[0] == "add-generic-password"
    assert args[-1] == "-w"
    assert args[args.index("-s") + 1] == "law-oc"


def test_set_unknown_name(repo: Path) -> None:
    """목록에 없는 이름은 넣지 않는다."""
    res = run(repo, "set", "nope")
    assert res.returncode == 1
    assert "secrets.txt에 없다" in res.stdout


def test_never_generates_values() -> None:
    """값을 자동으로 만들지 않는다: 난수·생성 모듈을 쓰지 않는다."""
    source = SCRIPT.read_text("utf-8")
    for word in ("import random", "import secrets", "token_", "uuid", "urandom"):
        assert word not in source


@pytest.mark.parametrize(
    ("text", "bad"),
    [
        ("DB_PASSWORD=hunter2", "DB_PASSWORD: 이름이 비밀값처럼 보임"),
        ("export GITHUB_TOKEN='abc'", "GITHUB_TOKEN: 이름이 비밀값처럼 보임"),
        ("LAW_OC=abcdef", "LAW_OC: secrets.txt의 비밀값"),
        ("SOME_URL=ghp_0123456789abcdef", "SOME_URL: 값이 토큰처럼 보임"),
        ("RABBITMQ_PASSWORD = guest", "RABBITMQ_PASSWORD: 이름이 비밀값처럼 보임"),
    ],
)
def test_check_env_blocks_secrets(repo: Path, text: str, bad: str) -> None:
    """.env에 비밀값이 있으면 1. 값은 출력하지 않는다."""
    (repo / ".env").write_text(f"PORT=8080\n{text}\n", encoding="utf-8")
    res = run(repo, "check-env")
    assert res.returncode == 1
    assert f".env:2 {bad}" in res.stdout
    value = text.split("=", 1)[1].strip().strip("'")
    assert value not in res.stdout


def test_check_env_allows_plain_values_and_references(repo: Path) -> None:
    """비밀이 아닌 값, 빈 값, 참조만 있으면 통과. .env.example은 보지 않는다."""
    (repo / ".env").write_text(
        "PORT=8080\nDB_HOST=localhost\nDB_PASSWORD=\n"
        "LAW_OC=keychain:law-oc\nAPI_KEY=arn:aws:secretsmanager:ap-northeast-2:1:x\n",
        encoding="utf-8",
    )
    (repo / ".env.example").write_text("DB_PASSWORD=change-me\n", encoding="utf-8")
    sub = repo / "node_modules/x"
    sub.mkdir(parents=True)
    (sub / ".env").write_text("TOKEN=abc\n", encoding="utf-8")
    res = run(repo, "check-env")
    assert res.returncode == 0, res.stdout


def test_check_env_reads_env_variants(repo: Path) -> None:
    """.env.local 같은 변형과 하위 폴더의 .env도 본다."""
    (repo / "api").mkdir()
    (repo / "api/.env.local").write_text("SECRET_KEY=x\n", encoding="utf-8")
    res = run(repo, "check-env")
    assert res.returncode == 1
    assert "api/.env.local:1 SECRET_KEY" in res.stdout


def render(dst: Path, **data: object) -> Path:
    """code 저장소 하나를 생성한다."""
    answers = {"project_name": "app", "description": "시험", "kind": "code", **data}
    run_copy(str(ROOT), dst, data=answers, defaults=True, vcs_ref="HEAD", quiet=True)
    return dst


def test_generated_repo_wiring(tmp_path: Path) -> None:
    """목록 파일은 값 없는 예시만, 레시피·setup·ship·훅이 keychain.py를 부른다."""
    path = render(tmp_path / "repo")
    listed = (path / "secrets.txt").read_text("utf-8")
    assert all(line.startswith("#") for line in listed.splitlines())
    assert "app-db-password | 로컬 DB 비밀번호 |" in listed
    assert "app-rabbitmq-user" in listed
    justfile = (path / "justfile").read_text("utf-8")
    assert '\nsecret *args:\n    python3 scripts/keychain.py "$@"\n' in justfile
    setup = justfile.split("\nsetup:\n", 1)[1].split("\n\n", 1)[0]
    assert setup.rstrip().endswith("python3 scripts/keychain.py list")
    assert '\nship msg evidence="":\n    bash scripts/ship.sh "$@"\n' in justfile
    ship = (path / "scripts/ship.sh").read_text("utf-8")
    first = ship.index('python3 "$here/keychain.py" check-env')
    assert first < ship.index("git status --porcelain")
    config = yaml.safe_load((path / ".pre-commit-config.yaml").read_text("utf-8"))
    hook = next(
        h for r in config["repos"] for h in r["hooks"] if h["id"] == "check-env"
    )
    assert hook["always_run"] is True and hook["pass_filenames"] is False
    gitignore = (path / ".gitignore").read_text("utf-8").split()
    assert ".env" in gitignore and ".env.*" in gitignore


def test_ship_refuses_env_secret(tmp_path: Path) -> None:
    """.env에 비밀값이 있으면 ship이 커밋도 PR도 만들지 않는다."""
    path = render(tmp_path / "repo")
    git = ["git", "-C", str(path)]
    subprocess.run([*git, "init", "-q", "-b", "main"], check=True)
    subprocess.run([*git, "add", "-A"], check=True)
    subprocess.run(
        [*git, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        + ["commit", "-q", "-m", "chore: 처음"],
        check=True,
    )
    (path / ".env").write_text("DB_PASSWORD=hunter2\n", encoding="utf-8")
    (path / "notes.md").write_text("x\n", encoding="utf-8")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(f'#!/bin/sh\necho "$*" >> {tmp_path / "gh.log"}\n', encoding="utf-8")
    gh.chmod(0o755)
    env = {**os.environ, "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    res = subprocess.run(
        ["just", "ship", "feat: x", "없음: 시험"],
        cwd=path,
        env=env,
        input="y\n",
        capture_output=True,
        text=True,
    )
    assert res.returncode != 0
    assert ".env:1 DB_PASSWORD: 이름이 비밀값처럼 보임" in res.stdout
    assert "hunter2" not in res.stdout + res.stderr
    assert not (tmp_path / "gh.log").exists()
    log = subprocess.run([*git, "log", "--oneline"], capture_output=True, text=True)
    assert len(log.stdout.splitlines()) == 1


@pytest.mark.slow
def test_empty_home_setup_then_check(tmp_path: Path) -> None:
    """빈 HOME에서 just setup 뒤 just check가 통과하고, 비밀값이 파일로 남지 않는다."""
    path = render(tmp_path / "repo", languages=[])
    home = tmp_path / "home"
    home.mkdir()
    fake = tmp_path / "security"
    fake.write_text(FAKE_SECURITY, encoding="utf-8")
    fake.chmod(0o755)
    (path / "secrets.txt").write_text(
        "app-db-password | 로컬 DB 비밀번호 | 사람이 새로 정해 넣는다\n", "utf-8"
    )
    store = tmp_path / "keychain.json"
    store.write_text(json.dumps({"app-db-password": SENTINEL}), encoding="utf-8")
    cache = os.environ.get("PRE_COMMIT_HOME") or str(
        Path.home() / ".cache" / "pre-commit"
    )
    env = {
        "PATH": os.environ["PATH"],
        "HOME": str(home),
        "PRE_COMMIT_HOME": cache,
        "GIT_CONFIG_GLOBAL": str(home / ".gitconfig"),
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
        "AIND_SECURITY": str(fake),
        "FAKE_KEYCHAIN": str(store),
    }
    for key in ("UV_CACHE_DIR", "XDG_CACHE_HOME", "TMPDIR"):
        if key in os.environ:
            env[key] = os.environ[key]

    def sh(*cmd: str) -> str:
        res = subprocess.run(cmd, cwd=path, env=env, capture_output=True, text=True)
        assert res.returncode == 0, (cmd, res.stdout, res.stderr)
        return res.stdout + res.stderr

    sh("git", "init", "-q", "-b", "work/first")
    sh("git", "add", "-A")
    setup = sh("just", "setup")
    assert "| app-db-password | APP_DB_PASSWORD | 있음 |" in setup
    sh("just", "check")
    probe = "import os;print(len(os.environ['APP_DB_PASSWORD']))"
    out = sh("just", "secret", "run", sys.executable, "-c", probe)
    assert str(len(SENTINEL)) in out.splitlines()
    for root in (path, home):
        for p in root.rglob("*"):
            if p.is_file() and ".git" not in p.parts:
                assert SENTINEL not in p.read_text("utf-8", errors="replace"), p


def script_names(folder: Path) -> set[str]:
    """템플릿 스크립트의 모듈 이름. 조건부 이름({% if %}x.py{% endif %})은 x."""
    names = set()
    for p in folder.iterdir():
        m = re.fullmatch(r"(?:\{%.*?%\})?([^{}]+)\.py(?:\{%.*?%\})?", p.name)
        if m:
            names.add(m.group(1))
    return names


def test_template_scripts_do_not_shadow_stdlib(tmp_path: Path) -> None:
    """템플릿 스크립트 이름이 표준 모듈과 겹치지 않는다(겹치면 import가 가려진다)."""
    names = script_names(ROOT / "template/scripts")
    assert {"keychain", "check_notes", "check_sources"} <= names
    assert not names & set(sys.stdlib_module_names)
    (tmp_path / "secrets.py").write_text("", encoding="utf-8")
    assert script_names(tmp_path) & set(sys.stdlib_module_names) == {"secrets"}
