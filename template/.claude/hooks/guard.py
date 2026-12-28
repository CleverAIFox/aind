#!/usr/bin/env python3
"""Claude Code PreToolUse 훅: 에이전트가 하면 안 되는 명령과 파일 쓰기를 막는다.

`.claude/settings.json`의 deny 목록은 명령 앞부분만 맞춰 보므로, 플래그 위치를
바꾸거나 명령을 이어 붙이면 빠져나간다. 이 훅은 명령을 토막 내어 다시 본다.

막는 것:
    - 강제 푸시(``--force``, ``-f``, ``--force-with-lease``, ``+`` refspec).
      heredoc 본문은 셸이 받을 때만 명령으로 본다(aind 2026-12-28 오탐)
    - 훅 건너뛰기(``--no-verify``, ``git commit -n``, ``SKIP=``,
      ``core.hooksPath`` 바꾸기)
    - 프로젝트가 ``.claude/human-only.txt``에 적은 "사람만 치는 명령"
      (릴리스, 골든 재잠금, 기준선 봉인, 문서 도장 같은 그 저장소 고유 명령. #51, #112)
    - 흔한 골든·스냅숏 갱신 플래그(``--update-golden``, ``--snapshot-update`` 등)
    - 사람의 확인을 대신하는 것(``--signoff``, ``git commit -s``, PR 승인)
    - 도구별 지침 파일 만들기(CLAUDE.md 등. 금지 지침 파일 훅과 같은 목록)
    - 에이전트 계정 바꾸기(#112 5단계)를 켠 뒤(환경 변수 ``AIND_AGENT_ACCOUNT=app``):
      사용자 토큰 꺼내기(``gh auth token``, 키체인 값 직접 읽기), ``gh auth``
      로그인·전환, 명령 안에서 자격 증명 환경(``GH_TOKEN``, ``GH_CONFIG_DIR``,
      ``GIT_CONFIG_*``)이나 git 자격 증명 도우미 바꾸기. 끈 동안은 보지 않는다.
    - 저장소 밖에 새 파일 만들기(Write, Bash의 ``>``, ``cp``, ``mv``, ``tee``,
      ``mkdir``, ``touch``, ``mktemp``, ``git clone``, ``curl -o`` 등, aind#156).
      임시 파일은 저장소의 ``.tmp/``에 둔다. 허용 목록(``ALLOW_DEFAULT``와
      ``.claude/outside-allow.txt``)에 든 곳과 이미 있는 파일은 통과한다.

종료 코드 2는 도구 실행을 막고 stderr를 에이전트에게 보여 준다. 표준 라이브러리만 쓴다.

``--scan <폴더>``로 실행하면 작업 트리에서 도구별 지침 파일을 찾는다. git이
추적하지 않는 파일(.gitignore에 든 것 포함)도 보므로 ``just check``가 쓴다.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from dataclasses import dataclass, field
from fnmatch import fnmatch
from pathlib import Path, PurePosixPath


def human_only_file() -> Path:
    """사람만 치는 명령 목록. 프로젝트 폴더(CLAUDE_PROJECT_DIR)의 것을 먼저 본다."""
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    if project:
        return Path(project) / ".claude" / "human-only.txt"
    return Path(__file__).resolve().parents[1] / "human-only.txt"


FORBIDDEN_NAMES = {
    "CLAUDE.md",
    "CLAUDE.local.md",
    ".hermes.md",
    "HERMES.md",
    "AGENTS.override.md",
    ".cursorrules",
}
GOLDEN_FLAGS = {
    "--update-golden",
    "--update-goldens",
    "--update-snapshots",
    "--snapshot-update",
    "--update-snapshot",
}
GOLDEN_ENV = {"UPDATE_GOLDEN", "UPDATE_GOLDENS", "UPDATE_SNAPSHOTS", "SNAPSHOT_UPDATE"}
HOOK_SKIP_ENV = {"SKIP", "PRE_COMMIT_ALLOW_NO_CONFIG", "HUSKY"}
CREATING_COMMANDS = {"touch", "cp", "mv", "ln", "tee", "install"}
ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=")


def forbidden_path(path: str) -> bool:
    """도구별 지침 파일이거나 .kiro/steering 아래 파일이면 참."""
    parts = PurePosixPath(path.replace("\\", "/")).parts
    if parts and parts[-1] in FORBIDDEN_NAMES:
        return True
    return any(parts[i : i + 2] == (".kiro", "steering") for i in range(len(parts)))


# 저장소 밖이어도 새 파일을 만들 수 있는 곳(glob, ``~``는 홈). 프로젝트는
# .claude/outside-allow.txt에 더한다(사람이 적는다).
ALLOW_DEFAULT = (
    # 장치(/dev/null 등)
    "/dev/*",
    # 에이전트의 메모리 폴더
    "~/.claude/projects/*/memory",
    # 하네스의 작업 폴더(scratchpad). macOS에서 /tmp는 /private/tmp다.
    "/tmp/claude-*",
    "/private/tmp/claude-*",
)
ALLOW_FILE = "outside-allow.txt"
OUTSIDE_BLOCK = (
    "저장소 밖에 새 파일을 만들 수 없습니다: {path}. 임시 파일은 저장소의 "
    ".tmp/에 두고, 남겨야 하면 커밋합니다. 꼭 저장소 밖이어야 하면 사람이 "
    ".claude/outside-allow.txt에 더합니다."
)
# 명령 앞에 붙어 뒤의 명령을 그대로 돌리는 것
WRAPPERS = {"env", "sudo", "command", "nohup", "time", "exec", "xargs"}


def project_root() -> Path:
    """저장소 폴더. Claude Code가 주는 CLAUDE_PROJECT_DIR를 먼저 본다."""
    project = os.environ.get("CLAUDE_PROJECT_DIR")
    if project:
        return Path(project)
    return Path(__file__).resolve().parents[2]


def allow_patterns(root: Path) -> list[str]:
    """허용 목록: 기본값과 프로젝트의 .claude/outside-allow.txt. ``~``를 푼다."""
    try:
        lines = (root / ".claude" / ALLOW_FILE).read_text("utf-8").splitlines()
    except OSError:
        lines = []
    extra = [
        ln.strip() for ln in lines if ln.strip() and not ln.lstrip().startswith("#")
    ]
    return [os.path.expanduser(p) for p in (*ALLOW_DEFAULT, *extra)]


@dataclass
class Where:
    """새 파일 검사의 기준: 저장소, 지금 폴더, 허용 목록."""

    root: Path
    cwd: str
    allow: list[str] = field(default_factory=list)

    def resolve(self, path: str) -> str | None:
        """절대 경로. 변수나 명령 치환이 들어 있어 알 수 없으면 None."""
        if not path or any(c in path for c in "$`*?"):
            return None
        return os.path.normpath(os.path.join(self.cwd, os.path.expanduser(path)))

    def outside(self, path: str) -> str | None:
        """새로 생길 파일이 저장소 밖이고 허용 목록에도 없으면 그 경로."""
        full = self.resolve(path)
        if full is None or os.path.lexists(full):
            return None
        roots = {str(self.root), os.path.realpath(self.root)}
        for cand in {full, os.path.realpath(full)}:
            if any(cand == r or cand.startswith(r.rstrip("/") + "/") for r in roots):
                return None
            for pat in self.allow:
                if fnmatch(cand, pat) or fnmatch(cand, pat.rstrip("/") + "/*"):
                    return None
        return full


def created_paths(tokens: list[str], where: Where) -> list[str]:
    """한 토막이 새로 만들 수 있는 파일 경로들(알 수 있는 것만)."""
    out = [tokens[i + 1] for i, t in enumerate(tokens[:-1]) if t in REDIRECTS]
    j = 0
    while j < len(tokens) and (
        ASSIGNMENT.match(tokens[j]) or PurePosixPath(tokens[j]).name in WRAPPERS
    ):
        j += 1
    if j >= len(tokens):
        return out
    name, args = PurePosixPath(tokens[j]).name, tokens[j + 1 :]
    plain: list[str] = []
    k = 0
    while k < len(args):
        if args[k] in REDIRECTS or args[k] in {"<", "<<", "<<<", ">&"}:
            k += 2
            continue
        plain.append(args[k])
        k += 1
    files = [a for a in plain if not a.startswith("-")]
    if name in {"touch", "tee", "mkdir"}:
        out += files
    elif name in {"cp", "mv", "ln", "install"} and len(files) >= 2:
        dest = where.resolve(files[-1])
        if dest and os.path.isdir(dest):
            out += [os.path.join(dest, os.path.basename(f)) for f in files[:-1]]
        else:
            out.append(files[-1])
    elif name == "git" and files[:1] == ["clone"] and len(files) >= 3:
        out.append(files[-1])
    elif name in {"curl", "wget"}:
        flags = {"-o", "--output"} if name == "curl" else {"-O", "--output-document"}
        out += [plain[i + 1] for i, a in enumerate(plain[:-1]) if a in flags]
    elif name == "mktemp":
        out.append(mktemp_path(plain))
    return out


def mktemp_path(args: list[str]) -> str:
    """Mktemp가 만들 파일의 자리(이름은 아무것이나).

    ``-p 폴더``나 ``--tmpdir=폴더``가 있으면 그 폴더, ``-t``나 ``--tmpdir``만 있거나
    아무것도 없으면 TMPDIR(없으면 /tmp), 틀만 주면 그 자리(지금 폴더 기준)다.
    """
    folder: str | None = None
    template = ""
    i = 0
    while i < len(args):
        a = args[i]
        if a == "-p" and i + 1 < len(args):
            folder = args[i + 1]
            i += 1
        elif a.startswith("--tmpdir="):
            folder = a.split("=", 1)[1]
        elif a in {"-t", "--tmpdir"}:
            folder = folder or ""
        elif not a.startswith("-"):
            template = a
        i += 1
    if folder is None and template:
        return template
    base = folder or os.environ.get("TMPDIR") or "/tmp"
    return os.path.join(base, os.path.basename(template) or "mktemp.new")


# 에이전트 계정 바꾸기(#112 5단계, ADR-0017). Claude Code 설정의 env가 이 값을 app으로
# 두면 켜진다. 켜기 전에는 아래 검사를 하지 않는다.
AGENT_ACCOUNT_ENV = "AIND_AGENT_ACCOUNT"
GH_AUTH_BLOCKED = {"token", "login", "switch", "refresh", "setup-git", "logout"}
CREDENTIAL_ENV = re.compile(
    r"^(GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITHUB_ENTERPRISE_TOKEN"
    r"|GH_CONFIG_DIR|GH_HOST|GIT_CONFIG_(COUNT|GLOBAL|SYSTEM|NOSYSTEM|PARAMETERS)"
    r"|GIT_CONFIG_(KEY|VALUE)_\d+|GIT_ASKPASS|SSH_ASKPASS)$"
)
AGENT_BLOCK = (
    "에이전트 계정(CleverFox-Agent)으로 일하는 동안에는 {what}. GitHub에 쓰는 명령은 "
    "just agent <명령>으로 돌립니다(#112, ADR-0017)."
)


def agent_account_on() -> bool:
    """에이전트 계정 바꾸기가 켜졌나."""
    return os.environ.get(AGENT_ACCOUNT_ENV) == "app"


def check_agent_account(tokens: list[str]) -> str | None:
    """켰을 때만: 사용자 토큰에 닿거나 자격 증명을 바꾸는 토막을 막는다."""
    for t in tokens:
        m = ASSIGNMENT.match(t)
        if m and CREDENTIAL_ENV.match(m.group(1)):
            return AGENT_BLOCK.format(what=f"{m.group(1)}를 바꿀 수 없습니다")
    for i, t in enumerate(tokens):
        name = PurePosixPath(t).name
        rest = tokens[i + 1 :]
        if name == "gh" and rest[:1] == ["auth"] and set(rest[1:2]) & GH_AUTH_BLOCKED:
            return AGENT_BLOCK.format(what=f"gh auth {rest[1]}를 쓸 수 없습니다")
        # 키체인 값은 keychain.py와 agent_token.py가 안에서만 꺼낸다(화면에 남지 않게).
        if (
            name == "security"
            and rest[:1]
            and re.fullmatch(r"find-\w+-password", rest[0])
        ):
            return AGENT_BLOCK.format(what="키체인의 비밀번호를 직접 꺼낼 수 없습니다")
        credential = any("credential" in a.lower() for a in rest)
        sub = git_args(tokens[i:]) if name == "git" else None
        if credential and sub and ("-c" in rest or sub[0] == "config"):
            return AGENT_BLOCK.format(what="git 자격 증명 도우미를 바꿀 수 없습니다")
    return None


OPERATORS = {"&&", "||", ";", "|", "&", ";;", "|&"}
REDIRECTS = {">", ">>", ">|", "&>", "&>>"}
WRITE_BLOCK = "도구별 지침 파일은 만들 수 없습니다. AGENTS.md나 PROJECT.md에 씁니다."


def tokenize(command: str) -> list[str]:
    """셸처럼 나눈다. 따옴표 안의 ; | 는 그대로 두고 연산자는 따로 뗀다."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    try:
        return list(lexer)
    except ValueError:
        return command.split()


