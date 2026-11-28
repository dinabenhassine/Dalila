"""Lecture à voix haute par edge-tts : voix neuronales gratuites (dont une voix tunisienne), mais en ligne.

Sans internet ou si le service refuse, `synthetiser` lève une exception et /voix/lire laisse la voix du navigateur
lire la réponse : elle n'est jamais bloquée (BNF4). Aucune clé n'est nécessaire.
"""
import asyncio
import logging
import time

log = logging.getLogger("dalila.voix")

VOIX = {"tn": "ar-TN-ReemNeural", "dz": "ar-DZ-AminaNeural", "ly": "ar-LY-ImanNeural", "ar": "ar-SA-ZariyahNeural",
        "fr": "fr-FR-DeniseNeural", "en": "en-US-JennyNeural", "de": "de-DE-KatjaNeural", "tr": "tr-TR-EmelNeural"}
_pause_jusqu_a = 0.0  # après un échec réseau, on laisse edge-tts de côté 5 minutes (pas d'attente à chaque phrase)
_cache: dict[tuple[str, str], bytes] = {}


def disponible() -> bool:
    try:
        import edge_tts  # noqa: F401
    except ImportError:
        return False
    return time.monotonic() >= _pause_jusqu_a


async def _flux(texte: str, voix: str) -> bytes:
    import edge_tts
    audio = bytearray()
    async for morceau in edge_tts.Communicate(texte, voix).stream():
        if morceau.get("type") == "audio":
            audio += morceau["data"]
    return bytes(audio)


def synthetiser(texte: str, lang: str, timeout: float = 8.0) -> bytes:
    """MP3 de la phrase ; lève une exception si le service est injoignable (l'appelant passe à Piper)."""
    global _pause_jusqu_a
    voix = VOIX.get(lang, VOIX["fr"])
    cle = (voix, texte)
    if cle in _cache:
        return _cache[cle]
    try:
        audio = asyncio.run(asyncio.wait_for(_flux(texte, voix), timeout))
    except Exception as exc:
        log.info("edge-tts : %s", type(exc).__name__)
        _pause_jusqu_a = time.monotonic() + 300
        raise
    if not audio:
        _pause_jusqu_a = time.monotonic() + 300
        raise RuntimeError("edge-tts : audio vide")
    if len(_cache) > 64:
        _cache.pop(next(iter(_cache)))
    _cache[cle] = audio
    return audio
