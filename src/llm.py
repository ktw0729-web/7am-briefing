"""요약용 LLM 공통 호출. 무료 경로만 사용한다.
순서(기본): Groq(gpt-oss-120b) -> Gemini -> Groq(gpt-oss-20b, 최후 예비). Cloudflare Workers AI 뉴런은 이미지 생성 전용이라 기본에서 뺐다.
- LLM_ORDER 환경변수로 순서를 바꿀 수 있다(토큰: groq, gemini, groq20, cf. cf는 명시했을 때만 쓴다).
- 응답을 parse(text)로 검사해 쓸 수 없는 결과(형식 오류·빈 결과)면 다음 모델로 넘어간다. 전부 실패하면 RuntimeError.
- 사용 모델과 AI 원문 응답(앞부분), 토큰·뉴런 사용량을 로그에 남긴다."""
import json, os, re, time, requests

CF_MODELS = [("@cf/openai/gpt-oss-120b", (31.818, 68.182)), ("@cf/meta/llama-3.3-70b-instruct-fp8-fast", (26.668, 204.805))]   # (입력, 출력) 뉴런/1천 토큰
GROQ_MODELS = ["openai/gpt-oss-120b"]   # llama-3.3-70b-versatile은 이 계정 모델 목록에 없음(404)
GROQ_SMALL = "openai/gpt-oss-20b"   # 품질이 낮아(요약 이유가 동어반복·수치와 모순) 마지막 예비로만
GROQ_TPM = {"openai/gpt-oss-120b": 8000, "openai/gpt-oss-20b": 8000}   # 무료 티어 분당 토큰(요청한 입력+max_tokens가 여기에 잡힘)
CHARS_PER_TOKEN = float(os.getenv("LLM_CHARS_PER_TOKEN", "1.3"))   # 실측 한글 프롬프트 약 1.4자/토큰 -> 약간 보수적으로              # 한글 프롬프트 토큰 추정(보수적)
NEURONS = 0.0   # 이 실행에서 쓴 Workers AI 뉴런 추정치(무료 한도: 하루 10,000, 이미지 생성과 공유)

def json_obj(text):
    t = (text or "").strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    return json.loads(t[t.find("{"): t.rfind("}") + 1])

def _norm(s):
    return re.sub(r"[\s·ㆍ・•\.,/()\[\]\-_&+~:]", "", str(s)).lower()

def match_rows(needed, got):
    """needed: 카테고리 이름 목록, got: 모델이 돌려준 행 목록(각 행에 'category'). {이름: 행}.
    1) 공백·가운뎃점·기호를 무시한 정규화 비교 2) 한쪽이 다른 쪽을 포함 3) 그래도 안 맞으면 응답 순서로 매칭."""
    out, used = {}, set()
    for how in ("exact", "contain", "order"):
        for i, nm in enumerate(needed):
            if nm in out: continue
            k = _norm(nm)
            for j, x in enumerate(got):
                if j in used: continue
                xn = _norm(x.get("category", ""))
                ok = (xn == k) if how == "exact" else ((bool(xn) and (xn in k or k in xn)) if how == "contain" else (j == i))
                if ok:
                    out[nm] = x; used.add(j)
                    if how != "exact": print(f"  카테고리 매칭({'포함' if how == 'contain' else '응답 순서'}): '{nm}' <- '{x.get('category', '')}'")
                    break
    miss = [n for n in needed if n not in out]
    print(f"카테고리 매칭: {len(out)}/{len(needed)}" + (f" (못 찾음: {miss})" if miss else ""))
    return out

def _chat(url, key, model, prompt, max_tokens, timeout):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens, "temperature": 0.2}
    if "gpt-oss" in model: body["reasoning_effort"] = "low"     # 추론 토큰을 줄여 한도·뉴런을 아낀다(요약·추출 용도라 충분)
    hdr = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    r = requests.post(url, headers=hdr, json=body, timeout=timeout)
    if r.status_code in (400, 422) and "reasoning" in r.text.lower() and "reasoning_effort" in body:
        body.pop("reasoning_effort"); r = requests.post(url, headers=hdr, json=body, timeout=timeout)   # 이 공급자가 지원하지 않으면 빼고 재시도
    if r.status_code != 200:
        raise RuntimeError(f"HTTP {r.status_code} {r.text[:200]}")
    j = r.json()
    msg = (j.get("choices") or [{}])[0].get("message") or {}
    text = msg.get("content") or ""
    if not text.strip():
        raise RuntimeError(f"빈 응답(finish={((j.get('choices') or [{}])[0]).get('finish_reason')}, 사용량 {j.get('usage')})")
    return text, j.get("usage") or {}

_USED = []   # (시각, 토큰): 최근 60초 Groq 사용량(분당 한도 대기용)

def _wait_window(tpm, need):
    """최근 60초 사용량 + 이번 요청(need)이 분당 한도를 넘으면 오래된 사용분이 빠질 때까지 기다린다."""
    while True:
        now = time.time(); _USED[:] = [(t, k) for t, k in _USED if now - t < 60]
        if sum(k for _, k in _USED) + need <= tpm or not _USED: return
        w = min(max(60 - (now - _USED[0][0]) + 1, 1), 65)
        print(f"Groq 분당 토큰 한도 대기 {w:.0f}초 (최근 1분 {sum(k for _, k in _USED)}토큰 + 이번 {need})"); time.sleep(w)

