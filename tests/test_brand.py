"""여우 브랜드(brand/) 시험.

``build.py``를 다시 돌려 ``tokens.css``와 SVG 로고가 커밋된 파일과 같은지, 색 대비가
전부 통과하는지 본다. PNG·ICO는 cairo(시스템 라이브러리)가 있어야 그려지므로 여기서는
만들지 않는다. cairosvg와 Pillow는 가짜 모듈로 바꿔 끼워 CI에서 몇 초 안에 끝난다.
"""

from __future__ import annotations

import importlib
import json
import re
import shutil
import subprocess
import sys
import time
import types
from collections.abc import Iterator
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "brand"


@pytest.fixture(scope="module")
def build() -> Iterator[types.ModuleType]:
    """PNG 도구 없이 build.py를 불러온다."""
    fake_pil = types.ModuleType("PIL")
    fake_pil.Image = types.SimpleNamespace(Image=object)  # type: ignore[attr-defined]
    saved = {k: sys.modules.get(k) for k in ("cairosvg", "PIL", "build", "glyphs")}
    sys.modules["cairosvg"] = types.ModuleType("cairosvg")
    sys.modules["PIL"] = fake_pil
    sys.modules.pop("build", None)
    sys.modules.pop("glyphs", None)
    sys.path.insert(0, str(BRAND))
    try:
        yield importlib.import_module("build")
    finally:
        sys.path.remove(str(BRAND))
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def test_contrast_all_pass(build: types.ModuleType) -> None:
    """밝은 화면과 어두운 화면에서 모든 짝이 기준 대비를 넘는다."""
    bad = []
    for mode in build.MODES:
        for a, b, need in build.CHECKS:
            ratio = build.contrast(build.color(a, mode), build.color(b, mode))
            if ratio < need:
                bad.append(f"{mode} {a}/{b}: {ratio:.2f} < {need}")
    assert not bad


def test_tokens_css_is_generated(build: types.ModuleType) -> None:
    """tokens.css는 tokens.json에서 다시 만든 것과 같다(손으로 고치지 않았다)."""
    assert build.css() == (BRAND / "tokens.css").read_text("utf-8")


def test_logos_are_generated(build: types.ModuleType) -> None:
    """logo/의 SVG는 build.py가 만드는 것과 같고, 남거나 빠진 파일이 없다."""
    expected = {"aind-bot.svg": build.bot(), "cleverfox-agent.svg": build.agent()}
    for mode in build.MODES:
        expected[f"fox-face-{mode}.svg"] = build.small(mode)
        for name in build.glyphs(build.FOX[mode]):
            expected[f"{name}-{mode}.svg"] = build.full(name, mode)
            expected[f"{name}-{mode}-happy.svg"] = build.full(name, mode, "happy")
            expected[f"{name}-{mode}-mini.svg"] = build.mini(name, mode)
    actual = {p.name: p.read_text("utf-8") for p in (BRAND / "logo").glob("*.svg")}
    assert set(actual) == set(expected)
    # build.py는 파일 끝에 줄바꿈 하나를 붙여 쓴다.
    assert [n for n in expected if actual[n] != expected[n] + "\n"] == []


def test_icons_exist_for_every_glyph(build: types.ModuleType) -> None:
    """물건마다 앱 아이콘과 파비콘이 있다(PNG 내용은 cairo가 있어야 다시 그린다)."""
    names = set(build.glyphs(build.FOX["dark"]))
    want = {
        f"{n}-{s}"
        for n in names
        for s in ("512.png", "192.png", "apple-touch.png", "favicon.ico")
    }
    want |= {"aind-bot-1024.png", "cleverfox-agent-1024.png"}
    assert {p.name for p in (BRAND / "icon").iterdir()} == want


def test_no_text_below_12px() -> None:
    """12px보다 작은 글씨가 없고 본문은 14px다(시안, 사용자 승인 2026-12-28, #157)."""
    sizes = json.loads((BRAND / "tokens.json").read_text("utf-8"))["size"]
    small = {k: v for k, v in sizes.items() if float(v.removesuffix("px")) < 12}
    assert small == {}
    assert sizes["body"] == "14px"


