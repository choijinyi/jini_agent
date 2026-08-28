#!/usr/bin/env python3
"""Twee 소설 → 인쇄용 책 PDF 출판기 (자기완결).

novel-multiverse로 쓴 소설(story.twee)을 표지·속표지·목차·장 간지·본문을
갖춘 인쇄용 책으로 조판하고 PDF로 뽑는다. 외부 파이프라인 없이 이 스크립트
하나로 끝난다. 의존성은 파이썬 표준 라이브러리뿐이고, PDF 변환은 컴퓨터에
있는 Chrome/Edge/Chromium(헤드리스 인쇄)을 자동으로 찾아 쓴다.

두 가지 책 형태:
  --mode gamebook   분기를 유지한 게임북. 절마다 번호가 붙고 선택지는
                    "N번으로" 안내가 된다. (기본값)
  --mode route      정본 루트 하나를 골라 선형 소설로 만든다.
                    루트 파일(--route, 패시지 이름을 한 줄에 하나씩) 필요.

PDF 엔진 (--engine auto 기본):
  1. weasyprint 가 설치돼 있으면 사용 — 본문에 쪽번호가 찍힌다.
  2. 아니면 Chrome/Edge/Chromium 헤드리스 인쇄 — 쪽번호 없이 조판된다.
  3. 둘 다 없으면 인쇄용 HTML만 만들고, 브라우저에서 인쇄(Ctrl+P)로
     PDF 저장하는 방법을 안내한다. (--engine html 로 강제 가능)

사용:
  python3 publish_book.py novel/story.twee -o novel/build/책.pdf --author "이름"
  python3 publish_book.py novel/story.twee -o 책.pdf --mode route --route novel/route.txt
"""

import argparse
import html as html_mod
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from build_html import LINK_RE, parse_link, parse_twee

SIGNAL_RE = re.compile(r'<span class="signal">(.*?)</span>', re.S)

SIZES = {"a5": ("148mm", "210mm"), "sinkuk": ("152mm", "225mm"), "b6": ("128mm", "188mm")}


# ---------- 구조 만들기 ----------

def chapter_key(name):
    """패시지 이름에서 장 식별자를 뽑는다. '1-1 소등'→'1', '엔딩-귀환'→'엔딩'."""
    if name.startswith("엔딩"):
        return "엔딩"
    m = re.match(r"^(\d+)\s*-", name)
    return m.group(1) if m else None


def order_passages(passages, start):
    """시작 패시지부터 너비 우선으로 읽기 순서를 정하고, 미도달 패시지는 뒤에 붙인다."""
    order, seen, queue = [], set(), [start]
    while queue:
        name = queue.pop(0)
        if name in seen or name not in passages:
            continue
        seen.add(name)
        order.append(name)
        for m in LINK_RE.finditer(passages[name]):
            queue.append(parse_link(m.group(1))[1])
    order += [n for n in passages if n not in seen]
    return order


def group_chapters(order):
    """읽기 순서를 장 단위로 묶는다. 반환: [(장 제목, [패시지 이름들])]."""
    chapters, current_key = [], None
    for name in order:
        key = chapter_key(name) or current_key or "1"
        if key != current_key:
            title = "엔딩" if key == "엔딩" else f"{key}장"
            chapters.append((title, []))
            current_key = key
        chapters[-1][1].append(name)
    return chapters


# ---------- 본문 렌더 ----------

def prose_html(text):
    """산문을 문단 HTML로. 신호 표기는 강조로, **굵게**/*기울임* 지원."""
    text = SIGNAL_RE.sub(r'<strong class="sig">\1</strong>', text)
    paragraphs = []
    for block in re.split(r"\n\s*\n", text):
        block = block.strip()
        if not block:
            continue
        block = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", block)
        block = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", block)
        paragraphs.append("<p>" + block.replace("\n", "<br>") + "</p>")
    return "".join(paragraphs)


def gamebook_section(name, body, numbers):
    choices = []

    def take(m):
        text, target = parse_link(m.group(1))
        if target in numbers:
            choices.append(f"<li>{html_mod.escape(text)} <span class='goto'>▸ {numbers[target]}번으로</span></li>")
        return ""

    prose = LINK_RE.sub(take, body).strip()
    out = f"<div class='sec'><h3><span class='no'>{numbers[name]}</span> {html_mod.escape(name)}</h3>{prose_html(prose)}"
    if choices:
        out += "<ul class='choices'>" + "".join(choices) + "</ul>"
    return out + "</div>"


def linear_section(body):
    lines = []
    for line in body.splitlines():
        if LINK_RE.search(line) and not LINK_RE.sub("", line).strip():
            continue
        lines.append(LINK_RE.sub("", line))
    text = "\n".join(lines).strip()
    return f"<div class='sec'>{prose_html(text)}</div>" if text else ""


# ---------- 책 HTML ----------

