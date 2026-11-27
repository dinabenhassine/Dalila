"""Construit l'ontologie, vérifie sa cohérence (raisonneur OWL RL) et l'exporte en Turtle (BNF19).

Usage : python scripts/construire_ontologie.py [--sortie data/ontologie.ttl]
Recette BNF19 : l'export Turtle se recharge sans erreur ; le raisonneur ne signale aucune incohérence ;
une requête SPARQL de test répond pour chaque famille de concepts.
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from rdflib import Graph  # noqa: E402

from app.semantique.ontologie import FICHIER_TTL, construire, exporter  # noqa: E402
from app.semantique.raisonnement import REQUETES_TEST, sparql, verifier_coherence  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie", default=str(FICHIER_TTL))
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    t0 = time.time()
    g = construire()
    print(f"Graphe construit : {len(g)} triplets en {time.time() - t0:.1f} s")
    t0 = time.time()
    erreurs = verifier_coherence(g)
    print(f"Raisonneur OWL RL : {len(erreurs)} incohérence(s) en {time.time() - t0:.1f} s")
    for e in erreurs[:10]:
        print("  -", e)
    sortie = exporter(g, Path(args.sortie))
    relu = Graph().parse(sortie, format="turtle")
    print(f"Export Turtle : {sortie} ({sortie.stat().st_size // 1024} Ko), rechargé : {len(relu)} triplets")
    for famille, q in REQUETES_TEST.items():
        print(f"  SPARQL {famille:<16} {len(sparql(q, relu)):>5} résultat(s)")
    sys.exit(1 if erreurs else 0)


if __name__ == "__main__":
    main()
