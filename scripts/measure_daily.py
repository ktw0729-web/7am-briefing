"""일간 브리핑 요약 입력 크기 + 주말 주식 기사 제외 확인(게시·업로드 없음)."""
import os, sys
from datetime import datetime
from zoneinfo import ZoneInfo
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import fetch_news, summarize, llm
now = datetime.now(ZoneInfo("Asia/Seoul"))
wk = fetch_news.fetch(now=now)
wd = fetch_news.fetch(now=datetime(2026, 12, 2, 9, tzinfo=ZoneInfo("Asia/Seoul")))   # 평일 가정(필터 없음)
cnt = lambda n: sum(len(v) for v in n.values())
hit = [it["title"] for v in wd.values() for it in v if fetch_news.STOCK.search(it["title"])]
print(f"오늘 {now:%a} 주말={fetch_news.is_weekend(now)} | 필터 없이 {cnt(wd)}건 중 주식성 {len(hit)}건 -> 필터 후 {cnt(wk)}건, 남은 주식성 {sum(1 for v in wk.values() for it in v if fetch_news.STOCK.search(it['title']))}건")
for t in hit[:5]: print("  제외 예:", t[:60])
print("발행일 표시된(오늘 아닌) 헤드라인:", sum(1 for v in wk.values() for it in v if it.get("pub") and it["pub"] != now.strftime("%Y-%m-%d")), "건")
prompt, flat, _ = summarize.build_prompt(wk, 10, "아침", "굿모닝 브리핑", ())
print("주말 규칙 문구 포함:", "주말(장이 열리지 않는 날)" in prompt, "| '발행' 표시 예:", next((l for l in prompt.splitlines() if "발행]" in l), "-")[:90])
d = summarize.summarize(wk, edition="아침", edition_name="굿모닝 브리핑", covered=())
for x in d["issues"]: print("ISSUE", x["category"], x["title"], "| 주식성" if fetch_news.STOCK.search(x["title"] + x["summary"]) else "")
print("RESULT 이슈", len(d["issues"]), "개, 주식성", sum(1 for x in d["issues"] if fetch_news.STOCK.search(x["title"] + x["summary"])), "개")

bad = sum(summarize.polite_fix(x["narration"])[1] for x in d["issues"]) + summarize.polite_fix(d["intro"])[1] + summarize.polite_fix(d["outro"])[1]
print("RESULT 존댓말 아닌 문장:", bad, "개 | intro:", d["intro"][:80])
for x in d["issues"][:3]: print("NARR", x["title"], "::", x["narration"].replace("\n\n", " / ")[:260])