def _groq(model, prompt, max_tokens):
    """Groq 무료 분당 토큰 한도에 맞춘다: 응답 공간이 없으면 건너뛰고(다음 공급자로), 최근 1분 사용량이 많으면 기다리며, 429면 안내된 시간만큼 기다려 재시도."""
    tpm = GROQ_TPM.get(model, 8000); est = int(len(prompt) / CHARS_PER_TOKEN)
    room = tpm - est - 300
    need = int(os.getenv("LLM_MIN_OUT", "1500"))
    if room < need:
        raise RuntimeError(f"입력 약 {est}토큰 + 응답 공간 {need}토큰이 분당 한도 {tpm}를 넘어 건너뜀")
    mt = min(max_tokens, room)
    for k in range(3):
        _wait_window(tpm, est + mt)
        try:
            text, usage = _chat("https://api.groq.com/openai/v1/chat/completions", os.environ["GROQ_API_KEY"], model, prompt, mt, 120)
            _USED.append((time.time(), usage.get("total_tokens") or (est + mt))); return text, usage
        except RuntimeError as e:
            if "429" not in str(e) or k == 2: raise
            m = re.search(r"try again in ([\d.]+)(ms|s|m)\b", str(e)); w = 20.0
            if m: w = float(m.group(1)) * {"ms": 0.001, "s": 1, "m": 60}[m.group(2)]
            print(f"Groq 429 -> {w + 2:.0f}초 후 재시도"); time.sleep(min(w + 2, 70)); _USED.append((time.time(), tpm))

def _providers():
    order = [x.strip() for x in (os.getenv("LLM_ORDER") or "groq,gemini,groq20").split(",") if x.strip()]
    out = []
    for o in order:
        if o == "cf" and os.getenv("CF_ACCOUNT_ID") and os.getenv("CF_API_TOKEN"):
            u = f"https://api.cloudflare.com/client/v4/accounts/{os.environ['CF_ACCOUNT_ID']}/ai/v1/chat/completions"
            out += [("cf", m, lambda p, mt, m=m, u=u: _chat(u, os.environ["CF_API_TOKEN"], m, p, mt, 240)) for m, _ in CF_MODELS]
        elif o in ("groq", "groq20") and os.getenv("GROQ_API_KEY"):
            out += [("groq", m, lambda p, mt, m=m: _groq(m, p, mt)) for m in (GROQ_MODELS if o == "groq" else [GROQ_SMALL])]
        elif o == "gemini" and os.getenv("GEMINI_API_KEY"):
            def g(p, mt):
                from summarize import _gemini_once
                for k in range(2):
                    try: return _gemini_once(p), {}
                    except RuntimeError as e:
                        if k == 0: print("Gemini 실패 -> 60초 후 한 번 더:", str(e)[:150]); time.sleep(60)
                        else: raise
            out.append(("gemini", "gemini", g))
    return out

def available():
    return bool(_providers())

def generate(prompt, parse, label="", max_tokens=8000, log_chars=2500, min_out=1500):
    """parse(text) -> 결과(쓸 수 있으면) 또는 None/예외(쓸 수 없으면 다음 모델). 반환: (결과, '공급자:모델')."""
    global NEURONS
    os.environ["LLM_MIN_OUT"] = str(min_out)
    print(f"[LLM {label}] 프롬프트 {len(prompt)}자 (추정 {int(len(prompt) / CHARS_PER_TOKEN)}토큰), 공급자 순서: {[f'{a}:{b}' for a, b, _ in _providers()]}")
    errs = []
    for prov, model, fn in _providers():
        tag = f"{prov}:{model}"
        try:
            text, usage = fn(prompt, max_tokens)
        except Exception as e:
            print(f"[LLM {label}] {tag} 호출 실패: {str(e)[:220]}"); errs.append(f"{tag}: {str(e)[:80]}"); continue
        pi, po = usage.get("prompt_tokens"), usage.get("completion_tokens")
        extra = ""
        if prov == "cf" and pi is not None:
            rate = dict(CF_MODELS)[model]; n = (pi * rate[0] + (po or 0) * rate[1]) / 1000; NEURONS += n
            extra = f" · 입력 {pi}·출력 {po} 토큰 ≈ {n:.0f} 뉴런(이 실행 누계 {NEURONS:.0f}) · 글자/토큰 {len(prompt) / max(pi, 1):.2f}"
        elif pi is not None: extra = f" · 입력 {pi}·출력 {po} 토큰 (프롬프트 {len(prompt)}자 → 글자/토큰 {len(prompt) / max(pi, 1):.2f})"
        print(f"[LLM {label}] 사용 모델: {tag}{extra}\n[LLM {label}] AI 원문 응답(앞 {log_chars}자 / 전체 {len(text)}자):\n{text[:log_chars]}")
        try:
            res = parse(text)
        except Exception as e:
            print(f"[LLM {label}] {tag} 응답 해석 실패: {str(e)[:200]}"); errs.append(f"{tag}: 해석 실패"); continue
        if res is None:
            print(f"[LLM {label}] {tag} 결과가 비었거나 기준 미달 -> 다음 모델로"); errs.append(f"{tag}: 빈 결과"); continue
        return res, tag
    raise RuntimeError(f"[{label}] 모든 모델이 실패하거나 빈 결과: " + " | ".join(errs))
