"""12/7 굿모닝 웹페이지만 영상 링크(fVJKVah6NFg) 넣어 재배포. 다른 곳은 건드리지 않음."""
import os, sys, json, re, subprocess, tempfile, html as H
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
import sitepage, cards
d = json.loads(subprocess.check_output(["git", "show", "5afd9fa:history/pending_2026-12-07_morning.json"], cwd=R))
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
tmp = tempfile.mkdtemp()
g = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True)
g("clone", "-q", "--depth", "1", "--branch", "pages", f"https://x-access-token:{tok}@github.com/{repo}.git", ".")
site = os.path.join(tmp, "2026-12-07_morning")
old = open(f"{site}/index.html", encoding="utf-8").read()
m = re.search(r"사실관계는 원문 보도를 확인해 주세요\.(?:<br>(.*?))?</div></footer>", old, re.S)
credit = H.unescape(m.group(1) or "") if m else ""
imgs = {i: f"{i:02d}.jpg" for i in range(1, 11) if os.path.exists(f"{site}/{i:02d}.jpg")}
base = f"https://{repo.split('/')[0].lower()}.github.io/{repo.split('/')[1]}/"
out = sitepage.render(d["date_str"], d["edition_name"], d["intro"], d["issues"], imgs, cards.COLORS, base, "2026-12-07_morning", "https://youtu.be/" + d["video_id"], credit)
assert 'class="vid"' in out and out.count("<article") == 10
open(f"{site}/index.html", "w", encoding="utf-8").write(out)
u = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
g(*u, "add", "-A"); g(*u, "commit", "-qm", "page 2026-12-07_morning: add video link"); g("push", "-q", "origin", "pages")
print("RESULT 웹페이지 배포 완료 imgs", len(imgs))
import threads_post as t, requests
pid = "18353564944255369"; txt = requests.get(f"{t.API}/{pid}", params={"fields": "text", "access_token": t._tok()}, timeout=30).json().get("text", "")
print("RESULT Threads 본문 링크:", "있음" if "youtu" in txt else "없음", "|", txt[-120:].replace("\n", " "))
if "fVJKVah6NFg" not in txt: print("RESULT 답글:", t._publish("▶ 영상: https://youtu.be/fVJKVah6NFg", pid))
