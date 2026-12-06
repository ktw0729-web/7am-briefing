"""이슈별 '사실적인 장면' 이미지를 Cloudflare Workers AI(FLUX.1 schnell)로 만든다. 무료 일일 한도(10,000 Neurons) 안에서 동작.
- CF_ACCOUNT_ID·CF_API_TOKEN이 없거나 생성에 실패하면 빈 값 -> 기존 방식(스톡 사진/분야 색상 배경)으로 대체된다.
- 무료 한도를 넘으면 Cloudflare가 오류를 돌려줄 뿐 과금되지 않는다(무료 플랜).
- 생성 이미지는 실제 사진이 아니므로 파일명을 'ai'로 시작하게 하고, 카드·영상에 'AI 생성 이미지'를 표시한다.
- FLUX는 한글을 제대로 못 그려서 간판·안내판에 깨진 글자가 나온다. 그래서
  1) 글자가 생기기 쉬운 사물(간판·전광판·현수막·화면 등)을 장면 문장에서 걷어내고, 얕은 심도(배경 흐림) 구도로 그리게 하며
  2) 생성 후 비전 모델(Llama 4 Scout)로 글자가 보이는지 검사해, 보이면 더 강한 구도로 다시 그린다(최대 MAX_TRIES회).
  검사 자체가 실패하면(한도 초과 등) 그 이미지를 그대로 쓴다."""
import os, io, re, json, base64, requests, concurrent.futures as cf
from datetime import datetime, timezone

MODEL = "@cf/black-forest-labs/flux-1-schnell"
VISION = "@cf/meta/llama-4-scout-17b-16e-instruct"   # 글자 검사용(작게 줄인 이미지 1장, 수십 Neurons)
STEPS = 4   # FLUX schnell 요금: 512x512 타일마다 (4.8 + 9.6 x 스텝) 뉴런 -> 1024x1024(4타일) 4스텝 = 172.8
# 하루(UTC 0시=한국 09시 초기화) 한도 10,000 뉴런을 굿모닝·정오·굿나잇 3판이 같이 쓴다. 요약 LLM은 Groq/Gemini로 옮겨 이미지 전용.
# 3판 x 10장 첫 생성 = 30 x (172.8 + 글자검사 약 40) ≈ 6,400. 글자 검사에 걸려 다시 그리는 것은 오늘 추정 사용량이 RETRY_BELOW 미만일 때만(나머지 판 몫을 남긴다).
COST_GEN = 4 * (4.8 + 9.6 * STEPS); COST_CHECK = 40; RETRY_BELOW = 5000
LEDGER = os.path.join("history", "cf_neurons_{day}.json")   # 오늘(UTC) 이 저장소 실행들이 쓴 추정 뉴런(수동 시험은 포함, 다른 곳 사용분은 모름)

def _day(): return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def used_today() -> float:
    try: return float(json.load(open(LEDGER.format(day=_day())))["neurons"])
    except Exception: return 0.0

def _add(n: float):
    try:
        os.makedirs("history", exist_ok=True); p = LEDGER.format(day=_day())
        json.dump({"neurons": round(used_today() + n, 1)}, open(p, "w"))
    except Exception: pass
MAX_TRIES = 2   # 글자가 보이면 한 번 더 그린다(첫 생성 포함 2회. 3회면 하루 3판에서 무료 한도를 넘길 수 있음)
# FLUX는 'no text' 같은 부정문을 잘 안 따르므로(오히려 글자를 떠올림) 글자 없는 구도를 긍정문으로 지시한다.
STYLE = ("Photorealistic editorial news photograph, natural light, documentary style, realistic colors. "
         "Shot on an 85mm lens at f/1.8 with very shallow depth of field: the main subject is sharp and the "
         "background melts into soft, creamy out-of-focus bokeh. All walls, panels, screens and surfaces are plain, "
         "blank and unmarked. Wordless image. "
         "People appear only as anonymous figures seen from behind or far away.")
STRONG = ("Tight close-up detail shot where the main object fills the frame, minimalist composition, "
          "plain blank background, extremely shallow depth of field. ")
