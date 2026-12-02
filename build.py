#!/usr/bin/env python3
"""README의 텍스트 섹션을 읽어 데스크톱 OS처럼 보이는 프로필 화면을 만든다.

원리: 화면 하나(창이 하나 열린 바탕화면)를 SVG 한 장으로 그린 뒤 조각으로 자른다.
조각을 <img>로 빈틈없이 이어 붙이고, 아이콘이나 목록 줄 아래의 조각에만 링크를 건다.
독 아이콘을 누르면 그 창이 열린 화면의 페이지로 이동한다.

내용의 원본은 README.md의 "## Now", "## How I work", "## Built", "## Work" 섹션이다.
섹션을 고친 뒤 `python3 build.py`를 실행하면 화면이 다시 만들어진다.

상세 화면: 링크가 없는 항목 아래에 두 칸 들여 쓴 "- " 줄을 달면, 그 항목을 눌렀을 때
그 줄들을 보여 주는 화면이 생긴다. 줄 안에서 **로 감싼 부분은 굵은 글씨로 강조된다. 예:
    - 회사 홈페이지 리뉴얼
      - 기간과 역할
      - 한 일
README에서는 <!-- OS:START --> ~ <!-- OS:END --> 사이만 바꾸고 나머지 글은 건드리지 않는다.

"이 컴퓨터 정보" 창(왼쪽 아래 메뉴 버튼)의 숫자는 stats.json에서 읽는다.
stats.json은 .github/scripts/update-stats.mjs가 만든다.

출력: README.md(바탕화면 블록), os/*.md, assets/os/**, preview/*.html(로컬 확인용, .gitignore 대상)
"""
import hashlib
import html
import json
import math
import pathlib
import re
import shutil
import unicodedata

USER = "ysh038"
ROOT = pathlib.Path(__file__).parent
W, H = 780, 476          # 세로 경계는 모두 28 + 32k 격자 위에 둔다 (아래 tiles()의 주석 참고)
PROFILE = f"https://github.com/{USER}"
REPO = f"{PROFILE}/{USER}"
REPOS_TAB = f"{PROFILE}?tab=repositories"
NOOP = "#os"
HOME = "now"             # 프로필 첫 화면에 열려 있는 창
# 창 순서 = 독 순서. (키, README 섹션 제목, 창 제목)
APPS = [("now", "Now", "Now"), ("how", "How I work", "How I work"), ("built", "Built", "Built"), ("work", "Work", "Work")]
PAGES = {}               # 앱 -> 쪽 수. main()에서 README를 읽은 뒤 채운다
TITLES = {k: t for k, _, t in APPS}
TITLES["about"] = "About"   # 독의 앱이 아니라 왼쪽 아래 메뉴 버튼으로 여는 창
STATS = {}               # stats.json 내용. main()에서 채운다
# "About" 창의 플랫폼별 제품 목록. GitHub가 알려 주지 않는 분류라 여기서 직접 관리한다. (이름, 색, 저장소)
PLATFORMS = [
    ("Web", "#3178c6", ["greenhouse", "create-harness"]),
    ("macOS", "#8250df", ["MACWIN"]),
    ("iOS", "#F05138", ["Tessync"]),
    ("Chrome extension", "#e9a800", ["context-translate"]),
    ("CLI / TUI", "#00ADD8", ["SSH-Desk"]),
    ("Backend library", "#1f883d", ["api-monitor"]),
]
LANG_COLORS = {"Python": "#3572A5", "JavaScript": "#f1e05a", "TypeScript": "#3178c6", "Swift": "#F05138", "Go": "#00ADD8",
               "C#": "#178600", "HTML": "#e34c26", "Java": "#b07219", "Kotlin": "#A97BFF", "Rust": "#dea584", "Shell": "#89e051"}
FONT = "-apple-system, 'Segoe UI', 'Apple SD Gothic Neo', 'Malgun Gothic', 'Noto Sans KR', 'Noto Sans', Helvetica, Arial, sans-serif"
MONO = "ui-monospace, SFMono-Regular, Menlo, Consolas, 'Apple SD Gothic Neo', 'Malgun Gothic', monospace"
E = html.escape

