"""요약·나레이션 사실 검증(12/12 '조희대 전 교육부 장관' 오류 재발 방지).
요약 단계는 헤드라인만 보고 쓰므로 직책·기관·수치를 지어낼 수 있다. 원문 본문(article.enrich가 읽은 것)을 근거로
1) 규칙 검사(무료·외부 장애 무관): 기관+직책, '전 ○○' 표기, 단위 있는 수치가 원문에 없으면 의심으로 표시한다.
2) 의심이 있으면 LLM(llm.generate: Groq→Gemini 순 폴백)에게 원문만 근거로 소제목·요약·나레이션을 다시 쓰게 하고 규칙을 다시 검사한다."""
import re, json

_ROLE = r"(?:장관|차관|대법원장|대법관|헌법재판소장|검찰총장|경찰청장|국세청장|처장|청장|총리|대통령|의장|위원장|총재|은행장|회장|사장)"
_PAT = [re.compile(r"[가-힣A-Za-z]{2,10}(?:부|처|청|원|위원회|은행|공사|공단)\s?" + _ROLE),   # 교육부 장관, 한국은행 총재
        re.compile(r"전\s?" + _ROLE),                                                       # 전 장관, 전 대통령
        re.compile(r"\d[\d,]*(?:\.\d+)?\s?(?:%|퍼센트|조|억|만|명|개|원|달러|위|배|건|곳|채|세|년|개월|주)")]   # 수치

def _norm(t): return re.sub(r"[\s,]", "", t or "")

def flags(x: dict, src: str) -> list:
    """요약·소제목·나레이션에서 원문에 없는 직책·기관·수치를 찾는다."""
    s = _norm(src); out = []
    for field in ("subtitle", "summary", "narration"):
        for p in _PAT:
            for m in p.finditer(x.get(field, "") or ""):
                w = m.group(0)
                if _norm(w) not in s and w not in out: out.append(w)
    return out

PROMPT = """아래 '원문'만 근거로 뉴스 이슈의 소제목·요약·나레이션을 다시 써라. 기존 글에 원문에 없는 내용이 섞여 있다: {bad}
규칙:
- 원문에 있는 사실·인물·직책·기관·수치만 쓴다. 원문에 없는 직책(예: 전 ○○ 장관)이나 수치는 절대 쓰지 않는다.
- 제목({title})이 다루는 사건을 그대로 다룬다.
- subtitle: 25자 안팎 한 줄. summary: 2문장. narration: 3단락(빈 줄 \\n\\n로 구분), 합쇼체('~했습니다', '~입니다'), 문장 끝은 존댓말.
- 오직 JSON만: {{"subtitle": "", "summary": "", "narration": ""}}

[기존 글]
소제목: {subtitle}
요약: {summary}
나레이션: {narration}

[원문]
{src}
"""

def check(issues: list) -> int:
    """issues를 검사해 의심 이슈의 글을 원문 기준으로 고친다. 고친 이슈 수를 돌려준다. (원문을 못 읽은 이슈는 검사 불가라 건너뜀)"""
    import llm
    from summarize import polite_fix
    fixed = 0
    for no, x in enumerate(issues, 1):
        src = x.pop("_src", "")
        if not src: continue
        bad = flags(x, src)
        if not bad: continue
        print(f"사실 검증: 이슈 {no} 원문에 없는 표현 {bad} -> 원문 기준으로 다시 작성")
        def ok(text):
            d = json.loads(text[text.find("{"): text.rfind("}") + 1])
            if not (isinstance(d, dict) and all(str(d.get(k, "")).strip() for k in ("subtitle", "summary", "narration"))): return None
            f = flags(d, src)
            if f: print("  새 글에도 원문에 없는 표현:", f); return None   # 새 글도 규칙을 통과해야 쓴다
            return d
        try:
            d, tag = llm.generate(PROMPT.format(bad=", ".join(bad), title=x["title"], subtitle=x.get("subtitle", ""), summary=x.get("summary", ""),
                                                narration=x.get("narration", ""), src=src[:6000]), ok, label="사실검증", max_tokens=1800, log_chars=600, min_out=150)
        except Exception as e:
            print(f"  이슈 {no} 다시 쓰기 실패: {str(e)[:120]} -> 원문 기사로 대체 불가, 의심 표현 유지 (로그 확인 필요)"); continue
        for k in ("subtitle", "summary", "narration"):
            x[k] = polite_fix(d[k])[0] if k != "subtitle" else d[k].strip()
        fixed += 1; print(f"  이슈 {no} 수정 완료 ({tag})")
    return fixed
