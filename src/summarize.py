"""분야별 이슈 10개 선정 + 요약 + 나레이션 대본 생성. GEMINI_API_KEY가 있으면 Gemini(무료 티어), 없으면 Claude 사용."""
import json, os, re, time, requests
from datetime import datetime
from zoneinfo import ZoneInfo

MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5-5")

PROMPT = """아래는 지금 시점의 분야별 뉴스 헤드라인(언론사 포함)이다.
오늘 날짜는 {today_kr}(한국시간)이다. 날짜를 언급해야 한다면 반드시 이 날짜만 쓰고, 헤드라인 속 다른 날짜나 추측한 날짜는 쓰지 말 것.
{weekend_rule}헤드라인 끝에 '[M/D 발행]'이 붙은 기사는 오늘 나온 기사가 아니다. 그 사건을 쓸 때 '오늘'이라고 쓰지 말고 발행일 기준으로 '어제'(하루 전) 또는 'M월 D일'로 정확히 쓸 것. 표시가 없는 기사는 오늘 발행이다. 증시·환율 기사는 특히 '오늘'이라는 표현을 쓰지 말고 장이 열린 날짜를 밝힐 것.
이번 판은 [{edition}판]이다. 같은 사건을 다룬 기사는 하나로 묶어, 오늘의 핵심 이슈 {n}개를 골라라.
선정 기준(중요도 순): ① 여러 언론사가 동시에 다루는 사건(헤드라인에 같은 사건이 몇 번 나오는지 세어 많을수록 중요) ② 국민 생활·경제·안보에 미치는 영향 범위 ③ 새로운 진전·발표가 있는 사건 ④ 단순 연예·스포츠·가십·홍보성 기사는 제외.
분야는 억지로 균등하게 맞추지 말고 중요도를 우선하되, 한 분야가 {n}개 중 4개를 넘지 않게 하고 가능하면 3개 이상의 분야를 포함할 것.

규칙:
- 오늘 앞선 판에서 이미 다룬 이슈 목록: {covered}
  같은 이슈는 새로운 진전이 있을 때만 다시 고르고(그 경우 제목에 새 진전을 드러낼 것), 그렇지 않으면 다른 이슈를 고를 것.
- 표기 규칙(title·subtitle·summary·narration 모두): 숫자는 한글로 풀어 쓰지 말고 아라비아 숫자로(예: 1.5배, 10조 달러, 2030조, 65세, 16개국), 영어는 한글 음역 대신 원래 영문으로(예: AI, APEC, USTR, SK, S&P500, MS) 쓸 것.
- 헤드라인에 없는 사실·수치를 지어내지 말 것. 불확실하면 쓰지 말 것.
- 헤드라인에 명시되지 않은 인물 이름·직함·기관명·발표 주체는 절대 쓰지 말 것. 헤드라인에 '정부'라고만 되어 있으면 '정부'로만 쓰고 총리·장관·대통령 등을 덧붙이지 말 것. 추정·추측·일반 상식·기억에 의존한 내용은 쓰지 말고, 헤드라인에서 확인되는 사실만 쓸 것.
- 기사 문장을 그대로 베끼지 말고 직접 재작성할 것.
- 각 이슈: category(경제/산업/국제/기술/사회), title(20자 내외), subtitle(핵심 쟁점 한 줄, 40자 내외),
  summary(스레드용 2~3문장, 200자 이내), narration(음성용 구어체이며 반드시 존댓말: 모든 문장을 '~습니다/~입니다/~해요' 체로 끝낼 것. 반말, '~다.' 같은 평어체, '~함/~임' 같은 개조식 종결은 쓰지 말 것. 2~3개 단락으로 나누고 단락 사이는 빈 줄(\\n\\n)로 구분. 단락마다 하나의 포인트: 무슨 일/왜 중요한가/앞으로 볼 점. 전체 4~6문장),
  sources(참고한 언론사 이름 목록),
  refs(이 이슈의 근거가 된 헤드라인 앞 괄호 안 번호 목록. 같은 사건을 다룬 헤드라인만(제목의 수치·사건이 다른 기사는 절대 섞지 말 것) 중요한 것부터 최대 6개, 예: [3, 17, 42]),
  photo_fit("high" 또는 "low". 일반 스톡 사진이 이슈 내용과 직접 맞을 때만 "high": 주식시장·증시, 특정 지역·건물·시설 풍경, 날씨·재난 현장 풍경, 에너지·교통·반도체 같은 산업·기술 장면. 정치·외교·통상 갈등·정부 발표·재판·사건사고·기업 실적·인물·제재 관련이면 "low". 애매하면 반드시 "low". 서울 전경 같은 엉뚱한 사진을 붙이는 것보다 사진을 생략하는 것이 낫다),
  image_keywords(photo_fit이 high일 때만 쓰는 사진 검색어. 이슈 내용과 직접 맞는 사진 검색어 영어 2~3개. 장소·주제를 구체적으로 쓰고 한국 이슈는 "South Korea"/"Seoul"/"Sejong" 등을 붙일 것. 예: 세종 청사 이전이면 ["Sejong city government complex Korea", "Korean government office building"], 증시면 ["stock market chart", "Seoul skyline"]. "government", "parliament", "flag" 같은 포괄 단어만 단독으로 쓰지 말 것(외국 국회·국기 사진이 나옴). 실존 인물·브랜드·로고·국기 금지),
  event_en(모든 이슈에 작성. AI 이미지용으로 이 이슈의 사건 유형을 영어 2~4단어로. 예: hailstorm damage, container port exports, tenant deposit dispute, tunnel truck fire),
  scene(모든 이슈에 작성. 제목의 사건 유형(우박·침수·수출·화재·재판·관세 등)이 그림에서 바로 알아볼 수 있어야 하며 서버실·창고·사무실 같은 일반 배경만으로 끝내지 말 것. AI 이미지 생성용으로, 이 이슈를 상징하는 '사실적인 보도사진 같은 장면'을 영어 1~2문장으로 묘사. 일반적인 장소·사물·상황 위주로 쓰고 사람은 익명(뒷모습·원경)으로만. 한국 국내 이슈는 장면이 대한민국임이 드러나도록 반드시 "in South Korea"를 넣고 등장하는 사람은 "Korean"으로 명시하며 한국의 실제 환경으로 묘사할 것. 단, AI가 한글을 못 그려 깨진 글자가 생기므로 간판·안내판·전광판·현수막·피켓·화면·신문·서류처럼 글자가 들어가기 쉬운 사물이 화면에 나오지 않는 구도로 쓸 것(핵심 사물 클로즈업, 사람 뒷모습, 배경이 흐린 얕은 심도). 역·거리 장면이면 승강장 바닥·열차 옆면·사람들 뒷모습처럼 글자 없는 부분을 중심으로. 해외 이슈는 헤드라인에 나온 해당 지역의 장면으로 묘사할 것. 실존 인물, 특정 기관·기업의 실제 건물, 로고, 간판, 글자, 숫자, 국기는 넣지 말 것. 예: 기준금리 인상이면 "A calculator and a stack of coins on a bank counseling desk, close-up, soft office light", 폭설이면 "Snow-covered city street at dawn with cars driving slowly and pedestrians holding umbrellas")
- intro·outro·narration은 모두 존댓말('~습니다/~입니다/~해요')로만 쓸 것.
- 추가로 intro(오프닝 멘트 1~2문장(“안녕하세요, {edition_name}입니다”로 시작))와 outro(마무리 1문장) 작성.
- 오직 JSON만 출력: {{"intro": "", "outro": "", "issues": [ ... ]}}

헤드라인:
{headlines}
"""

