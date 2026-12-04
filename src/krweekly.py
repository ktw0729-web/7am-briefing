"""토요일 09:00 '지난주 국장 주간 정리' (상승 TOP5 / 하락 TOP5 카드 2장).
- 업종 분류·종목·시세는 네이버 금융. 업종별 주간 등락률 = 업종 내 보통주의 시가총액 가중 주간 수익률(직접 계산, 공식 업종지수 아님).
- 주간 = 그 주 월~금 중 실제 거래일 기준: 전주 마지막 거래일 종가 -> 그 주 마지막 거래일 종가(코스피 거래일로 판단).
- 이유는 뉴스 헤드라인에 근거가 있을 때만, 없으면 '뚜렷한 개별 이슈 확인 안 됨'. 모델은 숫자를 만들지 않는다.
- 대표 종목은 해당 업종 시가총액 상위 보통주(네이버가 해당 업종으로 분류한 종목이라 상장은 자동 확인)."""
import json, re, urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, date
import feedparser, requests
import econ

H = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36", "Referer": "https://m.stock.naver.com/"}
NONE_REASON = "뚜렷한 개별 이슈 확인 안 됨"
MIN_STOCKS = 5          # 업종 최소 보통주 수(데이터 있는 종목 기준)
BASE = "https://news.google.com/rss"

def _num(s):
    try: return float(str(s).replace(",", ""))
    except Exception: return None

def week_range(now, force_monday=None):
    """(월요일 date, 금요일 date). 월~금(KST)에는 '지난주', 토·일에는 '이번 주'."""
    d = now.date()
    mon = d - timedelta(days=d.weekday())
    if force_monday: return force_monday, force_monday + timedelta(days=4)
    if d.weekday() < 5: mon -= timedelta(days=7)
    return mon, mon + timedelta(days=4)

def index_bars(code, count=60):
    r = requests.get(f"https://api.stock.naver.com/chart/domestic/index/{code}", params={"periodType": "dayCandle", "count": count}, headers=H, timeout=20)
    r.raise_for_status()
    return {datetime.strptime(x["localDate"], "%Y%m%d").date(): x["closePrice"] for x in r.json()["priceInfos"]}

def trading_window(now, force_monday=None):
    """코스피 거래일로 (기준일=전주 마지막 거래일, 종료일=그 주 마지막 거래일, 거래일 수, 지수 등락) 계산. 거래일이 없으면 None."""
    mon, fri = week_range(now, force_monday)
    kospi = index_bars("KOSPI")
    days = sorted(d for d in kospi if mon <= d <= fri)
    prev = sorted(d for d in kospi if d < mon)
    if not days or not prev: return None
    base, end = prev[-1], days[-1]
    out = {"mon": mon, "fri": fri, "base": base, "end": end, "ndays": len(days), "idx": []}
    for code, nm in (("KOSPI", "코스피"), ("KOSDAQ", "코스닥")):
        try:
            b = kospi if code == "KOSPI" else index_bars(code)
            if base in b and end in b: out["idx"].append({"name": nm, "pct": round((b[end] / b[base] - 1) * 100, 2)})
        except Exception as e: print("지수 조회 실패", code, str(e)[:80])
    return out

def groups():
    r = requests.get("https://m.stock.naver.com/api/stocks/industry", params={"page": 1, "pageSize": 100}, headers=H, timeout=20)
    r.raise_for_status()
    return [(g["no"], g["name"], g.get("totalCount", 0)) for g in r.json()["groups"]]

def constituents(no, total):
    out, page = [], 1
    while len(out) < total and page <= 20:
        r = requests.get(f"https://m.stock.naver.com/api/stocks/industry/{no}", params={"page": page, "pageSize": 100}, headers=H, timeout=20)
        r.raise_for_status()
        st = r.json().get("stocks", [])
        if not st: break
        out += st; page += 1
        if len(st) < 100: break
    return out

def closes(code, count=40):
    r = requests.get("https://fchart.stock.naver.com/sise.nhn", params={"symbol": code, "timeframe": "day", "count": count, "requestType": 0}, headers=H, timeout=20)
    r.raise_for_status()
    return {datetime.strptime(m.group(1), "%Y%m%d").date(): float(m.group(2)) for m in re.finditer(r'data="(\d{8})\|[^|]*\|[^|]*\|[^|]*\|([\d.]+)\|', r.text)}