CSS = """
  @page { size: __W__ __H__; margin: 17mm 15mm 19mm; }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: "Noto Serif KR", "Noto Serif CJK KR", "Nanum Myeongjo",
         "Batang", "AppleMyungjo", "Apple SD Gothic Neo", serif;
         font-size: 10.5pt; line-height: 1.9; color: #1a1a1a; }
  .sheet { page-break-after: always; }
  /* 표지 */
  .cover { background: #16213e; color: #f4f1e8; text-align: center;
           padding: 34% 8% 12%; min-height: 90vh;
           -webkit-print-color-adjust: exact; print-color-adjust: exact; }
  .cover .series { font-size: 9pt; letter-spacing: .5em; opacity: .75; }
  .cover h1 { font-size: 26pt; line-height: 1.4; margin: 14mm 0 6mm; font-weight: 700; }
  .cover .author { font-size: 11pt; letter-spacing: .25em; }
  .cover img { max-width: 100%; }
  /* 속표지 */
  .titlepage { text-align: center; padding-top: 38%; }
  .titlepage h1 { font-size: 18pt; font-weight: 700; margin: 0 0 4mm; }
  .titlepage .author { font-size: 10.5pt; letter-spacing: .2em; }
  /* 목차 */
  .toc h2, .part-title h2 { font-size: 13pt; letter-spacing: .3em; }
  .toc { padding-top: 12%; }
  .toc ol { list-style: none; padding: 0; margin-top: 10mm; }
  .toc li { padding: 2.2mm 0; border-bottom: .3pt dotted #999; font-size: 10.5pt; }
  /* 장 간지 */
  .part-title { text-align: center; padding-top: 34%; }
  .part-title .no { font-size: 34pt; color: #16213e; font-weight: 700; display: block; }
  .part-title .divider { width: 12mm; height: .6pt; background: #1a1a1a; margin: 6mm auto; }
  .part-title h2 { font-size: 14pt; font-weight: 700; letter-spacing: .1em; }
  /* 본문 */
  .body-ch p { margin: 0; text-indent: 1em; }
  .body-ch p + p { margin-top: .2em; }
  .sec { margin-bottom: 7mm; }
  .sec h3 { font-size: 11pt; margin: 0 0 3mm; border-bottom: .4pt solid #1a1a1a; padding-bottom: 1.5mm; }
  .sec h3 .no { display: inline-block; min-width: 7mm; font-weight: 700; }
  .choices { list-style: none; margin: 4mm 0 0; padding: 3mm 4mm; border: .5pt solid #1a1a1a; }
  .choices li { padding: .8mm 0; text-indent: 0; }
  .choices .goto { font-weight: 700; white-space: nowrap; }
  .sig { letter-spacing: .06em; }
  .colophon { padding-top: 70%; font-size: 8.5pt; color: #555; text-align: center; }
"""

WEASY_EXTRA = """
  @page { @bottom-center { content: counter(page); font-size: 8.5pt; color: #555; } }
  @page :first { @bottom-center { content: none; } }
"""


