"""12/12 굿모닝판 내리기(사용자 요청): YouTube 비공개, 웹페이지 제거, Threads·Instagram 해당 게시물 삭제 시도."""
import os, sys, tempfile, subprocess, shutil, requests, datetime as dt
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
VID, DIRN = "p-ZuhQK1lVI", "2026-12-12_morning"
lo, hi = dt.datetime(2026, 12, 11, 20, 0, tzinfo=dt.timezone.utc), dt.datetime(2026, 12, 11, 23, 48, tzinfo=dt.timezone.utc)   # 05:00~08:48 KST
# 1) YouTube 비공개(삭제 아님)
from youtube_upload import Credentials, build
yt = build("youtube", "v3", credentials=Credentials(None, refresh_token=os.environ["YT_REFRESH_TOKEN"], client_id=os.environ["YT_CLIENT_ID"],
           client_secret=os.environ["YT_CLIENT_SECRET"], token_uri="https://oauth2.googleapis.com/token"))
yt.videos().update(part="status", body={"id": VID, "status": {"privacyStatus": "private", "selfDeclaredMadeForKids": False}}).execute()
print("RESULT YouTube 비공개 전환 완료")
# 2) 웹페이지 제거(pages 브랜치에서 디렉터리 삭제; 기록은 git에 남음)
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
tmp = tempfile.mkdtemp(); g = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True, text=True)
g("clone", "-q", "--depth", "1", "--branch", "pages", f"https://x-access-token:{tok}@github.com/{repo}.git", ".")
if os.path.isdir(f"{tmp}/{DIRN}"):
    shutil.rmtree(f"{tmp}/{DIRN}"); u = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
    g(*u, "add", "-A"); g(*u, "commit", "-qm", "takedown " + DIRN); g("push", "-q", "origin", "pages"); print("RESULT 웹페이지 제거 완료")
else: print("RESULT 웹페이지 이미 없음")
def inwin(ts): t = dt.datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S%z"); return lo <= t <= hi
# 3) Threads: 시간대 안의 내 글(본문+답글)을 찾아 삭제
import threads_post as t
T = t.API; tk = t._tok()
r = requests.get(f"{T}/me/threads", params={"fields": "id,text,timestamp,permalink", "limit": 50, "access_token": tk}, timeout=30).json()
cand = [x for x in r.get("data", []) if inwin(x["timestamp"])]
print("Threads 후보:", [(x["id"], x["timestamp"][11:19], (x.get("text") or "")[:25]) for x in cand])
for x in cand:
    d = requests.delete(f"{T}/{x['id']}", params={"access_token": tk}, timeout=30)
    print("RESULT Threads 삭제", x["id"], d.status_code, d.text[:120])
# 4) Instagram: 같은 시간대의 해당 게시물 삭제 시도(Graph API는 게시물 삭제를 지원하지 않을 수 있음)
import instagram_post as ig
r = requests.get(f"{ig.API}/{os.environ['IG_USER_ID']}/media", params={"fields": "id,caption,timestamp,permalink", "limit": 20, "access_token": ig._tok()}, timeout=30).json()
cand = [x for x in r.get("data", []) if inwin(x["timestamp"].replace("+0000", "+00:00").replace("+0000", "+0000"))] if r.get("data") else []
print("Instagram 후보:", [(x["id"], x["timestamp"], x.get("permalink")) for x in cand], r.get("error"))
for x in cand:
    d = requests.delete(f"{ig.API}/{x['id']}", params={"access_token": ig._tok()}, timeout=30)
    print("RESULT Instagram 삭제 시도", x["id"], d.status_code, d.text[:160], x.get("permalink"))
