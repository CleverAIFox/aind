"""tokens.json으로 tokens.css, 로고, 아이콘을 만들고 밝은 화면과 어두운 화면의 색 대비를 검사한다."""

import io
import json
import math
import shutil
import sys
from pathlib import Path

# cairosvg·Pillow는 aind 개발 의존성에 넣지 않는다(Pillow 13.0.0까지 고친 판이 없는 취약점, GHSA-rr9w-vmjp-9cg9).
# 다시 만들 때만 uv run --with로 받는다. 그래서 pyright가 찾지 못하는 import는 이 두 줄만 넘긴다.
import cairosvg  # pyright: ignore[reportMissingImports]
from glyphs import glyphs
from PIL import Image  # pyright: ignore[reportMissingImports]

HERE = Path(__file__).parent
TOK = json.loads((HERE / "tokens.json").read_text(encoding="utf-8"))
P, SEM, COMP = TOK["primitive"], TOK["semantic"], TOK["component"]
MODES = ("light", "dark")
# shadcn/ui 화면의 여우 테마(aind#157). 템플릿 node 층이 주고, 대비는 템플릿 스크립트가 잰다.
TEMPLATE = HERE.parent / "template"
FOX_THEME = (
    TEMPLATE / "{% if 'node' in languages %}{{ node_dir }}{% endif %}/src/fox-theme.css"
)
CONTRAST = TEMPLATE / "scripts/{% if 'node' in languages %}theme_contrast.py{% endif %}"

# 로고 색. light는 밝은 타일, dark는 어두운 타일
FOX = {
    "light": dict(
        bg=P["blue-100"],
        main=P["blue-600"],
        light=P["white"],
        ear=P["blue-250"],
        ink=P["blue-900"],
        pop=P["orange-400"],
        line=P["blue-900"],
        on_line=P["white"],
        on_pop=P["blue-900"],
    ),
    "dark": dict(
        bg=P["blue-900"],
        main=P["blue-450"],
        light=P["white"],
        ear=P["blue-200"],
        ink=P["blue-900"],
        pop=P["orange-400"],
        line=P["blue-100"],
        on_line=P["blue-900"],
        on_pop=P["blue-900"],
    ),
}

# (글씨나 선, 바탕, 최소 대비). 컴포넌트 토큰 이름으로 적는다.
CHECKS = [
    ("button-primary-text", "button-primary-bg", 4.5),
    ("button-primary-text", "button-primary-bg-hover", 4.5),
    ("button-secondary-text", "button-secondary-bg", 4.5),
    ("link-text", "card-bg", 4.5),
    ("link-text", "@ground", 4.5),
    ("card-text", "card-bg", 4.5),
    ("@ink", "@ground", 4.5),
    ("@ink-muted", "@ground", 4.5),
    ("@ink-muted", "card-bg", 4.5),
    ("field-text", "field-bg", 4.5),
    ("field-placeholder", "field-bg", 4.5),
    ("field-label", "card-bg", 4.5),
    ("field-line", "field-bg", 3),
    ("field-line", "@ground", 3),
    ("field-focus", "field-bg", 3),
    ("field-success-text", "card-bg", 4.5),
    ("field-success-line", "field-bg", 3),
    ("field-error-text", "card-bg", 4.5),
    ("field-error-line", "field-bg", 3),
    ("field-notice-text", "card-bg", 4.5),
    ("field-notice-line", "field-bg", 3),
    ("success-text", "success-bg", 4.5),
    ("error-text", "error-bg", 4.5),
    ("notice-text", "notice-bg", 4.5),
]


def color(name: str, mode: str) -> str:
    """컴포넌트 이름이나 @의미 이름을 실제 색으로 바꾼다."""
    sem = name[1:] if name.startswith("@") else COMP[name]
    return P[SEM[sem][mode]]


