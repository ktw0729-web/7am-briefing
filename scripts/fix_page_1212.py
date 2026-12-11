"""12/12 굿모닝 4번 이슈 정정: 웹페이지 문구 + 유튜브 설명란 정정 문구. Threads·인스타·영상은 건드리지 않음."""
import os, sys, json, re, subprocess, tempfile, html as H
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
import sitepage, cards
d = json.loads(subprocess.check_output(["git", "show", "66fe21a:history/pending_2026-12-12_morning.json"], cwd=R))
x = d["issues"][3]; assert "조희대" in x["title"]
x["subtitle"] = "대학가 입장 발표 이어지고, 외교부 장관 후보자 청문보고서 채택 무산"
x["summary"] = "국회에서 조희대 대법원장 탄핵소추안이 가결된 뒤 대학 학생회들이 사법부 독립 훼손을 우려하는 입장을 잇따라 냈고, 외교부 장관 후보자 인사청문 경과보고서 채택도 무산됐습니다."
x["narration"] = ("국회에서 조희대 대법원장에 대한 탄핵소추안이 가결된 뒤, 대학가에서 입장 발표가 이어지고 있습니다. 고려대와 전북대, 서울대 학생회 등은 사법부 독립을 훼손한다며 비판했고, 일부 진보 단체는 탄핵에 찬성하는 대자보를 붙였습니다.\n\n"
                  "전국 15개 대학 총학생회 대표가 모인 공동포럼은 긴급회의를 열어 대응 방안을 논의했습니다. 국회 외교통일위원회에서는 임웅순 외교부 장관 후보자의 인사청문 경과보고서 채택이 무산됐고, 여야는 이를 두고 공방을 벌였습니다.\n\n"
                  "청문회를 마친 뒤 3일 안에 보고서가 제출되지 않으면, 대통령은 재송부를 요청한 뒤 임명을 진행할 수 있습니다.")
NOTE = "정정: 4번 이슈 초기 요약·영상 나레이션에서 조희대 대법원장을 '전 교육부 장관'으로 잘못 표기했습니다. 올바른 직책은 대법원장입니다."
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
tmp = tempfile.mkdtemp()
g = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True)
g("clone", "-q", "--depth", "1", "--branch", "pages", f"https://x-access-token:{tok}@github.com/{repo}.git", ".")
site = os.path.join(tmp, "2026-12-12_morning")
old = open(f"{site}/index.html", encoding="utf-8").read()
m = re.search(r"사실관계는 원문 보도를 확인해 주세요\.(?:<br>(.*?))?</div></footer>", old, re.S)
credit = H.unescape(m.group(1) or "") if m else ""
imgs = {i: f"{i:02d}.jpg" for i in range(1, 11) if os.path.exists(f"{site}/{i:02d}.jpg")}
base = f"https://{repo.split('/')[0].lower()}.github.io/{repo.split('/')[1]}/"
out = sitepage.render(d["date_str"], d["edition_name"], d["intro"], d["issues"], imgs, cards.COLORS, base, "2026-12-12_morning", "https://youtu.be/" + d["video_id"], (credit + " · " if credit else "") + NOTE)
assert 'class="vid"' in out and out.count("<article") == 10
open(f"{site}/index.html", "w", encoding="utf-8").write(out)
u = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
g(*u, "add", "-A"); g(*u, "commit", "-qm", "page 2026-12-12_morning: add video link"); g("push", "-q", "origin", "pages")
print("RESULT 웹페이지 배포 완료 imgs", len(imgs))

from youtube_upload import Credentials, build
yt = build("youtube", "v3", credentials=Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"], client_id=os.environ["YT_CLIENT_ID"],
           client_secret=os.environ["YT_CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token"))
v = yt.videos().list(part="snippet", id=d["video_id"]).execute()["items"][0]["snippet"]
if "정정:" not in v["description"]:
    v["description"] = "※ " + NOTE + "\n\n" + v["description"]
    yt.videos().update(part="snippet", body={"id": d["video_id"], "snippet": {k: v[k] for k in ("title", "description", "categoryId")}}).execute()
print("RESULT 유튜브 설명란 정정 완료:", v["title"][:40])
