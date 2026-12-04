"""'간밤 미국장' 카드 (Threads 독립 게시, 한국시간 07:30). 미국 정규장은 겨울 06:00(KST) 마감.
- 등락률은 섹터 ETF·대표 종목의 '종가 대비' 시세를 직접 받아 계산한다(모델은 숫자를 만들지 않는다).
- 이유(이슈)는 뉴스 헤드라인에 근거가 있을 때만 쓰고, 없으면 '뚜렷한 개별 이슈 확인 안 됨'.
- 관련 국내 종목은 econ.verified()(네이버 금융 조회)로 상장 확인된 것만."""
import json, os, re, urllib.parse
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import feedparser, requests
import econ

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"}
BASE = "https://news.google.com/rss"
NONE_REASON = "뚜렷한 개별 이슈 확인 안 됨"
# (카테고리, 대표 ETF, [(티커, 한글명)])  ETF 등락률 = 카테고리 등락률
CATS = [
    ("반도체", "SMH", [("NVDA", "엔비디아"), ("AVGO", "브로드컴"), ("AMD", "AMD")]),
    ("소프트웨어·AI", "IGV", [("MSFT", "마이크로소프트"), ("ORCL", "오라클"), ("PLTR", "팔란티어")]),
    ("빅테크·통신", "XLC", [("GOOGL", "알파벳"), ("META", "메타"), ("NFLX", "넷플릭스")]),
    ("경기소비재", "XLY", [("AMZN", "아마존"), ("TSLA", "테슬라"), ("HD", "홈디포")]),
    ("금융", "XLF", [("JPM", "JP모건"), ("GS", "골드만삭스"), ("BAC", "BofA")]),
    ("에너지", "XLE", [("XOM", "엑슨모빌"), ("CVX", "셰브론")]),
    ("헬스케어", "XLV", [("LLY", "일라이릴리"), ("UNH", "유나이티드헬스"), ("JNJ", "존슨앤존슨")]),
    ("산업재·방산", "XLI", [("GE", "GE에어로"), ("CAT", "캐터필러"), ("RTX", "RTX")]),
    ("소재", "XLB", [("FCX", "프리포트맥모란"), ("LIN", "린데")]),
    ("전력·유틸리티", "XLU", [("NEE", "넥스트에라"), ("VST", "비스트라"), ("CEG", "컨스텔레이션")]),
]
INDEX = [("^GSPC", "S&P500"), ("^IXIC", "나스닥"), ("^DJI", "다우")]
QUERIES = ["뉴욕증시 마감", "간밤 뉴욕증시", "미국 증시 반도체 엔비디아", "미국 증시 빅테크", "미국 증시 소프트웨어 AI",
           "미국 증시 금융 은행주", "국제유가 에너지주", "미국 증시 헬스케어 제약", "미국 증시 전력 유틸리티", "미국 증시 방산 산업재", "미국 증시 구리 소재", "미국 증시 테슬라 아마존 소비"]

def _yahoo(sym):
    r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}", params={"range": "10d", "interval": "1d"}, headers=UA, timeout=20)
    r.raise_for_status()
    res = r.json()["chart"]["result"][0]
    off = res["meta"].get("gmtoffset", 0)
    ts, cl = res["timestamp"], res["indicators"]["quote"][0]["close"]
    m = res["meta"]
    print(f"  [raw] {sym} 마지막3 원시:", [(str(datetime.utcfromtimestamp(t + off)), c) for t, c in zip(ts[-3:], cl[-3:])],
          "| regularMarketTime:", datetime.utcfromtimestamp(m.get("regularMarketTime", 0) + off), "price:", m.get("regularMarketPrice"), "prevClose:", m.get("chartPreviousClose"))
    bars = [((datetime.utcfromtimestamp(t + off)).date(), c) for t, c in zip(ts, cl) if c is not None]
    # ETF는 마감 직후 일봉 종가가 비어 있는 경우가 있어, 정규장 마감 시각(≥13시, 현지)의 확정 시세를 마지막 종가로 쓴다
    rt, px = m.get("regularMarketTime"), m.get("regularMarketPrice")
    if rt and px:
        t = datetime.utcfromtimestamp(rt + off)
        if t.hour >= 13 and (not bars or t.date() > bars[-1][0]):
            bars.append((t.date(), px))
    return bars

