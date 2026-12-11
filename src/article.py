"""웹페이지용 '자세한 기사' 만들기.
카드뉴스·영상은 짧은 요약(summary·narration)을 쓰고, 웹페이지는 원문 기사 본문을 읽고 다시 쓴 긴 글(article)을 쓴다.
1) 요약 단계에서 이슈마다 근거 헤드라인 번호(refs)를 받아 Google News 링크(links)를 붙여 둔다.
2) Google News 링크 -> 실제 언론사 주소로 바꾸고, 본문을 trafilatura로 뽑는다(이슈당 최대 3개 언론사).
3) Gemini(무료)에 본문 발췌를 주고 기사체로 다시 쓰게 한다(원문에 있는 사실만, 문장 베끼기 금지).
어느 단계든 실패하면 그 이슈는 article 없이 두고, 웹페이지는 기존 narration을 그대로 보여준다."""
import json, os, re, time, requests, concurrent.futures as cf

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36",
      "Accept-Language": "ko-KR,ko;q=0.9"}
PER_ISSUE = 3        # 이슈당 읽을 원문 수
MAX_CHARS = 2500     # 원문 하나당 넘길 최대 글자 수
BATCH = 5            # Gemini 한 번에 쓸 이슈 수

def decode(link: str) -> str:
    """news.google.com/rss/articles/<id> -> 실제 기사 주소. 실패하면 ''."""
    try:
        gid = link.split("/articles/")[1].split("?")[0]
        h = requests.get(f"https://news.google.com/rss/articles/{gid}", headers=UA, timeout=20).text
        sg = re.search(r'data-n-a-sg="([^"]+)"', h).group(1)
        ts = re.search(r'data-n-a-ts="([^"]+)"', h).group(1)
        inner = json.dumps(["garturlreq", [["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
                                           "X", "X", 1, [1, 1, 1], 1, 1, None, 0, 0, None, 0], gid, int(ts), sg])
        r = requests.post("https://news.google.com/_/DotsSplashUi/data/batchexecute",
                          data={"f.req": json.dumps([[["Fbv4je", inner, None, "generic"]]])},
                          headers={**UA, "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"}, timeout=20)
        m = re.search(r'garturlres\\",\\"(https?://[^\\"]+)', r.text)
        return m.group(1) if m else ""
    except Exception:
        return ""

def body(url: str) -> str:
    """기사 본문(앞부분). 실패하거나 너무 짧으면 ''."""
    try:
        import trafilatura
        r = requests.get(url, headers=UA, timeout=20)
        if r.status_code != 200:
            return ""
        t = trafilatura.extract(r.content, include_comments=False, include_tables=False, favor_precision=True) or ""
        t = re.sub(r"\n{2,}", "\n", t).strip()
        return t[:MAX_CHARS] if len(t) >= 200 else ""
    except Exception:
        return ""

def _texts(x: dict) -> list:
    """이슈 하나의 원문 본문 목록 [(언론사주소, 본문)]."""
    out = []
    for link in (x.get("links") or [])[:PER_ISSUE + 2]:   # 몇 개는 막힐 수 있어 여유 있게 시도
        url = decode(link)
        t = body(url) if url else ""
        if t:
            out.append((url, t))
        if len(out) >= PER_ISSUE:
            break
    return out

PROMPT = """너는 뉴스 브리핑 웹페이지의 기자다. 아래 이슈마다 여러 언론사 기사 본문 발췌가 있다.
이것을 바탕으로 웹페이지에 실을 '자세한 기사'를 이슈별로 써라. 오늘 날짜는 {today_kr}(한국시간)이다.

규칙:
- 분량: 원문이 충분하면 5~7단락, 700~1,100자. 원문이 적으면 그만큼 짧게(억지로 늘리지 말 것). 단락 사이는 빈 줄(\\n\\n).
- 구성: ① 무슨 일이 있었나(핵심 사실) ② 구체적인 내용·수치 ③ 배경·경위 ④ 쟁점·반응 ⑤ 앞으로의 일정·전망. 원문에 없는 항목은 건너뛸 것.
- 원문 발췌에 있는 사실·수치·인물·기관만 쓸 것. 원문에 없는 내용, 추측, 일반 상식으로 채우기 금지. 언론사끼리 내용이 다르면 공통된 내용만 쓰거나 '~라는 보도도 있다'로 구분.
- 원문 문장을 그대로 베끼지 말고 직접 다시 쓸 것(인용부호 속 발언은 짧게만 인용 가능).
- 문체: '~했습니다', '~입니다' 합니다체. 첫 단락은 제목·부제와 같은 말을 반복하지 말고 바로 핵심 사실로 시작.
- 표기: 숫자는 아라비아 숫자(예: 1.5배, 10조 달러, 65세), 영어는 원래 영문(예: AI, APEC, SK).
- 날짜는 원문에 있는 날짜만 쓰고, '오늘·어제' 같은 상대 표현보다 원문의 날짜를 우선할 것.
- 제목·부제가 말하는 핵심 사실(수치 포함)이 원문 발췌에 없으면 그 이슈는 쓰지 말고 "article": "", "covers": false 로 낼 것(다른 기사 내용으로 제목과 다른 글을 쓰지 말 것).
- 오직 JSON만 출력: {{"articles": [{{"no": 이슈번호, "covers": true, "article": "본문"}}]}}

이슈:
{items}
"""

def _write(batch: list, today_kr: str) -> dict:
    from summarize import _gemini_once, _claude
    blocks = []
    for no, x, texts in batch:
        src = "\n\n".join(f"[원문 {k}] {t}" for k, (_, t) in enumerate(texts, 1))
        blocks.append(f"### 이슈 {no}\n제목: {x['title']}\n부제: {x.get('subtitle', '')}\n{src}")
    prompt = PROMPT.format(today_kr=today_kr, items="\n\n".join(blocks))
    text = (_gemini_once(prompt) if os.getenv("GEMINI_API_KEY") else _claude(prompt)).strip()
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    return {int(a["no"]): str(a.get("article", "")).strip() for a in data.get("articles", []) if a.get("article") and a.get("covers", True) is not False}

def title_matches(x: dict, article: str) -> bool:
    """제목의 퍼센트 수치(예: 44%)가 본문에 없으면 제목과 다른 기사로 본다."""
    pct = re.findall(r"\d+(?:\.\d+)?\s*%", x.get("title", ""))
    body = article.replace(" ", "")
    return all(p.replace(" ", "") in body for p in pct)

def enrich(issues: list) -> int:
    """issues에 article(긴 기사)을 채운다. 채운 개수를 돌려준다."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    today_kr = f"{now.year}년 {now.month}월 {now.day}일"
    t0 = time.time()
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        got = list(ex.map(lambda x: _texts(x), issues))
    have = [(i, x, t) for i, (x, t) in enumerate(zip(issues, got), 1) if t]
    print(f"원문 본문 확보: {len(have)}/{len(issues)}개 이슈, 원문 {sum(len(t) for t in got)}건 ({int(time.time() - t0)}초)")
    done = 0
    for k in range(0, len(have), BATCH):
        part = have[k:k + BATCH]
        try:
            res = _write(part, today_kr)
        except Exception as e:
            print("자세한 기사 작성 실패(요약으로 대체):", str(e)[:200]); continue
        for no, x, texts in part:
            a = res.get(no, "")
            if len(a) >= 200 and not title_matches(x, a):
                print(f"이슈 {no} 제목 수치가 본문에 없어 자세한 기사 제외(요약 사용): {x['title']}"); continue
            if len(a) >= 200:
                x["article"] = a
                x["article_urls"] = [u for u, _ in texts]
                x["_src"] = "\n".join(t for _, t in texts)   # verify.check가 쓰고 지운다
                done += 1
    print(f"자세한 기사 {done}/{len(issues)}개 작성")
    return done