WX0, WX1, WY0, WY1, TB = 100, 640, 60, 444, 92   # 창 영역과 제목 표시줄 아래 경계
LIST_TOP, ROW_H, MAX_ROWS = 124, 64, 5           # 목록 줄: 124부터 64씩, 창 바닥(444)까지 5줄
TEXT_X, TEXT_MAX = WX0 + 24, WX1 - 24
SB = 32                                          # 쪽이 여러 개일 때 창 오른쪽에 두는 스크롤 막대 칸의 폭


def page(state):
    return PROFILE if state == HOME else f"{REPO}/blob/main/os/{state}.md"


# 항목이 한 창에 다 안 들어가면 쪽을 나눈다. 화면 이름은 1쪽이 "built", 2쪽부터 "built-2"이다.
def app_of(state):
    return state.split("-")[0].split("_")[0]


# 항목의 상세 화면 이름은 "work_3"(Work의 3번째 항목)이다.
def detail_of(state):
    return int(state.split("_")[1]) if "_" in state else None


def has_detail(item):
    return bool(item["details"]) and not item["url"]


def page_no(state):
    return int(state.split("-")[1]) if "-" in state else 1


def state_id(app, n):
    return app if n == 1 else f"{app}-{n}"


def visible(state, items):
    n = page_no(state)
    return items[(n - 1) * MAX_ROWS: n * MAX_ROWS]


# ----------------------------- README 읽기 -----------------------------------
def parse_sections(md):
    """'## 제목' 아래의 '- ' 항목을 {제목: [항목]}으로 읽는다."""
    sections, cur = {}, None
    for line in md.splitlines():
        m = re.match(r"##\s+(.*?)\s*$", line)
        if m:
            cur = sections.setdefault(m.group(1), [])
        elif cur is not None and line.startswith("- "):
            cur.append(parse_item(line[2:].strip()))
        elif cur and re.match(r"\s{2,}- ", line):
            cur[-1]["details"].append(line.strip()[2:].strip().replace("`", ""))
    return sections


def parse_item(s):
    """'[**name**](url): 설명 · <sub>날짜</sub> · 🏷 [tag](url)' 또는 평범한 글 한 줄."""
    m = re.match(r"\[(?:\*\*)?(.+?)(?:\*\*)?\]\((.+?)\):\s*(.*)$", s)
    if not m:
        return {"name": s, "url": None, "desc": "", "meta": "", "details": []}
    name, url, rest = m.groups()
    date = re.search(r"<sub>(.*?)</sub>", rest)
    tag = re.search(r"🏷\s*\[(.+?)\]", rest)
    desc = re.split(r"\s*·\s*<sub>", rest)[0].strip()
    meta = " · ".join(x for x in (tag and tag.group(1), date and date.group(1)) if x)
    return {"name": name, "url": url, "desc": desc, "meta": meta, "details": []}


# ----------------------------- 글자 폭 어림과 줄바꿈 ---------------------------
def width_units(s):
    """한글·한자는 1칸, 나머지는 0.56칸으로 어림한다. SVG 안에서는 글자 폭을 잴 수 없기 때문이다."""
    return sum(1.0 if unicodedata.east_asian_width(c) in "WF" else 0.56 for c in s)


def wrap(s, size, max_px, max_lines=2):
    limit = max_px / size
    lines, cur = [], ""
    for word in s.split(" "):
        trial = f"{cur} {word}".strip()
        if width_units(trial) <= limit or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while width_units(last + "…") > limit:
            last = last[:-1]
        lines = lines[: max_lines - 1] + [last.rstrip() + "…"]
    return lines


# ----------------------------- 그리기 ----------------------------------------
STROKE = 'fill="none" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"'
GLYPHS = {
    "now": ("#300a24", f'<path d="M14 18l7 6-7 6" {STROKE}/><path d="M25 31h9" {STROKE}/>'),
    "how": ("#4f6bed", f'<path d="M12 16h24M12 24h24M12 32h24" {STROKE}/><circle cx="19" cy="16" r="3.500" fill="#4f6bed" stroke="#fff" stroke-width="3"/><circle cx="30" cy="24" r="3.500" fill="#4f6bed" stroke="#fff" stroke-width="3"/><circle cx="17" cy="32" r="3.500" fill="#4f6bed" stroke="#fff" stroke-width="3"/>'),
    "built": ("#e9a800", f'<path d="M11 17v17a2 2 0 0 0 2 2h22a2 2 0 0 0 2-2V20a2 2 0 0 0-2-2H24l-3-4h-8a2 2 0 0 0-2 2z" {STROKE}/>'),
    "work": ("#1f883d", f'<rect x="10" y="18" width="28" height="18" rx="3" {STROKE}/><path d="M19 18v-3a2 2 0 0 1 2-2h6a2 2 0 0 1 2 2v3M10 26h28" {STROKE}/>'),
}
DOCK = [(k, 28 + i * 64) for i, (k, _, _) in enumerate(APPS)]   # 앱, 띠의 위쪽 경계 (띠 높이 64)
FOLDER = '<path d="M0 6a3 3 0 0 1 3-3h10l4 5h16a3 3 0 0 1 3 3v19a3 3 0 0 1-3 3H3a3 3 0 0 1-3-3z" fill="#f5b400"/><path d="M0 12h36v18a3 3 0 0 1-3 3H3a3 3 0 0 1-3-3z" fill="#ffcf40"/>'