def _stooq(sym):
    s = {"^GSPC": "^spx", "^IXIC": "^ndq", "^DJI": "^dji"}.get(sym, sym.lower().replace("-", ".") + ".us")
    r = requests.get("https://stooq.com/q/d/l/", params={"s": s, "i": "d"}, headers=UA, timeout=20)
    r.raise_for_status()
    rows = [l.split(",") for l in r.text.strip().splitlines()[1:] if l.count(",") >= 4]
    return [(datetime.strptime(x[0], "%Y-%m-%d").date(), float(x[4])) for x in rows[-10:]]

USED = set()
NAMES = {"_yahoo": "Yahoo Finance", "_stooq": "Stooq"}

def quote(sym, exp=None):
    """(마지막 종가일, 전일 종가 대비 등락률%) 또는 None. Yahoo 우선, 기준일과 다르면 Stooq도 확인한다."""
    best = None
    for fn in (_yahoo,):   # Stooq는 자동 접근을 막아(스크립트 응답) 사용하지 않음
        try:
            bars = fn(sym)
            print(f"  [{fn.__name__}] {sym} 최근 종가일:", [str(b[0]) for b in bars[-3:]])
            if len(bars) >= 2:
                q = (bars[-1][0], (bars[-1][1] / bars[-2][1] - 1) * 100)
                if exp is None or q[0] == exp:
                    USED.add(NAMES[fn.__name__]); return q
                best = best or q
        except Exception as e:
            print(f"시세 조회 실패({fn.__name__}) {sym}: {str(e)[:80]}")
    return best

def expected_session(now):
    """지금 시각 기준 '방금 마감된' 미국 정규장 날짜.
    - 화~토(KST): 전날 미국장. 일요일(KST): 직전 장 없음 -> None.
    - 월요일(KST): 새 장이 없으므로 직전 금요일 마감을 기준으로 한다(주말 뉴스 반영).
    휴장일은 시세의 마지막 날짜가 기준일과 달라 collect()에서 걸러진다."""
    k = now.astimezone(ZoneInfo("Asia/Seoul"))
    if k.weekday() == 0: return (k - timedelta(days=3)).date()
    et = now.astimezone(ZoneInfo("America/New_York"))
    d = et.date() if et.hour >= 17 else (et - timedelta(days=1)).date()
    return d if d.weekday() < 5 else None

def is_monday(now):
    return now.astimezone(ZoneInfo("Asia/Seoul")).weekday() == 0

def collect(now):
    """시세 수집. 마감 데이터(예상 세션일과 일치)만 쓴다. 불일치(휴장·미갱신)면 None."""
    exp = expected_session(now)
    if exp is None:
        print("직전 미국장 없음(주말)"); return None
    rows, idx = [], []
    for name, etf, tks in CATS:
        q = quote(etf, exp)
        if not q or q[0] != exp:
            print(f"{name}({etf}) 데이터가 마감 기준일({exp})과 다름: {q}"); continue
        us = []
        for tk, kr in tks:
            t = quote(tk, exp)
            if t and t[0] == exp: us.append({"name": kr, "pct": round(t[1], 1)})
        rows.append({"category": name, "etf": etf, "pct": round(q[1], 2), "us": us})
    for sym, nm in INDEX:
        q = quote(sym, exp)
        if q and q[0] == exp: idx.append({"name": nm, "pct": round(q[1], 2)})
    print(f"마감 기준일 {exp}: 카테고리 {len(rows)}개, 지수 {len(idx)}개")
    return {"session": str(exp), "rows": rows, "index": idx, "weekend": is_monday(now)}

def fetch_news(per=12, days=1):
    seen, out = set(), []
    for q in QUERIES:
        try:
            es = feedparser.parse(f"{BASE}/search?q={urllib.parse.quote(q)}+when:{days}d&hl=ko&gl=KR&ceid=KR:ko").entries
        except Exception as e:
            print("피드 실패:", q, e); continue
        n = 0
        for e in es:
            src = getattr(e, "source", {}).get("title", "")
            if any(b in src or b in e.title.rsplit(" - ", 1)[-1] for b in econ.EXCLUDE): continue   # 조선일보 제외
            key = re.sub(r"\W", "", e.title.rsplit(" - ", 1)[0])[:30]
            if key in seen: continue
            seen.add(key); out.append({"title": e.title.rsplit(" - ", 1)[0], "source": src}); n += 1
            if n >= per: break
    print(f"미국장 관련 헤드라인 {len(out)}건")
    return out