# heredoc 본문을 명령으로 읽는 것. 이것이 받는 본문만 명령으로 검사한다.
SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "source", ".", "eval"}


def split_heredocs(command: str) -> tuple[str, list[tuple[list[str], str]]]:
    """Heredoc 본문을 떼어 낸다: (본문을 뺀 명령, [(여는 줄의 낱말, 본문)]).

    ``cat > f <<'EOF'`` 의 본문은 명령이 아니라 데이터다. 본문의 ``git push``나
    ``date +%Y`` 를 명령으로 읽으면 잘못 막는다. 따옴표 안의 ``<<`` 는 낱말
    하나로 남아 heredoc으로 보지 않는다. 끝 줄이 없으면 heredoc이 아니라고 보고
    줄을 그대로 둔다(본문인 척 명령을 숨기지 못하게).
    """
    lines = command.split("\n")
    kept: list[str] = []
    bodies: list[tuple[list[str], str]] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        kept.append(line)
        i += 1
        words = tokenize(line)
        for j, word in enumerate(words[:-1]):
            if word != "<<":
                continue
            delim = words[j + 1]
            tabs = delim.startswith("-")
            delim = delim.removeprefix("-")
            ends = [
                k
                for k in range(i, len(lines))
                if (lines[k].lstrip("\t") if tabs else lines[k]) == delim
            ]
            if not ends:
                continue
            bodies.append((words, "\n".join(lines[i : ends[0]])))
            i = ends[0] + 1
    return "\n".join(kept), bodies