def text(x, y, s, size=13, fill="#1f2328", weight=400, anchor="start", font=FONT, extra=""):
    return f'<text x="{x}" y="{y}" font-family="{font}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}"{extra}>{E(s)}</text>'


def desktop_base(active):
    s = ['<defs><linearGradient id="wp" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#2c001e"/><stop offset="0.55" stop-color="#77216f"/><stop offset="1" stop-color="#e95420"/></linearGradient>'
         f'<clipPath id="win"><rect x="{WX0}" y="{WY0}" width="{WX1 - WX0}" height="{WY1 - WY0}" rx="10"/></clipPath></defs>']
    s.append(f'<rect width="{W}" height="{H}" fill="url(#wp)"/>')
    s.append(f'<path d="M{W} {H}L420 {H}Q560 340 {W} 310Z" fill="#ffffff" opacity="0.06"/>')
    s.append(f'<path d="M{W} {H}L560 {H}Q650 392 {W} 384Z" fill="#ffffff" opacity="0.07"/>')
    s.append('<circle cx="330" cy="150" r="170" fill="#ffffff" opacity="0.035"/>')
    # 상단 바
    s.append(f'<rect width="{W}" height="28" fill="#131313"/>')
    s.append(text(14, 18, "Activities", 12, "#ffffff", 500))
    s.append(text(W / 2, 18, USER, 12, "#ffffff", 600, "middle"))
    s.append('<g fill="none" stroke="#fff" stroke-width="1.500" stroke-linecap="round"><path d="M716 12q6-5 12 0"/><path d="M719 15.500q3-2.500 6 0"/></g><circle cx="722" cy="19" r="1.200" fill="#fff"/>')
    s.append('<rect x="742" y="9" width="20" height="10" rx="2" fill="none" stroke="#fff" stroke-width="1.200"/><rect x="744" y="11" width="12" height="6" rx="1" fill="#fff"/><rect x="763" y="12" width="2" height="4" fill="#fff"/>')
    # 독
    s.append(f'<rect x="0" y="28" width="64" height="{H - 28}" fill="#131313" opacity="0.78"/>')
    for name, top in DOCK:
        if name == active:
            s.append(f'<rect x="4" y="{top + 4}" width="56" height="56" rx="12" fill="#ffffff" opacity="0.14"/><circle cx="5" cy="{top + 32}" r="2.500" fill="#e95420"/>')
        bg, glyph = GLYPHS[name]
        s.append(f'<g transform="translate(10 {top + 10}) scale({44 / 48})"><rect x="2" y="2" width="44" height="44" rx="11" fill="{bg}"/>{glyph}</g>')
    if active == "about":
        s.append('<rect x="4" y="416" width="56" height="56" rx="12" fill="#ffffff" opacity="0.14"/>')
    for i in range(9):  # 메뉴 버튼
        s.append(f'<circle cx="{22 + (i % 3) * 10}" cy="{434 + (i // 3) * 10}" r="2.600" fill="#ffffff"/>')
    # 바탕화면 아이콘
    s.append(f'<g transform="translate(696 98)">{FOLDER}</g>')
    s.append(text(715, 149, "Repositories", 11, "#000000", 500, "middle", extra=' opacity="0.5"') + text(714, 148, "Repositories", 11, "#ffffff", 500, "middle"))
    return "".join(s)


