"""Réclamations et signalements des visiteurs (phase 4), dans la base propre à l'agent (data/agent.db).

Deux types :
- `mauvaise_reponse` : « Dalila a mal répondu » — l'AFI corrige la base de connaissances ; alimente l'apprentissage ;
- `reclamation`      : une plainte adressée à l'AFI (dossier, retard, lot…) — à traiter par un agent de l'AFI.

Le message est anonymisé (téléphones, e-mails, CIN masqués) SAUF le contact que le visiteur donne volontairement,
avec son consentement explicite, pour être recontacté (BNF16). La question et la réponse concernées sont reprises
du journal (log_id) pour que l'agent de l'AFI voie le contexte.
"""
import sqlite3
import threading
from datetime import datetime

from app import stockage
from app.journal import anonymiser

_verrou = threading.Lock()
TYPES = ("mauvaise_reponse", "reclamation")
STATUTS = ("nouvelle", "en_cours", "traitee", "rejetee")


def _connexion() -> sqlite3.Connection:
    con = stockage.connexion()
    con.execute("""CREATE TABLE IF NOT EXISTS reclamations (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cree_le TEXT, type TEXT NOT NULL, statut TEXT NOT NULL,
        log_id INTEGER, session_id TEXT, lang TEXT, message TEXT NOT NULL, contact TEXT,
        question TEXT, reponse TEXT, note_afi TEXT, traite_le TEXT)""")
    return con


def ajouter(type_: str, message: str, log_id: int | None = None, session_id: str | None = None,
            lang: str | None = None, contact: str | None = None, consentement_contact: bool = False) -> int:
    if type_ not in TYPES:
        raise ValueError(f"type inconnu : {type_}")
    message = (message or "").strip()
    if not message:
        raise ValueError("message vide")
    question = reponse = None
    with _verrou, _connexion() as con:
        if log_id:
            r = con.execute("SELECT question, reponse, lang FROM echanges WHERE id = ?", (log_id,)).fetchone() \
                if con.execute("SELECT name FROM sqlite_master WHERE name='echanges'").fetchone() else None
            if r:
                question, reponse, lang = r["question"], r["reponse"], lang or r["lang"]
        cur = con.execute(
            "INSERT INTO reclamations (cree_le, type, statut, log_id, session_id, lang, message, contact, question, reponse) "
            "VALUES (?, ?, 'nouvelle', ?, ?, ?, ?, ?, ?, ?)",
            (datetime.now().isoformat(timespec="seconds"), type_, log_id, session_id, lang, anonymiser(message)[:2000],
             (contact or "").strip()[:200] if consentement_contact and contact else None, question, reponse))
        return cur.lastrowid


def lister(statut: str | None = None, type_: str | None = None) -> list[dict]:
    clauses, params = [], []
    if statut:
        clauses.append("statut = ?"), params.append(statut)
    if type_:
        clauses.append("type = ?"), params.append(type_)
    q = "SELECT * FROM reclamations" + (" WHERE " + " AND ".join(clauses) if clauses else "") + " ORDER BY id DESC"
    with _connexion() as con:
        return [dict(r) for r in con.execute(q, params)]


def changer_statut(rec_id: int, statut: str, note: str | None = None) -> bool:
    if statut not in STATUTS:
        raise ValueError(f"statut inconnu : {statut}")
    with _verrou, _connexion() as con:
        cur = con.execute("UPDATE reclamations SET statut = ?, note_afi = COALESCE(?, note_afi), traite_le = ? WHERE id = ?",
                          (statut, note, datetime.now().isoformat(timespec="seconds"), rec_id))
        return cur.rowcount == 1
