"""텍스트 → 음성(mp3). edge-tts(무료) 사용. 필요시 다른 TTS로 교체."""
import asyncio, base64, os, subprocess, time, edge_tts, requests

VOICE = os.getenv("TTS_VOICE", "ko-KR-SunHiNeural")   # 대안: ko-KR-InJoonNeural(남)
FALLBACK = "ko-KR-SunHiNeural"
RATE = os.getenv("TTS_RATE", "+10%")   # 1.1배속

async def _run(text, path, rate, voice=None):
    try:
        await edge_tts.Communicate(text, voice or VOICE, rate=rate).save(path)
    except Exception as e:
        if voice or VOICE == FALLBACK:
            raise
        print("TTS 음성 실패, 기본 음성으로 대체:", e)
        await edge_tts.Communicate(text, FALLBACK, rate=rate).save(path)

FELL_BACK = False   # 이번 실행에서 Gemini TTS가 실패해 edge-tts로 대체했는지
GEMINI_MODEL = os.getenv("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
GEMINI_VOICE = os.getenv("GEMINI_TTS_VOICE", "Zephyr")
GEMINI_TEMPO = os.getenv("GEMINI_TTS_TEMPO", "1.1")   # 1.1배속
STYLE = "차분하고 신뢰감 있는 한국 뉴스 앵커처럼, 또박또박 자연스럽게 읽어주세요."

def _gemini(text: str, path: str):
    """Gemini TTS로 한 문장 합성 -> mp3(1.1배속). 실패하면 예외(호출부에서 edge-tts로 대체)."""
    key = os.environ["GEMINI_API_KEY"]
    body = {"contents": [{"parts": [{"text": f"{STYLE}\n\n{text}"}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": GEMINI_VOICE}}}}}
    last = None
    for attempt in range(3):
        try:
            r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent",
                              headers={"x-goog-api-key": key}, json=body, timeout=120)
            if r.status_code != 200:
                last = f"{r.status_code} {r.text[:150]}"; time.sleep(3 * (attempt + 1)); continue
            pcm = base64.b64decode(r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])
            if len(pcm) < 4800:
                last = "빈 오디오"; continue
            raw = path + ".pcm"; open(raw, "wb").write(pcm)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", raw,
                            "-filter:a", f"atempo={GEMINI_TEMPO}", "-q:a", "3", path], check=True)
            os.remove(raw); return
        except Exception as e:
            last = str(e)[:150]; time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"Gemini TTS 실패: {last}")

def speak(text: str, path: str, rate: str = None, voice: str = None):
    rate = rate or RATE
    if os.getenv("FAKE_TTS"):  # 네트워크 없이 파이프라인만 테스트: 글자수 비례 무음 생성
        sec = max(2, len(text) / 5)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono",
                        "-t", str(sec), "-q:a", "9", path], check=True)
        return
    if not voice and os.getenv("GEMINI_API_KEY") and os.getenv("TTS_PROVIDER", "gemini") == "gemini":
        try:
            _gemini(text, path); return
        except Exception as e:   # 실패하면 기존 edge-tts로 자동 전환
            global FELL_BACK
            FELL_BACK = True
            print("Gemini TTS 실패 -> edge-tts로 대체:", str(e)[:120])
    asyncio.run(_run(text, path, rate, voice))
