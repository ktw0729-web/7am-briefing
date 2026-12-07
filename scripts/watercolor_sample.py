"""샘플(게시 없음): 12/8 굿모닝 10개 기사 핵심 주제를 수채화풍 일러스트로 생성 -> probe 브랜치에 올림."""
import os, sys, io, base64, shutil, subprocess, tempfile, concurrent.futures as cf
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src")); os.chdir(R)
import aiphoto
from PIL import Image
STYLE = ("Hand-painted wet-on-wet watercolor on textured cotton paper, soft pigment bleeds and washes, visible paper grain, flat shapes, not vector art, "
         "very muted desaturated palette of beige, terracotta and blue-gray only, no outlines, soft edges, minimalist symbolic composition, "
         "the whole subject centered with generous empty margin on all sides, wide 16:9 landscape. "
         "No text, no letters, no numbers, no logos, no human faces. Subject: ")
T = ["a whole steel bank vault with its door cracked open, fully visible, small paper ID cards and card-like sheets drifting out of the crack, a broken padlock below",
     "a domed government building with a closed iron gate and a large padlock across it, an empty desk with a stack of papers in the foreground",
     "a plain round coin with a smooth blank surface and no engraving, split by a crack, a broken padlock beside it, a faint circuit pattern in the background",
     "three railway lines fanning out from a city skyline toward the horizon, a sleek commuter train on one of them, soft morning haze",
     "a small car silhouette and a rocket silhouette pulled apart on two sides of a torn paper, a thin descending line between them",
     "a distant fighter jet silhouette above a damaged concrete building with a thin plume of smoke, somber and calm, no people",
     "two hands shaking over an open briefcase full of plain blank paper bundles tied with bands, nothing printed on them, only hands visible, no faces",
     "an airplane taking off from a new runway on a coastal island, a tall construction crane beside the terminal, calm sea",
     "a round clock face with only tick marks and no numbers, a sun on one side and a moon on the other, a rising bar chart beneath it, whole subject visible",
     "a satellite in orbit above the curve of the earth with a thin dotted line to a missile being intercepted, dark blue-gray sky"]
def gen(i):
    base = STYLE + T[i]
    for kw in ({"width": 1344, "height": 768}, {}):
        try:
            res = aiphoto._run(aiphoto.MODEL, {"prompt": base[:2000], "steps": aiphoto.STEPS, **kw}); aiphoto._add(aiphoto.COST_GEN * (1.5 if kw else 1))
            im = Image.open(io.BytesIO(base64.b64decode(res["image"]))).convert("RGB"); break
        except Exception as e:
            print("실패", i + 1, kw, str(e)[:150]); im = None
    if im is None: return i, None
    w, h = im.size
    if abs(w / h - 16 / 9) > 0.05:   # 정사각형이면 16:9로 가운데를 자른다
        nh = int(w * 9 / 16); t = (h - nh) // 2; im = im.crop((0, t, w, t + nh))
    p = f"/tmp/w{i + 1:02d}.jpg"; im.save(p, quality=90); print("RESULT", i + 1, im.size); return i, p
with cf.ThreadPoolExecutor(3) as ex: res = dict(ex.map(gen, range(10)))
print("RESULT 생성", sum(1 for v in res.values() if v), "/10")
tok, repo = os.environ["GITHUB_TOKEN"], os.environ["GITHUB_REPOSITORY"]
tmp = tempfile.mkdtemp(); g = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, capture_output=True)
g("clone", "-q", "--depth", "1", "--branch", "probe", f"https://x-access-token:{tok}@github.com/{repo}.git", ".")
for i, p in res.items():
    if p: shutil.copy(p, f"{tmp}/w{i + 1:02d}.jpg")
u = ["-c", "user.name=github-actions[bot]", "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com"]
g(*u, "add", "-A"); g(*u, "commit", "-qm", "watercolor samples"); g("push", "-q", "origin", "probe"); print("RESULT probe 업로드 완료")
