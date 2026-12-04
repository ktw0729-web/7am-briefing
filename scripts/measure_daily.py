"""일간 브리핑 요약 입력 크기 측정 + Groq 단독 시험(게시·업로드 없음)."""
import os, sys, json
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from fetch_news import fetch
import summarize, llm
news = fetch()
prompt, flat, now = summarize.build_prompt(news, 10, "아침", "굿모닝 브리핑", ())
est = int(len(prompt) / llm.CHARS_PER_TOKEN)
print(f"헤드라인 {len(flat)}개, 프롬프트 {len(prompt)}자, 추정 입력 {est}토큰 (Groq gpt-oss-120b 분당 한도 8000, llama-3.3-70b 12000)")
try:
    d = summarize.summarize(news, edition="아침", edition_name="굿모닝 브리핑", covered=())
    print("RESULT 요약 성공: 이슈", len(d.get("issues", [])))
except RuntimeError as e:
    print("RESULT 요약 실패(Groq 단독):", str(e)[:400])