PROMPT = """아래는 미국 증시 {sess}(미국 현지) 마감 결과(수치)와 관련 뉴스 헤드라인이다. 각 카테고리가 오른/내린 이유와 국내 관련 종목을 정리하라.
수치(등락률)는 이미 확정돼 있으니 만들지 말고, 이유와 관련 종목만 쓴다.

카테고리별 마감 결과:
{table}

규칙:
- reason: 그 카테고리가 오르거나 내린 이유를 한 줄(40자 이내)로. 아래 헤드라인에 근거가 있는 사실만 쓴다. 추정·전망 단정·기억에 의존한 내용 금지. 날짜는 쓰지 말 것. 등락 방향과 모순되는 이유는 쓰지 말 것. 근거가 되는 헤드라인이 없으면 reason을 정확히 "{none}"으로 쓰고 refs는 []로 둔다.
{weekend_rule}- refs: 근거 헤드라인 번호 목록(0~3개).
- related: 이 카테고리의 미국 종목·이슈와 산업·밸류체인상 직접 연결되는 국내 코스피·코스닥 상장 기업 2~3개. 각 항목 {{"name":"정식 종목명","basis":"연결 근거 한 문장(어떤 제품·사업이 어떻게 이어지는지)"}}. 연결 근거를 구체적으로 쓸 수 없으면 넣지 말고 있는 만큼만. 확실하지 않으면 넣지 말 것. 매수·매도·목표가·전망 표현 금지.
- category는 위 카테고리 이름을 글자 그대로 쓴다.
- 오직 JSON만 출력: {{"rows":[{{"category":"","reason":"","refs":[],"related":[]}}]}}

헤드라인:
{lines}
"""

WK = "- 이번 판은 금요일 마감 결과이고 헤드라인에는 주말 뉴스가 섞여 있다. 주말 뉴스는 '주말 보도' 등 시점을 밝혀 사실로만 쓰고, 금요일 등락의 원인이라고 단정하지 말 것.\n"

def build(now, headlines, mk):
    import llm
    econ.selftest()
    sess = datetime.fromisoformat(mk["session"])
    table = "\n".join(f"- {r['category']} (ETF {r['etf']} {r['pct']:+.2f}%): 대표 종목 " + ", ".join(f"{u['name']} {u['pct']:+.1f}%" for u in r["us"]) for r in mk["rows"])
    lines = "\n".join(f"({i}) {h['title']} - {h['source']}" for i, h in enumerate(headlines, 1))
    prompt = PROMPT.format(weekend_rule=WK if mk.get("weekend") else "", sess=f"{sess.month}월 {sess.day}일", table=table, none=NONE_REASON, lines=lines)
    curated = {k: v for k, v in json.load(open(os.path.join(os.path.dirname(__file__), "..", "data", "stocks.json"), encoding="utf-8")).items() if not k.startswith("_")}
    cats = [r["category"] for r in mk["rows"]]

    def assemble(text):
        got = llm.match_rows(cats, llm.json_obj(text)["rows"])
        out, srcs = [], []
        for r in mk["rows"]:
            g = got.get(r["category"], {})
            refs = [int(x) for x in g.get("refs", []) if str(x).isdigit() and 1 <= int(x) <= len(headlines)]
            reason = (g.get("reason") or "").strip()
            if not refs or not reason: reason = NONE_REASON                 # 근거 헤드라인이 없으면 이유를 쓰지 않는다
            if reason == NONE_REASON: refs = []
            rel = []
            for m in g.get("related", []):
                nm, basis = m.get("name", "").strip(), m.get("basis", "").strip()
                if not nm or len(basis) < 8 or nm in [x[0] for x in rel]: continue
                if not econ.verified(nm, curated): print("관련 종목 검증 실패, 제외:", nm); continue
                rel.append((nm, basis))
            rel = rel[:3]
            for i in refs:
                sname = headlines[i - 1]["source"]
                if sname and sname not in srcs: srcs.append(sname)
            out.append({**r, "reason": reason, "related": [x[0] for x in rel], "basis": {x[0]: x[1] for x in rel}, "refs": refs})
        empty = sum(1 for r in out if r["reason"] == NONE_REASON and not r["related"])
        print(f"이유·관련 종목이 모두 빈 카테고리: {empty}/{len(out)}")
        if empty * 2 >= len(out): return None     # 절반 이상이 비면 쓰지 않는다(다음 모델로)
        return {"session": mk["session"], "index": mk["index"], "rows": out, "sources": srcs, "weekend": mk.get("weekend", False)}

    data, tag = llm.generate(prompt, assemble, label="미국장", max_tokens=6000)
    data["model"] = tag
    return data

WEEK = "월화수목금토일"
UPC, DNC = "#FF5C5C", "#5CA8FF"   # 한국식: 상승 빨강, 하락 파랑