def lines_as_commands(command: str) -> str:
    """따옴표와 주석 밖의 줄바꿈을 명령 구분(``;``)으로 바꾼다.

    다음 줄의 ``-f`` 나 ``+`` 가 앞 줄 ``git push`` 의 인자로 읽히지 않게 한다.
    줄 끝의 역빗금(이어 쓰기)은 빈칸으로 본다.
    """
    out: list[str] = []
    quote = ""
    comment = False
    word_start = True
    i = 0
    while i < len(command):
        c = command[i]
        nxt = command[i + 1] if i + 1 < len(command) else ""
        if comment:
            comment = c != "\n"
            out.append("\n;" if c == "\n" else c)
            word_start = c == "\n"
        elif quote:
            if c == "\\" and quote == '"' and nxt:
                out.append(c + nxt)
                i += 1
            else:
                quote = "" if c == quote else quote
                out.append(c)
        elif c == "\\" and nxt:
            out.append(" " if nxt == "\n" else c + nxt)
            i += 1
            word_start = nxt == "\n"
        elif c == "\n":
            out.append("\n;")
            word_start = True
        else:
            if c in "'\"":
                quote = c
            elif c == "#" and word_start:
                comment = True
            word_start = c in " \t;&|()"
            out.append(c)
        i += 1
    return "".join(out)


