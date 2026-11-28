"""Mémoire du promoteur connecté (flux F03, cas d'utilisation 10 « Suivre ses demandes et reprendre son projet »).

Seul un promoteur connecté (identifiant `contexte.promoteur_id` envoyé par Laravel) a une mémoire. Elle résume son
projet tel qu'il l'a décrit (secteur, gouvernorats, superficie, emplois, investissement, dernier lot regardé), sans
aucune donnée d'identité ni le texte de ses questions : le journal reste anonyme (BNF16).
"""
import json
import threading
from datetime import datetime

from app import stockage

_verrou = threading.Lock()
CHAMPS = ("secteur", "gouvernorats", "surface_m2", "emplois", "budget_dt", "lot_id")


def _connexion():
    con = stockage.connexion()
    con.execute("CREATE TABLE IF NOT EXISTS memoire_promoteur (promoteur_id INTEGER PRIMARY KEY, maj_le TEXT, projet TEXT)")
    return con


def memoire(promoteur_id: int | None) -> dict:
    if not promoteur_id:
        return {}
    with _connexion() as con:
        r = con.execute("SELECT projet, maj_le FROM memoire_promoteur WHERE promoteur_id = ?", (promoteur_id,)).fetchone()
    return {**json.loads(r["projet"]), "maj_le": r["maj_le"]} if r else {}


def retenir(promoteur_id: int | None, a) -> None:
    """Complète la mémoire avec ce que le promoteur vient de dire (pas ce qui est repris de l'historique)."""
    if not promoteur_id:
        return
    nouveau = {}
    for k in CHAMPS[:-1]:
        val = getattr(a, k, None)
        if val and k not in a.depuis_contexte:
            nouveau[k] = val.split("/")[-1] if k == "secteur" else val
    ctx = getattr(a, "contexte", None)
    if ctx and ctx.lot_id:
        nouveau["lot_id"] = ctx.lot_id
    if not nouveau:
        return
    with _verrou, _connexion() as con:
        r = con.execute("SELECT projet FROM memoire_promoteur WHERE promoteur_id = ?", (promoteur_id,)).fetchone()
        projet = {**(json.loads(r["projet"]) if r else {}), **nouveau}
        con.execute("INSERT INTO memoire_promoteur (promoteur_id, maj_le, projet) VALUES (?, ?, ?) "
                    "ON CONFLICT(promoteur_id) DO UPDATE SET maj_le = excluded.maj_le, projet = excluded.projet",
                    (promoteur_id, datetime.now().isoformat(timespec="seconds"), json.dumps(projet, ensure_ascii=False)))
