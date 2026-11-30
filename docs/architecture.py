"""Generate docs/architecture.svg and render docs/architecture.png.

Run from the repository root: python3 docs/architecture.py
Rendering uses headless Chrome and loads the Pretendard web font.
"""
import subprocess
import tempfile
from html import escape
from pathlib import Path

W, H = 1720, 1360
FONT = "'Pretendard', 'Apple SD Gothic Neo', sans-serif"
INK, SUB, LINE = "#16233b", "#43506a", "#d3dbe8"
out = []
warnings = []


def width(text, size):
    return sum(1.0 if ord(c) > 0x1100 else 0.56 for c in text) * size


def t(x, y, text, size=14, weight=500, color=SUB, anchor="start", limit=None, mono=False):
    if limit and width(text, size) > limit:
        warnings.append(f"overflow {width(text, size):.0f}>{limit}: {text}")
    fam = "'JetBrains Mono', ui-monospace, Menlo, monospace" if mono else FONT
    out.append(f'<text x="{x}" y="{y}" font-family="{fam}" font-size="{size}" '
               f'font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{escape(text)}</text>')


def r(x, y, w, h, fill="#fff", stroke=LINE, rx=10, sw=1, dash=None):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" '
               f'stroke="{stroke}" stroke-width="{sw}"{d}/>')


GLYPHS = {
    "disk": '<ellipse cx="17" cy="11" rx="8" ry="3"/><path d="M9 11v12c0 1.7 3.6 3 8 3s8-1.3 8-3V11"/><path d="M9 17c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "ip": '<path d="M17 27s-7-6.5-7-12a7 7 0 0 1 14 0c0 5.5-7 12-7 12z"/><circle cx="17" cy="15" r="2.6"/>',
    "nat": '<path d="M9 13h15l-4-4M25 21H10l4 4"/>',
    "key": '<circle cx="13" cy="17" r="4.5"/><path d="M17.5 17H26v4M22.5 17v3"/>',
    "badge": '<path d="M17 7l8 3v6c0 5-3.5 8.5-8 10-4.5-1.5-8-5-8-10v-6z"/><path d="M13.5 17l2.5 2.5 4.5-5"/>',
    "user": '<circle cx="17" cy="13" r="4"/><path d="M9.5 26c0-4.2 3.4-7 7.5-7s7.5 2.8 7.5 7"/>',
    "doc": '<path d="M11 7h8l5 5v15H11z"/><path d="M19 7v5h5M14 17h7M14 21h7"/>',
    "term": '<rect x="7.5" y="9" width="19" height="16" rx="2"/><path d="M11.5 15l3 2.5-3 2.5M17 20.5h5"/>',
    "check": '<circle cx="17" cy="17" r="9"/><path d="M13 17.2l2.8 2.8 5.2-5.6"/>',
    "play": '<circle cx="17" cy="17" r="9"/><path d="M15 13v8l6-4z"/>',
    "diff": '<path d="M12 8v18M22 8v18M8.5 12h7M18.5 22h7M22 12v0"/>',
    "broom": '<path d="M22 8l-6 9M11 18h10l2 8H9z"/><path d="M13 22v4M17 22v4"/>',
    "flag": '<path d="M10 27V8M10 9h13l-3 4.5 3 4.5H10"/>',
    "snap": '<rect x="7.5" y="11" width="19" height="14" rx="2.5"/><circle cx="17" cy="18" r="3.6"/><path d="M13 11l1.5-2.5h5L21 11"/>',
    "lock": '<rect x="10" y="15" width="14" height="11" rx="2"/><path d="M13 15v-3a4 4 0 0 1 8 0v3"/>',
}


def icon(x, y, glyph, color, soft=False):
    fill, stroke = ("#eef2f8", "#4a5b78") if soft else (color, "#fff")
    out.append(f'<g transform="translate({x},{y})"><rect width="34" height="34" rx="7" fill="{fill}"'
               f'{" stroke=%s" % chr(34) + "#d3dbe8" + chr(34) if soft else ""}/>'
               f'<g fill="none" stroke="{stroke}" stroke-width="1.8" stroke-linecap="round" '
               f'stroke-linejoin="round">{GLYPHS[glyph]}</g></g>')


