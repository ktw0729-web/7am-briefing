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

def _update(mutate, msg):
    """cards 브랜치를 받아 mutate(작업폴더)로 수정한 뒤 단일 커밋으로 push(force-with-lease, 충돌 시 재시도). 성공 여부 반환."""
    repo, tok = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_TOKEN")
    if not (repo and tok):
        return False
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
            mutate(tmp)
            git("add", "-A")
            tree = git("write-tree").stdout.strip()
            commit = git("commit-tree", tree, "-m", msg).stdout.strip()   # 부모 없는 단일 커밋(이력 압축)
            git("push", "-q", f"--force-with-lease=cards:{base}", url, f"{commit}:refs/heads/cards")
            return True
        except Exception as e:
            last = getattr(e, "stderr", e)
            print(f"cards 브랜치 갱신 재시도 {attempt + 1}/6:", str(last)[:200])
            time.sleep(2 + random.random() * 4)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    print("cards 브랜치 갱신 실패:", str(last)[:300])
    return False

def publish(card_dir, run_id, patterns=None):
    """card_dir의 파일을 cards 브랜치 {run_id}/ 아래에 '추가'하고 {파일명: URL} 반환. 실패하면 {}.
    기존 폴더는 보존하고(이름이 같으면 그 폴더만 교체), 오래된 날짜 폴더만 정리한다."""
    repo = os.getenv("GITHUB_REPOSITORY")
    files = sorted(sum((glob.glob(f"{card_dir}/{g}") for g in (patterns or ["ill*.png", "[0-9]*.png", "*_cover.png"])), []))
    if not (repo and os.getenv("GITHUB_TOKEN") and files):
        return {}
    def mutate(root):
        dest = os.path.join(root, run_id)
        shutil.rmtree(dest, ignore_errors=True); os.makedirs(dest)
        for p in files: shutil.copy(p, dest)
        _prune(root, run_id)
    if not _update(mutate, f"cards {run_id}"):
        print("카드 이미지 업로드 실패(텍스트로만 게시)"); return {}
    return {os.path.basename(p): f"https://raw.githubusercontent.com/{repo}/cards/{run_id}/{os.path.basename(p)}" for p in files}

def remove(names):
    """cards 브랜치에서 지정한 폴더(정확한 이름)만 삭제한다. 다른 폴더는 건드리지 않는다."""
    def mutate(root):
        for n in names:
            if n and "/" not in n and n != ".git": shutil.rmtree(os.path.join(root, n), ignore_errors=True)
    return _update(mutate, "cards remove " + ",".join(names))

def _alive(url, tries=1):
    import requests
    for i in range(tries):
        try:
            r = requests.get(f"{url}?v={int(time.time())}", timeout=15, stream=True)   # 캐시 우회용 쿼리(게시에 쓰는 주소는 그대로)
            ok = r.status_code == 200; r.close()
            if ok: return True
        except Exception:
            pass
        if i < tries - 1: time.sleep(5)
    return False

def _branch_files(run_id):
    """cards 브랜치의 {run_id}/ 폴더에 실제로 있는 파일명 집합. 조회 실패 시 None."""
    repo, tok = os.getenv("GITHUB_REPOSITORY"), os.getenv("GITHUB_TOKEN")
    if not (repo and tok): return None
    tmp = tempfile.mkdtemp()
    try:
        env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
        g = lambda *a: subprocess.run(["git", *a], cwd=tmp, check=True, env=env, capture_output=True, text=True)
        g("init", "-q"); g("fetch", "-q", "--depth", "1", f"https://x-access-token:{tok}@github.com/{repo}.git", "cards"); g("checkout", "-q", "-f", "FETCH_HEAD")
        d = os.path.join(tmp, run_id)
        return set(os.listdir(d)) if os.path.isdir(d) else set()
    except Exception as e:
        print("cards 브랜치 조회 실패:", str(getattr(e, "stderr", e))[:150]); return None
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

def ensure(card_dir, run_id, urls, patterns=None):
    """게시 직전 호출: 이미지 주소가 모두 살아 있는지 확인하고, 하나라도 없으면 같은 폴더를 다시 올린 뒤 확인(최대 3회).
    card_dir에 원본 파일이 없으면 다시 올릴 수 없어 기존 주소를 그대로 돌려준다."""
    have = _branch_files(run_id)    # CDN 캐시는 삭제 직후에도 200을 줄 수 있어 브랜치의 실제 파일도 함께 확인
    bad = [k for k, u in urls.items() if not _alive(u) or (have is not None and k not in have)]
    if not bad:
        print(f"카드 이미지 주소 확인 완료({len(urls)}개)"); return urls
    print("카드 이미지 주소 없음 -> 다시 올림:", bad[:5])
    new = urls
    for n in range(3):
        got = publish(card_dir, run_id, patterns)
        if got:
            new = got
            if all(_alive(u, tries=6) for u in got.values()):
                print(f"다시 올림 확인 완료({n + 1}회차)"); return got
        time.sleep(5)
    print("경고: 카드 이미지 주소를 끝내 확인하지 못함(그래도 게시 시도)")
    return new
