"""읽기 전용: Threads·Instagram 토큰이 지금 살아 있는지 확인(앱 제한 여파 점검). 게시 없음."""
import os, sys, requests
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import threads_post as t, instagram_post as ig
r = requests.get(f"{t.API}/me", params={"fields": "id,username", "access_token": t._tok()}, timeout=30)
print("RESULT Threads /me:", r.status_code, r.text[:200])
r = requests.get(f"{t.API}/me/threads", params={"fields": "id", "limit": 1, "access_token": t._tok()}, timeout=30)
print("RESULT Threads 목록:", r.status_code, r.text[:160])
r = requests.get(f"{ig.API}/{os.environ['IG_USER_ID']}", params={"fields": "id,username", "access_token": ig._tok()}, timeout=30)
print("RESULT Instagram:", r.status_code, r.text[:200])
