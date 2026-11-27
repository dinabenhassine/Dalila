"""Compréhension des questions difficiles par Gemini (BF17, BF12) — en renfort des règles, jamais à leur place.

Quand les règles ne savent pas répondre (réponse de secours, ou « hors périmètre » sans sujet manifestement étranger),
on demande à Gemini de traduire la question en une DEMANDE STRUCTURÉE : intention, lieu, superficie, budget, secteur,
commodité, services, thèmes. Chaque champ est vérifié contre les listes de l'agent ; ce qui n'y est pas est ignoré.

Ce que Gemini ne fait jamais ici : donner un chiffre, un prix, une disponibilité, une condition ou rédiger la réponse.
La réponse est construite ensuite par les outils métier, à partir des données de l'AFI, comme pour toute question.

Rapide ou rien : un essai par modèle, deux modèles au plus, quelques secondes en tout ; si Gemini ne répond pas,
la réponse des règles est gardée. Résultats mis en cache en mémoire (même question, même contexte : un seul appel).
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections import OrderedDict

import httpx

from app import llm
from app.config import get_settings
from app.nlp.comprehension import INTENTIONS, Analyse
from app.nlp.lexique import CONCEPTS, GOUV_FORMES

log = logging.getLogger("dalila.comprehension_llm")

# Intentions que Gemini peut choisir (les actes de dialogue restent aux règles).
_INTENTIONS_LLM = {
    "recherche_terrain": "chercher un lot / terrain (lieu, superficie, budget, prix, disponibilité)",
    "recherche_proximite": "lots ou zones près d'un port, aéroport, gare, autoroute, gaz",
    "comparaison": "comparer des zones ou trouver la moins chère",
    "fiche_zone": "informations sur une zone industrielle précise",
    "qualification_projet": "le visiteur décrit son projet (secteur, activité) et demande où investir / quoi faire",
    "incitations": "avantages, primes, aides de l'État, développement régional, fonds propres",
    "procedure_acquisition": "démarches, étapes, documents, conditions, délais pour acheter un lot à l'AFI",
    "service_afi": "un service de l'AFI : hypothèque, mainlevée, situation foncière, acte de précision, copie, enchère",
    "reglementation": "obligations de l'acheteur, règles de construction, réseaux, activités autorisées",
    "contact": "joindre l'AFI (adresse, téléphone)",
    "voisinage": "activité des lots voisins d'un lot, compatibilité d'un lot avec le projet",
    "demande_acquisition": "le visiteur veut réserver un lot / préparer ou déposer sa demande d'acquisition",
    "connaissance": "autre question sur l'AFI, l'APII, l'investissement industriel en Tunisie",
    "salutation": "bonjour ou « qui es-tu / que sais-tu faire »",
    "hors_perimetre": "sans rapport avec l'investissement industriel ou l'AFI (météo, sport, politique…)",
}
_SECTEURS = [k.split("/", 1)[1] for k in CONCEPTS if k.startswith("Secteur/")]
_SERVICES = [k.split("/", 1)[1] for k in CONCEPTS if k.startswith("Service/")]
_THEMES = [k.split("/", 1)[1] for k in CONCEPTS if k.startswith("Theme/")]
_COMMODITES = [k.split("/", 1)[1] for k in CONCEPTS if k.startswith("Commodite/")]
_GOUV = {gid: formes[0] for gid, formes in GOUV_FORMES.items()}

_CONSIGNE = """You convert an investor's question to Tunisia's industrial land agency (AFI) into JSON. The question can be in
French, English, German, Turkish, Modern Standard Arabic, or Tunisian / Algerian / Libyan dialect (Arabic letters or
"arabizi" with digits 3,5,7,9), often mixed and misspelled. Understand the MEANING. Do not answer the question.

Return ONLY a JSON object with these keys (use null or [] when not stated; never guess numbers):
- "intention": one of {intentions}
- "gouvernorats": list of governorate ids from {gouv}
- "zone": exact name of an AFI industrial zone if one is named, chosen from {zones}, else null
- "surface_m2": number in square metres if a plot size is stated (1 ha = 10000), else null
- "budget_dt": number in Tunisian dinars if a budget is stated, else null
- "emplois": number of jobs if stated, else null
- "secteur": one of {secteurs} if the activity belongs to it (sardine, fish, tuna -> peche; olive oil, dates -> agroalimentaire), else null
- "commodite": one of {commodites} if the visitor wants to be near it (sea/port -> port), else null
- "services": list from {services}
- "themes": list from {themes}

