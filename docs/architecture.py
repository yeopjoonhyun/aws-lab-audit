"""Generate the README architecture as SVG and PNG.

Run from the repository root: python3 docs/architecture.py
PNG rendering requires Google Chrome. Pass --svg-only to generate just the SVG.
"""

import argparse
import subprocess
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

WIDTH, HEIGHT = 1200, 670
INK = "#19263a"
MUTED = "#475569"
BLUE = "#245a92"
TEAL = "#0d756b"
PURPLE = "#62449d"
ORANGE = "#a64b14"

parts = []

ICONS = {
    "terminal": '<rect x="5" y="7" width="22" height="17" rx="2"/><path d="m9 12 4 4-4 4m7 0h6"/>',
    "identity": '<circle cx="16" cy="12" r="4"/><path d="M8 24a8 8 0 0 1 16 0z"/>',
    "volume": '<ellipse cx="16" cy="10" rx="9" ry="4"/><path d="M7 10v12a9 4 0 0 0 18 0V10M7 16a9 4 0 0 0 18 0"/>',
    "ip": '<path d="M16 26s-8-7-8-13a8 8 0 0 1 16 0c0 6-8 13-8 13z"/><circle cx="16" cy="13" r="3"/>',
    "nat": '<path d="M6 11h20l-5-5M26 21H6l5 5"/>',
    "snapshot": '<rect x="6" y="10" width="20" height="15" rx="2"/><circle cx="16" cy="17.5" r="4"/><path d="m11 10 2-3h6l2 3"/>',
    "filter": '<path d="M5 7h22L19 17v7l-6 2v-9z"/>',
    "report": '<path d="M9 5h9l5 5v17H9zM18 5v6h5M13 16h6m-6 5h6"/>',
    "compare": '<path d="M9 6v20m14-20v20M5 11h8m6 10h8"/>',
}


def rect(x, y, w, h, fill, stroke, radius=9):
    parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{radius}" '
                 f'fill="{fill}" stroke="{stroke}" stroke-width="1.4"/>')


def text(x, y, value, size=16, weight=500, color=INK, anchor="start"):
    parts.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" '
                 f'fill="{color}" text-anchor="{anchor}">{escape(value)}</text>')


def icon(x, y, name, color):
    rect(x, y, 32, 32, color, color, 6)
    parts.append(f'<g transform="translate({x} {y})" fill="none" stroke="#fff" '
                 f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'
                 f'{ICONS[name]}</g>')


def node(x, y, w, title, detail, symbol, color):
    rect(x, y, w, 66, "#ffffff", "#cbd5e1")
    icon(x + 12, y + 17, symbol, color)
    text(x + 56, y + 28, title, 17, 750)
    text(x + 56, y + 49, detail, 13, 500, MUTED)


def arrow(route, color):
    parts.append(f'<path d="{route}" fill="none" stroke="{color}" stroke-width="2" '
                 f'stroke-linejoin="round" marker-end="url(#{color[1:]})"/>')


def badge(x, y, number, color):
    parts.append(f'<circle cx="{x}" cy="{y}" r="11" fill="{color}"/>')
    text(x, y + 4.2, str(number), 12, 750, "#ffffff", "middle")


