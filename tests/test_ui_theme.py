"""node 층의 화면 기본(shadcn/ui, 여우 테마, 대비 검사, just ui-init) 시험(#157).

pnpm과 shadcn CLI는 가짜다. 진짜 CLI로 깐 결과는 PR #157의 그림으로 확인했다.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from copier import run_copy

ROOT = Path(__file__).resolve().parents[1]
THEME = (
    ROOT
    / "template/{% if 'node' in languages %}{{ node_dir }}{% endif %}/src/fox-theme.css"
)


def render(dst: Path, **data: object) -> Path:
    """템플릿으로 저장소 하나를 만든다."""
    base = {"project_name": "s", "description": "d", "kind": "code"}
    run_copy(
        str(ROOT), dst, data={**base, **data}, defaults=True, vcs_ref="HEAD", quiet=True
    )
    return dst


@pytest.fixture(scope="module")
def rendered(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """node 층을 켠 저장소(node_dir=web)."""
    return render(
        tmp_path_factory.mktemp("ui") / "repo", languages=["node"], node_dir="web"
    )


@pytest.fixture
def repo(rendered: Path, tmp_path: Path) -> Path:
    """시험마다 새 사본."""
    dst = tmp_path / "repo"
    shutil.copytree(rendered, dst)
    return dst


def contrast(repo: Path, *files: str) -> subprocess.CompletedProcess[str]:
    """저장소에서 대비 검사를 돌린다."""
    return subprocess.run(
        [sys.executable, "scripts/theme_contrast.py", *files],
        cwd=repo,
        capture_output=True,
        text=True,
        check=False,
    )


def test_node_layer_ships_theme_check_and_button(rendered: Path) -> None:
    """node 층에 여우 테마, 대비 훅, ui-init 버튼이 생긴다. 테마는 brand 그대로다."""
    theme = rendered / "web/src/fox-theme.css"
    assert theme.read_text("utf-8") == THEME.read_text("utf-8")
    hooks = (rendered / ".pre-commit-config.yaml").read_text("utf-8")
    assert "id: theme-contrast" in hooks
    assert r"files: ^web/src/.*\.css$" in hooks
    assert r"exclude: ^web/src/fox-theme\.css$" in hooks
    justfile = (rendered / "justfile").read_text("utf-8")
    assert "ui-init:\n    python3 scripts/ui_init.py" in justfile
    init = (rendered / "scripts/ui_init.py").read_text("utf-8")
    assert '"shadcn@4.24.1", "init", "--base", "base", "--preset", "luma"' in init


def test_no_node_no_theme(tmp_path: Path) -> None:
    """node 층이 없으면 테마도 검사도 버튼도 없다."""
    path = render(tmp_path / "repo", languages=["python"])
    assert not list(path.rglob("fox-theme.css"))
    assert not (path / "scripts/theme_contrast.py").exists()
    assert not (path / "scripts/ui_init.py").exists()
    assert "ui-init" not in (path / "justfile").read_text("utf-8")


def test_contrast_passes_for_template_theme(repo: Path) -> None:
    """템플릿 테마는 밝은·어두운 테마 모두 통과한다(node_dir는 답 파일에서 찾는다)."""
    r = contrast(repo)
    assert r.returncode == 0, r.stdout
    assert "글자 대비 68개 모두 4.5:1 이상" in r.stdout


def test_contrast_blocks_low_primary_override(repo: Path) -> None:
    """저장소가 덮어쓴 대표색이 대비 기준에 못 미치면 막는다."""
    (repo / "web/src/index.css").write_text(
        '@import "./fox-theme.css";\n\n'
        ":root {\n\t--primary: oklch(0.8 0.1 237);\n}\n\n"
        ".dark {\n\t--primary: oklch(0.75 0.1 232);\n}\n",
        "utf-8",
    )
    r = contrast(repo)
    assert r.returncode == 1
    assert "대비 부족 밝은 테마 primary-foreground / primary" in r.stdout
    assert "어두운" not in r.stdout


def test_contrast_reads_hex_and_alpha() -> None:
    """oklch와 #rrggbb를 읽고, 흰 바탕의 검은 글자는 21:1이다."""
    sys.path.insert(0, str(ROOT / "brand"))
    loader_path = (
        ROOT
        / "template/scripts/{% if 'node' in languages %}theme_contrast.py{% endif %}"
    )
    import importlib.machinery
    import importlib.util

    loader = importlib.machinery.SourceFileLoader("tc", str(loader_path))
    spec = importlib.util.spec_from_loader("tc", loader)
    assert spec is not None
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    white, black = mod.parse("oklch(1 0 0)"), mod.parse("#000000")
    assert round(mod.contrast(white, black), 1) == 21.0
    assert mod.parse("oklch(1 0 0 / 14%)")[3] == pytest.approx(0.14)
    with pytest.raises(ValueError):
        mod.parse("rgb(0 0 0)")