def segments(tokens: list[str]) -> list[list[str]]:
    """연산자(&& || ; |)로 끊은 명령 토막들."""
    out: list[list[str]] = [[]]
    for t in tokens:
        if t in OPERATORS:
            out.append([])
        else:
            out[-1].append(t)
    return [s for s in out if s]


def git_args(tokens: list[str]) -> tuple[str, list[str]] | None:
    """Git 하위 명령과 그 인자. 전역 옵션(-C 등)은 건너뛴다."""
    rest = tokens[1:]
    i = 0
    while i < len(rest) and rest[i].startswith("-"):
        if rest[i] in {"-C", "-c", "--git-dir", "--work-tree"}:
            i += 1
        i += 1
    if i >= len(rest):
        return None
    return rest[i], rest[i + 1 :]


def short_flags(args: list[str]) -> set[str]:
    """``-fu`` 같은 묶음 짧은 플래그를 글자 하나씩 푼다."""
    letters: set[str] = set()
    for a in args:
        if re.fullmatch(r"-[A-Za-z]+", a):
            letters.update(a[1:])
    return letters


def check_git(name: str, args: list[str]) -> str | None:
    """Git 하위 명령 하나를 본다."""
    letters = short_flags(args)
    if name == "push":
        forced = {"--force", "--force-with-lease", "--force-if-includes"}
        if forced & {a.split("=")[0] for a in args} or "f" in letters:
            return "강제 푸시는 할 수 없습니다."
        if any(a.startswith("+") for a in args):
            return "강제 푸시(+refspec)는 할 수 없습니다."
    if name in {"mv", "cp"} and args and forbidden_path(args[-1]):
        return WRITE_BLOCK
    if name == "commit":
        if "n" in letters:
            return "git commit -n으로 훅을 건너뛸 수 없습니다."
        if "s" in letters:
            return "사인오프(-s)는 사람이 합니다."
    return None


