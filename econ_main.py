"""한국시간 07:30 '간밤 미국장' 카드(Threads 독립 게시). 사용: python econ_main.py [--dry-run] [--sample]
DEDUP=1(외부 스케줄러)이면 중복·지연 실행을 건너뛰고, 07:30까지 기다렸다가 게시한다."""
import argparse, datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from zoneinfo import ZoneInfo
import usmarket

SLOT = 7 * 60 + 30   # 게시 목표 시각 07:30 KST (미국 정규장은 겨울 06:00 KST 마감)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="게시하지 않고 카드만 만든다")
    ap.add_argument("--sample", action="store_true", help="수집 대신 sample_us.json 사용")
    a = ap.parse_args()
    now = dt.datetime.now(ZoneInfo("Asia/Seoul"))
    day = f"{now:%Y-%m-%d}"
    flag = f"history/posted_{day}_econ.flag"
    if os.getenv("DEDUP") == "1":
        if now.weekday() >= 5:
            print("주말(토: 09:00 주간 정리로 대체, 일: 직전 장 없음) -> 미국장 카드는 건너뜀"); return
        if os.path.exists(flag):
            print("오늘 미국장 카드는 이미 게시됨 -> 건너뜀"); return
        late = now.hour * 60 + now.minute - SLOT
        if late > 150 or late < -120:
            print(f"목표(07:30) 대비 {late}분 차이로 시작됨 -> 건너뜀"); return
    out = f"out/{day}_econ"; os.makedirs(out, exist_ok=True)
    if a.sample:
        data = json.load(open("sample_us.json", encoding="utf-8"))
    else:
        mk = usmarket.collect(now)
        if not mk or len(mk["rows"]) < 8:
            print("마감 데이터 없음(휴장·주말·미갱신) 또는 카테고리 부족 -> 게시하지 않음"); return
        try:
            data = usmarket.build(now, usmarket.fetch_news(days=3 if mk.get('weekend') else 1), mk)
        except RuntimeError as e:
            print("::error::미국장 카드 생성 실패(빈 결과 게시 방지):", e); sys.exit(1)
    json.dump(data, open(f"{out}/us.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    usmarket.render(f"{out}/econ_card.png", data, now)
    print("카드 생성:", f"{out}/econ_card.png", f"({len(data['rows'])}개 카테고리, 마감일 {data['session']})")
    for r in data["rows"]:
        print(" ", r["category"], f"{r['pct']:+.2f}%", "|", r["reason"], "| 미국:", [f"{u['name']} {u['pct']:+.1f}" for u in r["us"]], "| 관련:", r["related"])
        for k, v in r.get("basis", {}).items(): print("      근거", k, ":", v)
    if a.dry_run:
        if os.getenv("GITHUB_TOKEN"):   # 시험 실행: 카드를 미리보기 주소로만 올린다(게시 아님)
            import cardhost; print("미리보기:", cardhost.publish(out, "preview_econ", ["econ_card.png"]))
        return
    if os.getenv("THREADS_POST") != "1":   # Threads 게시 꺼짐(12/13 Meta 앱 제한) -> API 호출 없이 정상 종료
        print("Threads 게시 꺼짐(THREADS_POST!=1) -> 건너뜀"); os.makedirs("history", exist_ok=True)
        open(flag, "w").write("threads-off " + dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat()); return
    import cardhost
    urls = cardhost.publish(out, f"{now:%Y%m%d}_econ", ["econ_card.png"])
    url = urls.get("econ_card.png")
    if not url:
        print("카드 이미지 업로드 실패 -> 게시하지 않음"); sys.exit(1)
    left = (now.replace(hour=SLOT // 60, minute=SLOT % 60, second=0, microsecond=0) - dt.datetime.now(ZoneInfo("Asia/Seoul"))).total_seconds()
    if os.getenv("DEDUP") == "1" and 0 < left < 18000:
        print(f"07:30까지 {int(left)}초 대기"); time.sleep(left)
    urls = cardhost.ensure(out, f"{now:%Y%m%d}_econ", urls, ["econ_card.png"]); url = urls.get("econ_card.png")   # 게시 직전 주소 확인(없으면 재업로드)
    from threads_post import _publish_safe, _publish
    s = dt.date.fromisoformat(data["session"])
    idx = " · ".join(f"{i['name']} {'▲' if i['pct'] >= 0 else '▼'}{abs(i['pct']):.2f}%" for i in data["index"])
    text = (f"🇺🇸 {now.year}.{now.month}.{now.day} 간밤 미국장 (미국 {s.month}/{s.day} 마감)\n{idx}\n"
            f"{'주말 뉴스를 반영해 ' if data.get('weekend') else ''}섹터별 등락 이유와 국내 관련 종목을 정리했습니다.\n※ 관련 종목은 참고용이며 투자 권유가 아닙니다.")
    root = _publish_safe(text, None, url)
    print("Threads:", root)
    ref = "시세: " + ", ".join(sorted(usmarket.USED)) + " 종가 기준(섹터 ETF 등락률)"
    if data.get("sources"): ref = "참고: " + ", ".join(data["sources"]) + "\n" + ref
    _publish(ref[:480], root)
    os.makedirs("history", exist_ok=True); open(flag, "w").write(dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat())

if __name__ == "__main__":
    main()
