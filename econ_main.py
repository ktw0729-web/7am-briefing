"""아침 8시 경제뉴스 카드(Threads 독립 게시). 사용: python econ_main.py [--dry-run] [--sample]
DEDUP=1(외부 스케줄러)이면 중복·지연 실행을 건너뛰고, 08:00까지 기다렸다가 게시한다."""
import argparse, datetime as dt, json, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from zoneinfo import ZoneInfo
import econ

SLOT = 8 * 60   # 게시 목표 시각 08:00 KST

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="게시하지 않고 카드만 만든다")
    ap.add_argument("--sample", action="store_true", help="수집·요약 대신 sample_econ.json 사용")
    a = ap.parse_args()
    now = dt.datetime.now(ZoneInfo("Asia/Seoul"))
    day = f"{now:%Y-%m-%d}"
    flag = f"history/posted_{day}_econ.flag"
    if os.getenv("DEDUP") == "1":
        if os.path.exists(flag):
            print("오늘 경제뉴스는 이미 게시됨 -> 건너뜀"); return
        late = now.hour * 60 + now.minute - SLOT
        if late > 150 or late < -120:
            print(f"목표(08:00) 대비 {late}분 차이로 시작됨 -> 건너뜀"); return
    out = f"out/{day}_econ"; os.makedirs(out, exist_ok=True)
    data = json.load(open("sample_econ.json", encoding="utf-8")) if a.sample else econ.build(econ.fetch())
    json.dump(data, open(f"{out}/econ.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    rows = data["rows"]
    if len(rows) < 6:
        print(f"분야가 {len(rows)}개뿐이라 게시하지 않음"); sys.exit(1)
    econ.render(f"{out}/econ_card.png", rows, now)
    print("카드 생성:", f"{out}/econ_card.png", f"({len(rows)}개 분야)")
    for r in rows:
        print(" ", r["sector"], "|", r["headline"], "| 언급:", r["mentioned"], "| 관련:", r["related"])
        for k, v in r.get("basis", {}).items(): print("      근거", k, ":", v)
    if a.dry_run:
        if os.getenv("GITHUB_TOKEN"):   # 시험 실행: 카드를 미리보기 주소로만 올린다(게시 아님)
            import cardhost; print("미리보기:", cardhost.publish(out, "preview_econ", ["econ_card.png"]))
        return
    import cardhost
    urls = cardhost.publish(out, f"{now:%Y%m%d}_econ", ["econ_card.png"])
    url = urls.get("econ_card.png")
    if not url:
        print("카드 이미지 업로드 실패 -> 게시하지 않음"); sys.exit(1)
    left = (now.replace(hour=SLOT // 60, minute=SLOT % 60, second=0, microsecond=0) - dt.datetime.now(ZoneInfo("Asia/Seoul"))).total_seconds()
    if os.getenv("DEDUP") == "1" and 0 < left < 18000:
        print(f"08:00까지 {int(left)}초 대기"); time.sleep(left)
    from threads_post import _publish_safe, _publish
    text = f"📊 {now.year}.{now.month}.{now.day} 오늘의 경제뉴스\n분야별 핵심 소식과 기사에 언급된 종목, 산업 연관 종목을 정리했습니다.\n※ 관련 종목은 참고용이며 투자 권유가 아닙니다."
    root = _publish_safe(text, None, url)
    print("Threads:", root)
    if data.get("sources"):
        _publish("참고: " + ", ".join(data["sources"])[:440], root)
    os.makedirs("history", exist_ok=True); open(flag, "w").write(dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat())

if __name__ == "__main__":
    main()
