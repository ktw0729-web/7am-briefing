"""12/6 굿나잇 웹페이지만 수정: 01·09 사진 교체, 07은 제목과 맞는 요약 본문 사용, 영상 링크 유지. (Threads·인스타·유튜브는 건드리지 않음)"""
import os, sys, json, re, subprocess, tempfile, shutil
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
import sitepage, cards
d = json.loads(subprocess.check_output(["git", "show", "4cf5f0a:history/pending_2026-12-06_evening.json"], cwd=R))
issues = d["issues"]
issues[6].pop("article", None); issues[6].pop("article_urls", None)      # 07: 제목과 다른 기사(경총 조사)로 쓴 본문 제거 -> 요약 나레이션 사용
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
url = f"https://x-access-token:{tok}@github.com/{repo}.git"
tmp = tempfile.mkdtemp()
g = lambda *a, **k: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True, **k)
g("clone", "-q", "--depth", "1", "--branch", "pages", url, ".")
site = os.path.join(tmp, "2026-12-06_evening")
old = open(f"{site}/index.html", encoding="utf-8").read()
m = re.search(r"사실관계는 원문 보도를 확인해 주세요\.(?:<br>(.*?))?</div></footer>", old, re.S)
credit = __import__("html").unescape(m.group(1) or "") if m else ""
for no, f in ((1, "c01_1.jpg"), (9, "c09_1.jpg")):     # 눈으로 확인한 후보(probe 브랜치)
    raw = subprocess.check_output(["git", "show", f"origin/probe:{f}"], cwd=R)
    p = os.path.join(tempfile.gettempdir(), f); open(p, "wb").write(raw)
    sitepage._jpg(p, f"{site}/{no:02d}.jpg")
imgs = {i: f"{i:02d}.jpg" for i in range(1, 11) if os.path.exists(f"{site}/{i:02d}.jpg")}
base = f"https://{repo.split('/')[0].lower()}.github.io/{repo.split('/')[1]}/"
html = sitepage.render(d["date_str"], d["edition_name"], d["intro"], issues, imgs, cards.COLORS, base, "2026-12-06_evening",
                       "https://youtu.be/M871kINepwo", credit)
assert 'class="vid"' in html and html.count("<article") == 10
open(f"{site}/index.html", "w", encoding="utf-8").write(html)
g("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com", "add", "-A")
g("-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com", "commit", "-qm", "page 2026-12-06_evening: fix photos 01/09, issue 07 body")
g("push", "-q", "origin", "pages"); print("RESULT 웹페이지 수정 배포 완료. credit:", credit[:80], "| imgs", len(imgs))
