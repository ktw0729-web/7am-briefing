"""이슈별 이미지 확보. Pixabay(우선) 또는 Pexels 무료 API 사용.
키가 없거나 실패하면 빈 리스트 -> 카드가 분야 색상 일러스트로 대체."""
import os, re, requests

def provider() -> str:
    if os.getenv("PIXABAY_API_KEY"):
        return "Pixabay"
    if os.getenv("PEXELS_API_KEY"):
        return "Pexels"
    return ""

# 내용과 무관한 국기·외국 랜드마크 사진이 걸리는 것을 막기 위한 태그 필터 (Pixabay는 hit마다 tags 제공)
_BAD_TAGS = ("hammer", "egg", "eggs", "chess", "puzzle", "domino", "dominoes", "concept", "metaphor", "abstract", "3d", "render", "symbol", "symbolic",
             "flag", "flags", "banner", "germany", "german", "deutschland", "reichstag", "bundestag",
             "usa", "american flag", "eu flag", "european union", "union jack", "united kingdom")

def _bad(tags: str, kw: str) -> bool:
    words = set(w.strip() for w in tags.lower().replace(",", " ").split())
    k = set(kw.lower().split())
    return any(b in words and b not in k for b in _BAD_TAGS if " " not in b)

# 검색어에서 '내용'이 아닌 장소·수식 단어(이것만 겹쳐서 걸린 사진은 엉뚱한 사진이다)
_GENERIC = {"south", "korea", "korean", "seoul", "sejong", "busan", "city", "street", "the", "of", "in", "a", "an", "and", "with", "at", "on", "for", "night", "day", "view", "scene", "modern", "new"}

def _stem(w: str) -> str:
    return w[:-1] if w.endswith("s") and len(w) > 3 else w

def _relevant(tags: str, kw: str) -> bool:
    """사진 태그에 검색어의 핵심 단어(장소·수식어 제외)가 절반 이상 있어야 쓴다. 핵심 단어가 없는 검색어는 통과."""
    core = {_stem(w) for w in kw.lower().split() if w not in _GENERIC}
    if not core: return True
    tg = {_stem(w.strip()) for w in tags.lower().replace(",", " ").split()}
    hit = sum(1 for c in core if c in tg or any(t.startswith(c) or c.startswith(t) for t in tg if len(t) > 3 and len(c) > 3))
    return hit >= (len(core) if len(core) <= 2 else -(-len(core) * 3 // 5))   # (12/7 정오: 'cyber attack'에서 'attack'만 겹친 망치·달걀 사진이 통과했다 -> 2단어면 둘 다, 그 이상이면 60% 이상)
    # 핵심 단어 절반 이상(올림)이 태그에 있어야 함: 'port'만 겹친 야경 다리 사진 등을 거른다

def _search(kw: str, strict: bool = True, k: int = 2) -> list[str]:
    if os.getenv("PIXABAY_API_KEY"):
        r = requests.get("https://pixabay.com/api/", params={
            "key": os.environ["PIXABAY_API_KEY"], "q": kw, "image_type": "photo",
            "orientation": "horizontal", "safesearch": "true", "per_page": 20}, timeout=20)
        r.raise_for_status()
        # 기본 정렬(관련도순) 사용 + 국기 등 엉뚱한 태그 제외
        hits = [h for h in r.json().get("hits", []) if not _bad(h.get("tags", ""), kw) and (not strict or _relevant(h.get("tags", ""), kw))]
        return [h["largeImageURL"] for h in hits[:k]]
    r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": os.environ["PEXELS_API_KEY"]},
                     params={"query": kw, "per_page": 10, "orientation": "landscape"}, timeout=20)
    r.raise_for_status()
    return [p["src"]["large"] for p in r.json().get("photos", []) if not strict or _relevant(p.get("alt", "") or "", kw)][:k]

def fetch(keywords: list[str], dest_prefix: str, n: int = 3) -> list[str]:
    if not provider() or not keywords:
        return []
    paths = []
    try:
        for kw in keywords:
            for url in _search(kw):
                if len(paths) >= n:
                    break
                img = requests.get(url, timeout=30)
                img.raise_for_status()
                path = f"{dest_prefix}_{len(paths)}.jpg"
                open(path, "wb").write(img.content)
                paths.append(path)
            if len(paths) >= n:
                break
    except Exception as e:
        print("이미지 가져오기 실패(무시):", e)
    return paths

# AI 이미지(Cloudflare)가 없을 때의 무료 사진 대체: 사건 유형(event_en) -> 제목 속 주제 -> 분야 일반 -> 분야 대표 사진 순.
_TOPIC = [(r"사이버|해킹|랜섬|정보 ?유출|(?<!국가)보안(?!법)", "server room data center"), (r"비트코인|암호화폐|가상자산", "bitcoin coin"), (r"장마|우박|강풍|태풍|폭우|호우|(?<![가-힣])비(?![가-힣])", "rain storm"), (r"폭설|한파|강추위|(?<![가-힣])눈(?![가-힣])", "snow winter cold"), (r"산불", "forest fire"),
          (r"지진", "earthquake damage"), (r"폭염|무더위", "heat wave sun"), (r"미세먼지", "smog city"), (r"환율|달러", "dollar banknotes"),
          (r"금리|연준|한국은행", "bank interest rate"), (r"수출|무역|항만|물류", "container port ship"), (r"반도체|칩", "semiconductor chip"),
          (r"배터리", "battery"), (r"유조선|호르무즈|해협", "oil tanker sea"), (r"전쟁|공습|미사일", "military"), (r"선거|투표", "ballot box voting"),
          (r"탄핵|재판|법원|검찰", "courthouse law"), (r"화재", "fire firefighter"), (r"교통|사고", "traffic road")]
_CAT = {"경제": ["economy money", "stock market chart"], "국제": ["world globe", "international diplomacy meeting"],
        "기술": ["technology", "computer circuit"], "사회": ["city people", "street crowd"], "산업": ["factory industry", "manufacturing"]}
_DEFAULT = {"경제": "business finance", "국제": "earth globe", "기술": "technology", "사회": "city", "산업": "factory"}

def fallback(issue: dict, dest: str, used: set) -> list[str]:
    """{dest}_0.jpg 한 장을 받는다. used에 든 사진(URL)은 같은 판에서 다시 쓰지 않는다. 언론사 사진은 쓰지 않는다. 못 찾으면 []."""
    if not provider(): return []
    ev = str(issue.get("event_en") or "").strip(); title = issue.get("title", "")
    tiers = [(w, True) for r, w in _TOPIC if re.search(r, title)] + ([(ev, True)] if ev else []) \
        + [(q, False) for q in _CAT.get(issue.get("category"), [])] + [(_DEFAULT.get(issue.get("category"), "city"), False)]
    for kw, strict in tiers:
        try:
            for url in _search(kw, strict, 8):
                if url in used: continue
                img = requests.get(url, timeout=30); img.raise_for_status()
                open(f"{dest}_0.jpg", "wb").write(img.content); used.add(url)
                print(f"무료 사진 대체: {kw!r} ({'엄격' if strict else '일반'})"); return [f"{dest}_0.jpg"]
        except Exception as e:
            print("무료 사진 검색 실패:", kw, str(e)[:80])
    return []
