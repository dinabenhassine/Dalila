"""Reconnaissance vocale (BF7, BNF3, BNF8, BNF10) : la voix devient du texte, affiché avant le traitement.

Moteurs interchangeables par configuration (`STT_PROVIDER`) :
- `whisper_tn` : Whisper-small affiné sur le tunisien (TheBiggyBang/whisper-small-tunisian-derja-ct2, CTranslate2 int8,
  Apache-2.0, 30,4 % d'erreurs de mots publiés), local, sans clé ; gère le français mêlé au tunisien ;
- `azure`      : Azure Speech (`ar-TN`, `ar-DZ`, `ar-LY`…), activé dès que `AZURE_SPEECH_KEY` est renseignée ;
- `navigateur` : rien côté serveur, la page utilise la reconnaissance du navigateur (Web Speech).
Les langues que le modèle local ne couvre pas (`whisper_langues`) passent par le navigateur ou par Azure.

Confidentialité (BNF8) : l'audio est décodé en mémoire (ffmpeg par tuyaux), jamais écrit sur disque ni conservé.
"""
import logging
import re
import subprocess
import threading
import time
from dataclasses import dataclass
from functools import lru_cache

import numpy as np

from app.config import get_settings

log = logging.getLogger("dalila.voix")
_verrou = threading.Lock()

# Code de la page -> langue Whisper ; les dialectes arabes passent par « ar » (le modèle tunisien les sert au mieux).
LANGUE_WHISPER = {"tn": "ar", "dz": "ar", "ly": "ar", "ar": "ar", "fr": "fr", "en": "en", "de": "de", "tr": "tr"}
REGION_AZURE = {"tn": "ar-TN", "dz": "ar-DZ", "ly": "ar-LY", "ar": "ar-SA", "fr": "fr-FR", "en": "en-US", "de": "de-DE",
                "tr": "tr-TR"}


class AudioInvalide(ValueError):
    pass


@dataclass
class Transcription:
    texte: str
    moteur: str
    langue: str | None
    duree_audio_s: float
    duree_ms: float
    niveau_db: float | None = None  # crête du signal reçu, en dBFS (diagnostic du micro)


def niveau_db(pcm: np.ndarray) -> float:
    return round(float(20 * np.log10(np.abs(pcm).max() + 1e-12)), 1)


def decoder(audio: bytes) -> np.ndarray:
    """N'importe quel format (WebM/Opus du navigateur, WAV, MP3…) -> PCM 16 kHz mono float32, en mémoire."""
    try:
        sortie = subprocess.run(
            [get_settings().ffmpeg, "-nostdin", "-loglevel", "error", "-i", "pipe:0", "-f", "f32le", "-ac", "1",
             "-ar", "16000", "pipe:1"], input=audio, capture_output=True, check=True, timeout=20).stdout
    except FileNotFoundError as exc:
        raise RuntimeError("ffmpeg introuvable : l'installer ou renseigner FFMPEG dans .env") from exc
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        raise AudioInvalide("audio illisible") from exc
    pcm = np.frombuffer(sortie, dtype=np.float32)
    if pcm.size < 16000 * 0.3:
        raise AudioInvalide("audio trop court")
    if pcm.size > 16000 * get_settings().voix_audio_max_s:
        raise AudioInvalide(f"audio limité à {get_settings().voix_audio_max_s} secondes")
    return pcm


_FICHIERS_MODELE = ["model.bin", "config.json", "tokenizer.json", "vocabulary.json", "vocabulary.txt",
                    "preprocessor_config.json"]


def _chemin_modele(depot: str) -> str:
    from huggingface_hub import snapshot_download
    s = get_settings()
    try:  # modèle déjà téléchargé : aucun appel réseau au démarrage
        return snapshot_download(depot, cache_dir=s.embeddings_cache, allow_patterns=_FICHIERS_MODELE,
                                 local_files_only=True)
    except Exception:
        return snapshot_download(depot, cache_dir=s.embeddings_cache, allow_patterns=_FICHIERS_MODELE)


@lru_cache
def _whisper():
    """Modèle tunisien (tn, dz, ly) : Whisper-small affiné sur le derja, français mêlé compris."""
    from faster_whisper import WhisperModel
    s = get_settings()
    return WhisperModel(_chemin_modele(s.whisper_modele), device="cpu", compute_type="int8",
                        cpu_threads=s.whisper_threads)


@lru_cache
def _whisper_multilingue():
    """Modèle multilingue (fr, en, de, tr, arabe standard) : Systran/faster-whisper-small, MIT."""
    from faster_whisper import WhisperModel
    s = get_settings()
    return WhisperModel(_chemin_modele(s.whisper_modele_multilingue), device="cpu", compute_type="int8",
                        cpu_threads=s.whisper_threads)