def test_fox_theme_is_generated(build: types.ModuleType) -> None:
    """템플릿의 fox-theme.css는 tokens.json에서 다시 만든 것과 같다."""
    assert build.fox_theme() == build.FOX_THEME.read_text("utf-8")
    assert "pretendard/dist/web/variable/pretendardvariable.css" in build.fox_theme()
    assert "http" not in build.fox_theme().split("*/", 1)[1]


def test_fox_theme_contrast(build: types.ModuleType) -> None:
    """여우 테마의 글자 대비가 밝은 테마와 어두운 테마 모두 4.5:1 이상이다(#157)."""
    tool = build.contrast_tool()
    theme = {":root": build.TOK["theme"]["light"], ".dark": build.TOK["theme"]["dark"]}
    rows = tool.measure(theme)
    assert len(rows) == 2 * len(tool.PAIRS)
    assert [r for r in rows if r[2] < 4.5] == []


def test_fox_theme_has_success(build: types.ModuleType) -> None:
    """성공 색이 두 테마에 있고, 대비 검사와 Tailwind 이름(text-success)에 들어간다."""
    for mode in ("light", "dark"):
        assert build.TOK["theme"][mode]["success"].startswith("oklch(")
    pairs = {(a, b, c) for a, b, c in build.contrast_tool().PAIRS if a == "success"}
    for bg in ("background", "card", "sidebar", "sidebar-accent"):
        assert ("success", bg, None) in pairs
    assert ("success", "background", "success/10") in pairs
    assert "\t--color-success: var(--success);\n" in build.fox_theme()


def test_regeneration_is_fast(build: types.ModuleType) -> None:
    """다시 만들기와 대비 검사가 CI 10초 상한 안에서 넉넉히 끝난다."""
    start = time.perf_counter()
    build.css()
    for mode in build.MODES:
        for name in build.glyphs(build.FOX[mode]):
            build.full(name, mode)
            build.mini(name, mode)
    assert time.perf_counter() - start < 2


def test_license_split_is_visible() -> None:
    """로고와 캐릭터는 MIT에서 빠지고, 그 예외가 brand/와 루트 양쪽에서 보인다."""
    brand_license = (BRAND / "LICENSE").read_text("utf-8")
    for part in ("logo", "icon", "glyphs.py", "build.py", "tokens.json", "tokens.css"):
        assert part in brand_license
    assert "모든 권리를 보유한다" in brand_license
    readme = (ROOT / "README.md").read_text("utf-8")
    notice = (ROOT / "NOTICE").read_text("utf-8")
    for text in (readme, notice):
        assert "brand/LICENSE" in text


def test_brand_readme_rules() -> None:
    """저작권 한 줄, ® 없음, 다크 모드는 OS 설정을 따름, 15px 하한."""
    readme = (BRAND / "README.md").read_text("utf-8")
    assert "© 2026 CleverAIFox" in readme
    assert "®" not in readme
    assert "OS 설정을 따른다" in readme
    assert "본문 14px, 작은 글씨 12~13px" in readme
    assert "사용자 승인" in readme


PROJECT_OVERRIDES = ("main", "main-strong", "on-main")


def test_theme_hierarchy_names_real_tokens() -> None:
    """테마 위계 표가 말하는 토큰이 tokens.json에 있다. 프로젝트 몫은 대표색 셋."""
    readme = (BRAND / "README.md").read_text("utf-8")
    section = readme.split("## 테마 위계", 1)[1].split("\n## ", 1)[0]
    assert "대표색과 로고만 덮어쓴다" in section
    assert "다시 보기 이슈" in section
    assert "토큰(MIT)은 copier 템플릿으로" in section
    assert "로고는" in section and "링크" in section
    tokens = json.loads((BRAND / "tokens.json").read_text("utf-8"))
    for name in PROJECT_OVERRIDES:
        assert f"`{name}`" in section
        assert set(tokens["semantic"][name]) >= {"light", "dark"}
    for common in ("success", "error"):
        assert common in tokens["semantic"]
    assert {"button", "card", "input"} <= set(tokens["radius"])
    adr = next((ROOT / "docs/adr").glob("0012-*.md")).read_text("utf-8")
    assert "테마 위계: aind가 공통" in adr


