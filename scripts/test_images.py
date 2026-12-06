"""굿모닝판 요약 -> 앞 3개 이슈로 AI 이미지만 시험 생성(게시 없음). 결과는 probe 브랜치에 올려 눈으로 확인한다."""
import os, sys, subprocess, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import fetch_news, summarize, aiphoto
d = summarize.summarize(fetch_news.fetch(), edition="아침", edition_name="굿모닝 브리핑", covered=())
out = tempfile.mkdtemp(); pick = d["issues"][:3]
before = aiphoto.used_today()
for i, x in enumerate(pick, 1): print(f"ISSUE {i} {x['title']} | event_en={x.get('event_en')} | scene={x.get('scene')}")
res = aiphoto.make_all(pick, out)
print(f"RESULT 생성 {len(res)}/3장 | 이번 시험 추정 {aiphoto.used_today() - before:.0f} 뉴런 (장당 약 {aiphoto.COST_GEN + aiphoto.COST_CHECK:.0f})")
for i, ps in res.items(): os.replace(ps[0], f"{out}/t{i}.jpg")
repo, tok = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
url = f"https://x-access-token:{tok}@github.com/{repo}.git"
g = lambda *a: subprocess.run(["git", *a], cwd=out, check=True, capture_output=True, text=True)
g("init", "-q", "-b", "probe"); g("config", "user.name", "bot"); g("config", "user.email", "b@x"); g("add", "t*.jpg"); g("commit", "-qm", "img test")
g("push", "-q", "--force", url, "probe"); print("RESULT probe 브랜치에 올림")
