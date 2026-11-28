"""Paramètres modifiables depuis le back-office, sans toucher au code (cas d'utilisation 16 « Paramétrer l'agent »).

Les valeurs choisies par l'administrateur sont gardées dans data/parametres.json et appliquées par-dessus la
configuration (.env) au démarrage et à chaque modification. Seules les clés listées ici sont modifiables ; les clés
d'API et les jetons restent dans .env (BNF9).
"""
import json
import threading
from pathlib import Path

from app.config import get_settings

LANGUES = ("tn", "fr", "en", "ar", "dz", "ly", "de", "tr")
_verrou = threading.Lock()

# clé → (valeurs permises ou type, description)
MODIFIABLES = {
    "langues_actives": (list, "Langues auxquelles Dalila répond ; une langue désactivée reçoit une réponse en français."),
    "stt_provider": (("whisper", "azure", "navigateur"), "Reconnaissance vocale : modèles locaux, Azure (clé) ou navigateur."),
    "tts_provider": (("edge", "piper", "azure", "navigateur"),
                     "Lecture à voix haute : edge-tts (gratuit, en ligne, repli Piper), voix locales Piper, Azure (clé) ou navigateur."),
    "comprehension_llm": (bool, "Gemini aide à comprendre les questions que les règles ne comprennent pas."),
    "apprentissage_auto": (bool, "Cycle d'apprentissage automatique quotidien."),
}


def _fichier() -> Path:
    return Path(get_settings().agent_db).parent / "parametres.json"


def lire() -> dict:
    s = get_settings()
    return {"langues_actives": list(s.langues_actives or LANGUES),
            "stt_provider": s.stt_provider, "tts_provider": s.tts_provider,
            "comprehension_llm": s.comprehension_llm, "apprentissage_auto": s.apprentissage_auto}


def valider(changements: dict) -> dict:
    propres = {}
    for k, v in changements.items():
        if k not in MODIFIABLES:
            raise ValueError(f"paramètre non modifiable : {k}")
        regle = MODIFIABLES[k][0]
        if regle is list:
            if not isinstance(v, list) or not v or any(x not in LANGUES for x in v):
                raise ValueError(f"langues_actives : liste non vide parmi {', '.join(LANGUES)}")
            if "fr" not in v:
                v = [*v, "fr"]  # le français reste la langue de repli
        elif regle is bool:
            if not isinstance(v, bool):
                raise ValueError(f"{k} : vrai ou faux")
        elif v not in regle:
            raise ValueError(f"{k} : une valeur parmi {', '.join(regle)}")
        propres[k] = v
    return propres


def appliquer(valeurs: dict) -> None:
    s = get_settings()
    for k, v in valeurs.items():
        setattr(s, k, v)


def charger() -> None:
    """Au démarrage : applique les choix enregistrés par l'administrateur."""
    try:
        valeurs = json.loads(_fichier().read_text(encoding="utf-8"))
        appliquer(valider(valeurs))
    except FileNotFoundError:
        pass
    except (ValueError, json.JSONDecodeError):
        pass  # fichier abîmé : la configuration .env reste en vigueur


def modifier(changements: dict) -> dict:
    propres = valider(changements)
    with _verrou:
        try:
            actuel = json.loads(_fichier().read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            actuel = {}
        actuel.update(propres)
        _fichier().parent.mkdir(parents=True, exist_ok=True)
        _fichier().write_text(json.dumps(actuel, ensure_ascii=False, indent=2), encoding="utf-8")
        appliquer(propres)
    return lire()


def langue_active(lang: str) -> bool:
    actives = get_settings().langues_actives
    return not actives or lang in actives