def window(state, items):
    if state == "desktop":
        return ""
    app, n, total = app_of(state), page_no(state), PAGES.get(app_of(state), 1)
    dark = app == "now"     # Now 창은 터미널처럼 어둡게
    tmax = TEXT_MAX - (SB - 8 if total > 1 else 0)
    c = dict(body="#300a24", name="#8ae234", desc="#e6dfe4", meta="#b9a7b4", line="#4a1c3c", plain="#f2f2f2") if dark else \
        dict(body="#fafafa", name="#0969da", desc="#59636e", meta="#8a8a8a", line="#e6e6e6", plain="#1f2328")
    w = WX1 - WX0
    s = [f'<rect x="{WX0 + 4}" y="{WY0 + 8}" width="{w}" height="{WY1 - WY0}" rx="10" fill="#000" opacity="0.28"/>']
    s.append('<g clip-path="url(#win)">')
    s.append(f'<rect x="{WX0}" y="{WY0}" width="{w}" height="{WY1 - WY0}" fill="{c["body"]}"/>')
    s.append(f'<rect x="{WX0}" y="{WY0}" width="{w}" height="{TB - WY0}" fill="#2b2b2b"/>')
    s.append(text((WX0 + WX1) / 2, WY0 + 21, TITLES[app], 13, "#ffffff", 600, "middle"))
    s.append(f'<circle cx="{WX1 - 24}" cy="{WY0 + 16}" r="9" fill="#e95420"/><path d="M{WX1 - 28} {WY0 + 12}l8 8M{WX1 - 20} {WY0 + 12}l-8 8" stroke="#fff" stroke-width="1.800" stroke-linecap="round"/>')
    if app == "about":
        s.append(about_body())
        s.append("</g>")
        return "".join(s)
    if detail_of(state):
        s.append(detail_body(app, items[detail_of(state) - 1], c))
        s.append("</g>")
        return "".join(s)
    # 제목 표시줄 아래의 안내 줄 (92~124)
    hint = {"now": f"$ ls -t ~/{USER}   # public repos I touched in the last 30 days", "how": "Setting up dev environments for coding agents", "built": "Scratching my own itch", "work": "What I do at work"}[app]
    s.append(text(TEXT_X, 113, hint, 12, c["meta"], 400, "start", MONO if dark else FONT))
    font = MONO if dark else FONT
    for i, it in enumerate(visible(state, items)):
        y = LIST_TOP + i * ROW_H
        s.append(f'<line x1="{TEXT_X}" y1="{y}" x2="{tmax}" y2="{y}" stroke="{c["line"]}"/>')
        if it["url"]:
            s.append(text(TEXT_X, y + 23, it["name"], 14, c["name"], 700, "start", font))
            if it["meta"]:
                s.append(text(tmax, y + 23, it["meta"], 11, c["meta"], 400, "end", font))
            for j, line in enumerate(wrap(it["desc"], 12, tmax - TEXT_X)):
                s.append(text(TEXT_X, y + 41 + j * 15, line, 12, c["desc"]))
        else:
            more = has_detail(it)   # 상세 화면이 있으면 오른쪽에 꺾쇠를 그려 누를 수 있음을 알린다
            for j, line in enumerate(wrap(it["name"], 14, tmax - TEXT_X - (24 if more else 0))):
                s.append(text(TEXT_X, y + 37 + j * 18, line, 14, c["name"] if more else c["plain"], 600 if more else 500))
            if more:
                s.append(f'<path d="M{tmax - 8} {y + 26}l6 6l-6 6" fill="none" stroke="{c["meta"]}" stroke-width="1.800" stroke-linecap="round" stroke-linejoin="round"/>')
    if total > 1:
        # 스크롤 막대: 위아래 버튼(각 32px)과 그 사이의 길. 손잡이 위치로 지금 몇 쪽인지 보여 준다.
        x0, cx = WX1 - SB, WX1 - SB / 2
        top, bottom = LIST_TOP + 32, WY1 - 32
        track = "#ffffff" if dark else "#000000"
        s.append(f'<rect x="{x0}" y="{LIST_TOP}" width="{SB}" height="{WY1 - LIST_TOP}" fill="{track}" opacity="0.06"/>')
        s.append(text(tmax, 113, f"{n} / {total}", 11, c["meta"], 400, "end", font))
        for up in (True, False):
            on = n > 1 if up else n < total
            cy = LIST_TOP + 16 if up else WY1 - 16
            d = f"M{cx - 5} {cy + 3}l5 -6l5 6" if up else f"M{cx - 5} {cy - 3}l5 6l5 -6"
            s.append(f'<path d="{d}" fill="none" stroke="{c["plain"]}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" opacity="{0.9 if on else 0.25}"/>')
        th = (bottom - top) / total
        s.append(f'<rect x="{cx - 4}" y="{top + (n - 1) * th + 2}" width="8" height="{th - 4}" rx="4" fill="{c["plain"]}" opacity="0.45"/>')
    s.append("</g>")
    return "".join(s)


