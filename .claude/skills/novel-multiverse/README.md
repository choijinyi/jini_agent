# novel-multiverse — 평행우주 인터랙티브 소설 집필 스킬

IDE 터미널에서 Claude CLI(Claude Code)를 열어 **분기형 인터랙티브 소설**을
기획부터 인쇄용 책까지 만드는 스킬이다. 핵심 설계는 두 가지다.

- **평행우주 분기** — 선택의 순간마다 이야기가 갈라진다. 독자는 선택지를
  누르며 여러 갈래의 우주를 여행하고, 갈래마다 다른 결말에 닿는다.
- **쓰기 전에 질문하는 AI** — AI가 곧바로 초안을 쏟아내는 대신, 장르·문체·
  인물·분기 철학이 확정될 때까지 인터뷰어처럼 먼저 묻는다. 답은 작가에게서
  나오고, AI는 그것을 구조와 문장으로 만든다.

## 사용법 — IDE에서

이 저장소를 IDE로 열고 터미널에서 `claude`를 실행하면 프로젝트 스킬로 자동
인식된다(`.claude/skills/novel-multiverse/`). 그 뒤에는 자연어로 부르면 된다:

```
> 우주 등대지기가 나오는 인터랙티브 소설 쓰고 싶어
> 이어서 써줘
> 2장 분기 하나 더 만들어줘
```

명시적으로 부르려면 대화에서 "novel-multiverse 스킬로"라고 말하면 된다.

**다른 폴더에서도 쓰려면** 개인 스킬로 복사한다 — 어느 프로젝트에서든 인식된다:

```bash
mkdir -p ~/.claude/skills
cp -r .claude/skills/novel-multiverse ~/.claude/skills/
```

## 무엇을 하는가

1. **기획 인터뷰** — 곧바로 쓰지 않는다. 장르·문체·주인공·분기 철학·금지선이
   확정될 때까지 라운드당 2~3개씩 질문한다(최대 3라운드).
2. **바이블·아웃라인** — `novel/bible.md`(설정 원장)와 `novel/outline.md`(분기
   지도)를 만들고 승인받는다. 이 파일들이 세션 간 기억이라, 내일 다시 `claude`를
   열어도 이어 쓸 수 있다.
3. **장면 집필** — `novel/story.twee`에 장 단위로 쓰고 피드백을 받는다. 바이블과
   모순되는 전개는 지어내지 않고 묻는다.
4. **빌드** — 장이 끝날 때마다 단일 HTML로 컴파일해 브라우저에서 바로
   플레이하며 검수한다. 끊어진 링크는 빌더가 경고로 잡아준다.

```bash
python3 .claude/skills/novel-multiverse/scripts/build_html.py novel/story.twee -o novel/build/story.html
```

5. **책으로 출판** — 내장 출판기가 표지·속표지·목차·장 간지·본문을 조판해
   **인쇄용 PDF**를 직접 만든다. 분기를 살린 **게임북**(절마다 번호,
   "N번으로" 안내)과 정본 루트 하나를 고른 **선형 소설** 두 모드,
   판형 3종(A5/신국판/B6)을 지원한다. PDF 변환은 컴퓨터에 이미 있는
   Chrome/Edge를 자동으로 찾아 쓰고(weasyprint가 있으면 쪽번호까지),
   둘 다 없으면 브라우저 인쇄용 HTML을 만들어 준다.

```bash
python3 .claude/skills/novel-multiverse/scripts/publish_book.py \
  novel/story.twee -o novel/build/책.pdf --author "저자 이름"
```

## 구성

```
.claude/skills/novel-multiverse/
├── SKILL.md                 # 워크플로우 본문 — Claude가 따르는 절차와 규칙
├── scripts/
│   ├── build_html.py        # Twee → 단일 HTML 플레이어 컴파일러 (표준 라이브러리만)
│   └── publish_book.py      # Twee → 인쇄용 책 PDF 출판기 (게임북/정본, 판형·표지·목차·간지)
└── templates/
    ├── example.twee         # 구조 예시 — 1장 + 분기 2개 + 결말 2개짜리 미니 소설
    └── bible.md             # 스토리 바이블 빈 양식
```

예시를 바로 빌드해보려면:

```bash
python3 .claude/skills/novel-multiverse/scripts/build_html.py \
  .claude/skills/novel-multiverse/templates/example.twee -o /tmp/example.html
```

생성된 `.twee`는 [Twine](https://twinery.org)에 Import → Twee 로 불러오면 분기
그래프를 시각적으로 볼 수 있다.

## 라이선스

MIT. Twine/Twee는 별도 프로젝트다(GPL-3.0, https://github.com/klembot/twinejs) —
이 스킬은 Twine 코드를 포함하지 않고 Twee 텍스트 형식만 생성한다.
