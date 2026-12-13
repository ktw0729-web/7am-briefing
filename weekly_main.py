"""토요일 09:00 '지난주 국장 주간 정리'. 사용: python weekly_main.py [--dry-run] [--sample] [--week-of YYYY-MM-DD(월요일)]
DEDUP=1(외부 스케줄러)이면 토요일이 아니거나 중복·지연이면 건너뛰고, 09:00까지 기다렸다가 게시한다."""
import argparse, datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from zoneinfo import ZoneInfo
import krweekly

SLOT = 9 * 60

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true"); ap.add_argument("--sample", action="store_true")
    ap.add_argument("--week-of", default="")
    a = ap.parse_args()
    now = dt.datetime.now(ZoneInfo("Asia/Seoul")); day = f"{now:%Y-%m-%d}"
    flag = f"history/posted_{day}_weekly.flag"
    if os.getenv("DEDUP") == "1":
        if now.weekday() != 5: print("토요일이 아님 -> 건너뜀"); return
        if os.path.exists(flag): print("이번 주 정리는 이미 게시됨 -> 건너뜀"); return
        late = now.hour * 60 + now.minute - SLOT
        if late > 150 or late < -120: print(f"목표(09:00) 대비 {late}분 차이 -> 건너뜀"); return
    out = f"out/{day}_weekly"; os.makedirs(out, exist_ok=True)
    if a.sample:
        data = json.load(open("sample_weekly.json", encoding="utf-8"))
    else:
        fm = dt.date.fromisoformat(a.week_of) if a.week_of else None
        win = krweekly.trading_window(now, fm)
        if not win: print("그 주 거래일 없음(휴장 주간) -> 게시하지 않음"); return
        print(f"기간 {win['mon']}~{win['fri']} 거래일 {win['ndays']}일, 기준일 {win['base']} -> 종료일 {win['end']}, 지수 {win['idx']}")
        rows = krweekly.compute(win)
        if len(rows) < 10: print("계산된 업종이 너무 적음 -> 게시하지 않음"); sys.exit(1)
        try:
            data = krweekly.build(win, rows)
        except RuntimeError as e:
            print("::error::주간 정리 생성 실패(빈 결과 게시 방지):", e); sys.exit(1)
    json.dump(data, open(f"{out}/weekly.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    krweekly.render(f"{out}/weekly_up.png", data, "up", now); krweekly.render(f"{out}/weekly_down.png", data, "down", now)
    for k in ("up", "down"):
        print(k.upper())
        for r in data[k]: print(f"  {r['name']} {r['pct']:+.2f}% (종목 {r['n']}/{r['total']}) | {r['reason']} | {r['stocks']}")
    if a.dry_run:
        if os.getenv("GITHUB_TOKEN"):
            import cardhost; print("미리보기:", cardhost.publish(out, "preview_weekly", ["weekly_up.png", "weekly_down.png"]))
        return
    if os.getenv("THREADS_POST") != "1":   # Threads 게시 꺼짐(12/13 Meta 앱 제한) -> API 호출 없이 정상 종료
        print("Threads 게시 꺼짐(THREADS_POST!=1) -> 건너뜀"); os.makedirs("history", exist_ok=True)
        open(flag, "w").write("threads-off " + dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat()); return
    import cardhost
    urls = cardhost.publish(out, f"{now:%Y%m%d}_weekly", ["weekly_up.png", "weekly_down.png"])
    if len(urls) < 2: print("카드 이미지 업로드 실패 -> 게시하지 않음"); sys.exit(1)
    left = (now.replace(hour=SLOT // 60, minute=SLOT % 60, second=0, microsecond=0) - dt.datetime.now(ZoneInfo("Asia/Seoul"))).total_seconds()
    if os.getenv("DEDUP") == "1" and 0 < left < 18000:
        print(f"09:00까지 {int(left)}초 대기"); time.sleep(left)
    urls = cardhost.ensure(out, f"{now:%Y%m%d}_weekly", urls, ["weekly_up.png", "weekly_down.png"])   # 게시 직전 주소 확인(없으면 재업로드)
    from threads_post import _publish_safe, _publish
    w = data["win"]; mon, end = dt.date.fromisoformat(w["mon"]), dt.date.fromisoformat(w["end"])
    idx = " · ".join(f"{i['name']} {'▲' if i['pct'] >= 0 else '▼'}{abs(i['pct']):.2f}%" for i in w["idx"])
    ups = ", ".join(r["name"] for r in data["up"])
    text = (f"📊 {now.year}.{now.month}.{now.day} 지난주 국장 주간 정리 ({mon.month}/{mon.day}~{end.month}/{end.day})\n{idx}\n"
            f"상승 TOP5: {ups}\n하락 TOP5는 아래 댓글 카드에서 확인하세요.\n※ 참고용이며 투자 권유가 아닙니다.")
    root = _publish_safe(text, None, urls["weekly_up.png"])
    print("Threads(상승):", root)
    dns = ", ".join(r["name"] for r in data["down"])
    r2 = _publish_safe(f"📉 하락 TOP5: {dns}", root, urls["weekly_down.png"])
    print("Threads(하락):", r2)
    ref = "시세·업종: 네이버 금융(업종 내 보통주 시가총액 가중 주간 수익률, 직접 계산)"
    if data.get("sources"): ref = "참고: " + ", ".join(data["sources"]) + "\n" + ref
    _publish(ref[:480], r2)
    os.makedirs("history", exist_ok=True); open(flag, "w").write(dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat())

if __name__ == "__main__":
    main()
