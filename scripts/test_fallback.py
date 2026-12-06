"""게시 없이: Cloudflare 실패를 가정해 이슈 10개 모두 무료 사진으로 채워지는지 + 3판 오프닝 확인."""
import os, sys, json, subprocess, tempfile, datetime as dt
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
import images
from summarize import opening
d = json.loads(subprocess.check_output(["git", "show", "5afd9fa:history/pending_2026-12-07_morning.json"], cwd=R))
out = tempfile.mkdtemp(); used = set(); n = 0
for i, x in enumerate(d["issues"], 1):
    got = images.fallback(x, f"{out}/photo{i:02d}", used); n += bool(got)
    print("RESULT", i, x["category"], x["title"][:28], "|", x.get("event_en"), "->", "있음" if got else "없음", os.path.getsize(got[0]) if got else 0)
print("RESULT 채워짐", n, "/10, 서로 다른 사진", len(used), "| 출처", images.provider())
now = dt.datetime(2026, 12, 7)
for nm in ("굿모닝 브리핑", "정오 브리핑", "굿나잇 브리핑"):
    o = opening(d["intro"], now, nm); print("RESULT 오프닝:", o[:70], "| 날짜 횟수", o.count("12월 7일"))