def compute(win):
    """업종별 시가총액 가중 주간 수익률. [{no,name,pct,n,total,stocks:[(name,pct)]}]"""
    gs = [g for g in groups() if g[2] >= MIN_STOCKS]
    cons = {}
    with ThreadPoolExecutor(8) as ex:
        for (no, nm, tot), st in zip(gs, ex.map(lambda g: constituents(g[0], g[2]), gs)): cons[no] = st
    codes = {s["itemCode"] for st in cons.values() for s in st if s["itemCode"].endswith("0")}   # 보통주(우선주 코드는 0으로 끝나지 않음)
    print(f"업종 {len(gs)}개, 보통주 {len(codes)}종목 시세 조회")
    def get(c):
        try: return c, closes(c)
        except Exception: return c, None
    px = {}
    with ThreadPoolExecutor(16) as ex:
        for c, v in ex.map(get, sorted(codes)):
            if v: px[c] = v
    rows = []
    for no, nm, tot in gs:
        num = den = 0.0; ok = []
        for s in cons[no]:
            c = s["itemCode"]
            if c not in codes or c not in px or win["base"] not in px[c] or win["end"] not in px[c]: continue
            cur, mv = _num(s.get("closePrice")), _num(s.get("marketValue"))
            if not cur or not mv: continue
            p0, p1 = px[c][win["base"]], px[c][win["end"]]
            w = mv * p0 / cur                     # 기준일 시가총액 ≈ 현재 시가총액 × (기준일 종가/현재가)  (주식 수 불변 가정)
            r = (p1 / p0 - 1) * 100
            num += w * r; den += w; ok.append((mv, s["stockName"], r))
        if len(ok) < MIN_STOCKS or den <= 0: continue
        ok.sort(reverse=True)
        rows.append({"no": no, "name": nm, "pct": round(num / den, 2), "n": len(ok), "total": tot, "stocks": [(n, round(r, 1)) for _, n, r in ok[:3]]})
    print(f"계산된 업종 {len(rows)}개")
    return rows

def fetch_news(names, per=8):
    seen, out = set(), []
    for nm in names:
        try:
            es = feedparser.parse(f"{BASE}/search?q={urllib.parse.quote(nm + ' 업종 주가')}+when:7d&hl=ko&gl=KR&ceid=KR:ko").entries
        except Exception as e:
            print("피드 실패:", nm, e); continue
        n = 0
        for e in es:
            src = getattr(e, "source", {}).get("title", "")
            if any(b in src or b in e.title.rsplit(" - ", 1)[-1] for b in econ.EXCLUDE): continue
            t = e.title.rsplit(" - ", 1)[0]; key = re.sub(r"\W", "", t)[:30]
            if key in seen: continue
            seen.add(key); out.append({"title": t, "source": src, "sector": nm}); n += 1
            if n >= per: break
    print(f"헤드라인 {len(out)}건")
    return out

PROMPT = """아래는 지난주({span}) 국내 증시 업종별 주간 등락(수치는 확정)과 업종별 관련 뉴스 헤드라인이다. 각 업종이 오르거나 내린 이유를 정리하라. 수치는 만들지 말고 이유만 쓴다.

업종:
{table}

규칙:
- reason: 그 업종이 지난주 오르거나 내린 이유를 한 줄(45자 이내)로. 헤드라인에 근거가 있는 사실만. 추정·전망 단정·기억에 의존한 내용 금지. 등락 방향과 모순되는 이유는 쓰지 말 것. 헤드라인이 그 업종 이슈와 직접 관련 없거나 근거가 없으면 reason을 정확히 "{none}"으로 쓰고 refs는 []로.
- refs: 근거 헤드라인 번호(0~3개).
- category는 업종 이름을 글자 그대로. 오직 JSON만: {{"rows":[{{"category":"","reason":"","refs":[]}}]}}

헤드라인:
{lines}
"""

def build(win, rows):
    import llm
    up = [r for r in sorted(rows, key=lambda r: -r["pct"]) if r["pct"] > 0][:5]
    dn = [r for r in sorted(rows, key=lambda r: r["pct"]) if r["pct"] < 0][:5]
    sel = up + dn
    if len(sel) < 6: raise RuntimeError(f"상승·하락 업종이 너무 적음({len(up)}/{len(dn)})")
    heads = fetch_news([r["name"] for r in sel])
    table = "\n".join(f"- {r['name']} {r['pct']:+.2f}% (대표: " + ", ".join(f"{n} {p:+.1f}%" for n, p in r["stocks"]) + ")" for r in sel)
    lines = "\n".join(f"({i}) [{h['sector']}] {h['title']} - {h['source']}" for i, h in enumerate(heads, 1))
    span = f"{win['base']:%m/%d} 종가~{win['end']:%m/%d} 종가"
    prompt = PROMPT.format(span=span, table=table, none=NONE_REASON, lines=lines)
    names = [r["name"] for r in sel]

    def assemble(text):
        got = llm.match_rows(names, llm.json_obj(text)["rows"])
        res, srcs = {}, []
        for r in sel:
            g = got.get(r["name"], {})
            refs = [int(x) for x in g.get("refs", []) if str(x).isdigit() and 1 <= int(x) <= len(heads)]
            reason = (g.get("reason") or "").strip()
            if not refs or not reason or reason == NONE_REASON: reason, refs = NONE_REASON, []
            res[r["name"]] = reason
            for i in refs:
                s_ = heads[i - 1]["source"]
                if s_ and s_ not in srcs: srcs.append(s_)
        none = sum(1 for v in res.values() if v == NONE_REASON)
        print(f"이유 없음(확인 안 됨) 업종: {none}/{len(sel)}")
        if none >= 0.8 * len(sel): return None     # 거의 다 비면 매칭·응답 이상으로 보고 다음 모델로
        return res, srcs

    (res, srcs), tag = llm.generate(prompt, assemble, label="주간", max_tokens=6000)
    for r in sel: r["reason"] = res[r["name"]]
    return {"win": {k: (str(v) if isinstance(v, date) else v) for k, v in win.items()}, "up": up, "down": dn, "sources": srcs, "model": tag}