def book_html(title, author, chapters_html, toc_items, size, cover_img, extra_css=""):
    w, h = SIZES[size]
    cover_inner = (
        f"<img src='{html_mod.escape(cover_img)}' alt=''>" if cover_img
        else f"<div class='series'>PARALLEL&nbsp;FICTION</div><h1>{html_mod.escape(title)}</h1>"
             f"<div class='author'>{html_mod.escape(author)}</div>"
    )
    toc = "".join(f"<li>{html_mod.escape(t)}</li>" for t in toc_items)
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="utf-8"><title>{html_mod.escape(title)}</title>
<style>{CSS.replace('__W__', w).replace('__H__', h)}{extra_css}</style></head>
<body>
<section class="sheet cover">{cover_inner}</section>
<section class="sheet titlepage"><h1>{html_mod.escape(title)}</h1><div class="author">{html_mod.escape(author)}</div></section>
<section class="sheet toc"><h2>차례</h2><ol>{toc}</ol></section>
{chapters_html}
<section class="colophon">{html_mod.escape(title)}<br>novel-multiverse 워크플로우로 집필·조판</section>
</body></html>"""


# ---------- PDF 엔진 ----------

CHROME_CANDIDATES = [
    "google-chrome", "chrome", "chromium", "chromium-browser", "msedge", "microsoft-edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
]


def find_chrome(explicit=None):
    for c in ([explicit] if explicit else []) + [os.environ.get("CHROME_PATH")] + CHROME_CANDIDATES:
        if not c:
            continue
        path = shutil.which(c) or (c if Path(c).exists() else None)
        if path:
            return path
    return None


def pdf_via_weasyprint(html_text, out_pdf):
    from weasyprint import HTML  # noqa: 선택 의존성 — auto 엔진에서 시도만 한다
    HTML(string=html_text, base_url=str(Path.cwd())).write_pdf(str(out_pdf))


def pdf_via_chrome(chrome, html_path, out_pdf):
    cmd = [chrome, "--headless=new", "--disable-gpu", "--no-sandbox",
           "--no-pdf-header-footer", f"--print-to-pdf={out_pdf}", Path(html_path).resolve().as_uri()]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0 or not Path(out_pdf).exists():
        raise RuntimeError(f"Chrome 인쇄 실패: {r.stderr.strip()[:500]}")


# ---------- 메인 ----------

def publish(args):
    passages, title, start = parse_twee(Path(args.twee).read_text(encoding="utf-8"))
    if not passages or start is None:
        sys.exit("오류: 패시지를 찾지 못했다. ':: 이름' 헤더가 있는 Twee 파일인지 확인하라.")
    title = args.title or title

    if args.mode == "route":
        if not args.route:
            sys.exit("오류: --mode route 에는 --route <파일> 이 필요하다.")
        order = [l.strip() for l in Path(args.route).read_text(encoding="utf-8").splitlines() if l.strip()]
        missing = [n for n in order if n not in passages]
        if missing:
            sys.exit(f"오류: 루트에 없는 패시지: {', '.join(missing)}")
    else:
        order = order_passages(passages, start)

    numbers = {name: i + 1 for i, name in enumerate(order)}
    chapters = group_chapters(order)

    toc_items, chapters_html = [], []
    for ch_title, names in chapters:
        toc_items.append(ch_title)
        no = re.sub(r"\D", "", ch_title) or "✦"
        chapters_html.append(
            f"<section class='sheet part-title'><span class='no'>{no}</span>"
            f"<div class='divider'></div><h2>{html_mod.escape(ch_title)}</h2></section>"
        )
        body = []
        for name in names:
            if args.mode == "gamebook":
                body.append(gamebook_section(name, passages[name], numbers))
            else:
                body.append(linear_section(passages[name]))
        chapters_html.append(f"<section class='sheet body-ch'>{''.join(b for b in body if b)}</section>")

    page = book_html(title, args.author, "".join(chapters_html), toc_items, args.size, args.cover)

    out_pdf = Path(args.out)
    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    html_path = out_pdf.with_suffix(".print.html")

    engine = args.engine
    if engine in ("auto", "weasyprint"):
        try:
            pdf_via_weasyprint(book_html(title, args.author, "".join(chapters_html),
                                         toc_items, args.size, args.cover, WEASY_EXTRA), out_pdf)
            html_path.write_text(page, encoding="utf-8")
            print(f"완료: {out_pdf} (weasyprint, 쪽번호 포함) · 장 {len(chapters)}개 · 모드 {args.mode}")
            return
        except ImportError:
            if engine == "weasyprint":
                sys.exit("오류: weasyprint 가 설치돼 있지 않다. pip install weasyprint")
        except Exception as e:
            if engine == "weasyprint":
                sys.exit(f"오류: weasyprint 실패 — {e}")

    html_path.write_text(page, encoding="utf-8")
    if engine in ("auto", "chrome"):
        chrome = find_chrome(args.chrome)
        if chrome:
            pdf_via_chrome(chrome, html_path, out_pdf)
            print(f"완료: {out_pdf} (Chrome 인쇄) · 장 {len(chapters)}개 · 모드 {args.mode}")
            print(f"인쇄용 HTML 사본: {html_path}")
            return
        if engine == "chrome":
            sys.exit("오류: Chrome/Edge/Chromium 을 찾지 못했다. --chrome <경로> 로 지정하라.")

    print(f"인쇄용 HTML 생성: {html_path}")
    print("PDF 엔진을 찾지 못했다. 브라우저로 이 파일을 열고 인쇄(Ctrl+P) → 'PDF로 저장'을 누르면 된다.")
    print("(용지 크기는 인쇄 대화상자에서 '기본값'이 아닌 문서 크기를 따르도록 배율 100%로 둔다)")


def main():
    ap = argparse.ArgumentParser(description="Twee 소설 → 인쇄용 책 PDF")
    ap.add_argument("twee", help="입력 .twee 파일")
    ap.add_argument("-o", "--out", required=True, help="출력 PDF 경로")
    ap.add_argument("--mode", choices=["gamebook", "route"], default="gamebook")
    ap.add_argument("--route", help="route 모드: 패시지 이름을 한 줄에 하나씩 적은 파일")
    ap.add_argument("--title", help="책 제목 (기본: StoryTitle)")
    ap.add_argument("--author", default="", help="저자 이름")
    ap.add_argument("--size", choices=sorted(SIZES), default="a5", help="판형 (기본 a5)")
    ap.add_argument("--cover", help="표지 이미지 파일 (없으면 타이포 표지 자동 생성)")
    ap.add_argument("--engine", choices=["auto", "weasyprint", "chrome", "html"], default="auto")
    ap.add_argument("--chrome", help="Chrome/Edge 실행 파일 경로 직접 지정")
    publish(ap.parse_args())


if __name__ == "__main__":
    main()
