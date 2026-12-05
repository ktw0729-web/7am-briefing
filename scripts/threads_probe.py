"""Threads 컨테이너 생성+상태 조회만(게시 안 함): 상태 필드 조회가 실제 API에서 되는지 확인."""
import os, sys, time, requests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import threads_post as t
tok = t._tok()
c = requests.post(f"{t.API}/me/threads", data={"media_type": "TEXT", "text": "probe (미게시)", "access_token": tok}, timeout=30)
print("create", c.status_code, list(c.json().keys()))
cid = c.json()["id"]
for i in range(4):
    r = requests.get(f"{t.API}/{cid}", params={"fields": "status,error_message", "access_token": tok}, timeout=30)
    print("status", i, r.status_code, r.json()); time.sleep(3)