def split_emphasis(s):
    """'가 **나** 다' -> ('가 나 다', 글자마다 강조 여부). 상세 줄에서 **로 감싼 부분이 강조된다."""
    plain, mask, on = [], [], False
    for part in s.split("**"):
        plain.append(part)
        mask += [on] * len(part)
        on = not on
    return "".join(plain), mask


def rich_text(x, y, line, mask, size, fill, strong):
    """강조 구간을 굵고 진한 글씨로 그린다."""
    mask = (mask + [False] * len(line))[:len(line)]
    out, i = [], 0
    while i < len(line):
        j = i
        while j < len(line) and mask[j] == mask[i]:
            j += 1
        seg = E(line[i:j])
        if mask[i]:
            seg = f'<tspan font-weight="700" fill="{strong}">{seg}</tspan>'
        out.append(seg)
        i = j
    return f'<text x="{x}" y="{y}" font-family="{FONT}" font-size="{size}" fill="{fill}" xml:space="preserve">{"".join(out)}</text>'


def detail_body(app, item, c):
    """항목 하나의 상세 화면: 뒤로 가기 줄(92~124), 제목, 설명 줄들."""
    s = [f'<path d="M{TEXT_X + 6} 103l-5 5l5 5" fill="none" stroke="{c["name"]}" stroke-width="1.800" stroke-linecap="round" stroke-linejoin="round"/>']
    s.append(text(TEXT_X + 14, 113, TITLES[app], 12, c["name"], 600))
    s.append(f'<line x1="{TEXT_X}" y1="{LIST_TOP}" x2="{TEXT_MAX}" y2="{LIST_TOP}" stroke="{c["line"]}"/>')
    y = LIST_TOP + 30
    for line in wrap(item["name"], 17, TEXT_MAX - TEXT_X):
        s.append(text(TEXT_X, y, line, 17, c["plain"], 700))
        y += 24
    y += 10
    bottom = WY1 - 16
    for d in item["details"]:
        plain, mask = split_emphasis(d)
        lines = wrap(plain, 13, TEXT_MAX - TEXT_X - 16, max_lines=3)
        if y + (len(lines) - 1) * 20 > bottom:
            print(f'  경고: "{item["name"]}"의 상세 내용이 창에 다 들어가지 않아 뒷부분을 뺐다')
            break
        s.append(f'<circle cx="{TEXT_X + 4}" cy="{y - 4}" r="2.200" fill="{c["meta"]}"/>')
        pos = 0   # wrap()은 낱말 사이 공백에서만 줄을 나누므로, 줄마다 길이 + 공백 1칸씩 전진하면 된다
        for line in lines:
            s.append(rich_text(TEXT_X + 16, y, line, mask[pos:pos + len(line)], 13, c["desc"], c["plain"]))
            pos += len(line) + 1
            y += 20
        y += 8
    return "".join(s)