def draw():
    rect(1, 1, 1198, 668, "#ffffff", "#cbd5e1", 14)
    text(600, 41, "AWS Lab Audit 아키텍처", 27, 800, anchor="middle")
    text(600, 67, "AWS 리소스 조회부터 로컬 보고서 비교까지", 16, 500, MUTED, "middle")

    rect(24, 90, 502, 411, "#f8fafc", "#64748b")
    rect(574, 90, 602, 411, "#fffcf8", "#64748b")
    text(43, 118, "로컬 · 사용자 터미널", 18, 750)
    text(593, 118, "AWS 계정", 18, 750)
    text(1155, 118, "지정한 리전 · 읽기 전용 API", 13, 600, MUTED, "end")

    node(44, 145, 460, "aws-lab-audit scan", "AWS 프로필 · 리전 · Project 태그", "terminal", BLUE)
    node(596, 145, 558, "AWS STS", "GetCallerIdentity로 현재 계정 확인", "identity", PURPLE)

    rect(596, 236, 558, 245, "#fff4e7", "#daa26c")
    text(614, 264, "Amazon EC2 · Describe API", 17, 750, ORANGE)
    node(614, 282, 252, "EBS 볼륨", "DescribeVolumes", "volume", ORANGE)
    node(884, 282, 252, "Elastic IP", "DescribeAddresses", "ip", ORANGE)
    node(614, 365, 252, "NAT 게이트웨이", "DescribeNatGateways", "nat", ORANGE)
    node(884, 365, 252, "EBS 스냅샷", "DescribeSnapshots", "snapshot", ORANGE)
    text(614, 459, "DescribeImages로 AMI 연결 확인 · 스냅샷과 AMI는 내 계정 소유만 조회", 13, 600, MUTED)

    node(44, 276, 460, "리소스 판정", "Project 값 일치 확인 · Keep=true · 상태와 연결 정보", "filter", TEAL)
    node(44, 404, 206, "JSON 보고서", "before.json · after.json", "report", TEAL)
    node(313, 404, 191, "compare", "같은 범위 · 같은 버전", "compare", PURPLE)

    arrow("M506 174H592", PURPLE)
    badge(550, 174, 1, PURPLE)
    arrow("M506 200H550V252H592", BLUE)
    badge(550, 226, 2, BLUE)
    arrow("M594 309H508", TEAL)
    badge(550, 309, 3, TEAL)
    arrow("M147 345V400", TEAL)
    badge(147, 372, 4, TEAL)
    arrow("M252 437H309", PURPLE)
    badge(280, 437, 5, PURPLE)

    rect(24, 519, 1152, 127, "#f8fafc", "#cbd5e1")
    text(43, 546, "번호로 보는 연결", 17, 750)
    legends = [
        (43, 575, 1, PURPLE, "scan이 STS로 현재 AWS 계정을 확인"),
        (603, 575, 2, BLUE, "boto3가 EC2 Describe API로 리소스와 AMI 정보를 조회"),
        (43, 602, 3, TEAL, "CLI에서 Project 태그와 연결 상태 등을 확인해 판정"),
        (603, 602, 4, TEAL, "정리 전후 각 scan 결과를 별도의 JSON으로 저장"),
        (43, 629, 5, PURPLE, "compare가 두 JSON을 읽어 변경 사항을 터미널에 출력"),
    ]
    for x, y, number, color, label in legends:
        badge(x + 11, y - 5, number, color)
        text(x + 30, y, label, 14, 500, MUTED)

    markers = "".join(
        f'<marker id="{color[1:]}" viewBox="0 0 10 10" refX="9" refY="5" '
        f'markerWidth="7" markerHeight="7" orient="auto">'
        f'<path d="M0 0 10 5 0 10z" fill="{color}"/></marker>'
        for color in (BLUE, TEAL, PURPLE)
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
        f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title description">\n'
        '<title id="title">AWS Lab Audit 아키텍처</title>\n'
        '<desc id="description">로컬 scan이 AWS STS에서 계정을 확인하고 EC2에서 리소스를 조회한다. '
        'CLI가 응답을 판정해 정리 전후 JSON 파일 두 개를 저장하고 compare가 로컬에서 두 파일을 비교한다.</desc>\n'
        f'<defs>{markers}</defs>\n'
        '<g font-family="Apple SD Gothic Neo, Noto Sans KR, Malgun Gothic, sans-serif">\n'
        + "\n".join(parts)
        + "\n</g>\n</svg>\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--svg-only", action="store_true")
    args = parser.parse_args()
    docs = Path(__file__).resolve().parent
    svg = draw()
    (docs / "architecture.svg").write_text(svg, encoding="utf-8")
    if args.svg_only:
        return

    chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    with TemporaryDirectory() as directory:
        html = Path(directory) / "architecture.html"
        html.write_text(
            '<!doctype html><meta charset="utf-8">'
            '<style>html,body{margin:0}svg{display:block}</style>' + svg,
            encoding="utf-8",
        )
        subprocess.run([
            chrome, "--headless", "--disable-gpu", "--hide-scrollbars",
            f"--user-data-dir={Path(directory) / 'chrome'}", "--force-device-scale-factor=2",
            f"--window-size={WIDTH},{HEIGHT}", f"--screenshot={docs / 'architecture.png'}",
            html.as_uri(),
        ], check=True, capture_output=True)


if __name__ == "__main__":
    main()
