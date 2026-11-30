"""나레이션 목소리 샘플 생성: edge-tts 여러 설정 + Gemini TTS. 결과를 out/voice/ 에 mp3 + index.html 로 만든다."""
import asyncio, base64, os, subprocess, sys, requests, edge_tts

OUT = sys.argv[1] if len(sys.argv) > 1 else "out/voice"
os.makedirs(OUT, exist_ok=True)
TEXT = ("안녕하세요, 정오 브리핑입니다. 오늘의 핵심 이슈를 전해드립니다. "
        "첫 번째 이슈입니다. 정부가 새로운 경제 대책을 발표했습니다. 이번 대책의 핵심은 세 가지입니다. "
        "먼저 금리 부담을 줄이는 방안이고, 다음으로 중소기업 지원 확대, 마지막으로 물가 안정 대책입니다. "
        "앞으로 국회 논의 과정에서 세부 내용이 달라질 수 있어, 추가 발표를 지켜볼 필요가 있습니다.")
results = []   # (제목, 파일명 or 오류)

async def edge(name, voice, rate="+0%", pitch="+0Hz"):
    fn = f"{name}.mp3"
    try:
        await edge_tts.Communicate(TEXT, voice, rate=rate, pitch=pitch).save(f"{OUT}/{fn}")
        results.append((f"{name}  ({voice}, 속도 {rate}, 피치 {pitch})", fn))
    except Exception as e:
        results.append((f"{name} ({voice})", f"실패: {e}"))

def gemini(name, voice, style, tempo=1.0):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        results.append((name, "실패: GEMINI_API_KEY 없음")); return
    last = None
    for model in ("gemini-3.1-flash-tts-preview", "gemini-2.5-flash-preview-tts"):
        body = {"contents": [{"parts": [{"text": f"{style}\n\n{TEXT}"}]}],
                "generationConfig": {"responseModalities": ["AUDIO"],
                                     "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
        for attempt in range(3):
            try:
                r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                  headers={"x-goog-api-key": key}, json=body, timeout=180)
                if r.status_code != 200:
                    last = f"{model}: {r.status_code} {r.text[:200]}"; continue
                part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
                pcm = base64.b64decode(part["data"])
                open(f"{OUT}/{name}.pcm", "wb").write(pcm)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1",
                                "-i", f"{OUT}/{name}.pcm", *(["-filter:a", f"atempo={tempo}"] if tempo != 1.0 else []), "-q:a", "3", f"{OUT}/{name}.mp3"], check=True)
                os.remove(f"{OUT}/{name}.pcm")
                results.append((f"{name}  (Gemini TTS {model}, 목소리 {voice}, 속도 {tempo}배)", f"{name}.mp3")); return
            except Exception as e:
                last = f"{model}: {e}"
    results.append((f"{name} (Gemini TTS, {voice})", f"실패: {last}"))

async def main():
    await edge("A_현재설정_SunHi_+10%", "ko-KR-SunHiNeural", "+10%")
    await edge("B_SunHi_기본속도", "ko-KR-SunHiNeural")
    await edge("C_InJoon_남성", "ko-KR-InJoonNeural")
    await edge("D_HyunsuMultilingual_남성", "ko-KR-HyunsuMultilingualNeural")
asyncio.run(main())
STYLE = "차분하고 신뢰감 있는 한국 뉴스 앵커처럼, 또박또박 자연스럽게 읽어주세요."
gemini("E_Gemini_Kore", "Kore", STYLE)
gemini("E2_Gemini_Kore_1.1배속", "Kore", STYLE, tempo=1.1)
gemini("F_Gemini_Charon", "Charon", STYLE)
gemini("G_Gemini_Puck", "Puck", STYLE)
gemini("F2_Gemini_Charon_1.1배속", "Charon", STYLE, tempo=1.1)
gemini("G2_Gemini_Puck_1.1배속", "Puck", STYLE, tempo=1.1)
gemini("H1_Gemini_Zephyr_1.1배속", "Zephyr", STYLE, tempo=1.1)
gemini("H2_Gemini_Leda_1.1배속", "Leda", STYLE, tempo=1.1)
gemini("H3_Gemini_Aoede_1.1배속", "Aoede", STYLE, tempo=1.1)
gemini("H4_Gemini_Callirhoe_1.1배속", "Callirhoe", STYLE, tempo=1.1)
gemini("H5_Gemini_Gacrux_1.1배속", "Gacrux", STYLE, tempo=1.1)
gemini("H6_Gemini_Sulafat_1.1배속", "Sulafat", STYLE, tempo=1.1)

rows = "".join(f"<p><b>{t}</b><br>" + (f'<audio controls preload="none" src="{f}"></audio>' if not f.startswith("실패") else f"<i>{f}</i>") + "</p>" for t, f in results)
open(f"{OUT}/index.html", "w", encoding="utf-8").write(
    f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
    f'<title>목소리 샘플</title><body style="font-family:sans-serif;max-width:640px;margin:20px auto;padding:0 12px">'
    f'<h2>나레이션 목소리 샘플</h2><p style="color:#555">{TEXT}</p>{rows}')
print("\n".join(f"{t} -> {f}" for t, f in results))