# 글자가 생기기 쉬운 표현 -> 글자 없는 표현(장면 문장 안에서 바꿔치기)
_HELD = r"(picket\s+signs?|signs?|banners?|placards?|posters?|flags?)"
_UNTIL = r"[^,.;]*?(?=\s+(?:in|at|on|under|inside|near)\b|[,.;]|$)"   # 'showing ...' 뒤 장소 표현은 남긴다
_TEXTY = [
    (rf"\b(holding|carrying|raising|waving)\s+(up\s+)?{_HELD}(\s+and\s+{_HELD})?", "raising their fists"),
    (rf"\b(departure|arrival|information|destination|electronic|digital|led)\s+(boards?|signs?|displays?|screens?)(\s+(showing|displaying|with)\s+{_UNTIL})?", "overhead ceiling lights"),
    (rf"\b(screens?|monitors?|displays?|tv|television)\s+(showing|displaying|with)\s+{_UNTIL}", "softly glowing blank screens"),
    (r"\b(stock\s+)?(tickers?|ticker\s+boards?|stock\s+boards?|quotation\s+boards?)\b", "glowing blurred colored lights"),
    (r"\b(neon\s+signs?|picket\s+signs?|sign\s*boards?|signage|signs?|billboards?|banners?|placards?|posters?)\b", "blurred colored lights"),
    (r"\b(newspapers?|headlines?|magazines?|menus?|labels?|name\s*tags?|name\s*plates?|license\s+plates?)\b", "plain objects"),
    (r"\b(storefronts?|shop\s*fronts?)\b", "blurred shop windows"),
    (r"\b(banknotes?|currency\s+notes?)\b", "coins"),
    (r"\b(documents?|papers?|contracts?|reports?)\s+(with|showing)\s+[^,.;]+", "blank papers"),
]
FALLBACK = {   # 요약에 scene이 없을 때(샘플 데이터 등) 분야별 기본 장면
    "경제": "Morning light on glass office towers in a downtown financial district, seen from street level",
    "산업": "Inside a modern factory with robotic arms and workers in safety gear seen from behind",
    "국제": "Rows of shipping containers and cargo cranes at a large international port under a cloudy sky",
    "기술": "Close-up of a semiconductor wafer and circuit boards on a clean-room workbench, cool blue light",
    "사회": "Anonymous pedestrians in winter coats crossing a city crosswalk, seen from behind at a distance",
}

def enabled() -> bool:
    return bool(os.getenv("CF_ACCOUNT_ID") and os.getenv("CF_API_TOKEN"))

def _clean(scene: str) -> str:
    """장면 문장에서 글자가 생기기 쉬운 사물을 글자 없는 사물로 바꾼다."""
    s = scene
    for pat, rep in _TEXTY:
        s = re.sub(pat, rep, s, flags=re.I)
    s = re.sub(r",?\s*\b(no|without)\s+(any\s+)?(visible\s+)?(text|words?|letters?|numbers?|logos?|flags?|signs?)\b[^,.;]*", "", s, flags=re.I)
    return re.sub(r"\s{2,}", " ", s).strip(" ,.")

def _no_korea(s: str) -> str:
    """재생성용: 'in South Korea'·'Korean' 같은 단서가 한글 간판을 불러오므로 뺀다."""
    s = re.sub(r"\b(Seoul|Busan|Incheon|Daejeon|Daegu|Gwangju|Ulsan)\b,?\s*", "", s, flags=re.I)
    s = re.sub(r",?\s*\b(in|across|of)\s+(South\s+)?Korea(n)?\b", "", s, flags=re.I)
    s = re.sub(r",\s*(South\s+)?Korea\b", "", s, flags=re.I)
    s = re.sub(r"\b(South\s+)?Korean\s+", "", s, flags=re.I)
    return re.sub(r"\s{2,}", " ", s).strip(" ,.")

def _run(model: str, payload: dict, timeout=120) -> dict:
    url = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/run/{model}"
    r = requests.post(url, headers={"Authorization": f"Bearer {os.environ['CF_API_TOKEN']}"}, json=payload, timeout=timeout)
    try:
        j = r.json()
    except ValueError:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:150]}")
    if not j.get("success"):
        raise RuntimeError(f"HTTP {r.status_code} {str(j.get('errors'))[:200]}")
    return j.get("result") or {}

