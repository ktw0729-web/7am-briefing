"""아침 8시 '오늘의 경제뉴스·관련 종목' 카드 (Threads 독립 게시). 경제 뉴스만 따로 수집한다.
- 기사 언급 종목: 근거 헤드라인에 이름이 실제로 나온 것만(상장 여부 검증 실패 시 상장 표기 없이 제외)
- 관련 종목: 산업·밸류체인 연결 근거(basis)가 있고, 국내 상장 여부가 검증된 종목만(분야당 최대 3개)
검증 순서: 네이버 금융 자동완성(이름 정확 일치) -> 실패 시 data/stocks.json(수동 확인 목록). 둘 다 아니면 버린다."""
import json, os, re, time, urllib.parse
from datetime import datetime
from zoneinfo import ZoneInfo
import feedparser, requests

BASE = "https://news.google.com/rss"
QUERIES = ["경제", "코스피 증시", "미국 증시 뉴욕증시", "반도체", "자동차 수출", "전력 전력기기", "조선 수주", "철도 건설 SOC",
           "유통 소비", "화장품 수출", "AI 통신 플랫폼", "바이오 제약", "배터리 에너지 정유", "금리 환율 물가"]
EXCLUDE = ["조선일보", "Chosun"]
WEEK = "월화수목금토일"
UA = {"User-Agent": "Mozilla/5.0"}

def fetch(per=14):
    seen, out = set(), []
    urls = [f"{BASE}/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko"] + \
           [f"{BASE}/search?q={urllib.parse.quote(q)}+when:1d&hl=ko&gl=KR&ceid=KR:ko" for q in QUERIES]
    for u in urls:
        try:
            es = feedparser.parse(u).entries
        except Exception as e:
            print("피드 실패:", u, e); continue
        n = 0
        for e in es:
            src = getattr(e, "source", {}).get("title", "")
            if any(b in src or b in e.title.rsplit(" - ", 1)[-1] for b in EXCLUDE):
                continue   # 조선일보 제외(사용자 요청)
            key = re.sub(r"\W", "", e.title.rsplit(" - ", 1)[0])[:30]
            if key in seen: continue
            seen.add(key); out.append({"title": e.title.rsplit(" - ", 1)[0], "source": src}); n += 1
            if n >= per: break
    print(f"경제 헤드라인 {len(out)}건 수집")
    return out

PROMPT = """아래는 오늘({today_kr}) 한국 경제 관련 뉴스 헤드라인이다. 오늘의 경제뉴스 {m}개 분야를 골라 표에 넣을 내용을 만들어라(이 중 {n}개만 쓰이므로 중요도 순으로 나열).
- 분야는 서로 겹치지 않게 {m}개(예: 철도 인프라, 반도체 공장, 반도체 소재, 전력기기, 자동차, AI, 유통, 화장품 수출, 미국 증시, 조선, 바이오, 에너지 등). 여러 언론이 다루는 중요한 소식이 있는 분야를 우선한다. 단순 홍보·가십은 제외.
- headline: 그 분야의 핵심 사실 한 줄(32자 이내, 짧을수록 좋음). 헤드라인에 있는 사실·수치만 쓸 것. 추정·전망·일반 상식·기억에 의존한 내용 금지. 헤드라인의 날짜·수치를 바꾸지 말 것.
- refs: 근거 헤드라인 번호 목록(1~4개).
- mentioned: 근거 헤드라인에 이름이 글자 그대로 나온 기업 목록. 각 항목 {{"name":"기업명","kind":"상장|해외|비상장"}}. kind: 국내 코스피·코스닥 상장사면 "상장", 외국 기업·해외 상장이면 "해외", 국내 비상장이면 "비상장". 헤드라인에 없는 기업은 절대 넣지 말 것(최대 3개). 없으면 [].
- related: 이 소식과 산업·밸류체인상 연결이 분명한 국내 상장 기업 2~3개. 각 항목 {{"name":"정식 종목명","basis":"연결 근거 한 문장(어떤 제품·사업이 이 소식과 어떻게 이어지는지)"}}. 연결 근거를 구체적으로 쓸 수 없으면 넣지 말고, 2개를 채우지 못하면 있는 만큼만(없으면 []). 국내 코스피·코스닥에 실제로 상장된 종목의 정확한 이름만. 기사의 구체적 사실(해당 기업이 그 제품을 만들거나 공급하거나 판매하는 등)과 직접 이어질 때만 넣고, 다른 나라 시장 통계처럼 간접적이면 넣지 말 것. 환율·금리·물가·부동산 정책·지수·정부 정책처럼 특정 산업이 아닌 거시·제도 소식은 related를 반드시 []로 둘 것(특정 기업·산업의 사업과 직접 이어질 때만 넣는다). 확실하지 않으면 넣지 말 것. 매수·매도·목표가·전망 표현 금지.
- 표기: 숫자는 아라비아 숫자, 영어는 원문 그대로.
- 오직 JSON만 출력: {{"rows":[{{"sector":"","headline":"","refs":[],"mentioned":[],"related":[]}}]}}

헤드라인:
{lines}
"""

