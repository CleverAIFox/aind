#!/usr/bin/env python3
"""``just ui-init``: 화면의 기본을 shadcn/ui로 깐다(aind#157). 한 번만 쓴다.

1. shadcn/ui를 공식 CLI로 깐다. Base UI 기반 Luma 스타일이다(``CLI``, 판 고정).
   - ``package.json``이 없으면 Vite 틀로 ``.tmp/ui-init/``에 새로 만든다. 그다음
     node_dir에 없는 파일만 옮긴다. 템플릿이 Biome를 쓰므로 ESLint와 Prettier는
     옮기지 않는다.
   - ``components.json``이 이미 있으면 CLI를 부르지 않는다.
2. Pretendard(가변 woff2)를 앱 의존성으로 넣는다. CDN을 쓰지 않는다.
3. ``biome.json``이 없으면 Tailwind 문법을 읽는 설정으로 만든다.
4. ``src/index.css``가 여우 테마(``src/fox-theme.css``, 템플릿이 관리)를 불러오게 한다.
   - 이 실행에서 처음 생긴 ``index.css``만 새로 쓴다.
   - 저장소가 이미 쓴 ``index.css``는 덮지 않고 할 일을 알린다.

표준 라이브러리만 쓴다. 부를 pnpm은 ``UI_INIT_PNPM``으로 바꿀 수 있다(시험용).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# 공식 CLI와 그 판. 판을 올릴 때는 이 줄과 aind#157의 기록을 같이 고친다.
CLI = ["dlx", "shadcn@4.24.1", "init", "--base", "base", "--preset", "luma"]
CLI_FLAGS = ["--pointer", "--no-monorepo", "--yes"]
# Vite 틀이 주지만 템플릿은 Biome를 쓰므로 옮기지 않는 것
SKIP_FILES = {
    "eslint.config.js",
    "package-lock.json",
    ".prettierrc",
    ".prettierignore",
    "README.md",
}
SKIP_DIRS = {"node_modules", ".git"}
DROP_DEP = re.compile(r"^(eslint|@eslint/|typescript-eslint$|globals$|prettier)")
DROP_SCRIPTS = {"lint", "format"}
# 테마가 Pretendard를 쓰므로 Luma가 넣는 Inter는 뺀다.
INTER = "@fontsource-variable/inter"
INDEX_CSS = """/* 이 저장소의 화면 CSS. 여우 테마(fox-theme.css, 템플릿 관리)를 부른다.
 * 대표색만 덮어쓴다. 바꾸면 scripts/theme_contrast.py가 글자 대비를 잰다(aind#157). */
@import "./fox-theme.css";

/* 대표색을 바꿀 때만 아래 주석을 푼다. 값은 여우 테마의 기본값이다.
:root {
	--primary: oklch(0.5 0.1 237);
	--primary-foreground: oklch(1 0 0);
	--ring: oklch(0.62 0.1 237);
}

.dark {
	--primary: oklch(0.75 0.1 232);
	--primary-foreground: oklch(0.2 0.03 240);
	--ring: oklch(0.65 0.1 235);
}
*/
"""


BIOME_JSON = """{
\t"css": {
\t\t"parser": {
\t\t\t"tailwindDirectives": true
\t\t}
\t}
}
"""


def node_dir() -> Path:
    """``.copier-answers.yml``의 node_dir."""
    answers = Path(".copier-answers.yml")
    if answers.exists():
        m = re.search(r"(?m)^node_dir:\s*(\S+)", answers.read_text("utf-8"))
        if m:
            return Path(m[1].strip("'\""))
    return Path(".")


def pnpm(*args: str, cwd: Path) -> None:
    """Pnpm을 돌린다. 실패하면 CalledProcessError."""
    exe = os.environ.get("UI_INIT_PNPM", "pnpm")
    print(f"$ ({cwd}) pnpm {' '.join(args)}")
    subprocess.run([exe, *args], cwd=cwd, check=True)


def copy_new(src: Path, dst: Path) -> list[str]:
    """Src의 파일 가운데 dst에 없는 것만 옮긴다. 옮긴 상대 경로들."""
    moved = []
    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        if path.is_dir() or set(rel.parts) & SKIP_DIRS or rel.name in SKIP_FILES:
            continue
        target = dst / rel
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
        moved.append(rel.as_posix())
    return moved


def strip_package(path: Path) -> None:
    """Vite 틀의 package.json에서 ESLint, Prettier, Inter를 뺀다."""
    data = json.loads(path.read_text("utf-8"))
    for key in ("dependencies", "devDependencies"):
        deps = data.get(key, {})
        for name in [n for n in deps if DROP_DEP.match(n) or n == INTER]:
            del deps[name]
    scripts = data.get("scripts", {})
    for name in DROP_SCRIPTS & set(scripts):
        del scripts[name]
    path.write_text(json.dumps(data, indent="\t", ensure_ascii=False) + "\n", "utf-8")


def deps(path: Path) -> set[str]:
    """package.json의 의존성 이름들."""
    data = json.loads(path.read_text("utf-8"))
    return set(data.get("dependencies", {})) | set(data.get("devDependencies", {}))


def main() -> int:
    """화면 기본을 깐다."""
    here = node_dir()
    here.mkdir(parents=True, exist_ok=True)
    index = here / "src/index.css"
    index_before = index.exists()
    try:
        if not (here / "package.json").exists():
            work = Path(".tmp/ui-init")
            shutil.rmtree(work, ignore_errors=True)
            work.mkdir(parents=True)
            pnpm(*CLI, "--template", "vite", "--name", "app", *CLI_FLAGS, cwd=work)
            moved = copy_new(work / "app", here)
            strip_package(here / "package.json")
            print(f"Vite 틀에서 {len(moved)}개 파일을 {here}에 옮겼습니다.")
            pnpm("install", cwd=here)
        elif (here / "components.json").exists():
            print("components.json이 있어 shadcn/ui CLI는 부르지 않습니다.")
        else:
            pnpm(*CLI, *CLI_FLAGS, cwd=here)
        biome = here / "biome.json"
        if not biome.exists():
            # 여우 테마의 Tailwind 문법(@theme, @apply)을 Biome가 읽게 한다.
            biome.write_text(BIOME_JSON, "utf-8")
            print(f"{biome}를 만들었습니다(Tailwind 문법 읽기).")
        names = deps(here / "package.json")
        if "pretendard" not in names:
            pnpm("add", "pretendard", cwd=here)
        if not index_before:
            index.parent.mkdir(parents=True, exist_ok=True)
            index.write_text(INDEX_CSS, "utf-8")
            print(f"{index}가 여우 테마를 불러옵니다.")
            if INTER in names:
                pnpm("remove", INTER, cwd=here)
    except subprocess.CalledProcessError as e:
        print(f"멈춤: {' '.join(map(str, e.cmd))} 가 실패했습니다({e.returncode}).")
        return 1
    if index_before and "fox-theme.css" not in index.read_text("utf-8"):
        print(
            f"{index}는 저장소가 쓴 파일이라 덮지 않았습니다. 맨 위에 "
            '@import "./fox-theme.css"; 를 넣고, 겹치는 :root와 .dark 색을 지운 뒤 '
            "대표색(--primary, --primary-foreground, --ring)만 남깁니다."
        )
    print("끝. 부품은 pnpm dlx shadcn@4.24.1 add <이름> 으로 받습니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
