"""threads_post 재시도 로직 모의 시험(네트워크·게시 없음): 4279009가 두 번 나도 새 컨테이너로 복구되는지."""
import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
os.environ["THREADS_ACCESS_TOKEN"] = "x"
import threads_post as t
t.time.sleep = lambda s: None
class R:
    def __init__(s, code, j): s.status_code, s._j, s.ok, s.text = code, j, code == 200, str(j)
    def json(s): return s._j
calls = {"create": 0, "publish": 0}
def post(url, data=None, timeout=0):
    if url.endswith("/threads"): calls["create"] += 1; return R(200, {"id": f"c{calls['create']}"})
    calls["publish"] += 1
    return R(200, {"id": "post1"}) if calls["create"] >= 3 else R(400, {"error": {"error_subcode": 4279009}})
t.requests = types.SimpleNamespace(post=post, get=lambda *a, **k: R(200, {"status": "FINISHED"}), RequestException=Exception)
assert t._publish("hi") == "post1" and calls["create"] == 3, calls      # 컨테이너 3번째에서 성공
calls.update(create=0, publish=0)
post2 = lambda url, data=None, timeout=0: R(400, {"e": 1}) if not url.endswith("/threads") else R(200, {"id": "c"})
t.requests.post = post2
try: t._publish("hi", image_url="u"); raise SystemExit("실패해야 함")
except RuntimeError: pass
print("OK")
