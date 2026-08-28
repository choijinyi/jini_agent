#!/usr/bin/env python3
"""Twee → 단일 HTML 플레이어 빌더.

retro-multiverse 워크플로우가 생성한 Twee 파일(부분집합)을 브라우저에서 바로
플레이할 수 있는 자기완결 HTML 하나로 컴파일한다. 의존성은 파이썬 표준
라이브러리뿐이다.

지원하는 Twee 부분집합:
  - 패시지 헤더:  :: 이름 [태그] {"position":"x,y"}
  - 특수 패시지:  StoryTitle, StoryData(JSON, "start" 사용)
  - 링크:        [[이름]] · [[텍스트->이름]] · [[이름<-텍스트]] · [[텍스트|이름]]
  - 서식:        **굵게**, *기울임*, 빈 줄 = 문단, 인라인 HTML 통과

사용:
  python3 build_html.py story.twee -o story.html
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

PASSAGE_RE = re.compile(r"^::[ \t]*(.+?)[ \t]*$")
LINK_RE = re.compile(r"\[\[(.+?)\]\]")


def parse_twee(text):
    """Twee 원문을 {이름: 본문} dict와 (제목, 시작 패시지)로 파싱한다."""
    passages = {}
    name = None
    buf = []

    def flush():
        if name is not None:
            passages[name] = "\n".join(buf).strip("\n")

    for line in text.splitlines():
        m = PASSAGE_RE.match(line)
        if m and line.startswith("::"):
            flush()
            header = m.group(1)
            # 태그 [..] 와 메타데이터 {..} 는 이름에서 떼어낸다
            header = re.sub(r"\{.*\}\s*$", "", header)
            header = re.sub(r"\[.*\]\s*$", "", header)
            name = header.strip()
            buf = []
        elif name is not None:
            buf.append(line)
    flush()

    title = passages.pop("StoryTitle", "").strip() or "Interactive Retrospective"
    start = None
    data_raw = passages.pop("StoryData", None)
    if data_raw:
        try:
            start = json.loads(data_raw).get("start")
        except json.JSONDecodeError:
            print("경고: StoryData 가 올바른 JSON이 아니라 무시한다.", file=sys.stderr)
    if not start or start not in passages:
        start = next(iter(passages), None)
    return passages, title, start


def parse_link(inner):
    """링크 내부 표기 4종을 (표시 텍스트, 대상 이름)으로 정규화한다."""
    if "->" in inner:
        text, target = inner.split("->", 1)
    elif "<-" in inner:
        target, text = inner.split("<-", 1)
    elif "|" in inner:
        text, target = inner.split("|", 1)
    else:
        text = target = inner
    return text.strip(), target.strip()


def compile_passages(passages):
    """각 패시지를 {html, links[]} 로 컴파일한다. 링크는 본문에서 분리해 버튼으로 만든다."""
    compiled = {}
    for name, body in passages.items():
        links = []

        def take_link(m):
            text, target = parse_link(m.group(1))
            links.append({"text": text, "target": target})
            return ""

        rest = LINK_RE.sub(take_link, body)

        paragraphs = []
        for block in re.split(r"\n\s*\n", rest):
            block = block.strip()
            if not block:
                continue
            block = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", block)
            block = re.sub(r"(?<!\*)\*([^*\n]+)\*(?!\*)", r"<em>\1</em>", block)
            paragraphs.append("<p>" + block.replace("\n", "<br>") + "</p>")

        compiled[name] = {"html": "".join(paragraphs), "links": links}

    # 끊어진 링크 경고
    for name, p in compiled.items():
        for link in p["links"]:
            if link["target"] not in compiled:
                print(f"경고: '{name}' 의 링크 대상 '{link['target']}' 패시지가 없다.", file=sys.stderr)
    return compiled


TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
  :root {
    --bg: #0b0e1a; --panel: #141a2e; --ink: #e8e9f0; --dim: #8a90ad;
    --accent: #7aa7ff; --signal: #ffd166;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; min-height: 100vh; background: var(--bg); color: var(--ink);
    font-family: "Pretendard", "Apple SD Gothic Neo", "Noto Sans KR", sans-serif;
    background-image:
      radial-gradient(1px 1px at 20% 30%, #ffffff88 0, transparent 40%),
      radial-gradient(1px 1px at 70% 10%, #ffffff55 0, transparent 40%),
      radial-gradient(1.5px 1.5px at 85% 60%, #ffffff66 0, transparent 40%),
      radial-gradient(1px 1px at 40% 80%, #ffffff44 0, transparent 40%),
      radial-gradient(1px 1px at 10% 65%, #ffffff55 0, transparent 40%);
  }
  main { max-width: 680px; margin: 0 auto; padding: 48px 20px 80px; }
  header { display: flex; justify-content: space-between; align-items: baseline;
           gap: 12px; margin-bottom: 28px; flex-wrap: wrap; }
  h1 { font-size: 1.2rem; margin: 0; letter-spacing: .02em; color: var(--dim); font-weight: 600; }
  #hud { font-size: .8rem; color: var(--dim); }
  #passage {
    background: var(--panel); border: 1px solid #232b4a; border-radius: 14px;
    padding: 28px 30px; line-height: 1.75; font-size: 1.02rem;
    box-shadow: 0 8px 40px #00000055; animation: land .35s ease-out;
  }
  @keyframes land { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; } }
  #passage h2 { margin: 0 0 16px; font-size: 1.05rem; color: var(--accent);
                letter-spacing: .04em; }
  #passage p { margin: 0 0 14px; }
  #choices { margin-top: 22px; display: flex; flex-direction: column; gap: 10px; }
  #choices button {
    text-align: left; padding: 12px 16px; border-radius: 10px; cursor: pointer;
    background: #1b2340; color: var(--ink); border: 1px solid #2c3763;
    font: inherit; font-size: .95rem; transition: border-color .15s, transform .15s;
  }
  #choices button:hover { border-color: var(--accent); transform: translateX(3px); }
  .signal { color: var(--signal); font-weight: 600; animation: blink 1.1s steps(2) infinite; }
  @keyframes blink { 50% { opacity: .15; } }
  footer { margin-top: 26px; display: flex; gap: 14px; font-size: .82rem; }
  footer a { color: var(--dim); cursor: pointer; text-decoration: underline dotted; }
  footer a:hover { color: var(--accent); }
</style>
</head>
<body>
<main>
  <header><h1>__TITLE__</h1><div id="hud"></div></header>
  <section id="passage" aria-live="polite"></section>
  <footer>
    <a id="back">← 이전 좌표</a>
    <a id="restart">⟲ 처음 우주로</a>
  </footer>
</main>
<script>
const STORY = __STORY__;
const START = __START__;
let history = [];
const visited = new Set();

function render(name) {
  const p = STORY[name];
  if (!p) return;
  visited.add(name);
  const el = document.getElementById('passage');
  el.style.animation = 'none';
  void el.offsetWidth;
  el.style.animation = '';
  let h = '<h2>' + escapeHtml(name) + '</h2>' + p.html;
  h += '<div id="choices">';
  for (const link of p.links) {
    h += '<button data-target="' + escapeHtml(link.target) + '">' + escapeHtml(link.text) + '</button>';
  }
  h += '</div>';
  el.innerHTML = h;
  for (const b of el.querySelectorAll('#choices button')) {
    b.addEventListener('click', () => {
      history.push(name);
      render(b.dataset.target);
    });
  }
  document.getElementById('hud').textContent =
    '방문한 좌표 ' + visited.size + ' / ' + Object.keys(STORY).length;
}

function escapeHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}

document.getElementById('back').addEventListener('click', () => {
  const prev = history.pop();
  if (prev) render(prev);
});
document.getElementById('restart').addEventListener('click', () => {
  history = [];
  render(START);
});
render(START);
</script>
</body>
</html>
"""


def build(twee_path, out_path):
    text = Path(twee_path).read_text(encoding="utf-8")
    passages, title, start = parse_twee(text)
    if not passages or start is None:
        sys.exit("오류: 패시지를 찾지 못했다. ':: 이름' 헤더가 있는 Twee 파일인지 확인하라.")
    compiled = compile_passages(passages)
    page = (
        TEMPLATE.replace("__TITLE__", html.escape(title))
        .replace("__STORY__", json.dumps(compiled, ensure_ascii=False))
        .replace("__START__", json.dumps(start, ensure_ascii=False))
    )
    Path(out_path).write_text(page, encoding="utf-8")
    print(f"완료: {out_path} (패시지 {len(compiled)}개, 시작: {start})")


def main():
    ap = argparse.ArgumentParser(description="Twee → 단일 HTML 플레이어")
    ap.add_argument("twee", help="입력 .twee 파일")
    ap.add_argument("-o", "--out", help="출력 .html 경로 (기본: 입력명.html)")
    args = ap.parse_args()
    out = args.out or str(Path(args.twee).with_suffix(".html"))
    build(args.twee, out)


if __name__ == "__main__":
    main()
