"""게시 없이: 12/12 굿모닝 4번(조희대) 잘못된 글이 원문 기준으로 고쳐지는지 시험."""
import os, sys, json, subprocess
R = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(R, "src"))
import verify
d = json.loads(subprocess.check_output(["git", "show", "66fe21a:history/pending_2026-12-12_morning.json"], cwd=R))
x = d["issues"][3]; x["_src"] = x["article"]
print("RESULT 전:", verify.flags(x, x["_src"]), "|", x["narration"][:60].replace("\n", " "))
n = verify.check([x])
print("RESULT 수정 수:", n, "| 후 의심:", verify.flags(x, x["article"]))
print("RESULT 소제목:", x["subtitle"]); print("RESULT 나레이션:", x["narration"].replace("\n", " / ")[:400])