UPC, DNC = "#FF5C5C", "#5CA8FF"

def render(path, data, kind, now):
    from PIL import ImageDraw
    import cards
    W, H_ = 1080, 1350
    rows = data[kind]; up = kind == "up"; col = UPC if up else DNC
    w = data["win"]; F = cards._font
    img = cards.bg_canvas(W, H_, "#1971C2"); d = ImageDraw.Draw(img)
    d.text((60, 42), "데일리브리핑 · 지난주 국장", font=F(30, True), fill="#8B949E")
    d.text((60, 84), "상승 TOP5" if up else "하락 TOP5", font=F(66, True), fill=col)
    mon, end = datetime.fromisoformat(w["mon"]), datetime.fromisoformat(w["end"])
    d.text((60, 166), f"{mon.month}/{mon.day}~{end.month}/{end.day} 주간 · 거래일 {w['ndays']}일 기준 업종별 등락", font=F(26, False), fill="#7FB8FF")
    x = 60
    for it in w["idx"]:
        c = UPC if it["pct"] >= 0 else DNC
        t1 = f"{it['name']} "; t2 = f"{'▲' if it['pct'] >= 0 else '▼'}{abs(it['pct']):.2f}%"
        d.text((x, 208), t1, font=F(24, True), fill="#C9D1D9"); x += d.textlength(t1, font=F(24, True))
        d.text((x, 208), t2, font=F(24, True), fill=c); x += d.textlength(t2, font=F(24, True)) + 28
    top, hh = 252, 40
    n = max(len(rows), 1); rh = min(188, (H_ - 110 - top - hh) // n)
    XA, XB, XC = 56, 360, 780
    d.rounded_rectangle([36, top, W - 36, top + hh + rh * len(rows) + 10], 22, fill="#161D26")
    for xx, t in ((XA, "업종·주간 등락률"), (XB, "오르내린 이유"), (XC, "대표 종목(주간)")):
        d.text((xx, top + 20), t, font=F(21, True), fill="#8B949E", anchor="lm")
    if not rows:
        d.text((XA, top + hh + 40), "해당 업종 없음", font=F(28, False), fill="#8B949E")
    for i, r in enumerate(rows):
        y = top + hh + i * rh
        d.line([XA, y, W - 56, y], fill="#2A3441", width=2)
        d.text((XA, y + 14), f"{i + 1}", font=F(30, True), fill=col)
        nm = r["name"]; sz = 32
        while sz > 18 and d.textlength(nm, font=F(sz, True)) > XB - XA - 60: sz -= 1
        d.text((XA + 34, y + 14), nm, font=F(sz, True), fill="white")
        d.text((XA, y + 70), f"{'▲' if r['pct'] >= 0 else '▼'} {abs(r['pct']):.2f}%", font=F(46, True), fill=col)
        sz = 22; ln = cards._wrap(d, r["reason"], F(sz, False), XC - XB - 30)
        while len(ln) > 5 and sz > 16: sz -= 1; ln = cards._wrap(d, r["reason"], F(sz, False), XC - XB - 30)
        ys = y + (rh - min(len(ln), 5) * (sz + 8)) // 2
        for j, t in enumerate(ln[:5]): d.text((XB, ys + j * (sz + 8)), t, font=F(sz, False), fill="#6E7681" if r["reason"] == NONE_REASON else "#C9D1D9")
        st = r["stocks"][:3]; ys = y + (rh - len(st) * 34) // 2
        for j, (sn, sp) in enumerate(st):
            a = sn; b = f" {sp:+.1f}%".replace("-0.0%", "0.0%").replace("+0.0%", "0.0%")
            f = F(22, True)
            while f.size > 14 and d.textlength(a + b, font=f) > W - 52 - XC: f = F(f.size - 1, True)
            d.text((XC, ys + j * 34), a, font=f, fill="#E6EDF3")
            d.text((XC + d.textlength(a, font=f), ys + j * 34), b, font=f, fill=UPC if sp >= 0 else DNC)
    d.text((60, H_ - 78), "※ 참고용이며 투자 권유가 아님", font=F(24, False), fill="#8B949E")
    d.text((60, H_ - 46), f"네이버 금융 업종 분류 · 보통주 시가총액 가중 주간 수익률(직접 계산, 공식 업종지수 아님) · {mon:%m/%d} 전 거래일 종가→{end:%m/%d} 종가", font=F(16, False), fill="#6E7681")
    img.save(path)
