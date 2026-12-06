"""분야별 뉴스 헤드라인 수집 (Google News RSS, 한국어)."""
import re, calendar
from datetime import datetime
from zoneinfo import ZoneInfo
import time, requests
import feedparser

BASE = "https://news.google.com/rss"
FEEDS = {
    "경제": f"{BASE}/headlines/section/topic/BUSINESS?hl=ko&gl=KR&ceid=KR:ko",
    "국제": f"{BASE}/headlines/section/topic/WORLD?hl=ko&gl=KR&ceid=KR:ko",
    "기술": f"{BASE}/headlines/section/topic/TECHNOLOGY?hl=ko&gl=KR&ceid=KR:ko",
    "사회": f"{BASE}/headlines/section/topic/NATION?hl=ko&gl=KR&ceid=KR:ko",
    "산업": f"{BASE}/search?q=산업+when:1d&hl=ko&gl=KR&ceid=KR:ko",
}

EXCLUDE = ["조선일보", "Chosun"]

# 주말(KST)엔 장이 안 열려 금요일 장 기사가 '오늘'로 나가므로 주식·증시 기사를 뺀다
STOCK = re.compile(r"코스피|코스닥|나스닥|나스다크|다우|S&P|증시|주식|주가|환율|원·?달러|특징주|종목|시총|시가총액|공매도|사이드카|외국인 순매|ETF|비트코인|이더리움|암호화폐|가상자산", re.I)

def is_weekend(now=None):
    return (now or datetime.now(ZoneInfo("Asia/Seoul"))).weekday() >= 5

def _pub(e):
    """발행일(KST) 'YYYY-MM-DD'. 없으면 빈 문자열."""
    t = getattr(e, "published_parsed", None)
    return datetime.fromtimestamp(calendar.timegm(t), ZoneInfo("Asia/Seoul")).strftime("%Y-%m-%d") if t else ""

def _feed(cat, url):
    """feedparser.parse는 HTTP 오류(429 등)에도 빈 결과를 조용히 돌려준다(12/7 굿모닝: 5개 분야 중 3개가 비었음). 상태를 확인하고 재시도한다."""
    for k in range(4):
        try:
            r = requests.get(url, headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"}, timeout=30)
            f = feedparser.parse(r.content) if r.status_code == 200 else None
            if f and f.entries: return f
            print(f"뉴스 수집 {cat}: HTTP {r.status_code}, 항목 {len(f.entries) if f else 0}개 -> 재시도 {k + 1}/4")
        except requests.RequestException as e:
            print(f"뉴스 수집 {cat}: 오류 {str(e)[:80]} -> 재시도 {k + 1}/4")
        time.sleep(4 * (k + 1))
    return feedparser.FeedParserDict(entries=[])

def fetch(per_category: int = 30, now=None) -> dict[str, list[dict]]:
    now = now or datetime.now(ZoneInfo("Asia/Seoul"))
    out = {}
    for cat, url in FEEDS.items():
        feed = _feed(cat, url); time.sleep(1)
        items = [
            {"title": e.title, "source": getattr(e, "source", {}).get("title", ""), "link": e.link, "pub": _pub(e)}
            for e in feed.entries
        ]
        # 제외 언론사(사용자 요청): 출처 또는 제목 끝의 " - 언론사"에 해당 이름이 있으면 뺀다
        items = [it for it in items if not any(b in it["source"] or b in it["title"].rsplit(" - ", 1)[-1] for b in EXCLUDE)]
        if is_weekend(now):
            items = [it for it in items if not STOCK.search(it["title"])]
        out[cat] = items[:per_category]
    print("뉴스 수집:", {c: len(v) for c, v in out.items()})
    if sum(1 for v in out.values() if v) < 3:
        raise RuntimeError("뉴스 수집 실패: 헤드라인이 있는 분야가 3개 미만 " + str({c: len(v) for c, v in out.items()}))
    return out
