"""Voice samples so the owner can pick a narrator. Trigger with 'SAMPLES' in triggers/run.txt."""
import asyncio
import base64
import subprocess

import edge_tts
import requests

from . import config
from .script import BASE, _headers

TEXT = ("Everyone on your timeline is talking about this one right now, and once you see why, you will "
        "understand the hype. A premise this simple should not work this well, but it does, because of one "
        "choice the writers made in the very first act. Hold on to that, because by the end of this video "
        "you will know exactly who should watch it, and who should skip it entirely.")

STYLE = ("### DIRECTOR'S NOTES\n"
         "Style: hyped, knowing film-fan YouTube narrator for an entertainment channel. Warm, a little cheeky, "
         "real excitement, conversational, like a friend who already watched it. Punch key words, short natural "
         "pauses before reveals. Never robotic, never announcer-like.\n"
         "Pace: brisk and engaging, about 165 words per minute. Do not drag.\n"
         "Read ONLY the transcript below, nothing else.\n\n#### TRANSCRIPT\n")

GEMINI_VOICES = ["Puck", "Charon", "Orus", "Fenrir", "Iapetus", "Algenib", "Kore", "Sulafat"]
EDGE_VOICES = [("en-US-ChristopherNeural", "+8%"), ("en-GB-RyanNeural", "+6%"),
               ("en-US-AndrewMultilingualNeural", "+10%"), ("en-US-BrianMultilingualNeural", "+8%")]


def tts_models():
    r = requests.get(f"{BASE}/models", headers=_headers(), params={"pageSize": 200}, timeout=60)
    names = [m["name"].split("/")[-1] for m in r.json().get("models", [])]
    return sorted([n for n in names if "tts" in n], reverse=True)


def gemini_tts(model, voice, text, out_mp3):
    body = {"contents": [{"parts": [{"text": STYLE + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                                 "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    r = requests.post(f"{BASE}/models/{model}:generateContent", headers=_headers(), json=body, timeout=300)
    if r.status_code != 200:
        return f"HTTP {r.status_code} {r.text[:400]}"
    part = r.json()["candidates"][0]["content"]["parts"][0]["inlineData"]
    pcm = base64.b64decode(part["data"])
    rate = 24000
    mt = part.get("mimeType", "")
    if "rate=" in mt:
        rate = int(mt.split("rate=")[1].split(";")[0])
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "s16le", "-ar", str(rate), "-ac", "1", "-i", "-",
                    "-b:a", "128k", str(out_mp3)], input=pcm, check=True)
    return "ok"


async def _edge(voice, rate, out):
    await edge_tts.Communicate(TEXT, voice, rate=rate).save(str(out))


def run():
    out = config.ROOT / "samples"
    out.mkdir(exist_ok=True)
    models = tts_models()
    print("TTS models:", models)
    for v in GEMINI_VOICES:
        for m in models[:3]:
            res = gemini_tts(m, v, TEXT, out / f"gemini_{v}.mp3")
            print("gemini", m, v, res[:300])
            if res == "ok":
                break
    for v, rate in EDGE_VOICES:
        try:
            asyncio.run(_edge(v, rate, out / f"edge_{v.split('-')[2] if '-' in v else v}.mp3"))
            print("edge", v, "ok")
        except Exception as e:
            print("edge", v, e)
