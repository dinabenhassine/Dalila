"""Registre de l'apprentissage : ce qui est appris, rejeté ou annulé, versionné (BF18, BF19, BF21, BNF15).

Deux types d'ajouts, tous deux appuyés sur un concept ou un texte officiel EXISTANT :
- `synonyme`    : une forme écrite par les visiteurs (« ma9sem », « Bauland ») rattachée à un concept de l'ontologie ;
- `formulation` : une façon de poser une question rattachée à une fiche validée (K…) ou à un extrait de source (S…, U…).
Rien de ce qui est appris ne contient de prix, de disponibilité ou de condition : le visiteur n'apporte que des mots
(BNF18). Les ajouts publiés sont appliqués en surcouche du lexique, de l'index des connaissances et de l'ontologie,
et retirés dès qu'ils sont annulés (BF21).
"""
import json
import logging
import threading
from datetime import datetime

from app import stockage

log = logging.getLogger("dalila.apprentissage")
_verrou = threading.RLock()

# Ajout en cours de contrôle : appliqué temporairement pour rejouer le jeu de test (bac à sable).
_bac_a_sable: list[dict] = []


def _connexion():
    con = stockage.connexion()
    con.execute("""CREATE TABLE IF NOT EXISTS apprentissage (
        id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, cle TEXT NOT NULL, cible TEXT NOT NULL,
        lang TEXT, nb_sessions INTEGER, preuves TEXT, exemples TEXT, statut TEXT NOT NULL, controle TEXT,
        version INTEGER, cree_le TEXT, decide_le TEXT, annule_le TEXT, motif_annulation TEXT)""")
    return con


def maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def enregistrer(c: dict, statut: str, controle: dict, version: int | None) -> int:
    with _verrou, _connexion() as con:
        cur = con.execute(
            """INSERT INTO apprentissage (type, cle, cible, lang, nb_sessions, preuves, exemples, statut, controle,
               version, cree_le, decide_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (c["type"], c["cle"], c["cible"], c.get("lang"), c["nb_sessions"], json.dumps(c["preuves"]),
             json.dumps(c.get("exemples", []), ensure_ascii=False), statut,
             json.dumps(controle, ensure_ascii=False), version, maintenant(), maintenant()))
        return cur.lastrowid


def lister(statut: str | None = None) -> list[dict]:
    with _connexion() as con:
        q = "SELECT * FROM apprentissage" + (" WHERE statut = ?" if statut else "") + " ORDER BY id DESC"
        rows = [dict(r) for r in con.execute(q, (statut,) if statut else ())]
    for r in rows:
        for k in ("preuves", "exemples", "controle"):
            r[k] = json.loads(r[k]) if r[k] else None
    return rows


def deja_traite(type_: str, cle: str, cible: str) -> dict | None:
    with _connexion() as con:
        r = con.execute("SELECT * FROM apprentissage WHERE type = ? AND cle = ? AND cible = ? ORDER BY id DESC LIMIT 1",
                        (type_, cle, cible)).fetchone()
    return dict(r) if r else None


def version_courante() -> int:
    with _connexion() as con:
        return con.execute("SELECT COALESCE(MAX(version), 0) FROM apprentissage WHERE statut = 'publie'").fetchone()[0]


def prochaine_version() -> int:
    with _connexion() as con:
        return con.execute("SELECT COALESCE(MAX(version), 0) FROM apprentissage").fetchone()[0] + 1


def annuler(ajout_id: int, motif: str | None = None) -> bool:
    """BF21 : l'agent de l'AFI retire un ajout a posteriori ; il n'est plus utilisé dès la question suivante,
    et il ne sera jamais réappris automatiquement."""
    with _verrou, _connexion() as con:
        n = con.execute("UPDATE apprentissage SET statut = 'annule', annule_le = ?, motif_annulation = ? "
                        "WHERE id = ? AND statut = 'publie'", (maintenant(), motif, ajout_id)).rowcount
    if n:
        appliquer()
    return n == 1


def retour_version(version: int, motif: str | None = None) -> int:
    """BNF15 : retour à une version précédente — annule tout ce qui a été publié après `version`."""
    with _verrou, _connexion() as con:
        n = con.execute("UPDATE apprentissage SET statut = 'annule', annule_le = ?, motif_annulation = ? "
                        "WHERE statut = 'publie' AND version > ?",
                        (maintenant(), motif or f"retour à la version {version}", version)).rowcount
    if n:
        appliquer()
    return n


# ------------------------------------------------------------------------------------------- surcouche active
def _actifs() -> list[dict]:
    try:
        publies = lister("publie")
    except Exception:  # base indisponible : l'agent fonctionne sans ce qui est appris (BNF4)
        publies = []
    return publies + list(_bac_a_sable)


def formes_apprises() -> dict[str, list[str]]:
    """Concept -> formes apprises (pour le lexique)."""
    out: dict[str, list[str]] = {}
    for a in _actifs():
        if a["type"] == "synonyme":
            out.setdefault(a["cible"], []).append(a["cle"])
    return out


def formulations_apprises() -> dict[str, list[tuple[int | None, str]]]:
    """Référence de document (K19, S5, U12) -> [(id de l'ajout, formulation)]."""
    out: dict[str, list[tuple[int | None, str]]] = {}
    for a in _actifs():
        if a["type"] == "formulation":
            out.setdefault(a["cible"], []).append((a.get("id"), a["cle"]))
    return out


def appliquer() -> None:
    """Recharge le lexique, l'index des connaissances (BM25 et sens) et l'ontologie avec les ajouts actifs."""
    from app.metier import recherche_texte
    from app.nlp import lexique
    from app.semantique import ontologie, sens
    lexique._compiled.cache_clear()
    for cache in ("_compiled_racines", "_mots_connus", "_racines_connues", "_mots_arabes"):
        f = getattr(lexique, cache, None)
        if f is not None and hasattr(f, "cache_clear"):
            f.cache_clear()
    from app.nlp import morpho
    morpho.corriger.cache_clear()
    recherche_texte.index_connaissances.cache_clear()
    sens.oublier("connaissances")
    ontologie.graphe.cache_clear()


class BacASable:
    """Applique un ajout candidat le temps d'un contrôle, puis le retire quoi qu'il arrive."""

    def __init__(self, candidat: dict):
        self.candidat = candidat

    def __enter__(self):
        with _verrou:
            _bac_a_sable.append(self.candidat)
        appliquer()
        return self

    def __exit__(self, *exc):
        with _verrou:
            _bac_a_sable.remove(self.candidat)
        appliquer()
        return False
