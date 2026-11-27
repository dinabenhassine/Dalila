"""Recherche plein texte (BM25) sur les textes de l'AFI, sans dépendance externe.

Trois corpus, tous en français (langue des textes officiels) :
- `connaissances` : chatbot_connaissances (85 réponses validées par l'AFI) ;
- `sources`       : chatbot_sources (extraits TIA, APII, APIA, FIPA, SICAD) ;
- `cahiers`       : cahiers des charges de lotissement, découpés par article (OCR, data/cahiers/*.json).

La phase 2 ajoutera la recherche par le sens (embeddings) ; BM25 reste le filet de sécurité rapide.
"""
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.db import fetch_all
from app.nlp.normalise import normalise

STOP_FR = set("""a au aux avec ce ces cette dans de des du elle en est et il ils je la le les leur lui ma mais me mes
mon ne nos notre nous on ou par pas pour qu que qui sa se ses son sur ta te tes ton tu un une vos votre vous y d l s n c j
etre sont sera seront ont avoir fait faire comme tout tous toute toutes peut doit doivent dont lors ainsi afin cet aussi
quel quelle quels quelles comment combien est-ce article present presente cahier charges""".split())


def tokens(texte: str) -> list[str]:
    out = []
    for t in normalise(texte).split():
        if len(t) < 2 or t in STOP_FR or t.isdigit():
            continue
        if len(t) > 4 and t[-1] in "sx":  # pluriels : « activites » -> « activite »
            t = t[:-1]
        out.append(t)
    return out


@dataclass
class Doc:
    id: str
    texte: str
    titre: str
    source: str  # libellé de la source à citer
    url: str | None = None
    meta: dict = field(default_factory=dict)


class BM25:
    def __init__(self, docs: list[Doc], k1: float = 1.4, b: float = 0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.tf = [Counter(tokens(d.titre + " " + d.titre + " " + d.texte)) for d in docs]  # titre compté deux fois
        self.len = [sum(c.values()) for c in self.tf]
        self.avg = sum(self.len) / max(len(self.len), 1)
        df = Counter(t for c in self.tf for t in c)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def chercher(self, requete: str, k: int = 5, filtre=None) -> list[tuple[float, Doc]]:
        q = tokens(requete)
        res = []
        for i, d in enumerate(self.docs):
            if filtre and not filtre(d):
                continue
            tf, s = self.tf[i], 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf[t] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * self.len[i] / self.avg))
            if s > 0:
                res.append((s, d))
        res.sort(key=lambda x: -x[0])
        return res[:k]


# ---------------------------------------------------------------------------
# Corpus
# ---------------------------------------------------------------------------
_SOURCE_URL = re.compile(r"\(Source\s*:\s*(.+?)\)\s*$", re.S)


@lru_cache
def index_connaissances() -> BM25:
    """Fiches validées par l'AFI, enrichies des formulations apprises (BF18) ; un extrait de source rattaché à
    une formulation apprise devient une fiche « A… » qui cite sa source."""
    from app.apprentissage.registre import formulations_apprises
    appris = formulations_apprises()
    docs = []
    for r in fetch_all("SELECT id, question, reponse, mots_cles, lang FROM chatbot_connaissances WHERE actif = 1"):
        m = _SOURCE_URL.search(r["reponse"] or "")
        extra = " ".join(f for _, f in appris.get(f"K{r['id']}", []))
        docs.append(Doc(id=f"K{r['id']}", titre=f"{r['question']} {r['mots_cles'] or ''} {extra}".strip(),
                        texte=r["reponse"], source=m.group(1).strip() if m else "Base de connaissances de l'AFI",
                        meta={"connaissance_id": r["id"], "lang": r["lang"]}))
    sources_par_id = {d.id: d for d in index_sources().docs}
    for ref, formulations in appris.items():
        src = sources_par_id.get(ref)
        if src is None:
            continue
        for aid, f in formulations:
            docs.append(Doc(id=f"A{aid or 0}", titre=f, texte=src.texte, source=src.source, url=src.url,
                            meta={"connaissance_id": None, "lang": "toutes", "appris": ref}))
    return BM25(docs)


@lru_cache
def index_sources() -> BM25:
    """Extraits de la base de l'AFI (chatbot_sources) + extraits des URL configurées (module sources)."""
    from app import sources
    docs = [Doc(id=f"S{r['id']}", titre=r["titre"] or "", texte=r["contenu"] or "", source=r["source"].upper(), url=r["url"])
            for r in fetch_all("SELECT id, source, url, titre, contenu FROM chatbot_sources")]
    return BM25(docs + sources.docs())


_ARTICLE = re.compile(r"(?m)^\s*(?:ARTICLE|Article|Art\.)\s*([A-Z]?\s?\d+)\s*[-—–:.]?\s*(.*)$")
_TOC = re.compile(r"\.{5,}|…{2,}")


def decouper_cahier(pages: list[str]) -> list[tuple[str, str, int]]:
    """Découpe un cahier des charges OCRisé en (numéro d'article, texte, page). Ignore le sommaire."""
    morceaux, courant, titre, page_debut = [], [], "Préambule", 1
    for p, page in enumerate(pages, start=1):
        lignes = page.splitlines()
        if sum(1 for l in lignes if _TOC.search(l)) > 3:  # page de sommaire
            continue
        for ligne in lignes:
            m = _ARTICLE.match(ligne)
            if m:
                if courant:
                    morceaux.append((titre, "\n".join(courant), page_debut))
                titre, courant, page_debut = f"Article {m.group(1).replace(' ', '')} — {m.group(2).strip()}", [ligne], p
            else:
                courant.append(ligne)
    if courant:
        morceaux.append((titre, "\n".join(courant), page_debut))
    return [(t, x, p) for t, x, p in morceaux if len(x) > 80]


@lru_cache
def noms_zones() -> dict[str, str]:
    return {str(r["code_zone"]): (r["zone_libelle_francais"] or "").strip()
            for r in fetch_all("SELECT code_zone, zone_libelle_francais FROM zones")}


def zone_du_fichier(code: str) -> str:
    noms = noms_zones()
    return code if code in noms else code[:6]


@lru_cache
def index_cahiers(dossier: str = "data/cahiers") -> BM25:
    docs = []
    for f in sorted(Path(dossier).glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        zone = zone_du_fichier(d["zone_id"])
        nom = noms_zones().get(zone, d["fichier"])
        for i, (titre, texte, page) in enumerate(decouper_cahier(d["pages"])):
            docs.append(Doc(id=f"C{zone}-{i}", titre=titre, texte=texte,
                            source=f"Cahier des charges du lotissement — ZI {nom} ({titre.split(' — ')[0]}, p. {page})",
                            meta={"zone_id": int(zone), "zone": nom, "article": titre, "page": page, "fichier": d["fichier"]}))
    return BM25(docs)


def zones_avec_cahier() -> set[int]:
    return {d.meta["zone_id"] for d in index_cahiers().docs}
