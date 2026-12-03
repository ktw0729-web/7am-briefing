"""cards 브랜치 도구. 사용: python scripts/cards_tool.py ensure-test | remove 폴더명 [폴더명 ...] | list"""
import os, sys, tempfile, subprocess
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import cardhost
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
def tree():
    t = tempfile.mkdtemp(); g = lambda *a: subprocess.run(["git", *a], cwd=t, capture_output=True, text=True, check=True)
    g("init", "-q"); g("fetch", "-q", "--depth", "1", f"https://x-access-token:{tok}@github.com/{repo}.git", "cards"); g("checkout", "-q", "FETCH_HEAD")
    return sorted(x for x in os.listdir(t) if x != ".git")
cmd = sys.argv[1]
if cmd == "list": print("cards:", tree())
elif cmd == "remove":
    print("삭제 전:", tree()); print("삭제:", sys.argv[2:], cardhost.remove(sys.argv[2:])); print("삭제 후:", tree())
elif cmd == "ensure-test":
    src = tempfile.mkdtemp(); open(f"{src}/1.png", "wb").write(b"\x89PNG ensure-test")
    from datetime import datetime; from zoneinfo import ZoneInfo
    rid = f"{datetime.now(ZoneInfo('Asia/Seoul')):%Y%m%d}_ensuretest"
    urls = cardhost.publish(src, rid, ["1.png"]); print("올림:", urls)
    print("정상 상태 -> ensure:", cardhost.ensure(src, rid, urls, ["1.png"]) == urls)
    print("삭제:", cardhost.remove([rid]), "->", rid in tree())          # 주소를 일부러 없앤다
    new = cardhost.ensure(src, rid, urls, ["1.png"])                   # 없어진 주소 -> 재업로드 확인
    ok = rid in tree() and cardhost._alive(list(new.values())[0], tries=6)
    print("RESULT", "PASS(없으면 다시 올림)" if ok else "FAIL"); cardhost.remove([rid]); sys.exit(0 if ok else 1)