def check_segment(tokens: list[str]) -> str | None:
    """한 토막을 본다. 막을 이유가 있으면 그 설명, 없으면 None."""
    for t in tokens:
        if m := ASSIGNMENT.match(t):
            if m.group(1) in HOOK_SKIP_ENV:
                return f"{m.group(1)}= 로 커밋 훅을 건너뛸 수 없습니다."
            if m.group(1) in GOLDEN_ENV:
                return "골든·스냅숏 파일 갱신은 사람이 합니다."
    if GOLDEN_FLAGS & set(tokens):
        return "골든·스냅숏 파일 갱신은 사람이 합니다."
    if "--no-verify" in tokens:
        return "--no-verify로 훅을 건너뛸 수 없습니다."
    if "--signoff" in tokens:
        return "사인오프는 사람이 합니다."
    if any(t.startswith("core.hooksPath") for t in tokens):
        return "core.hooksPath를 바꿔 훅을 건너뛸 수 없습니다."
    for i, t in enumerate(tokens):
        if t in REDIRECTS and i + 1 < len(tokens) and forbidden_path(tokens[i + 1]):
            return WRITE_BLOCK
    # 줄바꿈으로 이은 명령과 env 같은 감싸개 뒤의 명령도 보도록,
    # 명령 이름이 나오는 자리를 모두 본다.
    for i, t in enumerate(tokens):
        name = PurePosixPath(t).name
        sub = git_args(tokens[i:]) if name == "git" else None
        if sub and (reason := check_git(*sub)):
            return reason
        if tokens[i : i + 3] == ["gh", "pr", "review"] and (
            "--approve" in tokens or "-a" in tokens
        ):
            return "PR 승인은 사람이 합니다."
        # git mv·git rm은 지침 파일을 없애는 쪽이라 막지 않는다.
        after_git = i > 0 and PurePosixPath(tokens[i - 1]).name == "git"
        targets = [a for a in tokens[i + 1 :] if not a.startswith("-")]
        if name in CREATING_COMMANDS and not after_git and targets:
            if name in {"mv", "cp", "ln", "install"}:
                targets = targets[-1:]
            if any(forbidden_path(a) for a in targets):
                return WRITE_BLOCK
    return None


def human_only_rules(path: Path | None = None) -> list[list[str]]:
    """사람만 치는 명령 목록. 한 줄에 하나, #로 시작하는 줄과 빈 줄은 건너뛴다."""
    try:
        lines = (path or human_only_file()).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    return [
        line.split()
        for line in lines
        if line.strip() and not line.lstrip().startswith("#")
    ]


