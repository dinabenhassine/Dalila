"""Synthèse vocale locale (Piper, voix ONNX rhasspy/piper-voices, MIT ; moteur piper-tts, GPL-3.0) — BF8.

La lecture fonctionne ainsi dans toutes les langues, quel que soit le navigateur du visiteur, sans clé ni coût,
et sans envoyer le texte à l'extérieur. Tunisien, algérien et libyen sont lus avec la voix arabe (signalé au
visiteur), avec ajout automatique des voyelles brèves (tashkeel) pour une meilleure prononciation.
"""
import io
import logging
import threading
import wave
from functools import lru_cache
from pathlib import Path

from app.config import get_settings

log = logging.getLogger("dalila.voix")
_verrou = threading.Lock()

# Langue de la page -> voix Piper (chemin dans le dépôt rhasspy/piper-voices)
VOIX_PIPER = {
    "ar": "ar/ar_JO/kareem/medium/ar_JO-kareem-medium", "tn": "ar/ar_JO/kareem/medium/ar_JO-kareem-medium",
    "dz": "ar/ar_JO/kareem/medium/ar_JO-kareem-medium", "ly": "ar/ar_JO/kareem/medium/ar_JO-kareem-medium",
    "fr": "fr/fr_FR/siwis/medium/fr_FR-siwis-medium", "en": "en/en_US/amy/medium/en_US-amy-medium",
    "de": "de/de_DE/kerstin/low/de_DE-kerstin-low", "tr": "tr/tr_TR/dfki/medium/tr_TR-dfki-medium",
}


def _fichier(lang: str) -> Path | None:
    from huggingface_hub import snapshot_download
    nom = VOIX_PIPER.get(lang)
    if not nom:
        return None
    try:
        dossier = snapshot_download("rhasspy/piper-voices", cache_dir=get_settings().embeddings_cache,
                                    allow_patterns=[nom + ".onnx", nom + ".onnx.json"], local_files_only=True)
    except Exception:
        return None
    f = Path(dossier) / (nom + ".onnx")
    return f if f.exists() else None


@lru_cache
def _voix(chemin: str):
    from piper import PiperVoice
    return PiperVoice.load(chemin)


def disponible(lang: str) -> bool:
    try:
        import piper  # noqa: F401
    except ImportError:
        return False
    return _fichier(lang) is not None


def synthetiser(texte: str, lang: str) -> bytes:
    """Texte -> WAV (mono, 16 bits)."""
    f = _fichier(lang)
    if f is None:
        raise RuntimeError(f"aucune voix Piper pour {lang}")
    from piper.config import SynthesisConfig
    # La voix arabe est lente par défaut : débit accéléré de 20 % (length_scale < 1 = plus rapide).
    config = SynthesisConfig(length_scale=0.8 if lang in ("ar", "tn", "dz", "ly") else 0.95)
    tampon = io.BytesIO()
    with _verrou, wave.open(tampon, "wb") as w:
        _voix(str(f)).synthesize_wav(texte, w, syn_config=config)
    return tampon.getvalue()


def prechauffer() -> None:
    for lang in ("ar", "fr", "en", "de", "tr"):
        f = _fichier(lang)
        if f:
            try:
                _voix(str(f))
            except Exception:
                log.warning("Voix Piper %s non chargée", lang)