_cache = {}
def _naver_has(name):
    """네이버 금융 자동완성에 같은 이름의 종목이 있으면 (코드, 시장) 반환, 없으면 None, 조회 불가면 'ERR'."""
    try:
        r = requests.get("https://ac.stock.naver.com/ac", params={"q": name, "target": "stock"}, headers=UA, timeout=15)
        for it in r.json().get("items", []):
            if it.get("name", "").replace(" ", "").upper() == name.replace(" ", "").upper() and it.get("nationCode", "KOR") == "KOR":
                return (it.get("code", ""), it.get("typeName") or it.get("market") or "")
        return None
    except Exception as e:
        print("네이버 자동완성 조회 불가:", name, str(e)[:80]); return "ERR"

def verified(name, curated):
    """국내 상장 종목으로 검증되면 True."""
    if name in _cache: return _cache[name]
    ok = False
    res = _naver_has(name)
    if res == "ERR":
        ok = name in curated                     # 조회 자체가 안 될 때만 수동 확인 목록을 쓴다
    else:
        ok = bool(res)
    _cache[name] = ok
    print(("검증 통과: " if ok else "검증 실패: ") + name, res if res != "ERR" else "(조회 불가->수동목록)")
    return ok

def selftest():
    """종목 검증기가 실제로 동작하는지(존재하는 이름은 통과, 없는 이름은 거부) 실행 때마다 로그로 남긴다."""
    print("검증기 점검: 삼성전자 ->", _naver_has("삼성전자"), "| 가나다라전자 ->", _naver_has("가나다라전자"), "| 엔비디아 ->", _naver_has("엔비디아"))

def build(headlines, n=10):
    selftest()
    from summarize import _gemini
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    lines = "\n".join(f"({i}) {h['title']} - {h['source']}" for i, h in enumerate(headlines, 1))
    text = _gemini(PROMPT.format(today_kr=f"{now.year}년 {now.month}월 {now.day}일", n=n, m=n + 3, lines=lines)).strip()
    rows = json.loads(text[text.find("{"): text.rfind("}") + 1])["rows"]
    curated = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "stocks.json"), encoding="utf-8")).items() if not k.startswith("_")}
    out, srcs = [], []
    for r in rows:
        refs = [int(x) for x in r.get("refs", []) if str(x).isdigit() and 1 <= int(x) <= len(headlines)]
        text_ref = " ".join(headlines[i - 1]["title"] for i in refs)
        norm = lambda s: s.replace(" ", "").upper()
        ment, seen = [], set()
        for m in r.get("mentioned", [])[:3]:
            nm, kind = m.get("name", "").strip(), m.get("kind", "")
            if not nm or norm(nm) not in norm(text_ref) or nm in seen: continue   # 헤드라인에 실제로 없으면 제외
            res = _naver_has(nm)   # 모델의 상장/해외/비상장 분류는 믿지 않고 직접 조회한 결과로 표기를 정한다
            if res and res != "ERR": label = nm                                   # 국내 상장 확인됨
            elif res is None and kind == "해외": label = f"{nm}(해외)"             # 국내에 없고 모델이 해외로 분류
            elif res is None and kind == "비상장": print("비상장 기업은 종목이 아니므로 제외:", nm); continue   # 이름 표기 차이로 상장사를 비상장으로 오표기할 위험이 있어 표시하지 않음
            elif res == "ERR" and kind == "상장" and nm in curated: label = nm    # 조회 불가 시 수동 확인 목록만
            else: print("기사 언급 종목 검증 불가, 제외:", nm, kind); continue
            ment.append(label); seen.add(nm)
        rel = []
        for m in r.get("related", []):
            nm, basis = m.get("name", "").strip(), m.get("basis", "").strip()
            if not nm or len(basis) < 8 or nm in seen or nm in [x[0] for x in rel]: continue   # 근거 없는 것, 기사 언급과 중복은 제외
            if not verified(nm, curated): print("관련 종목 검증 실패, 제외:", nm); continue
            rel.append((nm, basis))
        rel = rel[:3]
        for i in refs:
            s = headlines[i - 1]["source"]
            if s and s not in srcs: srcs.append(s)
        out.append({"sector": r["sector"], "headline": r["headline"], "mentioned": ment,
                    "related": [x[0] for x in rel], "basis": {x[0]: x[1] for x in rel}, "refs": refs})
    with_stock = [r for r in out if r["mentioned"] or r["related"]]   # 종목 정보가 있는 분야를 우선(없는 분야는 부족할 때만 채움)
    rest = [r for r in out if r not in with_stock]
    out = (with_stock + rest)[:n]
    return {"rows": out, "sources": srcs}

