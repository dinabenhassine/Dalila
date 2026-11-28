"""Étude de projet guidée (phase 5) : 10 questions, une à la fois, puis une synthèse et un PDF téléchargeable.

L'état de l'étude est gardé dans data/agent.db (table `etudes`, une ligne par conversation). Chaque réponse est lue
avec l'analyseur habituel (secteur, superficie, gouvernorat, emplois, montant) ; ce qu'il ne reconnaît pas est gardé
tel quel. Le visiteur peut passer une question ou arrêter l'étude à tout moment. Aucune donnée personnelle demandée.
"""
import json
import re
import secrets
import sqlite3
import threading
from datetime import datetime

from app import stockage

_verrou = threading.Lock()

# Ordre des questions ; `champ` = où ranger la réponse, `choix` = boutons proposés (clés de gabarits).
QUESTIONS = [
    {"cle": "activite", "champ": "secteur"},
    {"cle": "superficie", "champ": "surface_m2", "choix": ["et_s_1000", "et_s_5000", "et_s_10000"]},
    {"cle": "lieu", "champ": "gouvernorats"},
    {"cle": "emplois", "champ": "emplois"},
    {"cle": "investissement", "champ": "budget_dt"},
    {"cle": "energie", "champ": "energie", "choix": ["et_e_standard", "et_e_elec", "et_e_gaz", "et_e_eau"]},
    {"cle": "marche", "champ": "marche", "choix": ["et_m_local", "et_m_export", "et_m_mixte"]},
    {"cle": "acces", "champ": "commodite", "choix": ["et_a_port", "et_a_autoroute", "et_a_aeroport", "et_a_egal"]},
    {"cle": "delai", "champ": "delai", "choix": ["et_d_6", "et_d_12", "et_d_plus"]},
    {"cle": "financement", "champ": "financement", "choix": ["et_f_propres", "et_f_credit", "et_f_definir"]},
]
COMMODITES = {"et_a_port": "port", "et_a_autoroute": "autoroute", "et_a_aeroport": "aeroport", "et_a_egal": None}


def _connexion() -> sqlite3.Connection:
    con = stockage.connexion()
    con.execute("""CREATE TABLE IF NOT EXISTS etudes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, ref TEXT UNIQUE, session_id TEXT, lang TEXT, cree_le TEXT,
        etape INTEGER NOT NULL, statut TEXT NOT NULL, reponses TEXT NOT NULL, synthese TEXT)""")
    stockage.ajouter_colonne(con, "etudes", "promoteur_id", "INTEGER")
    return con


