"""Threads API 게시: 첫 글(헤드라인 목록) + 답글(이슈별 요약)."""
import os, time, requests
import brand

API = "https://graph.threads.net/v1.0"

class PermError(RuntimeError):
    """권한·토큰·앱 제한 오류: 재시도해도 소용없고 호출만 늘리므로 즉시 중단한다."""

def _perm(j):
    e = j.get("error") if isinstance(j, dict) else None
    return bool(e) and (e.get("code") in (10, 190, 200, 102, 4) or e.get("error_subcode") in (5258006,) or e.get("type") == "OAuthException")

def _tok():
    return "".join(os.environ["THREADS_ACCESS_TOKEN"].split()).strip("\"'")  # 붙여넣기 중 섞인 공백·줄바꿈·따옴표 제거

def _wait_ready(cid, tok, limit=60):
    """컨테이너가 FINISHED가 될 때까지 상태를 조회(공식 권장). 조회 자체가 안 되면(생성 직후 전파 지연) 계속 기다린다."""
    st = "?"
    for _ in range(limit // 4):
        try:
            j = requests.get(f"{API}/{cid}", params={"fields": "status,error_message", "access_token": tok}, timeout=30).json()
            if _perm(j): raise PermError(f"Threads 권한 오류: {j}")
            st = j.get("status", "?")
            if st == "FINISHED": return
            if st in ("ERROR", "EXPIRED"): raise RuntimeError(f"컨테이너 {st}: {j.get('error_message')}")
        except PermError: raise
        except requests.RequestException: pass
        time.sleep(4)
    print(f"컨테이너 {cid} 상태 확인 시간 초과(마지막 상태 {st}) -> 게시 시도")

def _publish_once(text, reply_to, image_url, tok):
    data = {"media_type": "IMAGE" if image_url else "TEXT", "access_token": tok}
    if text: data["text"] = text[:500]
    if image_url: data["image_url"] = image_url
    if reply_to: data["reply_to_id"] = reply_to
    c = requests.post(f"{API}/me/threads", data=data, timeout=30); cj = c.json()
    if _perm(cj): raise PermError(f"Threads 권한 오류 {c.status_code}: {cj}")
    if "id" not in cj:
        raise RuntimeError(f"Threads 컨테이너 생성 실패 {c.status_code}: {cj}")
    _wait_ready(cj["id"], tok)
    for _ in range(2):
        r = requests.post(f"{API}/me/threads_publish", data={"creation_id": cj["id"], "access_token": tok}, timeout=30)
        if r.ok: return r.json()["id"]
        try:
            if _perm(r.json()): raise PermError(f"Threads 권한 오류 {r.status_code}: {r.text}")
        except ValueError: pass
        time.sleep(8)
    raise RuntimeError(f"Threads 게시 실패 {r.status_code}: {r.text}")

def _publish(text, reply_to=None, image_url=None):
    """12/5 굿모닝판: 컨테이너는 만들어졌는데 게시 시점에 'Media Not Found'(4279009)가 이미지·텍스트 모두에서 났다(API 쪽 일시 장애).
    같은 컨테이너만 재시도하지 않고 컨테이너를 새로 만들어 간격을 늘려가며 다시 시도한다."""
    tok = _tok(); err = None
    for wait in (0, 15):   # 최대 1회 재시도(컨테이너 새로 생성). 권한 오류는 재시도 없음
        time.sleep(wait)
        try:
            return _publish_once(text, reply_to, image_url, tok)
        except PermError: raise
        except RuntimeError as e:
            err = e; print(f"Threads 게시 재시도({wait}초 뒤 다음 시도):", str(e)[:200])
    raise err

def _publish_safe(text, reply_to, image_url, image_only=False):
    """이미지 게시가 실패하면 텍스트만으로 게시해 스레드가 끊기지 않게 한다. image_only면 이미지에는 글을 붙이지 않는다."""
    if image_url:
        try:
            return _publish("" if image_only else text, reply_to, image_url)
        except PermError: raise
        except Exception as e:
            print("이미지 게시 실패, 텍스트로 대체:", e)
    return _publish(text, reply_to)

def post_thread(date_str, intro, issues, link="", images=None, page_url=""):
    images = images or {}
    top = f"📰 {date_str} {brand.current['name']}\n{intro}\n" + (f"📖 기사 상세: {page_url}\n" if page_url else "") + (f"▶ 영상: {link}\n" if link else "") + "\n"
    head = top
    for i, x in enumerate(issues, 1):   # 500자 제한: 줄 단위로 넣고 넘치면 그만둔다
        ln = f"{i}. [{x['category']}] {x['title']}\n"
        if len(head) + len(ln) > 500:
            break
        head += ln
    head = head.rstrip()
    root = _publish_safe(head, None, images.get("00_cover.png"))
    prev = root
    for i, x in enumerate(issues, 1):
        body = f"{i}. [{x['category']}] {x['title']}\n{x['summary']}\n(참고: {', '.join(x.get('sources', []))})"
        prev = _publish_safe(body, prev, images.get(f"{i:02d}.png"))
        time.sleep(2)
    return root