def card(x, y, w, h, glyph, color, title, sub, soft=False, sub2=None, mono_sub=False):
    r(x, y, w, h)
    icon(x + 16, y + (h - 34) / 2, glyph, color, soft)
    lim = w - 70
    if sub2:
        t(x + 62, y + h / 2 - 12, title, 17, 700, INK, limit=lim)
        t(x + 62, y + h / 2 + 10, sub, 13, 500, SUB, limit=lim, mono=mono_sub)
        t(x + 62, y + h / 2 + 30, sub2, 13, 500, SUB, limit=lim)
    else:
        t(x + 62, y + h / 2 - 3, title, 17, 700, INK, limit=lim)
        t(x + 62, y + h / 2 + 19, sub, 13, 500, SUB, limit=lim, mono=mono_sub)


def path(d, color, dash=None, arrow=True, sw=1.8):
    da = f' stroke-dasharray="{dash}"' if dash else ""
    mk = f' marker-end="url(#a-{color[1:]})"' if arrow else ""
    out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}"{da}{mk}/>')


BLUE, PURPLE, SLATE, ORANGE, TEAL = "#2f5597", "#6b3fa0", "#5b6b86", "#c2620f", "#13827a"
AWS_ORANGE, AWS_GREEN, AWS_PURPLE, AWS_RED, AWS_PINK = "#ED7100", "#7AA116", "#8C4FFF", "#DD344C", "#E7157B"

# frame
out.append(f'<rect width="{W}" height="{H}" fill="#0d1117"/>')
t(40, 66, "AWS Lab Audit", 36, 700, "#ffffff")
r(40, 108, 1640, 1222, fill="#f5f7fb", stroke="#f5f7fb", rx=0)
t(88, 170, "AWS Lab Audit 동작 구조", 40, 800, "#1b2a44")
t(88, 208, "실습 종료 후 EBS 볼륨 · Elastic IP · NAT 게이트웨이 · EBS 스냅샷을 읽기 전용으로 조회하고, 정리 전후 보고서를 비교하는 Python CLI", 15, 500, SUB)
r(1420, 150, 228, 42, fill="#e6edf8", stroke="#b9c8e3", rx=21)
t(1534, 177, "시드니 · ap-southeast-2", 14, 600, "#2f4a7a", anchor="middle")

# left column
r(88, 320, 192, 150, fill="#e9eef6", stroke=LINE)
t(104, 350, "도구 구성", 17, 700, INK)
for i, line in enumerate(["Python 3.11+ · boto3", "uv · unittest", "GitHub Actions"]):
    t(104, 378 + i * 26, line, 14, 500, SUB, limit=168)
r(88, 528, 192, 92)
icon(104, 557, "term", "", soft=True)
t(150, 568, "사용자", 17, 700, INK)
t(150, 592, "터미널 · CLI", 13, 500, SUB, limit=120)

# AWS cloud
r(300, 244, 1076, 636, fill="#ffffff", stroke="#c9d3e3", rx=16)
out.append('<rect x="320" y="258" width="32" height="32" rx="4" fill="#232f3e"/>')
t(336, 279, "aws", 12, 700, "#ffffff", anchor="middle")
t(364, 282, "AWS Cloud", 20, 700, INK)
t(1356, 282, "계정 1개 · 리전 1개 · Project 태그 1개", 14, 500, SUB, anchor="end")

# panel A: IAM
r(322, 306, 300, 552, fill="#fcf1f3", stroke="#efc9cf", rx=12)
t(342, 340, "IAM · 인증", 18, 700, "#8f1d2c")
card(342, 370, 260, 76, "user", "", "원본 프로필", "default · 위임만 사용", soft=True)
card(342, 494, 260, 92, "key", AWS_RED, "IAM 역할", "aws-lab-audit-readonly", sub2="Describe 권한 5개만", mono_sub=True)
card(342, 634, 260, 76, "badge", AWS_RED, "AWS STS", "GetCallerIdentity")
path("M472 446 V490", PURPLE)
t(482, 474, "AssumeRole", 12, 600, PURPLE)
path("M472 586 V630", PURPLE)
t(482, 614, "계정 번호 확인", 12, 600, PURPLE)
r(342, 742, 260, 92, fill="#fff7f8", stroke="#f0d3d8", rx=10, dash="4 4")
t(358, 770, "생성 시도는 거부됨", 14, 700, "#8f1d2c")
t(358, 794, "UnauthorizedOperation", 13, 500, SUB, mono=True)
t(358, 816, "새 액세스 키를 만들지 않음", 13, 500, SUB, limit=230)

