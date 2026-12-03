"""cardhost.publish 검증: 연속 게시 시 앞 폴더 보존, 오래된 날짜 폴더 정리, 미리보기가 실제 폴더를 안 지움, 동시 게시 충돌 재시도."""
import os, sys, subprocess, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import cardhost
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
now = datetime.now(ZoneInfo("Asia/Seoul")); d = lambda n: (now - timedelta(days=n)).strftime("%Y%m%d")
src = tempfile.mkdtemp(); open(f"{src}/1.png", "wb").write(b"\x89PNG test")
def tree():
    t = tempfile.mkdtemp(); g = lambda *a: subprocess.run(["git", *a], cwd=t, capture_output=True, text=True, check=True)
    g("init", "-q"); g("fetch", "-q", "--depth", "1", f"https://x-access-token:{tok}@github.com/{repo}.git", "cards"); g("checkout", "-q", "FETCH_HEAD")
    return sorted(x for x in os.listdir(t) if x != ".git")
ok = True
def check(name, cond):
    global ok; ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name)
print("시작 상태:", tree())
cardhost.publish(src, f"{d(5)}_old", ["1.png"])                       # 5일 전 폴더(정리 대상)
cardhost.publish(src, f"{d(0)}_testA", ["1.png"]); t = tree(); print(t)
check("A 게시 후 5일 전 폴더 정리됨", f"{d(5)}_old" not in t); check("A 폴더 존재", f"{d(0)}_testA" in t)
cardhost.publish(src, f"{d(0)}_testB", ["1.png"]); t = tree(); print(t)
check("B 게시 후 A 폴더 보존(두 번 연속 게시)", f"{d(0)}_testA" in t and f"{d(0)}_testB" in t)
cardhost.publish(src, "preview_x", ["1.png"]); t = tree(); print(t)
check("미리보기 게시가 실제 날짜 폴더를 지우지 않음", f"{d(0)}_testA" in t and f"{d(0)}_testB" in t and "preview_x" in t)
res = {}
th = [threading.Thread(target=lambda k=k: res.__setitem__(k, cardhost.publish(src, f"{d(0)}_par{k}", ["1.png"]))) for k in range(3)]
[x.start() for x in th]; [x.join() for x in th]; t = tree(); print(t)
check("동시 3건 게시 모두 보존(충돌 재시도)", all(f"{d(0)}_par{k}" in t for k in range(3)) and all(res.values()))
for n in (f"{d(0)}_testA", f"{d(0)}_testB", f"{d(0)}_par0", f"{d(0)}_par1", f"{d(0)}_par2", "preview_x"): pass
print("RESULT", "ALL PASS" if ok else "FAILED"); sys.exit(0 if ok else 1)
