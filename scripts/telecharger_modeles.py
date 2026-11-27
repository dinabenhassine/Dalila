"""Télécharge une fois tous les modèles locaux dans data/modeles, AVANT de lancer le serveur.

    python scripts/telecharger_modeles.py

Pourquoi : au démarrage, le serveur télécharge les modèles de voix en tâche de fond. Sous Windows, le module de
téléchargement rapide de Hugging Face (hf_xet) peut planter et fermer tout le serveur sans message. Ce script
télécharge en HTTP classique (sans hf_xet), reprend là où il s'est arrêté si la connexion coupe, et récupère aussi
les voix de lecture Piper (que le serveur ne télécharge jamais lui-même). Ensuite, tout fonctionne hors ligne.
"""
import os
import sys
import time
from pathlib import Path

os.environ["HF_HUB_DISABLE_XET"] = "1"  # avant l'import de huggingface_hub

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from huggingface_hub import snapshot_download  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.voix.stt import _FICHIERS_MODELE  # noqa: E402
from app.voix.tts_piper import VOIX_PIPER  # noqa: E402

s = get_settings()
cache = s.embeddings_cache
taches = [
    ("Reconnaissance vocale tunisienne (~250 Mo)", s.whisper_modele, _FICHIERS_MODELE),
    ("Reconnaissance vocale multilingue fr/en/de/tr/ar (~250 Mo)", s.whisper_modele_multilingue, _FICHIERS_MODELE),
    ("Voix de lecture Piper (ar, fr, en, de, tr, ~300 Mo)", "rhasspy/piper-voices",
     sorted({f"{v}{ext}" for v in VOIX_PIPER.values() for ext in (".onnx", ".onnx.json")})),
]

echecs = 0
for titre, depot, fichiers in taches:
    print(f"\n=== {titre} : {depot}")
    for essai in range(1, 4):
        try:
            chemin = snapshot_download(depot, cache_dir=cache, allow_patterns=fichiers)
            print(f"OK -> {chemin}")
            break
        except Exception as e:  # coupure réseau : on réessaie, le téléchargement reprend
            print(f"Essai {essai}/3 échoué : {e}")
            time.sleep(5 * essai)
    else:
        echecs += 1

if not s.embeddings_actifs:
    print("\n(EMBEDDINGS_ACTIFS=false : modèle de recherche par le sens non vérifié)")
else:
    print("\n=== Recherche par le sens (déjà fourni dans data/modeles si vous avez Dalila_pret.zip)")
    try:
        from app.semantique import sens
        sens.modele()
        print("OK")
    except Exception as e:
        echecs += 1
        print(f"Échec : {e}")

print("\nTerminé." if not echecs else f"\n{echecs} téléchargement(s) en échec : relancez le script (il reprend).")
