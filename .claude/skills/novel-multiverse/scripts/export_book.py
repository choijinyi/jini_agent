#!/usr/bin/env python3
"""Twee 소설 → BOOK(bookwriter) 원고 내보내기.

novel-multiverse로 쓴 인터랙티브 소설(story.twee)을 SANGUKMA/BOOK 메타
템플릿의 집필부 원고 형식(`bookwriter/manuscripts/<책>/NN-chapter.md` +
`book.json`)으로 변환한다. 이후는 BOOK 파이프라인(/book-handoff →
/book-build)이 인쇄용 PDF까지 이어받는다.

두 가지 모드:
  --mode gamebook   분기를 유지한 게임북. 패시지마다 번호를 붙이고 선택지를
                    "N번으로 가시오" 형태로 바꾼다. (기본값)
  --mode route      정본 루트 하나를 골라 선형 소설로 만든다. 루트 파일
                    (--route, 패시지 이름을 한 줄에 하나씩)이 필요하다.

장 구분: 패시지 명명 규약을 따른다 — `1-1 소등`처럼 앞의 숫자가 장 번호,
`엔딩-귀환`처럼 `엔딩-` 접두는 마지막 장으로 묶인다. 접두가 없는 패시지는
직전 장에 붙는다.

사용:
  python3 export_book.py novel/story.twee -o <BOOK저장소>/bookwriter/manuscripts/내소설
  python3 export_book.py novel/story.twee -o out/내소설 --mode route --route route.txt
"""

import argparse
import json
import re
import sys
from pathlib import Path

from build_html import LINK_RE, parse_link, parse_twee


SIGNAL_RE = re.compile(r'<span class="signal">(.*?)</span>', re.S)


def print_ready(text):
    """화면용 표기를 인쇄용으로 바꾼다. 깜빡이는 신호는 굵은 글씨가 된다."""
    return SIGNAL_RE.sub(r"**\1**", text)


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
            _, target = parse_link(m.group(1))
            queue.append(target)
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


def gamebook_section(name, body, numbers):
    """패시지 하나를 게임북 절로 변환한다. 링크는 선택지 목록으로 바꾼다."""
    choices = []

    def take(m):
        text, target = parse_link(m.group(1))
        if target in numbers:
            choices.append(f"- {text} → **{numbers[target]}번**으로")
        return ""

    prose = LINK_RE.sub(take, body).strip()
    out = f"## {numbers[name]}. {name}\n\n{prose}\n"
    if choices:
        out += "\n**선택**\n\n" + "\n".join(choices) + "\n"
    return out


def linear_section(body):
    """루트 모드: 링크 표기를 걷어내고 산문만 남긴다."""
    lines = []
    for line in body.splitlines():
        stripped = LINK_RE.sub("", line).strip()
        if LINK_RE.search(line) and not stripped:
            continue  # 선택지만 있던 줄은 통째로 버린다
        lines.append(LINK_RE.sub("", line))
    return "\n".join(lines).strip()


def export(twee_path, out_dir, mode, route_path):
    passages, title, start = parse_twee(Path(twee_path).read_text(encoding="utf-8"))
    if not passages or start is None:
        sys.exit("오류: 패시지를 찾지 못했다. ':: 이름' 헤더가 있는 Twee 파일인지 확인하라.")

    if mode == "route":
        if not route_path:
            sys.exit("오류: --mode route 에는 --route <파일> 이 필요하다.")
        order = [l.strip() for l in Path(route_path).read_text(encoding="utf-8").splitlines() if l.strip()]
        missing = [n for n in order if n not in passages]
        if missing:
            sys.exit(f"오류: 루트에 없는 패시지: {', '.join(missing)}")
    else:
        order = order_passages(passages, start)

    numbers = {name: i + 1 for i, name in enumerate(order)}
    chapters = group_chapters(order)

    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for i, (ch_title, names) in enumerate(chapters, start=1):
        fname = f"{i:02d}-chapter.md"
        sections = []
        for name in names:
            body = print_ready(passages[name])
            if mode == "gamebook":
                sections.append(gamebook_section(name, body, numbers))
            else:
                sections.append(linear_section(body))
        text = f"# {ch_title}\n\n" + "\n\n".join(s for s in sections if s.strip()) + "\n"
        (out / fname).write_text(text, encoding="utf-8")
        manifest.append({"file": fname, "role": "body", "title": ch_title})

    book = {
        "title": title,
        "subtitle": "",
        "authors": [],
        "lang": "ko",
        "template": "typst-classic",
        "outputs": ["pdf"],
        "chapters": manifest,
    }
    (out / "book.json").write_text(json.dumps(book, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"완료: {out} — 장 {len(chapters)}개, 패시지 {len(order)}개, 모드 {mode}")
    print("다음 단계 (BOOK 저장소에서): /book-handoff → /book-build")


def main():
    ap = argparse.ArgumentParser(description="Twee → BOOK(bookwriter) 원고 내보내기")
    ap.add_argument("twee", help="입력 .twee 파일")
    ap.add_argument("-o", "--out", required=True, help="출력 폴더 (예: BOOK/bookwriter/manuscripts/내소설)")
    ap.add_argument("--mode", choices=["gamebook", "route"], default="gamebook")
    ap.add_argument("--route", help="route 모드: 패시지 이름을 한 줄에 하나씩 적은 파일")
    args = ap.parse_args()
    export(args.twee, args.out, args.mode, args.route)


if __name__ == "__main__":
    main()