def prechauffer_en_fond() -> None:
    """Charge les modèles locaux en tâche de fond au démarrage : la première question dictée n'attend pas."""
    if get_settings().stt_provider in ("whisper", "whisper_tn"):
        threading.Thread(target=lambda: (_essayer(_whisper), _essayer(_whisper_multilingue)),
                         name="whisper-chargement", daemon=True).start()


def _essayer(f) -> None:
    try:
        f()
    except Exception:
        log.warning("Modèle de reconnaissance vocale %s non chargé : repli sur le navigateur", f.__name__)


def moteur_pour(lang: str | None) -> str:
    """Moteur pour la langue de l'interface (None = inconnue : détection automatique de la langue)."""
    s = get_settings()
    if s.stt_provider == "azure" and s.azure_speech_key and s.azure_speech_region:
        return "azure"
    if s.stt_provider in ("whisper", "whisper_tn") and (lang is None or lang in s.whisper_langues):
        return "whisper"
    return "navigateur"


def _modele_pour(lang: str | None):
    """Dialectes maghrébins -> modèle tunisien ; autres langues ou langue inconnue -> modèle multilingue."""
    s = get_settings()
    if lang in s.whisper_langues_dialecte:
        return _whisper(), "whisper_tn"
    return _whisper_multilingue(), "whisper_multilingue"


def _ecouter(modele, pcm: np.ndarray, langue: str | None) -> tuple[str, str | None]:
    """Transcrit avec filtre de parole ; s'il écarte tout alors qu'il y a du signal, réessaie sans filtre en ne
    gardant que les segments où le modèle est sûr d'entendre de la parole (évite les phrases « hallucinées »)."""
    segments, info = modele.transcribe(pcm, language=langue, beam_size=3, vad_filter=True,
                                       vad_parameters={"threshold": 0.35, "min_silence_duration_ms": 500},
                                       condition_on_previous_text=False)
    texte = " ".join(s.text for s in segments).strip()
    if not texte:
        segments, info = modele.transcribe(pcm, language=langue, beam_size=3, vad_filter=False,
                                           condition_on_previous_text=False)
        texte = " ".join(s.text for s in segments if s.no_speech_prob < 0.6 and s.avg_logprob > -1.0).strip()
    return texte, info.language


def transcrire(audio: bytes, lang: str | None) -> Transcription:
    t0 = time.perf_counter()
    moteur = moteur_pour(lang)
    if moteur == "navigateur":
        raise NotImplementedError("reconnaissance par le navigateur pour cette langue")
    pcm = decoder(audio)
    crete = niveau_db(pcm)
    log.info("Audio reçu : %.1f s, crête %.1f dBFS, langue %s", pcm.size / 16000, crete, lang or "auto")
    if crete < get_settings().voix_seuil_silence_db:
        raise AudioInvalide(f"silence : le micro n'a capté aucun son (niveau {crete:.0f} dB)")
    pcm = (pcm * min(0.9 / max(float(np.abs(pcm).max()), 1e-9), 30.0)).astype(np.float32)  # voix faible amplifiée
    if moteur == "azure":
        from app.voix.azure import reconnaitre
        texte, langue = reconnaitre(pcm, REGION_AZURE.get(lang or "tn", "ar-TN")), lang
    else:
        modele, moteur = _modele_pour(lang)
        with _verrou:  # un calcul à la fois : les 8 vCPU sont déjà utilisés par un calcul
            texte, langue = _ecouter(modele, pcm, LANGUE_WHISPER.get(lang) if lang else None)
            if lang is None and langue == "ar":
                # Arabe détecté sans indication : le modèle tunisien comprend mieux les dialectes maghrébins.
                texte_tn, _ = _ecouter(_whisper(), pcm, "ar")
                texte, moteur = texte_tn or texte, "whisper_tn"
    if not texte:
        raise AudioInvalide("aucune parole reconnue : parlez plus près du micro, ou écrivez votre question")
    return Transcription(texte=post_traitement(texte), moteur=moteur, langue=langue,
                         duree_audio_s=round(pcm.size / 16000, 2), duree_ms=round((time.perf_counter() - t0) * 1000, 1),
                         niveau_db=crete)


