"""카드 이미지를 공개 URL로 올린다 (같은 저장소의 'cards' 브랜치, 매번 1커밋으로 덮어써서 용량이 늘지 않음).
Threads는 이미지를 '공개 URL'로만 받기 때문에 필요하다. GitHub Actions의 GITHUB_TOKEN을 사용."""
import os, glob, re, shutil, subprocess, tempfile, time, random
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

KEEP_DAYS = 3   # 날짜(YYYYMMDD_*) 폴더는 최근 3일치만 남긴다. 미리보기·시험용 폴더(preview_*, *_test)는 이름이 같을 때만 덮어쓴다.

def _prune(root, keep):
    """오늘 포함 최근 KEEP_DAYS일보다 오래된 'YYYYMMDD_*' 폴더만 지운다(방금 올린 폴더 keep 제외)."""
    cutoff = (datetime.now(ZoneInfo("Asia/Seoul")) - timedelta(days=KEEP_DAYS - 1)).strftime("%Y%m%d")
    for name in os.listdir(root):
        if name == ".git" or name == keep or not os.path.isdir(os.path.join(root, name)):
            continue
        m = re.match(r"(\d{8})_", name)
        if m and m.group(1) < cutoff:
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)

def publish(card_dir, run_id, patterns=None):
    """card_dir의 파일을 cards 브랜치 {run_id}/ 아래에 '추가'하고 {파일명: URL} 반환. 실패하면 {}.
    기존 cards 브랜치를 받아 그 위에 폴더를 더한다(다른 실행이 올린 폴더는 보존). 동시 실행으로 브랜치가 바뀌었으면
    (force-with-lease 거부) 다시 받아서 재시도한다. 이력은 매번 단일 커밋으로 압축해 용량이 늘지 않는다."""
    repo, tok = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_TOKEN")
    if not (repo and tok):
        return {}
    files = sorted(sum((glob.glob(f"{card_dir}/{g}") for g in (patterns or ["ill*.png", "[0-9]*.png", "*_cover.png"])), []))
    if not files:
        return {}
    url = f"https://x-access-token:{tok}@github.com/{repo}.git"
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    last = None
    for attempt in range(6):
        tmp = tempfile.mkdtemp()
        try:
            def git(*a, check=True):
                return subprocess.run(["git", *a], cwd=tmp, check=check, env=env, capture_output=True, text=True)
            git("init", "-q", "-b", "cards")
            git("config", "user.name", "github-actions[bot]")
            git("config", "user.email", "41898282+github-actions[bot]@users.noreply.github.com")
            f = git("fetch", "-q", "--depth", "1", url, "cards", check=False)
            base = ""
            if f.returncode == 0:
                base = git("rev-parse", "FETCH_HEAD").stdout.strip()
                git("checkout", "-q", "-f", "FETCH_HEAD")
            dest = os.path.join(tmp, run_id)
            shutil.rmtree(dest, ignore_errors=True); os.makedirs(dest)
            for p in files:
                shutil.copy(p, dest)
            _prune(tmp, run_id)
            git("add", "-A")
            tree = git("write-tree").stdout.strip()
            commit = git("commit-tree", tree, "-m", f"cards {run_id}").stdout.strip()   # 부모 없는 단일 커밋(이력 압축)
            git("push", "-q", f"--force-with-lease=cards:{base}", url, f"{commit}:refs/heads/cards")
            return {os.path.basename(p): f"https://raw.githubusercontent.com/{repo}/cards/{run_id}/{os.path.basename(p)}" for p in files}
        except Exception as e:
            last = getattr(e, "stderr", e)
            print(f"카드 이미지 업로드 재시도 {attempt + 1}/6:", str(last)[:200])
            time.sleep(2 + random.random() * 4)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("카드 이미지 업로드 실패(텍스트로만 게시):", str(last)[:300])
    return {}
