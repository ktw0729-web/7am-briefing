"""매일 아침 실행: 뉴스 수집 → 요약 → 자막+이미지 영상 → (Threads / YouTube)
사용:  python main.py --dry-run        # 게시·업로드 없이 영상까지만
       python main.py --sample         # 뉴스/Claude 없이 샘플 데이터로 테스트
"""
import shutil, argparse, glob, datetime as dt, json, os, re, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))
from zoneinfo import ZoneInfo
import cards, cardnews, tts, video, images, brand, illust, aiphoto

# 자막 표시 방식: "sentence" = 읽는 문장 하나만 / "paragraph" = 읽는 단락 전체 (둘 다 흰색, 이전·다음 글은 숨김)
SUBTITLE_MODE = os.getenv("SUBTITLE_MODE", "sentence")

# Threads 게시 시각 구간(KST, 자정부터의 분): 굿모닝 06:30~07:00 / 정오 11:30~12:00 / 굿나잇 19:00~19:30. 날짜·판으로 시드를 정해 그날 안에서는 항상 같은 시각이 나온다.
WINDOWS = {"morning": (6 * 60 + 30, 7 * 60), "noon": (11 * 60 + 30, 12 * 60), "evening": (19 * 60, 19 * 60 + 30)}
def slot_for(key, day):
    import random
    lo, hi = WINDOWS[key]; return random.Random(f"{day}-{key}").randint(lo, hi - 1)   # 구간 끝 분은 포함하지 않음(예: 06:30~06:59)

def split_caption(text: str, limit: int = 70) -> list[str]:
    """나레이션을 자막 단위(문장, 길면 쉼표/공백에서 분할)로 쪼갠다."""
    out = []
    for sent in re.split(r"(?<=[.!?。])\s+", text.strip()):
        sent = sent.strip()
        while len(sent) > limit:
            cut = max(sent.rfind(", ", 0, limit), sent.rfind(" ", 0, limit))
            if cut < 15:
                cut = limit
            out.append(sent[:cut + 1].strip()); sent = sent[cut + 1:].strip()
        if sent:
            out.append(sent)
    merged = []                      # 너무 짧은 꼬리 조각(12자 미만)은 앞 문장에 붙인다
    for c in out:
        if merged and len(c) < 12 and len(merged[-1]) + len(c) < limit + 12:
            merged[-1] += " " + c
        else:
            merged.append(c)
    return merged

def split_paragraphs(text: str, per: int = 2) -> list[str]:
    """나레이션을 단락 리스트로. 단락 구분이 없으면 문장 2개씩 묶는다."""
    paras = [p.strip() for p in re.split(r"\n\s*\n|\n", text.strip()) if p.strip()]
    if len(paras) <= 1:
        sents = [x for x in re.split(r"(?<=[.!?。])\s+", text.strip()) if x]
        paras = [" ".join(sents[i:i + per]) for i in range(0, len(sents), per)] or [text.strip()]
    return paras

def _expire(day, key, now):
    """지난 판은 다시 올라가지 않게: 게시 기록(flag)을 '만료'로 남기고 승인 대기 파일을 지운다."""
    os.makedirs("history", exist_ok=True)
    open(os.path.join("history", f"posted_{day}_{key}.flag"), "w").write(f"expired-not-posted {now.isoformat()}")
    try: os.remove(os.path.join("history", f"pending_{day}_{key}.json"))
    except OSError: pass

