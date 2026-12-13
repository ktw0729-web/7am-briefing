"""읽기 전용: Threads /me 한 번만 호출(게시·컨테이너 없음)."""
import os, sys, requests
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))
import threads_post as t
r = requests.get(f"{t.API}/me", params={"fields": "id,username", "access_token": t._tok()}, timeout=30)
print("RESULT Threads /me:", r.status_code, r.text[:300])
