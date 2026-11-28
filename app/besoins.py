"""Analyse des besoins exprimés (cas d'utilisation 15 « Consulter les besoins »).

Pour chaque conversation du journal (anonymisé) : profil du visiteur, intention principale, stade du projet,
sentiment, projet décrit (secteur, lieu, superficie) et questions restées sans bonne réponse. Tout est calculé par
règles à partir du journal ; aucune donnée personnelle n'est lue ni produite.
"""
import re
from collections import Counter, defaultdict

from app import stockage
from app.referentiel import GOUVERNORATS

# Stade le plus avancé atteint dans la conversation.
STADES = ["information", "recherche", "projet", "demande"]
_STADE = {
    "recherche_terrain": "recherche", "proximite": "recherche", "comparaison": "recherche", "fiche_zone": "recherche",
    "voisinage": "recherche", "favoris": "recherche",
    "qualification_projet": "projet", "etude_projet": "projet", "reprendre_projet": "projet",
    "demande_acquisition": "demande", "demande_confirmer": "demande", "suivi_dossier": "demande",
}
_NEUTRES = {"salutation", "merci", "hors_perimetre", "erreur_interne", ""}
_LANGUES_ETRANGERES = {"en", "de", "tr"}
_POSITIF = re.compile(r"\b(merci|parfait|super|excellent|thanks?|thank you|great|perfect|danke|super|teşekkür|tesekkur|"
                      r"sa[gğ]ol|y[a3]atik|ya3tik|bravo|mrigel|behi|بارك|شكرا|يعطيك|مزيان|ممتاز)\b", re.I)
_NEGATIF = re.compile(r"(\bnul\b|inutile|pas compris|n'importe quoi|faux|useless|wrong|bad answer|schlecht|falsch|"
                      r"kötü|yanlış|ma fhemt|mafhemt|ma fhemtch|5ayeb|khayeb|ما فهمتش|غالط|خايب|ماهوش صحيح)", re.I)


def _echanges(jours: int) -> list[dict]:
    con = stockage.connexion()
    try:
        con.execute("SELECT 1 FROM echanges LIMIT 1")
    except Exception:
        return []
    try:
        return [dict(r) for r in con.execute(
            "SELECT * FROM echanges WHERE cree_le >= datetime('now', ?) ORDER BY id", (f"-{int(jours)} days",))]
    finally:
        con.close()


def _sentiment(echs: list[dict]) -> str:
    score = 0
    for e in echs:
        score += (e.get("avis") or 0) * 2
        q = e.get("question") or ""
        score += 1 if _POSITIF.search(q) else 0
        score -= 1 if _NEGATIF.search(q) else 0
    return "positif" if score > 0 else "négatif" if score < 0 else "neutre"


def analyser(jours: int = 30) -> dict:
    from app.nlp.comprehension import extraire
    par_session: dict[str, list[dict]] = defaultdict(list)
    for e in _echanges(jours):
        par_session[e.get("session_id") or f"sans-session-{e['id']}"].append(e)
    conversations = []
    for sid, echs in par_session.items():
        intentions = Counter(e.get("intention") or "" for e in echs if (e.get("intention") or "") not in _NEUTRES)
        stade = max((_STADE.get(i, "information") for i in intentions), key=STADES.index, default="information")
        langues = Counter(e.get("lang") or "?" for e in echs)
        lang = langues.most_common(1)[0][0]
        profil = "investisseur étranger" if lang in _LANGUES_ETRANGERES else "investisseur"
        if stade == "demande":
            profil = "promoteur (demande en cours)"
        secteurs, lieux, surfaces = set(), set(), set()
        for e in echs:
            x = extraire(e.get("question") or "")
            secteurs |= {c.split("/")[-1] for c in x["concepts"] if c.startswith("Secteur/")}
            lieux |= {GOUVERNORATS.get(g, (str(g),))[0] for g in x.get("gouvernorats", [])}
            if x.get("surface_m2"):
                surfaces.add(int(x["surface_m2"]))
        sans = [e["question"] for e in echs if e.get("source") == "secours" and e.get("intention") not in ("salutation",)
                or e.get("avis") == -1]
        conversations.append({
            "conversation": sid[-8:], "debut": echs[0].get("cree_le"), "questions": len(echs),
            "langue": lang, "ecriture": Counter(e.get("script") or "?" for e in echs).most_common(1)[0][0],
            "profil": profil, "intention": intentions.most_common(1)[0][0] if intentions else "information",
            "stade": stade, "sentiment": _sentiment(echs), "secteurs": sorted(secteurs),
            "gouvernorats": sorted(lieux), "superficie_m2": max(surfaces) if surfaces else None,
            "sans_reponse": sans[:5]})
    conversations.sort(key=lambda c: c["debut"] or "", reverse=True)
    return {
        "jours": jours, "conversations": conversations[:300],
        "par_stade": dict(Counter(c["stade"] for c in conversations)),
        "par_sentiment": dict(Counter(c["sentiment"] for c in conversations)),
        "par_intention": dict(Counter(c["intention"] for c in conversations).most_common(10)),
        "secteurs_demandes": dict(Counter(s for c in conversations for s in c["secteurs"]).most_common(10)),
    }