def summarize(news: dict, n: int = 10, edition: str = "아침", edition_name: str = "브리핑", covered=()) -> dict:
    """Groq 무료 분당 토큰 한도(8,000)에 한 번에 안 들어가면 분야를 나눠 여러 번 요청해 합친다(요청 사이는 llm이 한도만큼 기다림)."""
    import llm
    provs = llm._providers()
    cats = sorted(((c, v) for c, v in news.items() if v), key=lambda kv: -len(kv[1]))   # 빈 분야는 요약에 넣지 않는다

    def split(k):   # 헤드라인 수가 비슷하도록 분야를 k묶음으로 나눈다
        gs = [[] for _ in range(k)]; sz = [0] * k
        for cat, items in cats:
            j = sz.index(min(sz)); gs[j].append(cat); sz[j] += len(items)
        return [g for g in gs if g], [z for g, z in zip(gs, sz) if g]
    groups, sizes = split(1)
    if provs and provs[0][0] == "groq":   # 실제로 가장 큰 묶음의 프롬프트가 분당 한도에 들어가는 가장 작은 k를 고른다(12/11 저녁: 평균으로 계산해 60개 묶음이 한도 초과)
        for k in range(1, len(cats) + 1):
            groups, sizes = split(k); nk = len(groups)
            worst = max(len(build_prompt({c: news[c] for c in g}, -(-n // nk) + 1, edition, edition_name, covered)[0]) for g in groups)
            reserve = 450 * (-(-n // nk) + 1) + 600   # 실제 요청이 잡는 응답 공간(_summarize_one의 min_out)
            if worst / llm.CHARS_PER_TOKEN + reserve + 500 <= llm.GROQ_TPM["openai/gpt-oss-120b"]: break
    k = len(groups)
    if k == 1:
        return _summarize_one(news, n, edition, edition_name, covered)
    results, cov = [], list(covered)
    for j, cats in enumerate(groups):
        nj = n // k + (1 if j < n % k else 0)
        part = {c: news[c] for c in news if c in cats}
        print(f"요약 {j + 1}/{k}: 분야 {cats} 헤드라인 {sizes[j]}개 -> 이슈 {nj}개")
        d = _summarize_one(part, nj, edition, edition_name, cov, max_tokens=1200 + 700 * (nj + 1), min_out=450 * (nj + 1) + 600, extra=1)
        cov += [x["title"] for x in d["issues"]]; results.append(d)
    merged = dict(results[0]); merged["issues"] = [x for grp in zip(*[r["issues"] for r in results]) for x in grp] + \
        [x for r in results for x in r["issues"][min(len(q["issues"]) for q in results):]]   # 번갈아 섞고, 남는 것은 뒤에 붙인다
    print(f"요약 합치기: {[len(r['issues']) for r in results]} -> {len(merged['issues'])}개")
    cnt = re.compile(r"(?:\d+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)\s*(?:가지|개)")   # 첫 요약이 쓴 '이슈 다섯 가지' 같은 개수를 실제 개수로 맞춘다
    for key in ("intro", "outro"):
        if isinstance(merged.get(key), str): merged[key] = cnt.sub(f"{len(merged['issues'])}가지", merged[key])
    return merged

def _models(key: str) -> list:
    """사용 가능한 flash 모델 목록(안정판 우선, 최신 우선). GEMINI_MODEL을 직접 지정하면 맨 앞에 둔다."""
    import re
    r = requests.get("https://generativelanguage.googleapis.com/v1beta/models?pageSize=200", headers={"x-goog-api-key": key}, timeout=60)
    r.raise_for_status()
    cands = []
    for m in r.json().get("models", []):
        n = m["name"].split("/")[-1]
        if "generateContent" not in m.get("supportedGenerationMethods", []): continue
        if not n.startswith("gemini-") or "flash" not in n: continue
        if any(x in n for x in ("lite", "image", "tts", "live", "audio", "thinking", "exp", "latest", "omni")): continue
        v = tuple(int(x) for x in re.findall(r"\d+", n.split("flash")[0])) or (0,)
        cands.append((("preview" not in n), v, n))
    names = [c[2] for c in sorted(cands, reverse=True)]
    if os.getenv("GEMINI_MODEL"):
        names.insert(0, os.environ["GEMINI_MODEL"])
    print("Gemini 후보(시도 순서):", names)
    return names

def _gemini_once(prompt: str) -> str:
    key = os.environ["GEMINI_API_KEY"]
    body = {"contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 16000}}
    last = None
    for model in _models(key):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        for attempt in range(3):
            try:
                r = requests.post(url, headers={"x-goog-api-key": key}, json=body, timeout=180)
            except requests.RequestException as e:
                last = f"{model}: {e}"; time.sleep(10); continue
            if r.status_code in (429, 500, 502, 503, 504):
                last = f"{model}: {r.status_code} {r.text[:150]}"; time.sleep(10 * (attempt + 1)); continue
            if r.status_code != 200:
                last = f"{model}: {r.status_code} {r.text[:150]}"; break   # 404/400 등 -> 다른 모델로
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                text = "".join(p.get("text", "") for p in parts)
                if "{" in text:
                    print("Gemini 사용 모델:", model); return text
                last = f"{model}: 빈 응답"
            except Exception as e:
                last = f"{model}: 응답 해석 실패 {e}"
            break
        print("Gemini 실패, 다른 모델 시도:", last)
    raise RuntimeError(f"Gemini 호출 실패: {last}")

def _gemini(prompt: str) -> str:
    """전 모델이 과부하(503)일 수 있어, 전체 후보 순회를 최대 5회 반복한다(회차 사이 90초 대기)."""
    err = None
    for rnd in range(5):
        try:
            return _gemini_once(prompt)
        except RuntimeError as e:
            err = e
            if rnd < 4:
                print(f"Gemini 전체 후보 실패({rnd+1}/5회차) -> 90초 후 재시도"); time.sleep(90)
    raise err

def _claude(prompt: str) -> str:
    import anthropic
    msg = anthropic.Anthropic().messages.create(
        model=MODEL, max_tokens=16000, messages=[{"role": "user", "content": prompt}])
    return "".join(b.text for b in msg.content if b.type == "text")

def build_prompt(news: dict, n: int = 10, edition: str = "아침", edition_name: str = "브리핑", covered=()):
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    lines, flat = [], []
    for cat, items in news.items():
        for it in items:
            flat.append(it)
            lines.append(f"[{cat}] ({len(flat)}) {it['title']}" + (f" [{int(it['pub'][5:7])}/{int(it['pub'][8:])} 발행]" if it.get("pub") and it["pub"] != now.strftime("%Y-%m-%d") else ""))

    today_kr = f"{now.year}년 {now.month}월 {now.day}일"
    wk = "오늘은 주말(장이 열리지 않는 날)이므로 코스피·코스닥·나스닥·다우·S&P·환율·증시 마감·특징주·종목 주가·비트코인 등 가상자산 시세 등 주식·증시·시세 기사는 이슈로 고르지 말고 다른 분야 기사로 채울 것.\n" if now.weekday() >= 5 else ""
    prompt = PROMPT.format(weekend_rule=wk, today_kr=today_kr, n=n, edition=edition, edition_name=edition_name, covered=("; ".join(covered) or "없음"), headlines="\n".join(lines))
    return prompt, flat, now

def _bg(t):
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", t or ""); return {t[i:i + 2] for i in range(len(t) - 1)}

def dedupe(issues, covered):
    """앞선 판(covered 제목)이나 같은 판에서 이미 나온 이슈를 제거한다. 제목 2글자 조각 겹침 비율 0.45 이상이면 같은 이슈로 본다
    (12/10 정오 실측: 중복쌍 0.57~0.92, 서로 다른 이슈 0.21 이하)."""
    seen, out = [_bg(c) for c in covered], []
    for x in issues:
        b = _bg(x.get("title", ""))
        if b and any(a and len(a & b) / min(len(a), len(b)) >= 0.45 for a in seen):
            print("중복 이슈 제거:", x.get("title")); continue
        seen.append(b); out.append(x)
    return out

def _summarize_one(news: dict, n: int, edition: str, edition_name: str, covered=(), max_tokens=16000, min_out=9000, extra=None) -> dict:
    wk = datetime.now(ZoneInfo("Asia/Seoul")).weekday() >= 5
    prompt, flat, now = build_prompt(news, n + ((extra if extra is not None else 3) if (wk or covered) else 0), edition, edition_name, covered)   # 주말 제외분·중복 제거분을 채우려 여유분을 더 받는다
    import llm
    def ok(text):
        d = llm.json_obj(text); iss = d.get("issues") or []
        if now.weekday() >= 5:   # 프롬프트를 어긴 주식 이슈는 게시 전에 제거
            from fetch_news import STOCK
            kept = [x for x in iss if not STOCK.search(f"{x.get('title','')} {x.get('summary','')} {x.get('narration','')}")]
            if len(kept) < len(iss): print(f"주말: 주식·증시 이슈 {len(iss) - len(kept)}개 제거")
            d["issues"] = iss = kept[:n]
        d["issues"] = iss = dedupe(iss, covered)[:n]   # 앞선 판·같은 판 중복 제거 후 n개로 자른다
        bad = 0   # 존댓말 검사: 고칠 수 있는 평어는 고치고, 못 고친 문장이 남으면 다음 모델로 재생성
        for k in ("intro", "outro"):
            if k in d: d[k], b = polite_fix(d[k]); bad += b
        for k in ("intro", "outro"):
            if k in d: d[k] = fix_titles(d[k])
        for x in iss:
            for k in ("title", "summary", "narration"): x[k] = fix_titles(x.get(k, ""))
            x["narration"], b = polite_fix(x.get("narration", "")); bad += b
        if bad: print(f"존댓말이 아닌 문장 {bad}개를 고치지 못함 -> 다음 모델로"); return None
        good = [x for x in iss if str(x.get("title", "")).strip() and str(x.get("summary", "")).strip() and str(x.get("narration", "")).strip()]
        print(f"이슈 {len(iss)}개 중 제목·요약·나레이션이 모두 있는 것 {len(good)}개")
        if len(good) < max(1, int(n * 0.8)) or not str(d.get("intro", "")).strip(): return None   # 빈·부족한 결과는 게시하지 않고 다음 모델로
        return d
    if llm.available():
        data, tag = llm.generate(prompt, ok, label="브리핑", max_tokens=max_tokens, log_chars=1500, min_out=min_out)
    else:   # 무료 경로(Cloudflare·Groq·Gemini) 키가 전혀 없을 때만 기존 방식
        text = _claude(prompt).strip(); data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    for x in data.get("issues", []):   # 웹페이지 '자세한 기사'용 원문 링크(article.py)
        refs = [int(r) for r in (x.get("refs") or []) if str(r).strip().isdigit() and 1 <= int(r) <= len(flat)]
        x["links"] = [flat[r - 1]["link"] for r in refs if flat[r - 1].get("link")]
    return _fix_dates(data, now)

_HG = 0xAC00
def _to_polite(w):
    """'…다'로 끝나는 평어 어절 w를 합쇼체로 바꾼다(했다→했습니다, 한다→합니다, 이다→입니다, 크다→큽니다). 바꿀 수 없으면 None."""
    c = w[-2:-1]
    if not c or not ("가" <= c <= "힣"): return None
    o = ord(c) - _HG; fin = o % 28; base = w[:-2]
    if fin == 0: return base + chr(ord(c) + 17) + "니다"          # 크다→큽니다, 이다→입니다 (받침 ㅂ=17)
    if fin == 4: return base + ("습니다" if c == "는" else chr(ord(c) - 4 + 17) + "니다")   # 한다→합니다, 먹는다→먹습니다
    if fin == 8: return base + chr(ord(c) - 8 + 17) + "니다"      # 길다→깁니다 (ㄹ 탈락)
    return base + c + "습니다"                                       # 했다·있다·좋다·없다→…습니다

_POLITE_END = ("니다", "요", "까", "죠", "네요", "세요", "시오")
_SENT = re.compile(r"[^\n]+?(?:[.!?]+(?=\s|$)|$)")   # 숫자 속 마침표(6.5%)에서는 문장을 끊지 않는다
_QUOTE = re.compile(r"[\"“‘'][^\"”’']*[\"”’']")

def polite_fix(text):
    """존댓말이 아닌 문장 종결을 고친다. (고친 글, 못 고친 문장 수) — 따옴표 안 인용문은 건드리지 않는다."""
    if not isinstance(text, str): return text, 0
    quotes = []
    masked = _QUOTE.sub(lambda m: quotes.append(m.group(0)) or f"\x00{len(quotes)-1}\x00", text)
    bad = 0
    def one(m):
        nonlocal bad
        sent = m.group(0); core = sent.rstrip(".!? ")
        if not core or core.endswith(_POLITE_END) or "\x00" in core[-3:] or not re.search("[가-힣]$", core): return sent
        w = core.split()[-1] if core.split() else core
        if w.endswith("다"):
            f = _to_polite(w)
            if f: return sent[: len(core) - len(w)] + f + sent[len(core):]
        bad += 1; print("  존댓말 아님(자동 수정 불가):", core[-40:]); return sent
    out = _SENT.sub(one, masked)
    return re.sub(r"\x00(\d+)\x00", lambda m: quotes[int(m.group(1))], out), bad

_TRUMP1 = re.compile(r"전\s*((?:미국\s*)?대통령)\s*((?:도널드\s*)?트럼프)")
_TRUMP2 = re.compile(r"트럼프\s*전\s*대통령")
def fix_titles(t):
    """AI가 현직인 트럼프에게 '전' 직함을 붙이는 반복 오류를 고친다(예: 전 미국 대통령 도널드 트럼프)."""
    return _TRUMP2.sub("트럼프 대통령", _TRUMP1.sub(r"\1 \2", t)) if isinstance(t, str) else t

def opening(intro, now, edition_name):
    """영상 나레이션 오프닝: 첫 문장을 코드에서 고정 문구('안녕하세요, ○○ 브리핑입니다.')로 쓰고, AI 인사 첫 문장은 걸러 나머지만 잇는다."""
    first = f"안녕하세요, {edition_name}입니다."   # 날짜는 바로 뒤 문장(intro)에 이미 나온다
    rest = " ".join(str(intro or "").split())
    m = re.match(r"\s*안녕하세요[^.!?]*[.!?]?\s*", rest)
    if m: rest = rest[m.end():]
    return f"{first} {rest}".strip()

def _fix_dates(data, now):
    """생성 글에 오늘이 아닌 'N월 M일'이 들어가면 오늘 날짜로 바로잡는다."""
    pat = re.compile(r"(\d{1,2})월\s*(\d{1,2})일")
    def fix(t):
        if not isinstance(t, str): return t
        return pat.sub(lambda m: m.group(0) if (int(m.group(1)), int(m.group(2))) == (now.month, now.day) else f"{now.month}월 {now.day}일", t)
    for k in ("intro", "outro"):
        if k in data: data[k] = fix(data[k])
    return data
