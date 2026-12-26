"""여우가 품는 물건. (0, 0)이 가운데, 반지름 54 안에 그린다. 새 프로젝트는 여기에 하나 더한다."""


def glyphs(c: dict[str, str]) -> dict[str, str]:
    """바탕(밝음, 어두움)에 맞춘 색으로 물건을 그린다. k 진한 선, m 여우색, p 포인트, bg 바탕."""
    k, m, p, bg, lt = c["line"], c["main"], c["pop"], c["bg"], c["on_line"]

    def plate(y: int, f: str) -> str:
        return (
            f'<path d="M-5 {y - 25} Q0 {y - 28} 5 {y - 25} L46 {y - 3} Q51 {y} 46 {y + 3} L5 {y + 25} Q0 {y + 28} -5 {y + 25} '
            f'L-46 {y + 3} Q-51 {y} -46 {y - 3} Z" fill="{f}" stroke="{bg}" stroke-width="8"/>'
        )

    def dot(x: int, y: int, r: int, f: str) -> str:
        return f'<circle cx="{x}" cy="{y}" r="{r}" fill="{f}"/>'

    line = f'stroke="{k}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round" fill="none"'
    return {
        # 쌓인 층: 모든 프로젝트의 바탕
        "aind": plate(24, k) + plate(1, m) + plate(-22, p),
        # 이어진 지식
        "vault": f'<path d="M0 0 L-2 -40 M0 0 L38 -16 M0 0 L26 34 M0 0 L-28 32 M0 0 L-40 -14 M-40 -14 L-2 -40 L38 -16" {line}/>'
        + dot(-2, -40, 11, k)
        + dot(38, -16, 11, k)
        + dot(26, 34, 11, k)
        + dot(-28, 32, 11, k)
        + dot(-40, -14, 11, k)
        + f'<circle r="19" fill="{p}" stroke="{bg}" stroke-width="6"/>',
        # 저울
        "maat": f'<path d="M0 -34 V42 M-22 44 H22 M-40 -26 H40 M-40 -26 L-56 8 M-40 -26 L-24 8 M40 -26 L24 8 M40 -26 L56 8" {line}/>'
        + f'<path d="M-60 8 H-20 A20 19 0 0 1 -60 8Z M20 8 H60 A20 19 0 0 1 20 8Z" fill="{p}"/>'
        + dot(0, -38, 10, p),
        # 음반
        "ptah": dot(0, 0, 54, k)
        + f'<path d="M-37 -14 A40 40 0 0 1 -14 -37 M37 14 A40 40 0 0 1 14 37 M-26 -10 A28 28 0 0 1 -10 -26 M26 10 A28 28 0 0 1 10 26" stroke="{lt}" stroke-opacity=".5" stroke-width="5" stroke-linecap="round" fill="none"/>'
        + dot(0, 0, 18, p)
        + dot(0, 0, 5, lt),
        # 터미널
        "dotfiles": f'<rect x="-52" y="-42" width="104" height="84" rx="20" fill="{k}"/>'
        f'<path d="M-30 -16 L-12 2 L-30 20" stroke="{lt}" stroke-width="10" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        f'<path d="M4 20 H30" stroke="{p}" stroke-width="10" stroke-linecap="round"/>',
        # 번역: 두 칸이 글자를 가리지 않게 모서리만 겹친다
        "translate": f'<rect x="-58" y="-52" width="64" height="64" rx="18" fill="{k}"/>'
        f'<path d="M-46 -36 H-26 Q-26 -14 -46 -6 M-13 -40 V-2 M-13 -22 H-4" stroke="{lt}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" fill="none"/>'
        f'<rect x="-6" y="-10" width="62" height="62" rx="18" fill="{p}" stroke="{bg}" stroke-width="7"/>'
        f'<path d="M11 38 L25 4 L39 38 M16 27 H34" stroke="{c["on_pop"]}" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" fill="none"/>',
    }
