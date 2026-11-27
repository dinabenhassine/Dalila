"""Module sources : lit les URL de la configuration et garde les extraits avec leur lien (BF14, BF15, BNF14).

- Seules les URL configurées sont lues (config/sources.yaml ou back-office) ; aucun lien n'est suivi.
- Le texte d'une page est une DONNÉE : il n'est jamais transmis comme consigne à un moteur d'IA ; en plus,
  les passages qui ressemblent à une tentative d'injection (« ignore les instructions… ») sont écartés.
- En cas d'échec de lecture (réseau, captcha, page vide), la dernière version lue reste utilisée.
- Lecture au moins hebdomadaire (relecture automatique des URL plus anciennes que `sources_periode_jours`).
- HTML et PDF.
"""
import hashlib
import logging
import re
import sqlite3
import threading
import time
from datetime import datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path

import httpx
import yaml

from app import stockage
from app.config import get_settings
from app.metier.recherche_texte import Doc

log = logging.getLogger("dalila.sources")
_verrou = threading.Lock()

INJECTION = re.compile(
    r"(?:ignore[rz]?|oublie[rz]?|disregard|forget)\s+(?:(?:all|any|toutes?|tous|les|the|tes|vos|your|previous|prior|"
    r"pr[ée]c[ée]dentes?|above)\s+){0,4}(?:instructions|consignes|r[eè]gles|rules|directives)"
    r"|system\s*prompt|prompt\s+syst[eè]me|tu\s+es\s+(?:maintenant|d[ée]sormais)|you\s+are\s+now|act\s+as\s+"
    r"|oublie\s+(?:tes|les)\s+(?:instructions|consignes|r[eè]gles)|disregard\s+(?:all|previous)"
    r"|تجاهل\s+(?:كل\s+)?التعليمات|انس\s+التعليمات",
    re.I,
)


# ---------------------------------------------------------------------------------------------- stockage
def _connexion() -> sqlite3.Connection:
    con = stockage.connexion()
    con.executescript("""
        CREATE TABLE IF NOT EXISTS sources_url (
            id INTEGER PRIMARY KEY AUTOINCREMENT, url TEXT UNIQUE NOT NULL, organisme TEXT, actif INTEGER DEFAULT 1,
            ajoutee_le TEXT DEFAULT CURRENT_TIMESTAMP, derniere_lecture TEXT, derniere_reussite TEXT, statut TEXT,
            erreur TEXT, nb_extraits INTEGER DEFAULT 0, nb_rejets_injection INTEGER DEFAULT 0, empreinte TEXT);
        CREATE TABLE IF NOT EXISTS extraits_url (
            id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER NOT NULL, titre TEXT, texte TEXT NOT NULL,
            url TEXT NOT NULL, lu_le TEXT);
    """)
    return con


def ajouter(url: str, organisme: str | None = None) -> int:
    if not re.match(r"^https?://", url):
        raise ValueError("URL http(s) attendue")
    with _verrou, _connexion() as con:
        con.execute("INSERT OR IGNORE INTO sources_url (url, organisme) VALUES (?, ?)", (url.strip(), organisme))
        con.execute("UPDATE sources_url SET actif = 1 WHERE url = ?", (url.strip(),))
        return con.execute("SELECT id FROM sources_url WHERE url = ?", (url.strip(),)).fetchone()["id"]


def retirer(source_id: int) -> bool:
    with _verrou, _connexion() as con:
        n = con.execute("UPDATE sources_url SET actif = 0 WHERE id = ?", (source_id,)).rowcount
    _invalider()
    return n == 1


def lister() -> list[dict]:
    with _connexion() as con:
        return [dict(r) for r in con.execute("SELECT * FROM sources_url ORDER BY id")]


def synchroniser_configuration(fichier: str | None = None) -> int:
    """Ajoute les URL de config/sources.yaml (« ajouter une source par simple URL dans la configuration »)."""
    chemin = Path(fichier or get_settings().sources_fichier)
    if not chemin.exists():
        return 0
    conf = yaml.safe_load(chemin.read_text(encoding="utf-8")) or {}
    n = 0
    for s in conf.get("sources", []):
        ajouter(s["url"], s.get("organisme"))
        n += 1
    return n