def _one(prompt: str, dest: str) -> str:
    res = _run(MODEL, {"prompt": prompt[:2000], "steps": STEPS}); _add(COST_GEN)
    if not res.get("image"):
        raise RuntimeError("이미지 없음")
    with open(dest, "wb") as f:
        f.write(base64.b64decode(res["image"]))
    return dest

def _small_b64(path: str) -> str:
    """검사용으로 작게 줄여(토큰·Neurons 절약) base64 JPEG로."""
    try:
        from PIL import Image
        im = Image.open(path).convert("RGB")
        im.thumbnail((640, 640))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=85)
        return base64.b64encode(buf.getvalue()).decode()
    except Exception:
        with open(path, "rb") as f:
            return base64.b64encode(f.read()).decode()

def has_text(path: str):
    """이미지에 글자(간판·화면 글씨·깨진 글자 포함)가 보이면 True, 없으면 False, 검사 실패면 None."""
    q = ("Look at this photo. Does it contain noticeable writing that a viewer would see as text: letters, words, "
         "numbers, Korean/Hangul or other script, including garbled or fake-looking characters on signs, boards, "
         "screens, banners or papers? Ignore tiny markings on small parts and shapes too blurred to look like characters. "
         "Answer with exactly one word: YES or NO.")
    try:
        _add(COST_CHECK)
        res = _run(VISION, {"messages": [{"role": "user", "content": [
            {"type": "text", "text": q},
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + _small_b64(path)}}]}],
            "max_tokens": 5, "temperature": 0}, timeout=60)
        ans = str(res.get("response", "")).strip().upper()
        if ans.startswith("YES"):
            return True
        if ans.startswith("NO"):
            return False
        print("글자 검사 응답 해석 불가:", ans[:40])
        return None
    except Exception as e:
        print("글자 검사 실패(그대로 사용):", e)
        return None

def _make(i: int, scene: str, outdir: str, event: str = "") -> str:
    dest = os.path.join(outdir, f"ai{i:02d}.jpg")
    base = _clean(scene)
    if event and event.lower() not in base.lower(): base = f"{event}: {base}"   # 사건 유형을 맨 앞에 둬 장면이 기사 핵심에서 벗어나지 않게
    for t in range(1, MAX_TRIES + 1):
        prompt = f"{base}. {STYLE}" if t == 1 else f"{STRONG}{_no_korea(base)}. {STYLE}"
        _one(prompt, dest)
        txt = has_text(dest)
        print(f"AI 이미지 {i}: {t}번째 생성, 글자 검사={txt}")
        if txt is not True:
            return dest
        if used_today() >= RETRY_BELOW:
            print(f"AI 이미지 {i}: 오늘 추정 사용 {used_today():.0f} 뉴런 -> 다시 그리지 않고 이 이미지 사용(다음 판 몫 보호)"); return dest
    print(f"AI 이미지 {i}: {MAX_TRIES}회 모두 글자 감지 -> 마지막(클로즈업) 이미지 사용")
    return dest

def make_all(issues: list, outdir: str, skip=()) -> dict:
    """{이슈번호: [이미지 경로]}. skip에 든 번호(이미 사진/일러스트가 있는 이슈)는 만들지 않는다. 개별 실패는 건너뛴다."""
    res = {}
    def job(i, x):
        scene = (x.get("scene") or "").strip() or FALLBACK.get(x.get("category"), FALLBACK["사회"])
        try:
            return i, _make(i, scene, outdir, str(x.get("event_en") or "").strip())
        except Exception as e:
            print(f"AI 이미지 {i} 실패(기존 방식으로 대체):", e)
            return i, None
    targets = [(i, x) for i, x in enumerate(issues, 1) if i not in set(skip)]
    try:
        with cf.ThreadPoolExecutor(max_workers=3) as ex:
            for i, p in ex.map(lambda t: job(*t), targets):
                if p:
                    res[i] = [p]
    except Exception as e:
        print("AI 이미지 생성 중단:", e)
    print(f"AI 이미지 {len(res)}/{len(targets)}개 생성 · 오늘(UTC) 추정 누계 {used_today():.0f}/10000 뉴런")
    return res

def is_ai(path) -> bool:
    return bool(path) and os.path.basename(str(path)).startswith("ai")