FAKE_PNPM = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
with open(os.environ["PNPM_LOG"], "a", encoding="utf-8") as f:
    f.write(os.getcwd() + " :: " + " ".join(sys.argv[1:]) + "\n")
a = sys.argv[1:]
if a[:1] == ["dlx"] and "--template" in a:
    app = Path(a[a.index("--name") + 1])
    (app / "src").mkdir(parents=True)
    (app / "package.json").write_text(json.dumps({
        "name": "app",
        "scripts": {"dev": "vite", "lint": "eslint .", "format": "prettier --write ."},
        "dependencies": {"react": "^19", "@fontsource-variable/inter": "^6"},
        "devDependencies": {"eslint": "^10", "@eslint/js": "^10",
                            "typescript-eslint": "^8",
                            "globals": "^17", "prettier": "^3", "vite": "^8"},
    }))
    (app / "components.json").write_text('{"style": "base-luma"}')
    (app / "eslint.config.js").write_text("export default []")
    css = '@import "tailwindcss";\n:root { --primary: red; }\n'
    (app / "src/index.css").write_text(css)
    (app / "src/main.tsx").write_text('import "./index.css"\n')
    (app / "node_modules/x").mkdir(parents=True)
elif a[:1] == ["dlx"]:
    Path("components.json").write_text('{"style": "base-luma"}')
"""


def run_init(
    repo: Path, tmp_path: Path
) -> tuple[subprocess.CompletedProcess[str], str]:
    """가짜 pnpm으로 ui_init.py를 돌린다: (결과, pnpm 호출 기록)."""
    fake = tmp_path / "pnpm"
    fake.write_text(FAKE_PNPM, "utf-8")
    fake.chmod(0o755)
    log = tmp_path / "pnpm.log"
    env = {**os.environ, "UI_INIT_PNPM": str(fake), "PNPM_LOG": str(log)}
    r = subprocess.run(
        [sys.executable, "scripts/ui_init.py"],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return r, log.read_text("utf-8") if log.exists() else ""


def test_ui_init_new_project(repo: Path, tmp_path: Path) -> None:
    """package.json이 없으면 공식 CLI의 Vite 틀로 만들고 Biome와 겹치는 것을 뺀다."""
    r, log = run_init(repo, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (
        "dlx shadcn@4.24.1 init --base base --preset luma --template vite --name app "
        "--pointer --no-monorepo --yes"
    ) in log
    web = repo / "web"
    pkg = json.loads((web / "package.json").read_text("utf-8"))
    names = set(pkg["dependencies"]) | set(pkg["devDependencies"])
    assert names == {"react", "vite"}
    assert set(pkg["scripts"]) == {"dev"}
    assert not (web / "eslint.config.js").exists()
    assert not (web / "node_modules").exists()
    assert (web / "components.json").exists()
    biome = json.loads((web / "biome.json").read_text("utf-8"))
    assert biome["css"]["parser"]["tailwindDirectives"] is True
    index = (web / "src/index.css").read_text("utf-8")
    assert index.startswith("/* 이 저장소의 화면 CSS.")
    assert '@import "./fox-theme.css";' in index
    calls = [line.split(" :: ")[1] for line in log.splitlines()]
    # Inter는 package.json을 고칠 때 이미 빠져 remove를 부르지 않는다.
    assert calls[1:] == ["install", "add pretendard"]
    assert contrast(repo).returncode == 0


def test_ui_init_keeps_project_index_css(repo: Path, tmp_path: Path) -> None:
    """이미 깐 저장소는 CLI를 부르지 않고, 저장소가 쓴 index.css를 덮지 않는다."""
    web = repo / "web"
    (web / "package.json").write_text('{"dependencies": {"react": "^19"}}', "utf-8")
    (web / "components.json").write_text("{}", "utf-8")
    own = '@import "tailwindcss";\n:root { --primary: oklch(0.5 0.1 237); }\n'
    (web / "src/index.css").write_text(own, "utf-8")
    r, log = run_init(repo, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "dlx" not in log
    assert "add pretendard" in log
    assert (web / "src/index.css").read_text("utf-8") == own
    assert '@import "./fox-theme.css"; 를 넣고' in r.stdout


def test_ui_init_existing_package_without_shadcn(repo: Path, tmp_path: Path) -> None:
    """package.json은 있고 shadcn/ui가 없으면 그 자리에서 공식 CLI를 부른다."""
    web = repo / "web"
    (web / "package.json").write_text('{"dependencies": {"pretendard": "^1"}}', "utf-8")
    r, log = run_init(repo, tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
    calls = log.splitlines()
    assert calls[0].endswith(
        ":: dlx shadcn@4.24.1 init --base base --preset luma"
        " --pointer --no-monorepo --yes"
    )
    assert calls[0].split(" :: ")[0].endswith("/web")
    assert "add pretendard" not in log
    assert '@import "./fox-theme.css";' in (web / "src/index.css").read_text("utf-8")