def render(path, rows, now=None):
    from PIL import ImageDraw
    import cards
    now = now or datetime.now(ZoneInfo("Asia/Seoul"))
    W, H = 1080, 1350
    img = cards.bg_canvas(W, H, "#E8590C"); d = ImageDraw.Draw(img); F = cards._font
    OR, GR = "#FF8A3D", "#9AA4B2"
    n = len(rows)
    d.text((60, 42), "데일리브리핑", font=F(30, True), fill="#8B949E")
    d.text((60, 84), "오늘의 경제뉴스", font=F(66, True), fill="white")
    d.text((60, 166), f"{now:%Y.%m.%d} {WEEK[now.weekday()]}요일 · 아침 8시 · {n}개 분야", font=F(28, False), fill="#E8590C")
    X1, X2, X3 = 60, 590, 815
    top, hh = 214, 44
    rh = min(100, (H - 100 - top - hh) // max(n, 1))
    d.rounded_rectangle([36, top, W - 36, top + hh + rh * n + 12], 22, fill="#161D26")
    d.text((X1, top + 22), "분야 · 핵심 뉴스", font=F(23, True), fill="#8B949E", anchor="lm")
    d.text((X2, top + 22), "기사 언급", font=F(23, True), fill=GR, anchor="lm")
    d.text((X3, top + 22), "관련 종목", font=F(23, True), fill=OR, anchor="lm")
    d.line([X2 - 14, top + 8, X2 - 14, top + hh + rh * n], fill="#2A3441", width=2)
    d.line([X3 - 14, top + 8, X3 - 14, top + hh + rh * n], fill="#E8590C", width=2)
    def fit(t, size, bold, maxw):
        while size > 14 and d.textlength(t, font=F(size, bold)) > maxw: size -= 1
        return F(size, bold)
    for i, r in enumerate(rows):
        y = top + hh + i * rh
        d.line([X1, y, W - 60, y], fill="#2A3441", width=2)
        d.text((X1, y + 7), r["sector"], font=F(27, True), fill="white")
        sz = 20
        ln = cards._wrap(d, r["headline"], F(sz, False), X2 - X1 - 36)
        while len(ln) > 2 and sz > 16:
            sz -= 1; ln = cards._wrap(d, r["headline"], F(sz, False), X2 - X1 - 36)
        for j, t in enumerate(ln[:2]):
            d.text((X1, y + 42 + j * 25), t, font=F(sz, False), fill="#C9D1D9")
        m = r["mentioned"]
        if m:
            ys = y + (rh - len(m) * 27) // 2 + 2
            for j, t in enumerate(m): d.text((X2, ys + j * 27), t, font=fit(t, 22, False, 200), fill="#E6EDF3")
        else:
            d.text((X2, y + rh // 2), "—", font=F(24, False), fill="#4A5563", anchor="lm")
        rel = r["related"]
        if rel:
            ys = y + (rh - len(rel) * 28) // 2 + 2
            for j, t in enumerate(rel): d.text((X3, ys + j * 28), t, font=fit(t, 23, True, W - 60 - X3), fill=OR)
        else:
            d.text((X3, y + rh // 2), "—", font=F(24, False), fill="#4A5563", anchor="lm")
    d.text((60, H - 50), "※ 관련 종목은 참고용이며 투자 권유가 아님", font=F(24, False), fill="#8B949E")
    img.save(path)
    img.convert("RGB").save(path[:-4] + ".jpg", quality=92)
