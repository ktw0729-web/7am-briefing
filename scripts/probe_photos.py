"""12/6 굿나잇 01·09번 사진 후보를 새 태그 검증으로 찾아 probe 브랜치에 올린다(눈으로 확인용, 페이지 변경 없음)."""
import os, sys, json, subprocess, shutil, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import images
d = json.loads(subprocess.check_output(["git", "show", "4cf5f0a:history/pending_2026-12-06_evening.json"]))
out = tempfile.mkdtemp()
for i in (1, 9):
    kws = d["issues"][i - 1]["image_keywords"]
    for kw in kws:
        for u in images._search(kw): print(f"HIT {i} [{kw}] {u}")
    got = images.fetch(kws, f"{out}/c{i:02d}", n=3)
    print(f"RESULT 이슈 {i}: 후보 {len(got)}장", got)
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
url = f"https://x-access-token:{tok}@github.com/{repo}.git"
g = lambda *a: subprocess.run(["git", *a], cwd=out, check=True, capture_output=True, text=True)
g("init", "-q", "-b", "probe"); g("config", "user.name", "bot"); g("config", "user.email", "b@x"); g("add", "."); g("commit", "-qm", "probe")
g("push", "-q", "--force", url, "probe"); print("RESULT probe 브랜치에 올림")
