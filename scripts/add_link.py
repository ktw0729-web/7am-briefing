"""12/6 굿나잇 Threads 글에 영상 링크 답글 + 공개 전환 + 굿모닝·정오 글에 영상 링크가 있는지 확인."""
import os, sys, requests
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import threads_post as t
from youtube_upload import make_public
VID, ROOT = "M871kINepwo", "18655385986024714"
make_public(VID); print("RESULT YouTube 공개 전환 완료:", VID)
rid = t._publish(f"▶ 영상: https://youtu.be/{VID}", ROOT)
print("RESULT 답글 게시:", rid)
tok = t._tok()
for name, pid in (("굿모닝", "18109033232640968"), ("정오", "18136941982749024"), ("굿나잇(오늘)", ROOT)):
    j = requests.get(f"{t.API}/{pid}", params={"fields": "text", "access_token": tok}, timeout=30).json()
    txt = j.get("text", "?"); print("RESULT", name, "영상 링크 있음" if "youtu" in txt else "영상 링크 없음", "|", txt[:60].replace("\n", " "))