def about_body():
    """'이 컴퓨터 정보' 창의 본문. 줄 높이 32px로 124부터 쌓는다."""
    s = [text(TEXT_X, 113, "About this computer", 12, "#8a8a8a")]
    year, month = STATS["joined"].split("-")
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    rows = [("User", STATS["login"], False), ("Public repos", str(STATS["publicRepos"]), True), ("Joined", f"{months[int(month) - 1]} {year}", False)]
    for i, (k, v, link) in enumerate(rows):
        y = LIST_TOP + i * 32
        s.append(f'<line x1="{TEXT_X}" y1="{y}" x2="{TEXT_MAX}" y2="{y}" stroke="#e6e6e6"/>')
        s.append(text(TEXT_X, y + 21, k, 13, "#59636e"))
        s.append(text(TEXT_X + 110, y + 21, v, 13, "#0969da" if link else "#1f2328", 600))
        if link:
            s.append(f'<path d="M{TEXT_MAX - 8} {y + 11}l5 5l-5 5" fill="none" stroke="#8a8a8a" stroke-width="1.800" stroke-linecap="round" stroke-linejoin="round"/>')
    y = LIST_TOP + len(rows) * 32
    s.append(f'<line x1="{TEXT_X}" y1="{y}" x2="{TEXT_MAX}" y2="{y}" stroke="#e6e6e6"/>')
    s.append(text(TEXT_X, y + 26, "Platforms", 13, "#59636e"))
    s.append(text(TEXT_MAX, y + 26, "what I have built for", 11, "#8a8a8a", 400, "end"))
    total = sum(len(repos) for _, _, repos in PLATFORMS) or 1
    # 비율 막대
    bx, by, bw = TEXT_X, y + 40, TEXT_MAX - TEXT_X
    s.append(f'<clipPath id="bar"><rect x="{bx}" y="{by}" width="{bw}" height="10" rx="5"/></clipPath><g clip-path="url(#bar)">')
    x = bx
    for _, color, repos in PLATFORMS:
        w = bw * len(repos) / total
        s.append(f'<rect x="{x:.2f}" y="{by}" width="{w + 0.5:.2f}" height="10" fill="{color}"/>')
        x += w
    s.append("</g>")
    # 범례: 플랫폼마다 한 줄, 오른쪽에 비율
    for i, (name, color, repos) in enumerate(PLATFORMS):
        ly = by + 34 + i * 23
        s.append(f'<circle cx="{TEXT_X + 5}" cy="{ly - 4}" r="5" fill="{color}"/>')
        s.append(text(TEXT_X + 18, ly, name, 13, "#1f2328", 500))
        s.append(text(TEXT_MAX, ly, f"{round(len(repos) / total * 100)}%", 12, "#59636e", 400, "end"))
    return "".join(s)