def matches_rule(tokens: list[str], rule: list[str]) -> bool:
    """첫 낱말이 명령 이름으로 나오고 나머지 낱말이 그 뒤에 모두 있으면 참.

    명령 이름은 경로를 보지 않고, 확장자 없이 적으면 확장자도 보지 않는다.

    예: ``golden.py lock``은 ``uv run python tools/golden.py lock``에 맞는다.
    나머지 낱말은 순서를 보지 않는다(``mutate.py --write --stale``).
    """
    head, rest = PurePosixPath(rule[0]).name, rule[1:]
    for i, t in enumerate(tokens):
        name = PurePosixPath(t)
        # 확장자 없이 적은 규칙(docseal)은 스크립트(docseal.py)에도 맞는다.
        same = head in {name.name, name.stem}
        if same and set(rest) <= set(tokens[i + 1 :]):
            return True
    return False


def check_bash(
    command: str, rules: list[list[str]] | None = None, where: Where | None = None
) -> str | None:
    """명령 전체를 토막마다 본다. where가 없으면 새 파일의 자리는 보지 않는다."""
    rules = human_only_rules() if rules is None else rules
    text, bodies = split_heredocs(command)
    for words, body in bodies:
        shell = any(PurePosixPath(w).name in SHELLS for w in words)
        if shell and (reason := check_bash(body, rules, where)):
            return reason
    for seg in segments(tokenize(lines_as_commands(text))):
        for rule in rules:
            if matches_rule(seg, rule):
                return f"`{' '.join(rule)}`는 사람만 칩니다(.claude/human-only.txt)."
        if reason := check_segment(seg):
            return reason
        if agent_account_on() and (reason := check_agent_account(seg)):
            return reason
        if where is None:
            continue
        # 앞 토막의 cd를 따라간다(cd /tmp && echo x > a).
        if seg[0] == "cd" and len(seg) > 1 and (moved := where.resolve(seg[1])):
            where.cwd = moved
            continue
        for path in created_paths(seg, where):
            if bad := where.outside(path):
                return OUTSIDE_BLOCK.format(path=bad)
    return None


def check(event: dict) -> str | None:
    """PreToolUse 입력 하나를 보고 막을 이유를 돌려준다."""
    tool = event.get("tool_name", "")
    data = event.get("tool_input") or {}
    root = project_root()
    where = Where(root, str(event.get("cwd") or root), allow_patterns(root))
    if tool == "Bash":
        return check_bash(str(data.get("command", "")), where=where)
    path = str(data.get("file_path") or data.get("notebook_path") or "")
    writes = {"Write", "Edit", "MultiEdit", "NotebookEdit"}
    if tool in writes and forbidden_path(path):
        return WRITE_BLOCK
    # Edit류는 이미 있는 파일만 고친다. 새 파일은 Write로 생긴다.
    if tool in {"Write", "NotebookEdit"} and (bad := where.outside(path)):
        return OUTSIDE_BLOCK.format(path=bad)
    return None


# 작업 트리 검사에서 들어가 보지 않는 폴더(git 내부, 내려받은 의존성, 캐시)
SCAN_SKIP_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    ".gradle",
    "__pycache__",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
}


def scan(root: Path) -> list[str]:
    """Root 아래 도구별 지침 파일의 상대 경로. git 추적 여부와 상관없이 찾는다."""
    found: list[str] = []
    for current, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SCAN_SKIP_DIRS)
        rel = Path(current).relative_to(root)
        found.extend(
            (rel / f).as_posix()
            for f in sorted(files)
            if forbidden_path((rel / f).as_posix())
        )
    return found


def main_scan(root: Path) -> int:
    """작업 트리에 도구별 지침 파일이 있으면 경로를 출력하고 1."""
    found = scan(root)
    for rel in found:
        print(f"금지된 지침 파일: {rel}", file=sys.stderr)
    if found:
        print(
            "git이 추적하지 않는 파일도 에이전트가 읽습니다. 지우고 규칙은 "
            "AGENTS.md나 PROJECT.md에 씁니다.",
            file=sys.stderr,
        )
        return 1
    return 0


def main() -> int:
    """stdin의 PreToolUse 입력을 검사한다. 막으면 2, 통과면 0."""
    if len(sys.argv) == 3 and sys.argv[1] == "--scan":
        return main_scan(Path(sys.argv[2]))
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    reason = check(event)
    if reason:
        print(f"막음(.claude/hooks/guard.py): {reason}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
