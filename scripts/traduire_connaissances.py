"""Pré-traduit les textes officiels de l'AFI en anglais, allemand, turc et arabe standard (cache data/traductions.json).

Usage (clé Gemini dans .env) : python scripts/traduire_connaissances.py [--langues ar,en,de,tr] [--cahiers]

- Les fiches de la base de connaissances (85), telles qu'elles sont affichées (sans la ligne « Source »),
  les fiches de services et de procédures en premier.
- `--cahiers` : aussi les articles des cahiers des charges (1 617) ; sinon ils sont traduits à la demande.
- Traduction GROUPÉE (plusieurs fiches par requête) et rotation des modèles : l'offre gratuite de Gemini limite le
  nombre de requêtes par jour et par modèle. Relancer le script le lendemain complète ce qui manque.
Les dialectes (tn, dz, ly, arabizi) utilisent la traduction en arabe standard. Chaque traduction passe par les
garde-fous (chiffres, liens) ; une traduction altérée est rejetée et le texte reste en français.
À FAIRE avant la production : faire relire par l'AFI les traductions des fiches de services.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import llm  # noqa: E402
from app.agent import _sans_source  # noqa: E402
from app.metier.recherche_texte import index_cahiers, index_connaissances  # noqa: E402

PRIORITAIRES = {13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 39, 40, 41, 54, 87, 88, 89, 90}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--langues", default="ar,en,de,tr")
    ap.add_argument("--cahiers", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    if not llm.disponible():
        sys.exit("Aucun moteur de traduction : renseigner GEMINI_API_KEY dans .env, puis : python scripts/verifier_gemini.py")
    docs = sorted((d for d in index_connaissances().docs if d.meta.get("lang") in ("fr", "toutes")),
                  key=lambda d: d.meta.get("connaissance_id") not in PRIORITAIRES)
    textes = [_sans_source(d.texte)[0] for d in docs]
    if args.cahiers:
        textes += [d.texte[:900] + ("…" if len(d.texte) > 900 else "") for d in index_cahiers().docs]
    t0 = time.time()
    for langue in args.langues.split(","):
        manquants = [t for t in textes if llm.en_cache(t, langue) is None]
        print(f"[{langue}] {len(manquants)} texte(s) à traduire (modèle : {llm._modele()})", flush=True)
        r = llm.traduire_lot(manquants, langue)
        print(f"[{langue}] valides : {sum(r.values())}, rejetées : {sum(1 for v in r.values() if not v)}, "
              f"non traitées : {len(manquants) - len(r)} ({time.time() - t0:.0f} s)", flush=True)
    total = sum(1 for l in args.langues.split(",") for t in textes if llm.en_cache(t, l))
    print(f"\nEn cache : {total}/{len(textes) * len(args.langues.split(','))} traductions. "
          f"Modèles au quota épuisé aujourd'hui : {sorted(llm._epuises) or 'aucun'}")


if __name__ == "__main__":
    main()