# ----------------------------- 누를 수 있는 영역과 조각 ------------------------
def hotspots(state, items):
    """(x0, y0, x1, y1, 링크, 대체 텍스트). 세로 경계는 반드시 28 + 32k 격자 위에 둔다."""
    hs = [(0, top, 64, top + 64, page(name), TITLES[name]) for name, top in DOCK]
    hs += [(0, 412, 64, 476, page("about"), "About this computer"), (664, 92, 764, 156, REPOS_TAB, "Repositories")]
    if state != "desktop":
        app, n, total = app_of(state), page_no(state), PAGES.get(app_of(state), 1)
        hs.append((WX1 - 48, WY0, WX1, TB, page("desktop"), "Close window"))
        d = detail_of(state)
        if d:   # 상세 화면: 왼쪽 위의 뒤로 가기만 있다. 그 항목이 있던 쪽으로 돌아간다
            hs.append((WX0, TB, WX0 + 160, LIST_TOP, page(state_id(app, (d - 1) // MAX_ROWS + 1)), f"Back to {TITLES[app]}"))
            return hs
        if n > 1:
            hs.append((WX1 - SB, LIST_TOP, WX1, LIST_TOP + 32, page(state_id(app, n - 1)), "Scroll up"))
        if n < total:
            hs.append((WX1 - SB, WY1 - 32, WX1, WY1, page(state_id(app, n + 1)), "Scroll down"))
        if app == "about":   # 둘째 줄 "공개 저장소"만 누를 수 있다
            hs.append((WX0, LIST_TOP + 32, WX1, LIST_TOP + 64, REPOS_TAB, "Repositories"))
        right = WX1 - SB if total > 1 else WX1   # 스크롤 막대 칸은 목록 줄의 링크에서 뺀다
        for i, it in enumerate(visible(state, items)):
            href = it["url"] or (page(f"{app}_{(n - 1) * MAX_ROWS + i + 1}") if has_detail(it) else None)
            if href:
                hs.append((WX0, LIST_TOP + i * ROW_H, right, LIST_TOP + (i + 1) * ROW_H, href, it["name"]))
    return hs


def tiles(state, items):
    """화면을 (y0, y1, [(x0, x1, 링크, 대체 텍스트)]) 줄들로 자른다. 링크가 같은 이웃 조각은 합친다."""
    hs = hotspots(state, items)
    ys = sorted({0, H} | {v for h in hs for v in (h[1], h[3])})
    rows = []
    for ya, yb in zip(ys, ys[1:]):
        live = [h for h in hs if h[1] <= ya and h[3] >= yb]
        xs = sorted({0, W} | {v for h in live for v in (h[0], h[2])})
        cells = []
        for xa, xb in zip(xs, xs[1:]):
            hit = next((h for h in live if h[0] <= xa and h[2] >= xb), None)
            href, alt = (hit[4], hit[5]) if hit else (NOOP, "")
            if cells and cells[-1][2] == href:
                cells[-1] = (cells[-1][0], xb, href, alt)
            else:
                cells.append((xa, xb, href, alt))
        if rows and [c[:3] for c in rows[-1][2]] == [c[:3] for c in cells]:
            rows[-1] = (rows[-1][0], yb, cells)
        else:
            rows.append((ya, yb, cells))
    for ya, yb, _ in rows:
        # 휴대폰에서는 화면이 0.4배쯤으로 줄어든다. 줄이 28px보다 낮으면 줄어든 높이가 <kbd>의
        # 줄 높이(10px) 아래로 내려가 줄 사이에 틈이 생긴다.
        assert yb - ya >= 28, f"{state}: {ya}-{yb} 줄이 너무 낮다"
    return rows


def build_state(state, items):
    inner = desktop_base(app_of(state)) + window(state, items)
    out = ROOT / "assets" / "os" / state
    out.mkdir(parents=True, exist_ok=True)
    rows_out = []
    for r, (ya, yb, cells) in enumerate(tiles(state, items)):
        row = []
        for c, (xa, xb, href, alt) in enumerate(cells):
            w, h = xb - xa, yb - ya
            svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{xa} {ya} {w} {h}" width="{w}" height="{h}">{inner}</svg>\n'
            # 파일 이름에 내용의 해시를 넣는다. 이름이 그대로면 브라우저와 GitHub의 이미지 캐시 때문에
            # 다시 만든 뒤에도 옛 조각과 새 조각이 섞여 보인다.
            name = f"r{r}c{c}-{hashlib.sha1(svg.encode()).hexdigest()[:8]}.svg"
            (out / name).write_text(svg)
            row.append((name, w, href, alt))
        rows_out.append(row)
    return rows_out


def pct(w):
    """조각 폭의 백분율. 소수 6자리에서 올림해야 원래 크기일 때 정확한 픽셀 폭이 되어 이음매가 안 보인다."""
    return f"{math.ceil(w / W * 1e8) / 1e6:.6f}"


def markup(state, rows, asset_prefix, link=lambda href: href, bare=False):
    """조각 사이에 공백이 없는 HTML 한 줄.

    폭을 백분율로 주고 height를 생략해서 좁은 화면에서 모든 조각이 같은 비율로 줄어든다.
    조각을 <kbd> 안에 넣는 이유: GitHub가 <kbd>에 줄 높이 10px를 주기 때문이다. 일반 블록에서는
    글줄 높이 24px 때문에 줄어든 화면에서 줄 사이에 틈이 생긴다. 화면 테두리도 <kbd>가 그려 준다.
    bare=True이면 <kbd> 블록만 돌려준다 (바깥쪽 <div>를 생략한다).
    """
    lines = ["".join(f'<a href="{E(link(href))}"><img src="{asset_prefix}/{state}/{name}" width="{pct(w)}%" align="top" alt="{E(alt)}"></a>'
                     for name, w, href, alt in row) for row in rows]
    inner = f'<kbd>{"<br>".join(lines)}</kbd>'
    if bare:
        return inner
    return f'<div align="center" id="os">{inner}</div>'


PREVIEW_CSS = """
:root{color-scheme:light dark;--bg:#fff;--fg:#1f2328;--muted:#59636e;--border:#d1d9e0;--link:#0969da}
@media(prefers-color-scheme:dark){:root{--bg:#0d1117;--fg:#f0f6fc;--muted:#9198a1;--border:#3d444d;--link:#4493f8}}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 -apple-system,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif}
.note{max-width:928px;margin:16px auto 0;padding:0 24px;color:var(--muted);font-size:13px;box-sizing:border-box}
.markdown-body{max-width:896px;margin:16px auto;padding:24px;border:1px solid var(--border);border-radius:6px;box-sizing:border-box}
a{color:var(--link);text-decoration:none}
img{max-width:100%;height:auto;box-sizing:content-box;border-style:none}
kbd{display:inline-block;padding:4px;font:11px ui-monospace,SFMono-Regular,Menlo,monospace;line-height:10px;vertical-align:middle;background:var(--bg);border:1px solid var(--border);border-radius:6px;box-shadow:inset 0 -1px 0 var(--border)}
"""
OS_BLOCK = re.compile(r"<!-- OS:START -->.*?<!-- OS:END -->", re.S)


def main():
    readme_path = ROOT / "README.md"
    md = readme_path.read_text()
    sections = parse_sections(md)
    items = {k: sections.get(heading, []) for k, heading, _ in APPS}
    items["desktop"] = items["about"] = []
    stats_path = ROOT / "stats.json"
    assert stats_path.exists(), "stats.json이 없다. 먼저 `node .github/scripts/update-stats.mjs`를 실행한다"
    STATS.update(json.loads(stats_path.read_text()))
    for k, heading, _ in APPS:
        assert items[k], f'README에 "## {heading}" 섹션의 항목이 없다'
        PAGES[k] = math.ceil(len(items[k]) / MAX_ROWS)
    # 메인 화면: README에 <details name="os"> 아코디언으로 넣을 화면들
    main_states = [k for k, _, _ in APPS] + ["about"]
    # 보조 화면: os/*.md로 보낼 화면들 (쪽 나누기, 상세 화면, 빈 바탕화면)
    sub_states = [state_id(k, n) for k, _, _ in APPS for n in range(2, PAGES[k] + 1)]
    sub_states += [f"{k}_{i + 1}" for k, _, _ in APPS for i, it in enumerate(items[k]) if has_detail(it)]
    sub_states.append("desktop")
    all_states = main_states + sub_states

    # 메인 화면의 URL 집합: 독 아이콘·닫기 버튼 링크를 바꿀 때 쓴다
    main_pages = {page(s) for s in main_states} | {page("desktop")}

    for d in ("assets/os", "os", "preview"):
        shutil.rmtree(ROOT / d, ignore_errors=True)
    (ROOT / "os").mkdir()
    (ROOT / "preview").mkdir()

    # SVG 조각 만들기
    all_rows = {}
    count = 0
    for state in all_states:
        rows = build_state(state, items[app_of(state)])
        all_rows[state] = rows
        count += sum(len(r) for r in rows)

    # README: 메인 화면들을 <details name="os"> 아코디언으로 조립
    ICONS = {"now": "🖥️", "how": "⚙️", "built": "🏗️", "work": "💼", "about": "ℹ️"}
    parts = []
    for state in main_states:
        rows = all_rows[state]
        open_attr = " open" if state == HOME else ""
        icon, title = ICONS[state], TITLES[state]
        content = markup(state, rows, "assets/os",
                         link=lambda href, _mp=main_pages: NOOP if href in _mp else href,
                         bare=True)
        parts.append(f'<details name="os"{open_attr}>\n<summary>{icon} <b>{title}</b></summary>\n\n{content}\n\n</details>')

    block = "<!-- OS:START -->\n<div align=\"center\" id=\"os\">\n\n" + "\n\n".join(parts) + "\n\n</div>\n<!-- OS:END -->"
    if OS_BLOCK.search(md):
        md = OS_BLOCK.sub(lambda _: block, md)
    else:
        md = f"{block}\n\n<details>\n<summary>Text version</summary>\n\n{md.strip()}\n\n</details>\n"
    readme_path.write_text(md)

    # os/*.md: 보조 화면들 (독 아이콘 → 프로필 페이지로 돌아간다)
    for state in sub_states:
        rows = all_rows[state]
        content = markup(state, rows, "../assets/os",
                         link=lambda href, _mp=main_pages: PROFILE if href in _mp else href)
        back = f'<sub><a href="{PROFILE}">← {USER}</a></sub>\n'
        (ROOT / "os" / f"{state}.md").write_text(content + "\n\n" + back)

    # 로컬 미리보기
    local = {page(s): f"{s}.html" for s in all_states}
    for state in all_states:
        rows = all_rows[state]
        body = markup(state, rows, "../assets/os", lambda href: local.get(href, href))
        (ROOT / "preview" / f"{state}.html").write_text(
            f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>미리보기: {state}</title><style>{PREVIEW_CSS}</style></head>'
            f'<body><p class="note">로컬 미리보기. 화면: {state}</p><article class="markdown-body">{body}</article></body></html>\n')
    print(f"화면 {len(all_states)}개, 조각 {count}개 ({', '.join(all_states)})")


if __name__ == "__main__":
    main()
