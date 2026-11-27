"""Journal des échanges et des avis (F06, BF12, BF18), dans une base propre à l'agent (data/agent.db).

La base de l'AFI reste en lecture seule. Les questions sont anonymisées avant d'être enregistrées (BNF16) :
téléphones, e-mails, numéros de CIN / RNE sont masqués.
"""
import re
import sqlite3
import threading

from app import stockage

_verrou = threading.Lock()
_MASQUES = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[email]"),
    (re.compile(r"(?:\+|00)?216[\s.-]?\d{2}[\s.-]?\d{3}[\s.-]?\d{3}"), "[telephone]"),
    (re.compile(r"\b\d{2}[\s.-]?\d{3}[\s.-]?\d{3}\b"), "[telephone]"),
    (re.compile(r"\b\d{7}[A-Za-z]\b"), "[RNE]"),
    (re.compile(r"\b\d{8}\b"), "[CIN]"),
]


def anonymiser(texte: str) -> str:
    for motif, remplacement in _MASQUES:
        texte = motif.sub(remplacement, texte)
    return texte


def _connexion() -> sqlite3.Connection:
    con = stockage.connexion()
    con.execute("""CREATE TABLE IF NOT EXISTS echanges (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cree_le TEXT DEFAULT CURRENT_TIMESTAMP, session_id TEXT,
        question TEXT, lang TEXT, script TEXT, intention TEXT, source TEXT, reponse TEXT, duree_ms REAL,
        avis INTEGER, avis_commentaire TEXT)""")
    # Référence du document qui a servi à répondre (K19, S5, U12, A3…) : base des « formulations » apprises.
    stockage.ajouter_colonne(con, "echanges", "ref", "TEXT")
    return con


def enregistrer(session_id: str | None, question: str, lang: str, script: str, intention: str, source: str,
                reponse: str, duree_ms: float, ref: str | None = None) -> int | None:
    try:
        with _verrou, _connexion() as con:
            cur = con.execute(
                "INSERT INTO echanges (session_id, question, lang, script, intention, source, reponse, duree_ms, ref) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (session_id, anonymiser(question), lang, script, intention, source, reponse, round(duree_ms, 1), ref))
            return cur.lastrowid
    except sqlite3.Error:
        return None  # le journal ne doit jamais bloquer une réponse (BNF4)


def enregistrer_avis(log_id: int, utile: bool, commentaire: str | None) -> bool:
    try:
        with _verrou, _connexion() as con:
            cur = con.execute("UPDATE echanges SET avis = ?, avis_commentaire = ? WHERE id = ?",
                              (1 if utile else -1, anonymiser(commentaire) if commentaire else None, log_id))
            return cur.rowcount == 1
    except sqlite3.Error:
        return False