def render(path, data, now):
    from PIL import ImageDraw
    import cards
    W, H = 1080, 1350
    rows = data["rows"]; n = len(rows)
    img = cards.bg_canvas(W, H, "#1971C2"); d = ImageDraw.Draw(img); F = cards._font
    OR, GR = "#FF8A3D", "#9AA4B2"
    s = datetime.fromisoformat(data["session"])
    d.text((60, 42), "데일리브리핑", font=F(30, True), fill="#8B949E")
    d.text((60, 84), "간밤 미국장", font=F(66, True), fill="white")
    d.text((60, 166), f"{now:%Y.%m.%d} {WEEK[now.weekday()]}요일 · 미국 {s.month}/{s.day} 마감 기준" + (" · 주말 뉴스 반영" if data.get("weekend") else ""), font=F(26, False), fill="#7FB8FF")
    x = 60
    for it in data["index"]:
        col = UPC if it["pct"] >= 0 else DNC
        t1 = f"{it['name']} "; t2 = f"{'▲' if it['pct'] >= 0 else '▼'}{abs(it['pct']):.2f}%"
        d.text((x, 208), t1, font=F(24, True), fill="#C9D1D9"); x += d.textlength(t1, font=F(24, True))
        d.text((x, 208), t2, font=F(24, True), fill=col); x += d.textlength(t2, font=F(24, True)) + 28
    XA, XB, XC, XD = 56, 268, 612, 822
    top, hh = 252, 40
    rh = min(96, (H - 96 - top - hh) // max(n, 1))
    d.rounded_rectangle([36, top, W - 36, top + hh + rh * n + 10], 22, fill="#161D26")
    for xx, t, c in ((XA, "카테고리·등락", "#8B949E"), (XB, "상승·하락 이유", "#8B949E"), (XC, "대표 미국 종목", GR), (XD, "관련 국내 종목", OR)):
        d.text((xx, top + 20), t, font=F(21, True), fill=c, anchor="lm")
    for xx in (XC - 12, XD - 12):
        d.line([xx, top + 8, xx, top + hh + rh * n], fill="#2A3441" if xx == XC - 12 else "#E8590C", width=2)
    def fit(t, size, bold, maxw):
        while size > 13 and d.textlength(t, font=F(size, bold)) > maxw: size -= 1
        return F(size, bold)
    for i, r in enumerate(rows):
        y = top + hh + i * rh
        d.line([XA, y, W - 56, y], fill="#2A3441", width=2)
        up = r["pct"] >= 0; col = UPC if up else DNC
        d.text((XA, y + 10), r["category"], font=fit(r["category"], 25, True, XB - XA - 12), fill="white")
        d.text((XA, y + 46), f"{'▲' if up else '▼'} {abs(r['pct']):.2f}%", font=F(26, True), fill=col)
        sz = 19; ln = cards._wrap(d, r["reason"], F(sz, False), XC - XB - 28)
        while len(ln) > 3 and sz > 15:
            sz -= 1; ln = cards._wrap(d, r["reason"], F(sz, False), XC - XB - 28)
        ys = y + (rh - min(len(ln), 3) * (sz + 6)) // 2
        gray = r["reason"] == NONE_REASON
        for j, t in enumerate(ln[:3]): d.text((XB, ys + j * (sz + 6)), t, font=F(sz, False), fill="#6E7681" if gray else "#C9D1D9")
        us = r["us"][:3]
        if us:
            ys = y + (rh - len(us) * 25) // 2
            for j, u in enumerate(us):
                a = f"{u['name']} "; b = f"{u['pct']:+.1f}%".replace("-0.0%", "0.0%").replace("+0.0%", "0.0%")
                f = fit(a + b, 19, False, XD - XC - 24)
                d.text((XC, ys + j * 25), a, font=f, fill="#E6EDF3")
                d.text((XC + d.textlength(a, font=f), ys + j * 25), b, font=f, fill=UPC if u["pct"] >= 0 else DNC)
        rel = r["related"]
        if rel:
            ys = y + (rh - len(rel) * 27) // 2
            for j, t in enumerate(rel): d.text((XD, ys + j * 27), t, font=fit(t, 22, True, W - 52 - XD), fill=OR)
        else:
            d.text((XD, y + rh // 2), "—", font=F(24, False), fill="#4A5563", anchor="lm")
    d.text((60, H - 70), "※ 관련 종목은 참고용이며 투자 권유가 아님", font=F(24, False), fill="#8B949E")
    d.text((60, H - 38), "등락률은 섹터 ETF 및 개별 종목의 전일 종가 대비 · 국내 종목은 상장 확인분만", font=F(19, False), fill="#6E7681")
    img.save(path)
    img.convert("RGB").save(path[:-4] + ".jpg", quality=92)