# user -> profile
path("M280 574 H308 V408 H338", BLUE, sw=2)
t(300, 503, "scan", 13, 700, BLUE, anchor="end")

# panel B: targets
r(642, 306, 420, 552, fill="#eaf5f6", stroke="#c6dfe2", rx=12)
t(662, 340, "조회 대상 · Project 태그 범위", 18, 700, "#0f5e66")
t(662, 364, "tag:Project 필터 뒤 태그 값을 정확히 다시 비교", 13, 500, SUB, limit=380)
TARGET_Y = (384, 476, 568, 660)  # card tops; each card is 82 high
card(662, TARGET_Y[0], 380, 82, "disk", AWS_GREEN, "EBS 볼륨", "DescribeVolumes · 모든 페이지", sub2="available · 미연결 → 점검 대상")
card(662, TARGET_Y[1], 380, 82, "ip", AWS_ORANGE, "Elastic IP", "DescribeAddresses", sub2="연결 정보 없음 → 점검 대상")
card(662, TARGET_Y[2], 380, 82, "nat", AWS_PURPLE, "NAT 게이트웨이", "DescribeNatGateways · Filter", sub2="deleted · failed 제외 (요금 없음)")
card(662, TARGET_Y[3], 380, 82, "snap", AWS_GREEN, "EBS 스냅샷", "DescribeSnapshots · 내 소유만", sub2="내 AMI가 사용 → 연결됨")
r(662, 762, 182, 34, fill="#ffffff", stroke="#c6dfe2", rx=17)
t(753, 784, "Keep=true → 유지 예외", 13, 600, "#0f5e66", anchor="middle", limit=170)
r(856, 762, 186, 34, fill="#ffffff", stroke="#c6dfe2", rx=17)
t(949, 784, "조회 실패 → 확인 불가", 13, 600, "#0f5e66", anchor="middle", limit=170)
t(662, 832, "공인 IP 값과 EBS 데이터는 보고서에 넣지 않음", 13, 500, SUB, limit=380)

# role -> targets (read-only describes)
MID = [y + 41 for y in TARGET_Y]
path(f"M602 540 H632 M632 {MID[0]} V{MID[-1]}", BLUE, arrow=False, sw=2)
for y in MID:
    path(f"M632 {y} H658", BLUE, sw=2)

# panel C: verdicts
r(1082, 306, 274, 552, fill="#f2eefb", stroke="#d9d0f0", rx=12)
t(1102, 340, "판정 결과", 18, 700, "#4b2a8a")
rows = [("#e8730c", "점검 대상", "정리 후보 · 요금 발생 가능"),
        ("#3f9b3a", "유지 예외", "Keep=true 태그"),
        ("#2f6fd1", "연결됨", "EBS · EIP · AMI 스냅샷"),
        ("#8a94a6", "상태 확인 필요", "pending · deleting 등")]
for i, (dot, label, desc) in enumerate(rows):
    y = 370 + i * 66
    r(1102, y, 234, 54)
    out.append(f'<circle cx="1120" cy="{y + 27}" r="6" fill="{dot}"/>')
    t(1136, y + 23, label, 15, 700, INK, limit=190)
    t(1136, y + 42, desc, 12.5, 500, SUB, limit=190)
t(1102, 664, "보고서 형식 버전 3", 14, 700, "#4b2a8a")
t(1102, 688, "버전 1 · 2 보고서끼리도 비교 가능", 13, 500, SUB, limit=234)
t(1102, 710, "버전이 다르면 비교 거부", 13, 500, SUB, limit=234)
t(1102, 752, "확인 불가 유형은", 13, 500, SUB)
t(1102, 774, "전후 비교에서 건너뜀", 13, 500, SUB, limit=234)
path(f"M1072 {MID[0]} V{MID[-1]}" + "".join(f" M1042 {y} H1072" for y in MID), SLATE, dash="5 4", arrow=False)
path(f"M1072 {(MID[0] + MID[-1]) // 2} H1098", SLATE, dash="5 4")