def publish_stage():
    """승인 후 단계: 유튜브 공개 전환 + Threads + 인스타그램 게시."""
    pend = json.load(open(os.getenv("PENDING", "pending/pending.json"), encoding="utf-8")); threads_err = None
    now = dt.datetime.now(ZoneInfo("Asia/Seoul"))
    key, day, slot = pend["key"], pend["day"], pend["slot"]
    flag = os.path.join("history", f"posted_{day}_{key}.flag")
    if day != f"{now:%Y-%m-%d}":
        print(f"{day} {key}판은 지난 날짜 -> 게시하지 않음"); _expire(day, key, now); return
    if pend["scheduled"]:
        if os.path.exists(flag):
            print("이미 게시된 판 -> 건너뜀"); return
        if slot < 60: slot *= 60   # 예전 pending(시 단위) 호환
        slot_dt = dt.datetime.fromisoformat(day).replace(hour=slot // 60, minute=slot % 60, tzinfo=ZoneInfo("Asia/Seoul"))
        late = (now - slot_dt).total_seconds() / 60
        if late > 150:
            print(f"승인이 목표 시각보다 {int(late)}분 늦음 -> 게시하지 않음(영상은 비공개 유지)"); _expire(day, key, now); return
        if late < 0:
            print(f"목표 시각 {slot_dt:%H:%M}까지 {int(-late*60)}초 대기"); time.sleep(-late * 60)
    brand.current["name"] = pend["edition_name"]
    video_id, link = pend["video_id"], ""
    if video_id and (pend["public"] or os.getenv("REPOST_PUBLIC")):   # 수동 재게시(repost.yml)는 검수 끝난 판이라 영상도 함께 공개
        from youtube_upload import make_public
        for n in range(3):   # 12/6: 수동 경로에서 공개 전환이 빠져 Threads 글에 영상 링크가 없었다. 일시 오류에 대비해 재시도
            try: make_public(video_id); link = f"https://youtu.be/{video_id}"; print("YouTube 공개 전환:", video_id); break
            except Exception as e: print(f"::warning::YouTube 공개 전환 실패({n+1}/3): {e}"); time.sleep(20)
        else: threads_err = RuntimeError("YouTube 공개 전환 실패 -> 영상 링크 없이 게시")
    urls = pend["urls"]
    if urls and pend.get("run_id") and os.path.isdir("pending/cards"):
        import cardhost
        urls = cardhost.ensure("pending/cards", pend["run_id"], urls, pend.get("patterns"))   # 게시 직전 주소 확인(없으면 재업로드)
    if os.getenv("THREADS_POST") == "1" and os.getenv("THREADS_ACCESS_TOKEN"):   # Threads 게시 스위치(12/13 Meta 앱 제한으로 끔). 다시 켜려면 워크플로 env에 THREADS_POST: "1"
        from threads_post import post_thread
        try:
            print("Threads:", post_thread(pend["date_str"], pend["intro"], pend["issues"], link, urls, pend["page_url"]))
        except Exception as e:   # Threads가 실패해도 인스타그램·게시 기록은 진행하고, 마지막에 실패로 끝내 알린다
            threads_err = e; print(f"::error::Threads 게시 실패: {e}")
    if os.getenv("IG_POST") == "1" and os.getenv("IG_ACCESS_TOKEN") and os.getenv("IG_USER_ID"):   # 인스타 게시는 사용자 요청(12/12)으로 중단. 다시 켜려면 워크플로 env에 IG_POST: "1"
        try:
            import instagram_post
            jp = [urls[k] for k in sorted(urls) if k.endswith(".jpg") and not k.startswith(("00_", "99_"))][:10]
            cap = instagram_post.build_caption(pend["date_str"], pend["edition_name"], pend["intro"], pend["issues"], pend["page_url"], link)
            print("Instagram:", instagram_post.post_carousel(jp, cap))
        except Exception as e:
            print("Instagram 게시 실패(무시):", e)
    os.makedirs("history", exist_ok=True)
    open(flag, "w").write(now.isoformat())
    try: os.remove(os.path.join("history", f"pending_{day}_{key}.json"))
    except OSError: pass
    if threads_err: sys.exit(1)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--sample", action="store_true")
    ap.add_argument("--no-threads", action="store_true")
    ap.add_argument("--no-youtube", action="store_true")
    ap.add_argument("--tts-sample", action="store_true", help="음성 후보 샘플 mp3 생성 후 종료")
    ap.add_argument("--no-site", action="store_true")
    ap.add_argument("--stage", choices=["all", "prepare", "publish"], default="all", help="prepare: 만들어 두기(비공개), publish: 승인 후 공개·게시")
    ap.add_argument("--no-illust", action="store_true")
    ap.add_argument("--illust-only", action="store_true", help="일러스트만 만들어 보고 종료(테스트)")
    ap.add_argument("--no-aiphoto", action="store_true", help="Cloudflare AI 장면 이미지 끄기")
    ap.add_argument("--aiphoto-only", action="store_true", help="AI 장면 이미지와 카드만 만들어 cards 브랜치에 올리고 종료(테스트)")
    ap.add_argument("--no-article", action="store_true", help="웹페이지용 자세한 기사(원문 본문 기반) 끄기")
    ap.add_argument("--article-only", action="store_true", help="자세한 기사만 만들어 out/에 테스트 페이지로 저장하고 종료(테스트, artifact로 확인)")
    a = ap.parse_args()

    if a.stage == "publish":
        return publish_stage()
    today = dt.datetime.now(ZoneInfo("Asia/Seoul"))
    # 하루 3판: 아침(06:00) / 점심(11:30) / 저녁(20:30) 게시. 실행 시각(KST)으로 판을 정한다. EDITION 환경변수로 강제 가능.
    key = os.getenv("EDITION") or ("morning" if today.hour < 8 else "noon" if today.hour < 16 else "evening")
    edition, edition_name = brand.EDITIONS[key]
    flag = os.path.join("history", f"posted_{today:%Y-%m-%d}_{key}.flag")
    pend_mark = os.path.join("history", f"pending_{today:%Y-%m-%d}_{key}.json")
    if os.getenv("DEDUP") == "1" and (os.path.exists(flag) or os.path.exists(pend_mark)):
        print(f"{today:%Y-%m-%d} {key}판은 이미 게시됨/승인 대기 중 -> 건너뜀"); return
    if os.getenv("DEDUP") == "1":   # 스케줄이 몇 시간 늦게 도착한 경우(GitHub 지연) 엉뚱한 시간대에 올리지 않고 건너뜀
        slot_ = slot_for(key, today.strftime('%Y-%m-%d'))
        late_min = today.hour * 60 + today.minute - slot_
        if late_min > 150 or late_min < -300:   # 너무 늦게/너무 일찍(전날 판의 지연 도착 등) 시작된 실행은 건너뜀
            print(f"{key}판 목표({slot_//60:02d}:{slot_%60:02d}) 대비 {late_min}분 차이로 시작됨 -> 게시하지 않고 건너뜀"); return
    brand.current["name"] = edition_name
    date_str = f"{today.year}.{today.month}.{today.day}"
    day = today.strftime("%Y-%m-%d")
    out = os.path.join("out", f"{day}_{key}"); os.makedirs(out, exist_ok=True)
    hist_path = os.path.join("history", f"{day}.json")
    covered = json.load(open(hist_path, encoding="utf-8")) if os.path.exists(hist_path) else []

    if a.tts_sample:
        txt = "안녕하세요, 굿모닝 브리핑입니다. 오늘 아침은 AI 대형 상장과 수출 1조 달러 돌파, APEC 외교전까지 핵심 이슈 열 가지를 전해드립니다."
        for v in ["ko-KR-InJoonNeural", "ko-KR-SunHiNeural"]:
            try:
                tts.speak(txt, f"{out}/voice_{v.split('-')[2].replace('Neural','')}.mp3", voice=v)
            except Exception as e:
                print("실패", v, e)
        import cardhost; print(cardhost.publish(out, 'tts_test', ["voice_*.mp3"])); return

    if a.sample:
        data = json.load(open("sample_data.json", encoding="utf-8"))
    else:
        from fetch_news import fetch
        from summarize import summarize
        data = summarize(fetch(), edition=edition, edition_name=edition_name, covered=covered)
    json.dump(data, open(f"{out}/issues.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    if not a.sample and not a.dry_run:   # 오늘 다룬 이슈 기록 -> 다음 판에서 중복 방지
        os.makedirs("history", exist_ok=True)
        json.dump(covered + [x["title"] for x in data["issues"]], open(hist_path, "w", encoding="utf-8"),
                  ensure_ascii=False, indent=1)
    issues = data["issues"]
    total = len(issues)

    # 웹페이지용 '자세한 기사': 원문 기사 본문을 읽고 다시 쓴다(카드뉴스·영상은 기존 요약 그대로). 실패해도 진행.
    if not a.sample and not a.no_article and not a.aiphoto_only and not a.illust_only:
        try:
            import article
            article.enrich(issues)
            import verify; verify.check(issues)   # 원문 기준 사실 검증(직책·기관·수치)
            json.dump(data, open(f"{out}/issues.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2)
        except Exception as e:
            print("자세한 기사 단계 실패(요약으로 대체):", e)
    if a.article_only:
        import sitepage
        open(f"{out}/article_test.html", "w", encoding="utf-8").write(
            sitepage.render(date_str, edition_name, data["intro"], issues, {}, cards.COLORS, "", "article_test"))
        print("자세한 기사 테스트 페이지:", f"{out}/article_test.html"); return

    if a.illust_only:
        r = illust.make_all(issues, out, cards.COLORS); print(r)
        import cardhost; print(cardhost.publish(out, 'illust_test')); return
    ills = illust.make_all(issues, out, cards.COLORS) if os.getenv("ANTHROPIC_API_KEY") and not a.no_illust else {}
    # 사진 고르기: (1) 일러스트 (2) 기사 내용에 맞춘 무료 AI 장면 이미지 (3) AI 실패 시 사진이 잘 맞는 이슈(photo_fit=high)만 스톡 사진 (4) 모두 없으면 분야 색상 배경
    # (스톡 사진은 검색어만으로 고르다 보니 '한파' 기사에 유럽 거리 사진처럼 엉뚱하게 걸리는 경우가 많아 AI 이미지를 우선한다)
    aiph = aiphoto.make_all(issues, out, skip=set(ills)) if aiphoto.enabled() and not a.no_aiphoto else {}
    stock = {}
    used_urls = set()
    for i, x in enumerate(issues, 1):
        if not ills.get(i) and not aiph.get(i):   # AI 이미지가 없으면 무료 사진을 반드시 찾는다(단색 배경 금지)
            got = images.fallback(x, f"{out}/photo{i:02d}", used_urls)
            if got:
                stock[i] = got
            else:
                print(f"경고: 이슈 {i} 이미지를 못 구해 분야 색상 배경 사용")
    if a.aiphoto_only:
        cardnews.build(f"{out}/cardnews", date_str, issues, {i: ([ills[i]] if ills.get(i) else aiph.get(i) or stock.get(i) or [])
                                                             for i in range(1, total + 1)}, images.provider() if stock else "")
        import cardhost; print(cardhost.publish(f"{out}/cardnews", 'aiphoto_test', ["[0-9]*.png"])); return

    # 슬라이드 정의: (종류, 음성 [(문장, 단락끝여부)], 화면 [(문장, 단락번호)], 이슈, 번호, 사진목록)
    from summarize import opening   # 나레이션 오프닝 첫 문장은 날짜+판 이름 고정 문구
    slides = [("intro", [(opening(data["intro"], today, edition_name), False, -1)], [], None, 0, [])]
    for i, x in enumerate(issues, 1):
        photos = [ills[i]] if ills.get(i) else (aiph.get(i) or stock.get(i) or [])   # 셋 다 없으면 분야 색상 배경
        spoken, shown = [(f"{i}번. {x['title']}.", True, -1)], []
        for pi, para in enumerate(split_paragraphs(x["narration"])):
            chunks = split_caption(para)
            for ci, c in enumerate(chunks):
                spoken.append((c, ci == len(chunks) - 1, pi)); shown.append((c, pi))
        slides.append(("issue", spoken, shown, x, i, photos))
    slides.append(("outro", [(" ".join(data["outro"].split()), False, -1)], [], None, 99, []))
    used_photo = any(p for s in slides for p in s[5] if "/ill" not in p and not aiphoto.is_ai(p))   # 사진 출처 표기는 스톡 사진을 쓴 경우만
    used_ai = any(aiphoto.is_ai(p) for s in slides for p in s[5])   # AI 장면 이미지를 쓴 경우 '실제 사진 아님'을 밝힌다
    cardnews.build(f"{out}/cardnews", date_str, issues, {s[4]: s[5] for s in slides if s[0] == "issue"},
                   images.provider() if used_photo else "")

    VIDEO = os.getenv("VIDEO") == "1"   # 영상 제작·YouTube 업로드는 사용자 요청(12/12)으로 중단. 다시 켜려면 워크플로 env에 VIDEO: "1"
    clips, owner, n, final = [], [], 0, ""
    if VIDEO:
        jobs = []
        for kind, spoken, shown, issue, idx, photos in slides:
            for ci, (cap, para_end, pi) in enumerate(spoken):
                png, mp3, mp4 = f"{out}/f{n:03d}.png", f"{out}/a{n:03d}.mp3", f"{out}/c{n:03d}.mp4"
                if kind == "issue":
                    # 단락이 바뀌면 화면(사진)이 바뀌고, 자막은 읽는 부분만 흰색으로 표시 (제목 낭독 중에는 자막 없음)
                    photo = photos[max(pi, 0) % len(photos)] if photos else None
                    if pi < 0:
                        units = []
                    elif SUBTITLE_MODE == "paragraph":
                        units = [(c, 0) for c, p_ in shown if p_ == pi]
                    else:
                        units = [(cap, 0)]
                    cards.issue_frame(png, idx, total, issue, date_str, units, None, photo,
                                      images.provider() if used_photo else "")
                else:
                    sub = f"오늘의 핵심 이슈 {total}개" if kind == "intro" else "시청해 주셔서 감사합니다"
                    cards.title_frame(png, date_str, sub, cap)
                jobs.append((cap, mp3, png, mp4, 0.5 if (ci == len(spoken) - 1 or (kind == 'issue' and para_end)) else 0.15))
                clips.append(os.path.abspath(mp4)); owner.append(idx); n += 1
        # 음성 합성은 한꺼번에: Gemini TTS가 한 문장이라도 실패하면(무료 한도 등) 한 영상 안에서 목소리가 섞이지 않도록 전부 edge-tts로 다시 만든다
        tts.FELL_BACK = False
        for cap, mp3, png, mp4, pad in jobs:
            tts.speak(cap, mp3)
            if tts.FELL_BACK: break
        if tts.FELL_BACK:
            print("Gemini TTS 실패 -> 이 영상 전체를 edge-tts로 다시 합성")
            os.environ["TTS_PROVIDER"] = "edge"
            for cap, mp3, png, mp4, pad in jobs: tts.speak(cap, mp3)
        for cap, mp3, png, mp4, pad in jobs: video.clip(png, mp3, mp4, pad=pad)
        final = f"{out}/news_{today.strftime('%Y%m%d')}_{key}.mp4"
        video.concat(clips, os.path.abspath(final), os.path.abspath(f"{out}/list.txt"))
        print("영상 생성:", final, f"(자막 {n}컷)")
    if a.dry_run:
        return

    # 예약 게시: 스케줄 실행(PUBLISH_WAIT=1)은 목표 시각(06:00/11:30/20:30 KST) 전(최대 5시간)에 만들어 두고 그 시각에 맞춰 게시한다.
    slot = slot_for(key, day)
    target = today.replace(hour=slot // 60, minute=slot % 60, second=0, microsecond=0)
    left = (target - dt.datetime.now(ZoneInfo("Asia/Seoul"))).total_seconds()
    scheduled = os.getenv("PUBLISH_WAIT") == "1" and 0 < left < 18000
    privacy = os.getenv("YT_PRIVACY", "private")
    prepare = a.stage == "prepare"   # 승인 방식: 영상은 비공개로만 올리고, 공개·Threads·인스타는 승인 후 publish 단계에서
    want_public = privacy == "public"
    if prepare:
        privacy = "private"; scheduled = False
    video_id = ""

    # 썸네일(유튜브)·링크 미리보기(웹페이지): 영상 첫 화면(제목 화면, 자막 없이) 1280x720
    from PIL import Image
    thumb = f"{out}/thumb.jpg"
    cards.title_frame(f"{out}/thumb_src.png", date_str, f"오늘의 핵심 이슈 {total}개", "")
    src = Image.open(f"{out}/thumb_src.png").convert("RGB")
    base = Image.new("RGB", src.size, "#101418"); base.paste(src, (0, 125))   # 글자를 화면 가운데로
    base.resize((1280, 720)).save(thumb, quality=92)

    if VIDEO and not a.no_youtube and os.getenv("YT_REFRESH_TOKEN"):
        from youtube_upload import upload
        t0, chap, seen = 0.0, [], set()   # 이슈별 시작 시각(타임스탬프). 첫 줄은 반드시 0:00
        for cp, ow in zip(clips, owner):
            if ow not in seen and ow != 99:   # 마무리는 10초 미만일 수 있어(챕터 최소 길이) 따로 두지 않고 마지막 이슈에 포함
                seen.add(ow); chap.append((t0, "오프닝" if ow == 0 else f"{ow}. {issues[ow - 1]['title']}"))
            t0 += video._dur(cp)
        stamps = "\n".join(f"{int(t // 60)}:{int(t % 60):02d} {nm}" for t, nm in chap)
        repo_ = os.getenv("GITHUB_REPOSITORY", "")
        site_ = f"https://{repo_.split('/')[0].lower()}.github.io/{repo_.split('/')[1]}/{day}_{key}/" if "/" in repo_ else ""
        desc = f"{brand.BRAND} · {edition_name} {date_str}\n" + (f"▶ 기사 원문 링크와 자세한 내용: {site_}\n" if site_ else "") + f"\n{stamps}\n\n[이슈 요약]\n" + "\n".join(
            f"{i}. [{x['category']}] {x['title']} - {x['subtitle']}" for i, x in enumerate(issues, 1))
        desc += "\n\n※ 언론 보도를 AI로 요약·재구성한 영상입니다."
        if used_photo:
            desc += f"\n사진 출처: {images.provider()}"
        if used_ai:
            desc += "\n일부 장면 이미지는 AI로 생성한 것으로 실제 사진이 아닙니다."
        # 공개 모드 + 예약 실행이면: 지금 올려 두고(처리 시간 확보) YouTube가 목표 시각에 자동 공개
        publish_at = target.isoformat() if (scheduled and privacy == "public") else None
        kw = " · ".join(x["title"][:22].rstrip() for x in issues[:2])   # 제목에 그날 핵심 이슈 키워드(검색 노출). 100자 제한
        video_id = upload(final, f"[{today.month}.{today.day} {edition_name}] {kw}"[:100], desc, privacy, publish_at, thumb)
        print("YouTube:", video_id, f"(예약 공개 {publish_at})" if publish_at else f"({privacy})")

    # 상세 웹페이지(GitHub Pages): 스레드 링크로 연결. 목표 시각 전에 미리 올려 둔다.
    page_url = ""
    if not a.no_site:
        import sitepage
        vurl = f"https://youtu.be/{video_id}" if video_id else ""   # 비공개/예약 업로드여도 링크는 같다(공개 전환은 게시 단계). 예전엔 public일 때만 넣어 빠졌다
        page_url = sitepage.publish(out, f"{day}_{key}" + ("_test" if a.sample else ""), date_str, edition_name, data["intro"], issues,
                                    {s_[4]: s_[5] for s_ in slides if s_[0] == "issue"}, cards.COLORS, vurl,
                                    " · ".join(([f"사진 출처: {images.provider()}"] if used_photo else []) +
                                               (["일부 이미지는 AI 생성(실제 사진 아님)"] if used_ai else [])), thumb)
        print("웹페이지:", page_url or "(없음)")

    if scheduled:
        left = (target - dt.datetime.now(ZoneInfo("Asia/Seoul"))).total_seconds()
        if left > 0:
            print(f"목표 시각 {target:%H:%M}까지 {int(left)}초 대기")
            time.sleep(left)

    if not a.no_threads and os.getenv("THREADS_ACCESS_TOKEN"):
        from threads_post import post_thread
        link = f"https://youtu.be/{video_id}" if (video_id and privacy == "public") else ""
        import cardhost
        cdir = f"{out}/cardnews"
        if os.getenv("IG_ACCESS_TOKEN"):   # 인스타는 JPEG만 허용 → 같은 카드의 jpg 사본을 함께 올림
            from PIL import Image
            for f_ in sorted(glob.glob(f"{cdir}/*.png")):
                Image.open(f_).convert("RGB").save(f_[:-4] + ".jpg", quality=92)
        PAT = ["ill*.png", "[0-9]*.png", "*_cover.png", "*.jpg"]; run_id = f"{today.strftime('%Y%m%d')}_{key}"
        urls = cardhost.publish(cdir, run_id, PAT)
        print("카드 이미지 URL:", len(urls), "개")
        if prepare:
            os.makedirs("pending/cards", exist_ok=True)   # 승인 후 단계에서 주소가 사라졌을 때 다시 올릴 수 있도록 원본을 함께 보관
            for g_ in PAT:
                for f_ in glob.glob(f"{cdir}/{g_}"): shutil.copy(f_, "pending/cards")
            pend = {"day": day, "key": key, "slot": slot, "scheduled": os.getenv("DEDUP") == "1", "public": want_public,
                    "video_id": video_id, "urls": urls, "run_id": run_id, "patterns": PAT, "date_str": date_str, "edition_name": edition_name,
                    "intro": data["intro"], "issues": issues, "page_url": page_url}
            os.makedirs("pending", exist_ok=True); os.makedirs("history", exist_ok=True)
            for pp in (("pending/pending.json",) if a.sample else ("pending/pending.json", pend_mark)):   # 샘플 테스트는 정기 실행을 막는 표시 파일을 남기지 않음
                json.dump(pend, open(pp, "w", encoding="utf-8"), ensure_ascii=False)
            print("승인 대기 상태로 저장:", pend_mark); return
        if urls: urls = cardhost.ensure(cdir, run_id, urls, PAT)   # 게시 직전 주소 확인(없으면 재업로드)
        if os.getenv("THREADS_POST") == "1": print("Threads:", post_thread(date_str, data["intro"], issues, link, urls, page_url))
        else: print("Threads 게시 꺼짐(THREADS_POST!=1) -> API 호출 없음")
        if os.getenv("IG_POST") == "1" and os.getenv("IG_ACCESS_TOKEN") and os.getenv("IG_USER_ID"):   # 인스타 게시는 사용자 요청(12/12)으로 중단. 다시 켜려면 워크플로 env에 IG_POST: "1"
            try:
                import instagram_post
                jp = [urls[k] for k in sorted(urls) if k.endswith(".jpg") and not k.startswith(("00_", "99_"))][:10]   # 표지·안내 카드는 빼고 이슈 10개(표지 내용은 캡션 텍스트로 대체)
                cap = instagram_post.build_caption(date_str, brand.current["name"], data["intro"], issues, page_url, link)
                print("Instagram:", instagram_post.post_carousel(jp, cap))
            except Exception as e:
                print("Instagram 게시 실패(무시):", e)
        os.makedirs("history", exist_ok=True); open(flag, "w").write(dt.datetime.now(ZoneInfo("Asia/Seoul")).isoformat())

if __name__ == "__main__":
    main()
