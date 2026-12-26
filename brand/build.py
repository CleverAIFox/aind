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

    out = "/* tokens.json에서 자동 생성. 직접 고치지 않는다. 화면 코드는 --c-, --font-, --size-, --radius-만 읽는다. */\n"
    out += (
        ":root {\n  color-scheme: light;\n"
        + "".join(f"  --p-{k}: {v};\n" for k, v in P.items())
        + sem("light")
    )
    out += (
        "".join(
            f"  --{g}-{k}: {v};\n"
            for g in ("font", "size", "radius")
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
    if bad:
        sys.exit(f"색 대비 {bad}개가 기준 미달이라 파일을 만들지 않았습니다.")
    for d in ("logo", "icon"):
        shutil.rmtree(HERE / d, ignore_errors=True)
        (HERE / d).mkdir()
    (HERE / "tokens.css").write_text(css(), encoding="utf-8")

    def w(p: str, s: str) -> None:
        # 파일 끝 줄바꿈은 저장소 훅(end-of-file-fixer)과 맞춘다.
        (HERE / p).write_text(s + "\n", encoding="utf-8")

    w("logo/aind-bot.svg", bot())
    png(bot(square=True), 1024).convert("RGB").save(HERE / "icon/aind-bot-1024.png")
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