# right column: local output
t(1396, 286, "로컬 출력", 18, 700, INK)
card(1396, 330, 270, 76, "doc", "", "JSON 보고서", "계정 · 리전 · Project 포함", soft=True)
card(1396, 424, 270, 76, "flag", "", "종료 코드", "0 완료 · 1 오류 · 2 확인 불가", soft=True)
card(1396, 518, 270, 76, "term", "", "터미널 출력", "상태와 판단 근거 표시", soft=True)
card(1396, 612, 270, 76, "lock", "", "보고서 보호", "기존 파일 덮어쓰지 않음", soft=True)
path("M1356 368 H1392", SLATE, dash="5 4")

# bottom 1: before/after
r(80, 898, 1596, 208, fill="#fffaf5", stroke="#ecd9c6", rx=14)
t(98, 934, "정리 전후 비교 / 같은 계정 · 리전 · Project", 21, 700, "#b4530b")
steps = [(98, 260, "doc", "before.json", "실습 직후 scan"),
         (410, 260, "broom", "실습 정리", "destroy · 수동 삭제"),
         (722, 260, "doc", "after.json", "같은 범위로 다시 scan"),
         (1034, 260, "diff", "compare", "버전 · 범위 일치 검사"),
         (1346, 312, "check", "비교 결과", "사라짐 · 변경 없음 · 새로 조회")]
colors = ["", "#7B42BC", "", "#2f5597", "#3f9b3a"]
for (x, w, g, title, sub), c in zip(steps, colors):
    card(x, 1004, w, 76, g, c, title, sub, soft=not c)
for x in (358, 670, 982, 1294):
    path(f"M{x} 1042 H{x + 48}", ORANGE, dash="6 4")
r(722, 952, 312, 32, fill="#ffffff", stroke="#ecd9c6", rx=16)
t(878, 973, "Keep=true 리소스는 남아 있어야 정상", 13, 600, "#b4530b", anchor="middle", limit=290)

# bottom 2: verification
r(80, 1124, 1596, 152, fill="#f3faf9", stroke="#c8e3df", rx=14)
t(98, 1160, "검증 · 자동 테스트", 21, 700, TEAL)
checks = [(98, 360, "term", "", "모의 테스트", "botocore Stubber · 10개"),
          (488, 360, "flag", AWS_ORANGE, "실계정 검증", "11-28 EBS · EIP · 11-29 NAT"),
          (878, 360, "lock", "", "가린 증거", "docs/evidence · 계정 · ID 가림"),
          (1268, 390, "play", "#24292f", "GitHub Actions", "Python 3.11 · 3.13 · 증거 재현")]
for x, w, g, c, title, sub in checks:
    card(x, 1184, w, 72, g, c, title, sub, soft=not c)
for x in (458, 848, 1238):
    path(f"M{x} 1220 H{x + 26}", TEAL, dash="6 4")

# legend
lx = 88
for color, dash, label in [(BLUE, None, "읽기 전용 조회"), (PURPLE, None, "역할 위임"),
                           (SLATE, "5 4", "판정 흐름"), (ORANGE, "6 4", "정리 전후"), (TEAL, "6 4", "검증")]:
    path(f"M{lx} 1303 H{lx + 34}", color, dash=dash, arrow=False, sw=2.2)
    t(lx + 44, 1308, label, 13, 600, SUB)
    lx += 44 + width(label, 13) + 52
t(1666, 1308, "github.com/yeopjoonhyun/aws-lab-audit", 13, 600, SUB, anchor="end")

markers = "".join(
    f'<marker id="a-{c[1:]}" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" '
    f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{c}"/></marker>'
    for c in (BLUE, PURPLE, SLATE, ORANGE, TEAL))
svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">'
       f'<defs>{markers}</defs>' + "\n".join(out) + "</svg>\n")

docs = Path(__file__).resolve().parent
(docs / "architecture.svg").write_text(svg, encoding="utf-8")
html = Path(tempfile.mkdtemp()) / "render.html"
html.write_text(
    '<!doctype html><meta charset="utf-8"><link rel="stylesheet" '
    'href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.min.css">'
    '<style>html,body{margin:0;background:#0d1117}svg{display:block}</style>' + svg, encoding="utf-8")
subprocess.run([
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "--headless=new",
    "--disable-gpu", "--hide-scrollbars", f"--window-size={W},{H}", "--virtual-time-budget=8000",
    f"--screenshot={docs / 'architecture.png'}", html.as_uri(),
], check=True, capture_output=True)
print("\n".join(warnings) or "no overflow warnings")