# -------------------------------------------------------------------------------------- après la reconnaissance
_UNITES_FR = {"zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
              "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
              "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "cents": 100}
_MULT_FR = {"mille": 1000, "million": 1_000_000, "millions": 1_000_000}
_AR_NOMBRES = {"واحد": 1, "زوز": 2, "اثنين": 2, "ثلاثة": 3, "ثلاثه": 3, "ثلاث": 3, "أربعة": 4, "اربعة": 4, "اربعه": 4,
               "خمسة": 5, "خمسه": 5, "ستة": 6, "سته": 6, "سبعة": 7, "ثمانية": 8, "تسعة": 9, "عشرة": 10, "عشره": 10,
               "مية": 100, "مائة": 100, "ميه": 100}
_AR_MILLE = {"آلاف": 1000, "الاف": 1000, "ألف": 1000, "الف": 1000, "مليون": 1_000_000, "ملاين": 1_000_000}


def _nombres_fr(texte: str) -> str:
    """« trois mille cinq cents » -> « 3500 » (assez pour les superficies, budgets et emplois dictés)."""
    mots, out, i = texte.split(), [], 0
    while i < len(mots):
        j, total, courant, vu = i, 0, 0, False
        while j < len(mots):
            m = mots[j].lower().strip(",.?!").replace("-", " ")
            parts = m.split()
            if parts and all(p in _UNITES_FR or p in _MULT_FR or p == "et" for p in parts) and m != "et":
                for p in parts:
                    if p in _UNITES_FR:
                        v = _UNITES_FR[p]
                        courant = courant * v if v == 100 and courant else courant + v
                    elif p in _MULT_FR:
                        total += (courant or 1) * _MULT_FR[p]
                        courant = 0
                vu, j = True, j + 1
            else:
                break
        if vu and not (j - i == 1 and mots[i].lower() in ("un", "une")):  # « un terrain » reste un mot
            out.append(str(total + courant))
            i = j
        else:
            out.append(mots[i])
            i += 1
    return " ".join(out)


def _nombres_ar(texte: str) -> str:
    """« ثلاثة آلاف » / « ثلاث الاف » -> « 3000 » ; « ألف » seul -> « 1000 »."""
    def rempl(m: re.Match) -> str:
        n = _AR_NOMBRES.get(m.group(1), 1) if m.group(1) else 1
        return str(n * _AR_MILLE[m.group(2)])
    motif = "|".join(map(re.escape, _AR_NOMBRES))
    return re.sub(rf"(?:({motif})\s+)?({'|'.join(map(re.escape, _AR_MILLE))})(?=\s|$|[؟?.,])", rempl, texte)


def _recoller_lieux(texte: str) -> str:
    """Noms de lieux coupés par la reconnaissance : « s fax » -> « Sfax », « kai rouan » -> « Kairouan »."""
    from app.nlp.lexique import GOUV_FORMES
    noms = {f.replace(" ", "").lower(): f for formes in GOUV_FORMES.values() for f in formes if f.isascii() and len(f) >= 4}
    mots = texte.split()
    out, i = [], 0
    while i < len(mots):
        fait = False
        for n in (3, 2):
            if i + n <= len(mots):
                colle = "".join(mots[i:i + n]).lower().strip(",.?!")
                if colle in noms:
                    out.append(noms[colle].title())
                    i, fait = i + n, True
                    break
        if not fait:
            prec = mots[i - 1].lower() if i else ""
            out.append(_lieu_approche(mots[i], noms, contexte_lieu=prec in _PREPOSITIONS_LIEU or mots[i][:1].isupper()))
            i += 1
    return " ".join(out)


# Mot précédé d'une préposition de lieu, ou écrit avec une majuscule (nom propre) : seul cas où l'on corrige
# un nom de lieu approximatif — sinon « gives » deviendrait « Gabes ».
_PREPOSITIONS_LIEU = {"à", "a", "au", "en", "de", "près", "vers", "in", "at", "near", "to", "bei", "nach", "von", "fi",
                      "f", "fel", "في", "ب", "الى", "إلى", "قرب"}


def _distance(a: str, b: str) -> int:
    d = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prec, d[0] = d[0], i
        for j, y in enumerate(b, 1):
            prec, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, prec + (x != y))
    return d[len(b)]


def _lieu_approche(mot: str, noms: dict[str, str], contexte_lieu: bool = True) -> str:
    """« suffax » -> Sfax, « S-Fargs » -> Sfax : nom de gouvernorat mal reconnu (même initiale, 1 à 2 lettres d'écart),
    seulement là où un lieu est attendu."""
    m = re.sub(r"[^\w]", "", mot.lower())
    if m in noms:
        return noms[m].title()
    if m[:1] in ("a", "à") and m[1:] in noms:  # « Asfax » : « à Sfax » collé par la reconnaissance
        return "à " + noms[m[1:]].title()
    if m[:1] in ("e", "i", "é") and m[1:] in noms:  # « Esfax », « Isfax » : voyelle d'appui prononcée devant
        return noms[m[1:]].title()
    if not contexte_lieu or len(m) < 5 or not m.isalpha():
        return mot
    tolerance = 2 if len(m) >= 5 else 1
    proches = [(d, v) for k, v in noms.items() if k[0] == m[0] and (d := _distance(m, k)) <= tolerance]
    if not proches and len(m) >= 6:  # « sfargs » (Sfax prononcé à l'allemande) : préfixe commun de 3 lettres
        proches = [(_distance(m, k), v) for k, v in noms.items() if len(k) >= 4 and m[:3] == k[:3]]
    return min(proches)[1].title() if proches else mot


def post_traitement(texte: str) -> str:
    from app.nlp.nombres_parles import convertir  # villes mal entendues (« جابس » → قابس, « في سوس » → سوسة…)
    return convertir(_recoller_lieux(_nombres_ar(_nombres_fr(texte))))