def en_cours(session_id: str | None) -> dict | None:
    if not session_id:
        return None
    with _connexion() as con:
        r = con.execute("SELECT * FROM etudes WHERE session_id = ? AND statut = 'en_cours' ORDER BY id DESC LIMIT 1",
                        (session_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["reponses"] = json.loads(d["reponses"])
    return d


def commencer(session_id: str | None, lang: str, reponses: dict | None = None, promoteur_id: int | None = None) -> dict:
    with _verrou, _connexion() as con:
        if session_id:
            con.execute("UPDATE etudes SET statut = 'abandonnee' WHERE session_id = ? AND statut = 'en_cours'", (session_id,))
        ref = "E" + datetime.now().strftime("%y%m%d") + "-" + secrets.token_hex(3).upper()
        con.execute("INSERT INTO etudes (ref, session_id, lang, cree_le, etape, statut, reponses, promoteur_id) "
                    "VALUES (?, ?, ?, ?, 0, 'en_cours', ?, ?)",
                    (ref, session_id, lang, datetime.now().isoformat(timespec="seconds"),
                     json.dumps(reponses or {}, ensure_ascii=False), promoteur_id))
    return en_cours(session_id) if session_id else {"ref": ref, "etape": 0, "reponses": reponses or {}, "lang": lang}


def enregistrer(e: dict, statut: str = "en_cours", synthese: str | None = None) -> None:
    with _verrou, _connexion() as con:
        con.execute("UPDATE etudes SET etape = ?, statut = ?, reponses = ?, lang = ?, synthese = COALESCE(?, synthese) WHERE ref = ?",
                    (e["etape"], statut, json.dumps(e["reponses"], ensure_ascii=False), e.get("lang"), synthese, e["ref"]))


def lire(ref: str) -> dict | None:
    if not re.fullmatch(r"E\d{6}-[0-9A-F]{6}", ref or ""):
        return None
    with _connexion() as con:
        r = con.execute("SELECT * FROM etudes WHERE ref = ?", (ref,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["reponses"] = json.loads(d["reponses"])
    return d


def derniere_du_promoteur(promoteur_id: int | None) -> dict | None:
    """Dernière étude (en cours ou terminée) d'un promoteur connecté, quelle que soit la conversation."""
    if not promoteur_id:
        return None
    with _connexion() as con:
        r = con.execute("SELECT * FROM etudes WHERE promoteur_id = ? AND statut IN ('en_cours', 'terminee') "
                        "ORDER BY id DESC LIMIT 1", (promoteur_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["reponses"] = json.loads(d["reponses"])
    return d


def rattacher(ref: str, session_id: str) -> None:
    """Reprendre une étude en cours dans une nouvelle conversation du même promoteur."""
    with _verrou, _connexion() as con:
        con.execute("UPDATE etudes SET statut = 'abandonnee' WHERE session_id = ? AND statut = 'en_cours' AND ref != ?",
                    (session_id, ref))
        con.execute("UPDATE etudes SET session_id = ? WHERE ref = ?", (session_id, ref))


def prochaine(e: dict) -> int | None:
    """Indice de la prochaine question sans réponse (les réponses déjà données plus tôt sont sautées)."""
    for i in range(e["etape"], len(QUESTIONS)):
        if QUESTIONS[i]["champ"] not in e["reponses"]:
            return i
    return None


_NOMBRE = re.compile(r"\d+(?:[ .,]\d{3})*(?:[.,]\d+)?")


def lire_reponse(i: int, a, texte_bouton_vers_cle: dict[str, str]) -> object:
    """Valeur de la réponse à la question i, à partir de l'analyse du message (None : non reconnue)."""
    q = QUESTIONS[i]
    champ = q["champ"]
    cle_bouton = texte_bouton_vers_cle.get(a.texte.strip().lower())
    if q.get("choix") and cle_bouton in q["choix"]:
        if champ == "commodite":
            return COMMODITES[cle_bouton] or "egal"
        if champ == "surface_m2":
            return int(cle_bouton.rsplit("_", 1)[1])
        return cle_bouton
    if champ == "secteur":
        libre = a.texte.strip()
        if a.secteur:
            return a.secteur.split("/")[-1]
        # Activité non reconnue : gardée telle quelle, sauf une réponse qui n'en est pas une (« 3000 », « ok »).
        return libre[:120] if len(libre) > 2 and not _NOMBRE.fullmatch(libre.replace(" ", "")) else None
    if champ == "gouvernorats":
        return a.gouvernorats or None
    if champ in ("surface_m2", "emplois", "budget_dt"):
        val = getattr(a, champ)
        if val:
            return val
        m = _NOMBRE.search(a.texte)  # réponse nue : « 25 », « 2000 »
        if m:
            n = float(re.sub(r"[ .,](?=\d{3}\b)", "", m.group()).replace(",", "."))
            return int(n) if champ != "budget_dt" else n
        return None
    if champ == "commodite":
        return a.commodite
    return a.texte.strip()[:200] or None


def pdf(e: dict, titre: str, lignes: list[tuple[str, str]], synthese: str, mention: str) -> bytes:
    """PDF de l'étude (texte dans la langue du visiteur ; l'arabe est mis en forme de droite à gauche)."""
    import html
    import fitz
    rtl = (e.get("lang") or "").split("_")[0] in ("ar", "tn", "dz", "ly") and not (e.get("lang") or "").endswith("_az")
    d = ' dir="rtl"' if rtl else ""
    lignes_html = "".join(f"<tr><td><b>{html.escape(k)}</b></td><td>{html.escape(str(v))}</td></tr>" for k, v in lignes)
    propre = re.sub(r"\[\[(?:LOT|ZONE):\d+:([^\]]+)\]\]", r"\1", synthese)
    propre = re.sub(r"\[\[(?:CHOIX|PDF):[^\]]*\]\]", "", propre).strip()
    corps = "".join(f"<p>{html.escape(p)}</p>" for p in propre.split("\n") if p.strip())
    doc_html = (f"<div{d}><h2>{html.escape(titre)}</h2><p><i>{html.escape(e['ref'])} — {e.get('cree_le', '')[:10]}</i></p>"
                f"<table border='1' cellpadding='4' style='border-collapse:collapse;width:100%'>{lignes_html}</table>"
                f"{corps}<p style='font-size:9px;color:#555'>{html.escape(mention)}</p></div>")
    out = fitz.open()
    story = fitz.Story(doc_html, user_css="body{font-size:11px} h2{color:#0b4f6c}")
    writer = fitz.DocumentWriter(sortie := __import__("io").BytesIO())
    plus = True
    while plus:
        dev = writer.begin_page(fitz.paper_rect("a4"))
        plus, _ = story.place(fitz.Rect(40, 40, 555, 800))
        story.draw(dev)
        writer.end_page()
    writer.close()
    out.close()
    return sortie.getvalue()