Intentions:
{descriptions}
{contexte}
Question: {question}
JSON:"""

_cache: OrderedDict[str, dict | None] = OrderedDict()
_verrou = threading.Lock()


def disponible() -> bool:
    s = get_settings()
    return bool(getattr(s, "comprehension_llm", True)) and llm.disponible() and s.llm_provider == "gemini"


def _prompt(texte: str, historique: list[dict] | None) -> str:
    """Question ANONYMISÉE avant l'envoi (téléphones, e-mails, CIN, RNE masqués) : l'offre gratuite de Gemini peut
    utiliser les contenus reçus pour améliorer les produits de Google (BNF9, BNF16)."""
    from app.journal import anonymiser
    from app.metier.donnees import referentiel
    zones = sorted({z.nom_fr for z in referentiel().zones.values() if z.nom_fr})
    texte = anonymiser(texte)
    precedents = [anonymiser(m["content"]) for m in (historique or []) if m.get("role") == "user"][-3:]
    contexte = ("Previous questions of the same visitor (for context only):\n- " + "\n- ".join(precedents) + "\n"
                if precedents else "")
    return _CONSIGNE.format(
        intentions=json.dumps(list(_INTENTIONS_LLM)), gouv=json.dumps(_GOUV, ensure_ascii=False),
        zones=json.dumps(zones, ensure_ascii=False), secteurs=json.dumps(_SECTEURS), commodites=json.dumps(_COMMODITES),
        services=json.dumps(_SERVICES), themes=json.dumps(_THEMES),
        descriptions="\n".join(f"- {k}: {v}" for k, v in _INTENTIONS_LLM.items()),
        contexte=contexte, question=texte.strip()[:600])


def _appeler(prompt: str, budget_s: float) -> str | None:
    """Un essai par modèle, deux modèles au plus, sans attente : le visiteur ne patiente pas pour un quota."""
    fin = time.monotonic() + budget_s
    for modele in [m for m in llm._liste_modeles() if m not in llm._epuises][:2]:
        reste = fin - time.monotonic()
        if reste < 1:
            break
        try:
            r = llm._appel_gemini(modele, prompt, reste)
        except httpx.HTTPError as exc:
            log.info("Compréhension Gemini (%s) sans réponse : %s", modele, type(exc).__name__)
            continue
        if r.status_code == 200:
            try:
                parts = r.json()["candidates"][0]["content"]["parts"]
                return "".join(p.get("text", "") for p in parts)
            except (KeyError, IndexError, ValueError):
                continue
        log.info("Compréhension Gemini (%s) : HTTP %s", modele, r.status_code)
    return None


def _json(sortie: str) -> dict | None:
    m = re.search(r"\{.*\}", sortie or "", re.S)
    if not m:
        return None
    try:
        d = json.loads(m.group(0))
    except ValueError:
        return None
    return d if isinstance(d, dict) else None


def _nombre(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if x > 0 else None


def valider(d: dict) -> dict:
    """Ne garde que des valeurs connues de l'agent : rien d'inventé ne passe."""
    from app.metier.donnees import referentiel
    ref = referentiel()
    intention = d.get("intention") if d.get("intention") in _INTENTIONS_LLM and d.get("intention") in INTENTIONS else None
    gouvs = []
    for g in d.get("gouvernorats") or []:
        try:
            g = int(g)
        except (TypeError, ValueError):
            continue
        if g in _GOUV and g not in gouvs:
            gouvs.append(g)
    zones = []
    if isinstance(d.get("zone"), str):
        nom = d["zone"].strip().lower()
        zones = [z.id for z in ref.zones.values() if z.nom_fr and z.nom_fr.strip().lower() == nom][:1]
    secteur = f"Secteur/{d['secteur']}" if d.get("secteur") in _SECTEURS else None
    commodite = d.get("commodite") if d.get("commodite") in _COMMODITES else None
    services = [x for x in (d.get("services") or []) if x in _SERVICES]
    themes = [x for x in (d.get("themes") or []) if x in _THEMES]
    surface = _nombre(d.get("surface_m2"))
    budget = _nombre(d.get("budget_dt"))
    emplois = _nombre(d.get("emplois"))
    return {"intention": intention, "gouvernorats": gouvs, "zones": zones, "secteur": secteur, "commodite": commodite,
            "services": services, "themes": themes, "surface_m2": int(surface) if surface else None,
            "budget_dt": budget, "emplois": int(emplois) if emplois else None}


def comprendre(texte: str, historique: list[dict] | None = None, budget_s: float | None = None) -> dict | None:
    """Demande structurée validée, ou None (Gemini absent, lent, ou réponse inutilisable)."""
    if not disponible() or not texte.strip():
        return None
    cle = json.dumps([texte.strip(), [m.get("content") for m in (historique or [])[-6:]]], ensure_ascii=False)
    with _verrou:
        if cle in _cache:
            _cache.move_to_end(cle)
            return _cache[cle]
    budget = budget_s or getattr(get_settings(), "comprehension_llm_timeout_s", 8.0)
    sortie = _appeler(_prompt(texte, historique), budget)
    d = _json(sortie) if sortie else None
    resultat = valider(d) if d else None
    if resultat and not resultat["intention"]:
        resultat = None
    with _verrou:
        _cache[cle] = resultat
        while len(_cache) > 500:
            _cache.popitem(last=False)
    return resultat


def appliquer(a: Analyse, d: dict) -> None:
    """Remplace l'intention et complète les entités de l'analyse des règles (la langue détectée reste la même)."""
    a.intention = d["intention"]
    for attr in ("gouvernorats", "zones", "services", "themes"):
        if d[attr]:
            setattr(a, attr, d[attr])
    for attr in ("surface_m2", "budget_dt", "emplois", "commodite", "secteur"):
        if d[attr] is not None:
            setattr(a, attr, d[attr])
    if d["secteur"]:
        a.concepts.setdefault(d["secteur"], "gemini")
    for s in d["services"]:
        a.concepts.setdefault(f"Service/{s}", "gemini")
    for t in d["themes"]:
        a.concepts.setdefault(f"Theme/{t}", "gemini")
    if d["commodite"]:
        a.concepts.setdefault(f"Commodite/{d['commodite']}", "gemini")
    a.depuis_contexte.append("gemini")