def test_root_readme_shows_fox_per_scheme() -> None:
    """루트 README 맨 위에 밝은·어두운 화면별 aind 여우가 있고, 그 파일이 있다."""
    readme = (ROOT / "README.md").read_text("utf-8")
    head = readme.split("\n## ", 1)[0]
    assert '<source media="(prefers-color-scheme: dark)"' in head
    paths = re.findall(r'(?:srcset|src)="([^"]+)"', head)
    assert "brand/logo/aind-dark.svg" in paths
    assert "brand/logo/aind-light.svg" in paths
    assert all((ROOT / p).is_file() for p in paths)


# 사용자가 고른 CleverFox-Agent 그림(aind#136 본문의 SVG)의 SHA-256.
# 그림이 바뀌면 실패한다.
AGENT_SHA256 = "e67f7b40ff891772436d645934896061fa57a51cf2a7603bd41137f9d3f79c2b"


def test_agent_logo_is_the_chosen_picture(build: types.ModuleType) -> None:
    """build.py가 만드는 CleverFox-Agent SVG는 이슈의 원본과 글자까지 같다."""
    import hashlib

    assert hashlib.sha256(build.agent().encode()).hexdigest() == AGENT_SHA256
    # 토큰에서 온 색이 원본 색과 같다(바꾼 색이 없다).
    assert "{" not in build.agent()


def test_agent_icon_is_a_full_1024_square() -> None:
    """PNG는 1024×1024이고 투명 없는 RGB다(PNG 머리에서 읽는다)."""
    head = (BRAND / "icon/cleverfox-agent-1024.png").read_bytes()[:26]
    assert head[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = int.from_bytes(head[16:20]), int.from_bytes(head[20:24])
    assert (width, height) == (1024, 1024)
    assert head[25] == 2  # 색 형식 2: RGB


def test_bot_colors_and_badges_are_recorded() -> None:
    """와인·금색이 원시값에 있고, 두 봇의 배경색 표와 권리 보유 문구가 있다."""
    prim = json.loads((BRAND / "tokens.json").read_text("utf-8"))["primitive"]
    assert prim["wine-700"] == "#7A1730"
    assert prim["gold-400"] == "#E8B84A"
    assert prim["gold-600"] == "#B07F22"
    readme = (BRAND / "README.md").read_text("utf-8")
    assert "| AIND-Bot | `icon/aind-bot-1024.png` | `#0C2233` |" in readme
    assert "| CleverFox-Agent | `icon/cleverfox-agent-1024.png` | `#7A1730` |" in readme
    assert prim["blue-900"] == "#0C2233" and prim["wine-700"] == "#7A1730"
    assert "CleverFox-Agent" in (BRAND / "LICENSE").read_text("utf-8")


NODE_DIR = "{% if 'node' in languages %}{{ node_dir }}{% endif %}"
FOX_THEME_TS = ROOT / "template" / NODE_DIR / "src/fox-theme.ts"

FOLLOW_SCRIPT = """
const { followTheme } = await import(process.argv[1]);
const cls = new Set(); let theme = null;
const root = {
  classList: { toggle: (n, on) => (on ? cls.add(n) : cls.delete(n)) },
  getAttribute: () => theme,
};
let listener = null;
const media = { matches: false, addEventListener: (_, f) => (listener = f),
  removeEventListener: () => (listener = null) };
const seen = [];
followTheme(root, media); seen.push(cls.has("dark"));
media.matches = true; listener(); seen.push(cls.has("dark"));
theme = "light"; listener(); seen.push(cls.has("dark"));
theme = "dark"; media.matches = false; listener(); seen.push(cls.has("dark"));
console.log(JSON.stringify(seen));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node가 없다")
def test_theme_follows_os_unless_fixed() -> None:
    """OS가 어두워지면 .dark를 붙이고, data-theme이 있으면 그것을 따른다."""
    done = subprocess.run(
        ["node", "--input-type=module", "-e", FOLLOW_SCRIPT, FOX_THEME_TS.as_uri()],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == [False, True, False, True]


def test_spacing_tokens_reach_both_css(build: types.ModuleType) -> None:
    """간격 토큰은 tokens.css와 여우 테마 둘 다에 간다(aind#78)."""
    unit = build.TOK["space"]["unit"]
    assert f"--space-unit: {unit};" in build.css()
    assert f"--spacing: {unit};" in build.fox_theme()