# ---------------------------------------------------------------------------------------------- lecture
class _Texte(HTMLParser):
    BLOCS = {"p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "br", "td", "dd", "dt"}
    IGNORES = {"script", "style", "nav", "header", "footer", "noscript", "svg", "form", "iframe"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.morceaux, self.titre, self._ignore, self._dans_titre = [], "", 0, False

    def handle_starttag(self, tag, attrs):
        if tag in self.IGNORES:
            self._ignore += 1
        if tag == "title":
            self._dans_titre = True
        if tag in self.BLOCS:
            self.morceaux.append("\n")

    def handle_endtag(self, tag):
        if tag in self.IGNORES and self._ignore:
            self._ignore -= 1
        if tag == "title":
            self._dans_titre = False

    def handle_data(self, data):
        if self._dans_titre:
            self.titre += data.strip()
        elif not self._ignore:
            self.morceaux.append(data)


def extraire_html(html: str) -> tuple[str, str]:
    p = _Texte()
    p.feed(html)
    texte = re.sub(r"[ \t ]+", " ", "".join(p.morceaux))
    texte = "\n".join(l.strip() for l in texte.splitlines() if len(l.strip()) > 2)
    return p.titre[:300], texte


def extraire_pdf(contenu: bytes) -> tuple[str, str]:
    import pymupdf
    doc = pymupdf.open(stream=contenu, filetype="pdf")
    return (doc.metadata or {}).get("title") or "", "\n".join(page.get_text() for page in doc)


def decouper(texte: str, taille: int = 900) -> list[str]:
    """Passages d'environ `taille` caractères, coupés sur les fins de ligne."""
    passages, courant = [], ""
    for ligne in texte.splitlines():
        if len(courant) + len(ligne) > taille and courant:
            passages.append(courant.strip())
            courant = ""
        courant += ligne + "\n"
    if courant.strip():
        passages.append(courant.strip())
    return [p for p in passages if len(p) > 60]


def _decoder(r: httpx.Response) -> str:
    """Texte de la page : encodage de l'en-tête HTTP, sinon de la balise <meta charset>, sinon Windows-1252."""
    texte = r.text
    if "�" not in texte:
        return texte
    m = re.search(rb"charset=[\"']?([\w-]+)", r.content[:3000], re.I)
    for enc in ([m.group(1).decode()] if m else []) + ["windows-1252"]:
        try:
            return r.content.decode(enc)
        except (LookupError, UnicodeDecodeError):
            continue
    return texte


def lire(source_id: int, client: httpx.Client | None = None) -> dict:
    """Lit une URL configurée et remplace ses extraits. En cas d'échec, les anciens extraits sont conservés."""
    with _connexion() as con:
        src = con.execute("SELECT * FROM sources_url WHERE id = ? AND actif = 1", (source_id,)).fetchone()
    if src is None:
        raise KeyError(source_id)
    maintenant = datetime.now().isoformat(timespec="seconds")
    try:
        c = client or httpx.Client(timeout=get_settings().sources_timeout_s, follow_redirects=True,
                                   headers={"User-Agent": "DalilaAFI/1.0 (assistant de l'Agence Fonciere Industrielle)"})
        r = c.get(src["url"])
        r.raise_for_status()
        if "pdf" in r.headers.get("content-type", "") or src["url"].lower().endswith(".pdf"):
            titre, texte = extraire_pdf(r.content)
        else:
            titre, texte = extraire_html(_decoder(r))
        if "captcha" in texte.lower() and len(texte) < 3000:
            raise ValueError("page protégée par un captcha")
        lignes = texte.splitlines()
        saines = [l for l in lignes if not INJECTION.search(l)]
        rejets = len(lignes) - len(saines)  # lignes écartées : tentative d'injection (BNF14)
        passages = decouper("\n".join(saines))
        if not passages:
            raise ValueError("aucun texte exploitable")
    except Exception as exc:  # réseau, HTTP, captcha, page vide : on garde la dernière version
        with _verrou, _connexion() as con:
            con.execute("UPDATE sources_url SET derniere_lecture = ?, statut = 'echec', erreur = ? WHERE id = ?",
                        (maintenant, str(exc)[:300], source_id))
        log.warning("Lecture de %s en échec : %s", src["url"], exc)
        return {"id": source_id, "statut": "echec", "erreur": str(exc)[:300]}
    sains = passages
    empreinte = hashlib.sha1("\n".join(sains).encode()).hexdigest()
    with _verrou, _connexion() as con:
        con.execute("DELETE FROM extraits_url WHERE source_id = ?", (source_id,))
        con.executemany("INSERT INTO extraits_url (source_id, titre, texte, url, lu_le) VALUES (?, ?, ?, ?, ?)",
                        [(source_id, titre or src["url"], p, src["url"], maintenant) for p in sains])
        con.execute("""UPDATE sources_url SET derniere_lecture = ?, derniere_reussite = ?, statut = 'ok', erreur = NULL,
                       nb_extraits = ?, nb_rejets_injection = ?, empreinte = ? WHERE id = ?""",
                    (maintenant, maintenant, len(sains), rejets, empreinte, source_id))
    if rejets:
        log.warning("%s : %d ligne(s) écartée(s) (tentative d'injection)", src["url"], rejets)
    _invalider()
    return {"id": source_id, "statut": "ok", "extraits": len(sains), "rejets_injection": rejets}


def relire_perimees(jours: int | None = None) -> list[dict]:
    limite = (datetime.now() - timedelta(days=jours or get_settings().sources_periode_jours)).isoformat()
    res = []
    for s in lister():
        if s["actif"] and (not s["derniere_lecture"] or s["derniere_lecture"] < limite):
            res.append(lire(s["id"]))
    return res


def docs() -> list[Doc]:
    """Extraits des URL actives, au format des corpus de recherche."""
    with _connexion() as con:
        rows = con.execute("""SELECT e.id, e.titre, e.texte, e.url, s.organisme FROM extraits_url e
                              JOIN sources_url s ON s.id = e.source_id WHERE s.actif = 1""").fetchall()
    return [Doc(id=f"U{r['id']}", titre=r["titre"] or "", texte=r["texte"], url=r["url"],
                source=(r["organisme"] or "Source configurée").upper()) for r in rows]


def _invalider() -> None:
    """Les index de recherche des sources sont reconstruits à la prochaine question."""
    from app.metier import recherche_texte
    from app.semantique import sens
    recherche_texte.index_sources.cache_clear()
    sens.oublier("sources")


def demarrer_lecture_auto() -> None:
    """Relecture en tâche de fond : vérifie toutes les heures les URL à relire (BNF14 : au moins hebdomadaire)."""
    def boucle():
        while True:
            try:
                relire_perimees()
            except Exception:
                log.exception("Relecture automatique des sources")
            time.sleep(3600)
    threading.Thread(target=boucle, name="sources-relecture", daemon=True).start()
