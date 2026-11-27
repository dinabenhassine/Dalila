"""Azure Speech (REST) : reconnaissance `ar-TN`… et voix neuronales tunisiennes, algériennes, libyennes (BF7, BF8).

Activé uniquement si `AZURE_SPEECH_KEY` et `AZURE_SPEECH_REGION` sont renseignées dans `.env` (BNF9, BNF10).
Seul l'audio de la question (sans identité) ou le texte de la réponse est envoyé ; rien n'est conservé.
"""
import io
import wave
from xml.sax.saxutils import escape

import httpx
import numpy as np

from app.config import get_settings

# Voix neuronales (liste Azure, à valider à l'écoute : le cahier demande de vérifier qu'elles sonnent tunisien).
VOIX = {"tn": "ar-TN-ReemNeural", "dz": "ar-DZ-AminaNeural", "ly": "ar-LY-ImanNeural", "ar": "ar-SA-ZariyahNeural",
        "fr": "fr-FR-DeniseNeural", "en": "en-US-JennyNeural", "de": "de-DE-KatjaNeural", "tr": "tr-TR-EmelNeural"}


def disponible() -> bool:
    s = get_settings()
    return bool(s.azure_speech_key and s.azure_speech_region)


def _wav(pcm: np.ndarray) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes((np.clip(pcm, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def reconnaitre(pcm: np.ndarray, langue: str) -> str:
    s = get_settings()
    url = (f"https://{s.azure_speech_region}.stt.speech.microsoft.com/speech/recognition/conversation/"
           f"cognitiveservices/v1")
    r = httpx.post(url, params={"language": langue, "format": "simple"}, content=_wav(pcm), timeout=15,
                   headers={"Ocp-Apim-Subscription-Key": s.azure_speech_key,
                            "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000"})
    r.raise_for_status()
    return r.json().get("DisplayText", "")


def synthetiser(texte: str, lang: str) -> bytes:
    """SSML -> MP3. Les nombres sont lus comme des nombres (say-as cardinal est implicite pour les chiffres)."""
    s = get_settings()
    voix = VOIX.get(lang, VOIX["ar"])
    locale = "-".join(voix.split("-")[:2])
    ssml = (f'<speak version="1.0" xml:lang="{locale}"><voice name="{voix}">{escape(texte)}</voice></speak>')
    r = httpx.post(f"https://{s.azure_speech_region}.tts.speech.microsoft.com/cognitiveservices/v1",
                   content=ssml.encode("utf-8"), timeout=15,
                   headers={"Ocp-Apim-Subscription-Key": s.azure_speech_key, "Content-Type": "application/ssml+xml",
                            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "DalilaAFI"})
    r.raise_for_status()
    return r.content
