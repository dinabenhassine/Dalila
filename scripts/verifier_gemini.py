"""Vérifie la clé Gemini et la traduction d'un texte officiel dans les 4 langues cibles.

Usage : python scripts/verifier_gemini.py   (la clé est lue dans .env, jamais affichée)
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import llm  # noqa: E402
from app.config import get_settings  # noqa: E402

EXEMPLE = ("Attestation de mainlevée — frais : 50 DT.\nÉtapes : 1) demande écrite justifiée au nom du PDG de l'AFI ; "
           "2) vérification du statut légal et foncier du terrain ; 3) paiement de 50 DT ; 4) remise au demandeur.")


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    s = get_settings()
    if not s.gemini_api_key:
        sys.exit("GEMINI_API_KEY est vide dans .env : y coller la clé (https://aistudio.google.com/apikey).")
    try:
        modeles = llm.modeles_gemini()
    except Exception as exc:
        sys.exit(f"Clé refusée ou réseau indisponible : {llm._sans_cle(str(exc))[:200]}")
    print(f"Clé valide. Modèle configuré : {s.gemini_model} ; utilisé : {llm._modele()} "
          f"({len(modeles)} modèles disponibles)")
    for langue in ("en", "de", "tr", "ar"):
        tr = llm.traduire(EXEMPLE, langue, timeout=60)
        print(f"\n[{langue}] {'OK' if tr else 'ÉCHEC'}\n{tr or ''}")


if __name__ == "__main__":
    main()
