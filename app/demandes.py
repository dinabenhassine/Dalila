"""Demandes d'acquisition préremplies (phase 5 — BF11), dans la base propre à l'agent (data/agent.db).

Dalila remplit ce qu'elle sait de la conversation (lot, zone, superficie, activité, emplois, investissement) ; le
visiteur relit le récapitulatif et confirme. RIEN n'est déposé auprès de l'AFI par Dalila : la demande confirmée est
remise à l'application Laravel (`GET /admin/demandes`, action `ouvrir_demande:<ref>`), qui ouvre le formulaire
officiel prérempli ; le promoteur y complète son identité et ses pièces et valide lui-même le dépôt.
"""
import json
import secrets
import sqlite3
import threading
from datetime import datetime

from app import stockage

_verrou = threading.Lock()
CHAMPS = ("lot_id", "zone_id", "superficie", "secteur", "emplois", "investissement")


def _connexion() -> sqlite3.Connection:
    con = stockage.connexion()
    con.execute("""CREATE TABLE IF NOT EXISTS demandes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE, cree_le TEXT, modifie_le TEXT, statut TEXT NOT NULL,
        session_id TEXT, lang TEXT, lot_id INTEGER, zone_id INTEGER, superficie INTEGER, secteur TEXT,
        emplois INTEGER, investissement REAL, donnees TEXT)""")
    stockage.ajouter_colonne(con, "demandes", "promoteur_id", "INTEGER")  # promoteur connecté (suivi, reprise)
    return con


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def brouillon(session_id: str | None) -> dict | None:
    if not session_id:
        return None
    with _connexion() as con:
        r = con.execute("SELECT * FROM demandes WHERE session_id = ? AND statut = 'brouillon' ORDER BY id DESC LIMIT 1",
                        (session_id,)).fetchone()
    return dict(r) if r else None


def enregistrer_brouillon(session_id: str | None, lang: str, champs: dict, promoteur_id: int | None = None) -> dict:
    """Crée ou met à jour le brouillon de la conversation : les valeurs nouvelles complètent les anciennes."""
    with _verrou, _connexion() as con:
        ancien = None
        if session_id:
            ancien = con.execute("SELECT * FROM demandes WHERE session_id = ? AND statut = 'brouillon' "
                                 "ORDER BY id DESC LIMIT 1", (session_id,)).fetchone()
        if ancien:
            fusion = {k: champs.get(k) if champs.get(k) is not None else ancien[k] for k in CHAMPS}
            con.execute(f"UPDATE demandes SET {', '.join(f'{k} = ?' for k in CHAMPS)}, lang = ?, modifie_le = ?, "
                        "promoteur_id = COALESCE(?, promoteur_id) WHERE id = ?",
                        (*[fusion[k] for k in CHAMPS], lang, _maintenant(), promoteur_id, ancien["id"]))
            rid = ancien["id"]
        else:
            ref = "D" + datetime.now().strftime("%y%m%d") + "-" + secrets.token_hex(2).upper()
            cur = con.execute(
                f"INSERT INTO demandes (ref, cree_le, modifie_le, statut, session_id, lang, {', '.join(CHAMPS)}, donnees, "
                f"promoteur_id) VALUES (?, ?, ?, 'brouillon', ?, ?, {', '.join('?' for _ in CHAMPS)}, ?, ?)",
                (ref, _maintenant(), _maintenant(), session_id, lang, *[champs.get(k) for k in CHAMPS],
                 json.dumps({}, ensure_ascii=False), promoteur_id))
            rid = cur.lastrowid
        return dict(con.execute("SELECT * FROM demandes WHERE id = ?", (rid,)).fetchone())


def confirmer(session_id: str | None) -> dict | None:
    with _verrou, _connexion() as con:
        r = con.execute("SELECT * FROM demandes WHERE session_id = ? AND statut = 'brouillon' ORDER BY id DESC LIMIT 1",
                        (session_id,)).fetchone() if session_id else None
        if not r:
            return None
        con.execute("UPDATE demandes SET statut = 'confirmee', modifie_le = ? WHERE id = ?", (_maintenant(), r["id"]))
        return dict(con.execute("SELECT * FROM demandes WHERE id = ?", (r["id"],)).fetchone())


def lister(statut: str | None = None, promoteur_id: int | None = None) -> list[dict]:
    conditions, params = [], []
    if statut:
        conditions.append("statut = ?"); params.append(statut)
    if promoteur_id:
        conditions.append("promoteur_id = ?"); params.append(promoteur_id)
    with _connexion() as con:
        q = "SELECT * FROM demandes" + (" WHERE " + " AND ".join(conditions) if conditions else "") + " ORDER BY id DESC"
        return [dict(r) for r in con.execute(q, params)]


def lire(ref: str) -> dict | None:
    with _connexion() as con:
        r = con.execute("SELECT * FROM demandes WHERE ref = ?", (ref,)).fetchone()
    return dict(r) if r else None


def changer_statut(ref: str, statut: str) -> bool:
    if statut not in ("confirmee", "transmise", "annulee"):
        raise ValueError(f"statut inconnu : {statut}")
    with _verrou, _connexion() as con:
        return con.execute("UPDATE demandes SET statut = ?, modifie_le = ? WHERE ref = ?",
                           (statut, _maintenant(), ref)).rowcount == 1