def lum(h: str) -> float:
    """WCAG 상대 휘도."""
    v = [int(h[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def contrast(a: str, b: str) -> float:
    """두 색의 대비."""
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def css() -> str:
    """세 층을 CSS 변수로 쓴다. 화면 코드는 --c-(컴포넌트)만 읽는다."""

    def sem(m: str) -> str:
        return "".join(f"  --s-{k}: var(--p-{v[m]});\n" for k, v in SEM.items())

    def ind(s: str) -> str:
        return "".join("  " + x + "\n" for x in s.splitlines())

    out = "/* tokens.json에서 자동 생성. 직접 고치지 않는다. 화면 코드는 --c-, --font-, --size-, --space-, --radius-만 읽는다. */\n"
    out += (
        ":root {\n  color-scheme: light;\n"
        + "".join(f"  --p-{k}: {v};\n" for k, v in P.items())
        + sem("light")
    )
    out += (
        "".join(
            f"  --{g}-{k}: {v};\n"
            for g in ("font", "size", "space", "radius")
            for k, v in TOK[g].items()
        )
        + "}\n"
    )
    dark = "  color-scheme: dark;\n" + sem("dark")
    out += (
        '@media (prefers-color-scheme: dark) {\n  :root:not([data-theme="light"]) {\n'
        + ind(dark)
        + "  }\n}\n"
    )
    out += ':root[data-theme="dark"] {\n' + dark + "}\n"
    out += ":root {\n" + "".join(f"  --c-{k}: var(--s-{v});\n" for k, v in COMP.items())
    return (
        out
        + "  --c-page-bg: var(--s-ground);\n  --c-page-text: var(--s-ink);\n  --c-text-muted: var(--s-ink-muted);\n}\n"
    )


def fox_theme() -> str:
    """shadcn/ui 화면의 여우 테마 CSS. tokens.json의 theme, font, radius로 만든다.

    저장소의 index.css가 이 파일을 불러오고 대표색(primary, primary-foreground,
    ring)만 덮어쓴다. 모양은 Biome 형식(탭)이다.
    """
    theme, radius, space = TOK["theme"], TOK["radius"], TOK["space"]
    font = TOK["font"]["sans"]

    def block(mode: str) -> str:
        return "".join(f"\t--{k}: {v};\n" for k, v in theme[mode].items())

    return f"""/* 여우 테마: shadcn/ui 화면의 색, 글꼴, 둥글기. aind brand/tokens.json에서 자동 생성(brand/build.py). 직접 고치지 않는다.
 * 템플릿 갱신 때 덮어쓴다. 저장소는 src/index.css에서 이 파일을 불러오고 대표색(--primary, --primary-foreground, --ring)만 덮어쓴다.
 * 글자 대비는 scripts/theme_contrast.py가 잰다(aind#157). */
@import "tailwindcss";
@import "tw-animate-css";
@import "shadcn/tailwind.css";
/* 글꼴은 앱에 넣는다(CDN을 쓰지 않는다). 가변 woff2 한 벌이다 */
@import "pretendard/dist/web/variable/pretendardvariable.css";

@custom-variant dark (&:is(.dark *));

@theme inline {{
\t--font-sans:
\t\t{font.replace(", sans-serif", ",\n\t\tsans-serif")};
\t--font-heading: var(--font-sans);
\t/* 간격 단위(Tailwind의 p-1, gap-4 등은 이 값의 배수). tokens.json의 space */
\t--spacing: {space["unit"]};
\t--radius-sm: calc(var(--radius) * 0.6);
\t--radius-md: calc(var(--radius) * 0.8);
\t--radius-lg: var(--radius);
\t--radius-xl: calc(var(--radius) * 1.4);
\t--radius-2xl: calc(var(--radius) * 1.8);
\t--radius-3xl: calc(var(--radius) * 2.2);
\t--radius-4xl: calc(var(--radius) * 2.6);
\t--color-background: var(--background);
\t--color-foreground: var(--foreground);
\t--color-card: var(--card);
\t--color-card-foreground: var(--foreground);
\t--color-popover: var(--card);
\t--color-popover-foreground: var(--foreground);
\t--color-primary: var(--primary);
\t--color-primary-foreground: var(--primary-foreground);
\t--color-secondary: var(--muted);
\t--color-secondary-foreground: var(--foreground);
\t--color-muted: var(--muted);
\t--color-muted-foreground: var(--muted-foreground);
\t--color-accent: var(--muted);
\t--color-accent-foreground: var(--foreground);
\t--color-destructive: var(--destructive);
\t--color-warn: var(--warn);
\t--color-success: var(--success);
\t--color-border: var(--border);
\t--color-input: var(--input);
\t--color-ring: var(--ring);
\t--color-sidebar: var(--sidebar);
\t--color-sidebar-foreground: var(--foreground);
\t--color-sidebar-primary: var(--primary);
\t--color-sidebar-primary-foreground: var(--primary-foreground);
\t--color-sidebar-accent: var(--sidebar-accent);
\t--color-sidebar-accent-foreground: var(--foreground);
\t--color-sidebar-border: var(--border);
\t--color-sidebar-ring: var(--ring);
}}

:root {{
\tcolor-scheme: light;
\t--radius: {radius["base"]};
{block("light")}}}

.dark {{
\tcolor-scheme: dark;
{block("dark")}}}

@layer base {{
\t* {{
\t\t@apply border-border outline-ring/50;
\t}}
\tbody {{
\t\t@apply bg-background text-foreground font-sans text-sm antialiased;
\t\tword-break: keep-all;
\t}}
\tbutton:not(:disabled) {{
\t\tcursor: pointer;
\t}}
}}

/* 움직임을 줄이라고 하면 부품이 정한 움직임까지 끈다. 부품의 값을 이기려면 !important가 있어야 한다 */
@media (prefers-reduced-motion: reduce) {{
\t*,
\t*::before,
\t*::after {{
\t\t/* biome-ignore lint/complexity/noImportantStyles: 부품의 움직임을 이겨야 한다 */
\t\tanimation: none !important;
\t\t/* biome-ignore lint/complexity/noImportantStyles: 부품의 움직임을 이겨야 한다 */
\t\ttransition: none !important;
\t}}
}}
"""


def contrast_tool():
    """템플릿의 대비 검사 스크립트(theme_contrast.py)를 모듈로 읽는다."""
    import importlib.machinery
    import importlib.util

    # 파일 이름이 copier 조건(.py로 끝나지 않음)이라 로더를 직접 준다.
    loader = importlib.machinery.SourceFileLoader("theme_contrast", str(CONTRAST))
    spec = importlib.util.spec_from_loader("theme_contrast", loader)
    if spec is None:
        raise RuntimeError(f"{CONTRAST}를 읽지 못했습니다.")
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def ring(a0: float, a1: float, n: int) -> tuple[list, list]:
    """굵기가 변하는 고리(몸통과 꼬리)."""
    o, i = [], []
    for k in range(n + 1):
        t = k / n
        u = min(1, max(0, (t - 0.30) / 0.42))
        e = max(0, (t - 0.78) / 0.22)
        h = (74 + 30 * u * u * (3 - 2 * u)) * math.sqrt(max(0, 1 - e**2.4)) / 2
        a = math.radians(a0 + (a1 - a0) * t)
        s, c = -math.sin(a), -math.cos(a)
        o.append((256 + (140 + h) * s, 320 + (140 + h) * c))
        i.append((256 + (140 - h) * s, 320 + (140 - h) * c))
    return o, i


def poly(o: list, i: list) -> str:
    """바깥선과 안쪽 선을 이은 경로."""
    return "M" + "L".join(f"{x:.1f},{y:.1f}" for x, y in o + i[::-1])


HEAD = "M256 82 C326 82 368 116 386 162 C392 177 406 186 408 199 C410 212 398 219 388 226 C352 254 306 270 256 270 C206 270 160 254 124 226 C114 219 102 212 104 199 C106 186 120 177 126 162 C144 116 186 82 256 82 Z"
MASK = "M100 196 C140 178 186 180 214 198 C232 210 244 214 256 214 C268 214 280 210 298 198 C326 180 372 178 412 196 L412 290 L100 290 Z"


def body(c: dict) -> str:
    """동그랗게 만 몸통과 흰 꼬리 끝."""
    o, i = ring(20, 318, 160)
    cut = 121
    (ox, oy), (px, py), (qx, qy) = o[cut], o[cut - 14], i[cut - 14]
    tip = (
        poly(o[cut:], i[cut:])
        + f"Q{(px + qx) / 2:.1f},{(py + qy) / 2:.1f} {ox:.1f},{oy:.1f}Z"
    )
    return f'<path d="{poly(o, i)}Z" fill="{c["main"]}"/><path d="{tip}" fill="{c["light"]}"/>'


def face(c: dict, uid: str, eyes: str = "open", big: bool = False) -> str:
    """얼굴. eyes는 open, happy, visor(봇)."""
    ear = "".join(
        f'<g transform="translate(256 0) scale({s} 1) translate(-256 0)">'
        f'<path d="M150 150 C138 96 140 52 152 34 C158 25 168 25 177 32 C202 51 224 76 236 104 Z" fill="{c["main"]}"/>'
        f'<path d="M168 122 C163 96 163 78 167 68 C169 63 174 63 178 67 C191 79 202 93 209 106 Z" fill="{c["ear"]}"/></g>'
        for s in (1, -1)
    )
    w, h, y = (38, 50, 156) if big else (28, 40, 164)
    look = {
        "open": "".join(
            f'<rect x="{x - w / 2}" y="{y}" width="{w}" height="{h}" rx="{w / 2}" fill="{c["ink"]}"/>'
            f'<circle cx="{x - 5}" cy="{y + h * 0.28}" r="{w * 0.2}" fill="#fff"/>'
            for x in (202, 310)
        ),
        "happy": f'<path d="M184 192 q18 -24 36 0 M292 192 q18 -24 36 0" fill="none" stroke="{c["ink"]}" stroke-width="11" stroke-linecap="round"/>',
        "visor": f'<rect x="136" y="122" width="240" height="76" rx="38" fill="{c.get("visor", "none")}" stroke="{c["light"]}" stroke-width="7"/>'
        f'<path d="M202 148 V172 M310 148 V172" stroke="{c.get("glow", "none")}" stroke-width="26" stroke-linecap="round"/>'
        f'<path d="M168 142 Q176 136 184 136" stroke="{c["light"]}" stroke-opacity=".55" stroke-width="6" stroke-linecap="round" fill="none"/>',
    }[eyes]
    nx, ny, nw, nh = (235, 205, 42, 28) if big else (241, 207, 30, 20)
    return (
        f'<path d="{HEAD}" fill="none" stroke="{c["bg"]}" stroke-width="22" stroke-linejoin="round"/>{ear}'
        f'<clipPath id="{uid}"><path d="{HEAD}"/></clipPath><path d="{HEAD}" fill="{c["main"]}"/>'
        f'<path d="{MASK}" fill="{c["light"]}" clip-path="url(#{uid})"/>{look}'
        f'<rect x="{nx}" y="{ny}" width="{nw}" height="{nh}" rx="{nh / 2}" fill="{c["ink"]}"/>'
    )


def tile(c: dict, inner: str, square: bool) -> str:
    """타일에 담는다. square는 모서리까지 꽉 찬 네모(앱 아이콘용)."""
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512"><rect width="512" height="512" '
        f'rx="{0 if square else 116}" fill="{c["bg"]}"/>{inner}</svg>'
    )


def full(name: str, mode: str, eyes: str = "open", square: bool = False) -> str:
    """물건을 품은 여우 전체."""
    c = FOX[mode]
    g = f'<g transform="translate(256 340) scale(1.12)">{glyphs(c)[name]}</g>'
    return tile(
        c,
        f'<g transform="translate(256 256) scale(.88) translate(-256 -262)">{body(c)}{face(c, f"{name}-{mode}-{eyes}", eyes)}{g}</g>',
        square,
    )


def small(mode: str, square: bool = False) -> str:
    """얼굴만. 64px 이하에서 쓴다."""
    c = FOX[mode]
    return tile(
        c,
        f'<g transform="translate(256 266) scale(1.34) translate(-256 -150)">{face(c, f"face-{mode}", big=True)}</g>',
        square,
    )


def mini(name: str, mode: str, square: bool = False) -> str:
    """귀 달린 물건. 브라우저 탭에서 프로젝트를 구분할 때 쓴다."""
    c = FOX[mode]
    ears = "".join(
        f'<g transform="translate(256 0) scale({s} 1)"><path d="M-196 190 C-206 120 -196 62 -178 44 C-168 34 -154 36 -142 46 C-108 74 -76 108 -56 150 Z" fill="{c["main"]}"/></g>'
        for s in (1, -1)
    )
    return tile(
        c,
        f'{ears}<g transform="translate(256 300) scale(3.35)">{glyphs(c)[name]}</g>',
        square,
    )


def bot(square: bool = False) -> str:
    """AIND-Bot: 바이저를 쓴 여우."""
    c = FOX["dark"] | {"visor": P["blue-950"], "glow": P["orange-400"]}
    halo = "".join(
        f'<path d="M256 34 A222 222 0 0 1 448 145" transform="rotate({d} 256 256)" fill="none" stroke="{c["main"]}" stroke-opacity=".55" stroke-width="9" stroke-linecap="round"/>'
        f'<circle cx="256" cy="34" r="12" transform="rotate({d} 256 256)" fill="{c["pop"]}"/>'
        for d in (0, 120, 240)
    )
    return tile(
        c,
        f'{halo}<g transform="translate(256 266) scale(1.12) translate(-256 -156)">{face(c, "bot", "visor", big=True)}</g>',
        square,
    )


# CleverFox-Agent(에이전트의 GitHub App): 사용자가 고른 그림(aind#136). 모양은 바꾸지 않는다.
# 색 가운데 tokens.json에 있는 것만 {원시값 이름}으로 적고, 나머지는 원본 그대로다.
AGENT_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><defs><linearGradient id="lg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#08111A"/><stop offset="1" stop-color="#1F4A63"/></linearGradient>
<clipPath id="face"><path d="M512 230 C640 230 716 284 748 376 C762 414 794 446 818 484 C829 506 816 522 796 529 C764 542 738 558 714 586 C658 648 594 686 512 686 C430 686 366 648 310 586 C286 558 260 542 228 529 C208 522 195 506 206 484 C230 446 262 414 276 376 C308 284 384 230 512 230 Z"/></clipPath>
<clipPath id="body"><path d="M66 1024 C76 872 178 802 356 748 L512 700 L668 748 C846 802 948 872 958 1024 Z"/></clipPath>
<clipPath id="eL"><path d="M302 390 C348 380 422 386 474 408 C474 470 440 500 392 500 C336 500 304 450 302 390 Z"/></clipPath>
<clipPath id="eR"><path d="M552 398 C592 368 668 362 726 380 C726 450 690 500 640 500 C590 500 558 460 552 398 Z"/></clipPath>
<clipPath id="lens"><path d="M282 456 C345 450 420 454 474 464 C466 520 430 548 372 548 C318 548 286 516 282 456 Z M742 456 C679 450 604 454 550 464 C558 520 594 548 652 548 C706 548 738 516 742 456 Z"/></clipPath></defs><rect width="1024" height="1024" fill="{wine-700}"/><g transform="translate(512 470) scale(1.1) translate(-512 -452)">
<!-- 몸: 정장 -->
<path d="M66 1024 C76 872 178 802 356 748 L512 716 L668 748 C846 802 948 872 958 1024 Z" fill="{blue-950}"/>
<path d="M394 640 L630 640 L640 790 L512 1024 L384 790 Z" fill="{blue-600}"/>
<path d="M360 742 L664 742 L690 806 L512 1100 L334 806 Z" fill="#fff"/>
<path d="M404 730 L620 730 L604 790 L512 916 L420 790 Z" fill="{blue-600}"/>
<path d="M440 776 C456 788 470 780 482 792 C494 784 504 790 512 800 C520 790 530 784 542 792 C554 780 568 788 584 776 L512 912 Z" fill="{blue-100}"/>
<path d="M512 912 L512 1040" stroke="{slate-300}" stroke-width="5"/>
<!-- 라펠 -->
<path d="M352 742 L270 776 L196 872 L286 884 L254 926 L420 1024 L512 1024 L430 880 L336 806 Z" fill="{blue-800}"/>
<path d="M672 742 L754 776 L828 872 L738 884 L770 926 L604 1024 L512 1024 L594 880 L688 806 Z" fill="{blue-800}"/>
<path d="M196 872 L286 884 L254 926 L420 1024 M828 872 L738 884 L770 926 L604 1024" fill="none" stroke="{gold-400}" stroke-width="5" stroke-linejoin="round"/>
<!-- 셔츠 깃 -->
<path d="M392 708 L344 754 L404 884 L512 912 C462 862 420 796 392 708 Z M632 708 L680 754 L620 884 L512 912 C562 862 604 796 632 708 Z" fill="#fff" stroke="{slate-300}" stroke-width="5" stroke-linejoin="round"/>
<!-- 옷깃 핀 -->
<circle cx="738" cy="836" r="20" fill="{orange-400}"/><circle cx="738" cy="836" r="8" fill="{orange-50}"/>
<!-- 머리 -->
<g transform="rotate(7 512 560) translate(0 18)">
<path d="M512 230 C640 230 716 284 748 376 C762 414 794 446 818 484 C829 506 816 522 796 529 C764 542 738 558 714 586 C658 648 594 686 512 686 C430 686 366 648 310 586 C286 558 260 542 228 529 C208 522 195 506 206 484 C230 446 262 414 276 376 C308 284 384 230 512 230 Z" transform="translate(0 26)" fill="#071019" opacity=".38" clip-path="url(#body)"/>
<g><path d="M290 392 C250 274 242 152 264 94 C271 76 290 73 306 86 C378 138 440 196 474 266 Z" fill="{blue-450}"/>
<path d="M322 306 C302 240 298 184 306 154 C310 141 321 139 331 149 C366 180 394 214 414 250 C378 260 346 278 322 306 Z" fill="{blue-200}"/></g><g transform="translate(1024 0) scale(-1 1)"><path d="M290 392 C250 274 242 152 264 94 C271 76 290 73 306 86 C378 138 440 196 474 266 Z" fill="{blue-450}"/>
<path d="M322 306 C302 240 298 184 306 154 C310 141 321 139 331 149 C366 180 394 214 414 250 C378 260 346 278 322 306 Z" fill="{blue-200}"/></g>
<path d="M512 230 C640 230 716 284 748 376 C762 414 794 446 818 484 C829 506 816 522 796 529 C764 542 738 558 714 586 C658 648 594 686 512 686 C430 686 366 648 310 586 C286 558 260 542 228 529 C208 522 195 506 206 484 C230 446 262 414 276 376 C308 284 384 230 512 230 Z" fill="{blue-450}"/>
<path d="M180 500 C290 456 386 470 438 520 C466 546 488 556 512 556 C536 556 558 546 586 520 C638 470 734 456 844 500 L844 720 L180 720 Z" fill="#fff" clip-path="url(#face)"/>
<!-- 앞머리 -->
<path d="M428 262 C418 194 470 146 556 150 C538 160 532 170 536 180 C574 176 604 192 618 222 C598 218 584 222 580 234 L582 262 Z" fill="{blue-450}"/>
<path d="M462 216 C476 190 498 178 524 176" fill="none" stroke="{blue-600}" stroke-width="10" stroke-linecap="round"/>
<!-- 눈 -->
<g clip-path="url(#eL)"><rect x="290" y="340" width="210" height="150" fill="#fff"/><circle cx="410" cy="418" r="43" fill="{orange-400}"/><circle cx="410" cy="420" r="26" fill="{blue-950}"/><circle cx="394" cy="408" r="11" fill="#fff"/></g>
<g clip-path="url(#eR)"><rect x="530" y="330" width="220" height="160" fill="#fff"/><circle cx="642" cy="410" r="43" fill="{orange-400}"/><circle cx="642" cy="412" r="26" fill="{blue-950}"/><circle cx="626" cy="400" r="11" fill="#fff"/></g>
<path d="M302 390 C348 380 422 386 474 408" fill="none" stroke="{blue-950}" stroke-width="18" stroke-linecap="round"/>
<path d="M552 398 C592 368 668 362 726 380 L742 370" fill="none" stroke="{blue-950}" stroke-width="18" stroke-linecap="round" stroke-linejoin="round"/>
<!-- 눈썹 -->
<path d="M322 340 C364 326 416 332 458 354" fill="none" stroke="{blue-950}" stroke-width="21" stroke-linecap="round"/>
<path d="M568 324 C602 284 660 276 706 308" fill="none" stroke="{blue-950}" stroke-width="21" stroke-linecap="round"/>
<!-- 코, 입 -->
<path d="M473 570 C473 554 486 547 512 547 C538 547 551 554 551 570 C551 591 533 605 512 605 C491 605 473 591 473 570 Z" fill="{blue-950}"/>
<path d="M466 636 C520 658 586 642 622 594" fill="none" stroke="{blue-950}" stroke-width="14" stroke-linecap="round"/>
<path d="M606 586 C618 584 630 590 636 600" fill="none" stroke="{blue-950}" stroke-width="12" stroke-linecap="round"/>
<!-- 내려 쓴 선글라스 -->
<path d="M276 452 L222 424 M748 452 L802 424" stroke="{blue-950}" stroke-width="20" stroke-linecap="round"/>
<path d="M270 438 C340 430 430 436 494 448 C498 452 526 452 530 448 C594 436 684 430 754 438 C762 440 764 448 762 458 C754 528 716 566 652 566 C590 566 552 536 538 482 C534 470 490 470 486 482 C472 536 434 566 372 566 C308 566 270 528 262 458 C260 448 262 440 270 438 Z" fill="{blue-950}"/>
<g clip-path="url(#lens)"><path d="M262 452 L770 452 L770 580 L262 580 Z" fill="url(#lg)"/><path d="M322 440 L362 440 L304 580 L264 580 Z M382 440 L396 440 L338 580 L324 580 Z M610 440 L650 440 L592 580 L552 580 Z M670 440 L684 440 L626 580 L612 580 Z" fill="#fff" opacity=".26"/></g>
<path d="M276 444 C342 437 430 442 492 455 C500 459 524 459 532 455 C594 442 682 437 748 444" fill="none" stroke="{gold-400}" stroke-width="10" stroke-linecap="round"/>
</g></g></svg>"""


def agent() -> str:
    """CleverFox-Agent: 정장에 선글라스를 내려 쓴 여우. 꽉 찬 네모(1024×1024)."""
    return AGENT_SVG.format_map(P)


def png(svg: str, size: int) -> Image.Image:
    """SVG를 PNG로."""
    raw = cairosvg.svg2png(svg.encode(), output_width=size, output_height=size)
    if raw is None:
        raise RuntimeError("cairosvg가 PNG를 돌려주지 않았습니다.")
    return Image.open(io.BytesIO(raw)).convert("RGBA")


def main() -> None:
    """대비를 검사하고, 통과하면 파일을 만든다."""
    bad = 0
    for mode in MODES:
        for a, b, need in CHECKS:
            r = contrast(color(a, mode), color(b, mode))
            bad += r < need
            print(
                f"{'통과' if r >= need else '실패'} {mode:5} {a} / {b}: {r:.2f} (기준 {need})"
            )
    tool = contrast_tool()
    theme = {":root": TOK["theme"]["light"], ".dark": TOK["theme"]["dark"]}
    for mode, pair, r in tool.measure(theme):
        bad += r < tool.NEED
        print(f"{'통과' if r >= tool.NEED else '실패'} {mode} 테마 {pair}: {r:.2f}")
    if bad:
        sys.exit(f"색 대비 {bad}개가 기준 미달이라 파일을 만들지 않았습니다.")
    FOX_THEME.parent.mkdir(parents=True, exist_ok=True)
    FOX_THEME.write_text(fox_theme(), encoding="utf-8")
    for d in ("logo", "icon"):
        shutil.rmtree(HERE / d, ignore_errors=True)
        (HERE / d).mkdir()
    (HERE / "tokens.css").write_text(css(), encoding="utf-8")

    def w(p: str, s: str) -> None:
        # 파일 끝 줄바꿈은 저장소 훅(end-of-file-fixer)과 맞춘다.
        (HERE / p).write_text(s + "\n", encoding="utf-8")

    w("logo/aind-bot.svg", bot())
    png(bot(square=True), 1024).convert("RGB").save(HERE / "icon/aind-bot-1024.png")
    w("logo/cleverfox-agent.svg", agent())
    png(agent(), 1024).convert("RGB").save(HERE / "icon/cleverfox-agent-1024.png")
    for mode in MODES:
        w(f"logo/fox-face-{mode}.svg", small(mode))
        for name in glyphs(FOX[mode]):
            w(f"logo/{name}-{mode}.svg", full(name, mode))
            w(f"logo/{name}-{mode}-happy.svg", full(name, mode, "happy"))
            w(f"logo/{name}-{mode}-mini.svg", mini(name, mode))
    for name in glyphs(FOX["dark"]):
        for s in (512, 192):
            png(full(name, "dark", square=True), s).convert("RGB").save(
                HERE / f"icon/{name}-{s}.png"
            )
        png(full(name, "dark", square=True), 180).convert("RGB").save(
            HERE / f"icon/{name}-apple-touch.png"
        )
        png(mini(name, "dark"), 48).save(
            HERE / f"icon/{name}-favicon.ico", sizes=[(16, 16), (32, 32), (48, 48)]
        )
    print("완료")


if __name__ == "__main__":
    main()
