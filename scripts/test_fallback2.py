"""게시 없이: 12/7 정오 이슈로 무료 사진 대체를 시험하고, 눈으로 볼 수 있게 probe 브랜치에 올린다."""
import os, sys, json, subprocess, tempfile, shutil
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
import images
d = json.loads(subprocess.check_output(["git", "show", "6a434ef:history/pending_2026-12-07_noon.json"], cwd=R))
out = tempfile.mkdtemp(); used = set(); n = 0
for i, x in enumerate(d["issues"], 1):
    got = images.fallback(x, f"{out}/n{i:02d}", used); n += bool(got)
    print("RESULT", i, x["title"][:26], "->", "있음" if got else "없음")
print("RESULT 채워짐", n, "/10, 서로 다른", len(used))
tok, repo = os.environ["GITHUB_TOKEN"], os.environ["GITHUB_REPOSITORY"]
tmp = tempfile.mkdtemp(); g = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True)
g("clone", "-q", "--depth", "1", "--branch", "probe", f"https://x-access-token:{tok}@github.com/{repo}.git", ".")
for f in os.listdir(out): shutil.copy(f"{out}/{f}", f"{tmp}/{f}")
u = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
g(*u, "add", "-A"); g(*u, "commit", "-qm", "noon fallback test photos"); g("push", "-q", "origin", "probe"); print("RESULT probe 업로드 완료")
