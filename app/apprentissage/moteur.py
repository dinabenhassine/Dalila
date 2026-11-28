"""Apprentissage automatique (phase 4 — BF12, BF18, BF19, BNF15, BNF17, BNF18).

Cycle, lancé chaque nuit (APPRENTISSAGE_AUTO) ou à la demande depuis le back-office :

1. REPÉRER  — dans le journal, les questions mal traitées : réponse de secours, « hors périmètre » sans sujet
               manifestement étranger, avis 👎. Regroupées par ressemblance ; un groupe n'est retenu que s'il vient
               d'au moins N conversations distinctes, et aucune ne pèse plus de la moitié des preuves.
2. PROPOSER — deux types d'ajouts, toujours rattachés à quelque chose qui EXISTE déjà :
               - synonyme    : un mot inconnu des visiteurs (« بروجي », « Bauland ») -> un concept du lexique ;
                               le concept vient de la reformulation réussie qui a suivi dans la même conversation,
                               ou, si une clé est configurée, de Gemini (choix parmi les concepts existants) ;
               - formulation : une façon de poser la question -> la fiche (K…) qui a répondu juste après dans
                               la même conversation, sans avis négatif.
               Jamais de prix, de disponibilité ni de condition : un visiteur n'apporte que des mots (BNF18).
3. CONTRÔLER — automatiquement : forme sans chiffre de montant, cible existante, puis l'ajout est appliqué dans un
               bac à sable et les deux jeux de test sont rejoués : aucune langue ne doit perdre une seule bonne
               réponse, et les questions du groupe doivent être mieux comprises (BNF17). Sinon : rejet motivé.
4. PUBLIER  — table `apprentissage` versionnée ; appliqué à chaud ; annulable à tout moment (BF21).
"""
from __future__ import annotations

import json
import logging
import re
import sqlite3
import threading
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import yaml

from app import stockage
from app.apprentissage import registre
from app.config import get_settings

log = logging.getLogger("dalila.apprentissage")
_RACINE = Path(__file__).resolve().parents[2]
_JEUX = [_RACINE / "tests" / "jeu_de_test.yaml", _RACINE / "tests" / "jeu_nouvelles_questions.yaml"]
_verrou_cycle = threading.Lock()

# Concepts auxquels un synonyme peut être rattaché (objets du métier, pas les actes de dialogue).
_PREFIXES_CIBLES = ("Lot", "Zone", "Projet", "Secteur/", "Service/", "Theme/", "Commodite/", "Organisme/", "Banque")


# ------------------------------------------------------------------------------------------------ 1. repérer
def _echanges(depuis_jours: int | None) -> list[dict]:
    con = stockage.connexion()
    try:
        if not con.execute("SELECT name FROM sqlite_master WHERE name='echanges'").fetchone():
            return []
        q = "SELECT * FROM echanges"
        params: tuple = ()
        if depuis_jours:
            q += " WHERE cree_le >= ?"
            params = ((datetime.now() - timedelta(days=depuis_jours)).strftime("%Y-%m-%d %H:%M:%S"),)
        return [dict(r) for r in con.execute(q + " ORDER BY id", params)]
    finally:
        con.close()


def _rate(e: dict) -> bool:
    """Question mal traitée : secours, hors périmètre sans sujet étranger, ou avis négatif."""
    if e.get("avis") == -1:
        return True
    if e.get("source") == "secours" and e.get("intention") != "salutation":
        if e.get("intention") == "hors_perimetre":
            from app.nlp.comprehension import extraire
            return "HorsSujet" not in extraire(e["question"] or "")["concepts"]
        return True
    return False


def _mots(texte: str) -> set[str]:
    from app.nlp.normalise import normalise
    return {t for t in normalise(texte or "").split() if len(t) >= 3 and not t.isdigit()}


def _regrouper(rates: list[dict], seuil: float = 0.5) -> list[list[dict]]:
    """Regroupement glouton par ressemblance des mots (indice de Jaccard) : simple, sans modèle, explicable."""
    groupes: list[tuple[set[str], list[dict]]] = []
    for e in rates:
        m = _mots(e["question"])
        if not m:
            continue
        for mots, membres in groupes:
            if len(m & mots) / len(m | mots) >= seuil:
                membres.append(e)
                mots |= m
                break
        else:
            groupes.append((set(m), [e]))
    return [membres for _, membres in groupes]


def _sessions_valides(membres: list[dict]) -> bool:
    s = get_settings()
    sessions = Counter(e.get("session_id") or f"anonyme-{e['id']}" for e in membres)
    return len(sessions) >= s.apprentissage_min_sessions and \
        max(sessions.values()) <= max(1, s.apprentissage_part_max_session * len(membres))


def reperer(depuis_jours: int | None = 30) -> dict:
    """Questions sans bonne réponse, groupées : ce que le back-office montre (BF12) et ce que l'apprentissage traite."""
    tous = _echanges(depuis_jours)
    rates = [e for e in tous if _rate(e)]
    groupes = _regrouper(rates)
    return {"echanges": tous, "rates": rates,
            "groupes": sorted(groupes, key=lambda g: -len({e.get("session_id") for e in g}))}


# ------------------------------------------------------------------------------------------------ 2. proposer
def _vocabulaire_connu() -> set[str]:
    from app.nlp.langue import MARQUEURS_AR, MARQUEURS_ARABIZI, STOPWORDS, PAN_DIALECTE
    from app.nlp.lexique import CONCEPTS, GOUV_FORMES
    from app.nlp.normalise import normalise
    connus: set[str] = set()
    for formes in list(CONCEPTS.values()) + list(GOUV_FORMES.values()):
        for f in formes:
            connus |= set(normalise(f).split())
    for ens in list(STOPWORDS.values()) + list(MARQUEURS_AR.values()) + list(MARQUEURS_ARABIZI.values()) + [PAN_DIALECTE]:
        connus |= {normalise(w) for w in ens}
    try:
        from app.metier.donnees import referentiel
        for z in referentiel().zones.values():
            connus |= set(normalise(z.nom_fr).split()) | set(normalise(z.nom_ar).split())
    except Exception:
        pass
    return connus


def _suite_reussie(e: dict, par_session: dict[str, list[dict]]) -> dict | None:
    """Échange suivant de la même conversation, bien traité et sans avis négatif (la reformulation du visiteur)."""
    for f in par_session.get(e.get("session_id") or "", []):
        if f["id"] > e["id"] and f.get("source") not in ("secours", None) and f.get("avis") != -1:
            return f
        if f["id"] > e["id"] + 6:
            break
    return None


def _concepts_forts(texte: str) -> set[str]:
    from app.nlp.comprehension import extraire
    return {k for k in extraire(texte)["concepts"] if k.startswith(_PREFIXES_CIBLES)}


def _concept_par_gemini(mot: str, exemples: list[str]) -> str | None:
    """Gemini choisit le concept EXISTANT que désigne un mot inconnu (ou aucun). Jamais de création de concept."""
    from app import llm
    from app.nlp import comprehension_llm
    from app.nlp.lexique import CONCEPTS
    if not comprehension_llm.disponible():
        return None
    cibles = [k for k in CONCEPTS if k.startswith(_PREFIXES_CIBLES)]
    prompt = ("A visitor of Tunisia's industrial land agency used the word below (any language or dialect, maybe "
              "misspelled). Which ONE concept key does the word itself mean? Answer with the key only, or NONE.\n"
              f"Keys: {json.dumps(cibles)}\nWord: {mot}\nExamples of use:\n- " + "\n- ".join(exemples[:5]) + "\nKey:")
    # (les exemples viennent du journal, déjà anonymisé à l'enregistrement)
    sortie = comprehension_llm._appeler(prompt, 8.0)
    if not sortie:
        return None
    cle = sortie.strip().strip("`\"' .").split()[0] if sortie.strip() else ""
    return cle if cle in CONCEPTS and cle.startswith(_PREFIXES_CIBLES) else None


_MONTANT = re.compile(r"\d{2,}")  # un synonyme n'est jamais un nombre ni un montant (BNF18)


def _session(e: dict) -> str:
    return e.get("session_id") or f"anonyme-{e['id']}"


def groupes_par_mot_inconnu(rates: list[dict], connus: set[str]) -> dict[str, list[dict]]:
    """Mot inconnu -> questions ratées qui l'emploient (« blassa » dans « n7eb blassa fi sfax », « fama blassa… »)."""
    par_mot: dict[str, list[dict]] = defaultdict(list)
    for e in rates:
        for m in _mots(e["question"]) - connus:
            if not _MONTANT.search(m):
                par_mot[m].append(e)
    return par_mot


def proposer_synonyme(mot: str, membres: list[dict], par_session: dict[str, list[dict]]) -> dict | None:
    """Rattache un mot inconnu au concept EXISTANT que les visiteurs ont employé en reformulant (ou, à défaut,
    à celui que choisit Gemini parmi les concepts existants)."""
    s = get_settings()
    sessions = {_session(e) for e in membres}
    if len(sessions) < s.apprentissage_min_sessions or not _sessions_valides(membres):
        return None
    gains: Counter = Counter()
    for e in membres:
        f = _suite_reussie(e, par_session)
        if f:
            gains.update(_concepts_forts(f["question"]) - _concepts_forts(e["question"]))
    cible, origine = None, "reformulation"
    if gains:
        c, n = gains.most_common(1)[0]
        constant = len(gains) == 1 or gains.most_common(2)[1][1] < n
        if n >= s.apprentissage_min_sessions and constant:
            cible = c
    if not cible:
        cible, origine = _concept_par_gemini(mot, [e["question"] for e in membres]), "gemini"
    if not cible:
        return None
    return {"type": "synonyme", "cle": mot, "cible": cible,
            "lang": Counter(e.get("lang") for e in membres).most_common(1)[0][0], "nb_sessions": len(sessions),
            "preuves": [e["id"] for e in membres], "exemples": [e["question"] for e in membres][:5], "origine": origine}


def proposer(groupe: list[dict], par_session: dict[str, list[dict]], connus: set[str]) -> list[dict]:
    s = get_settings()
    candidats: list[dict] = []
    preuves = [e["id"] for e in groupe]
    exemples = [e["question"] for e in groupe][:5]
    lang = Counter(e.get("lang") for e in groupe).most_common(1)[0][0]

    # Formulation : la fiche qui a répondu à la reformulation, la même pour N conversations.
    refs: Counter = Counter()
    sessions_ref: dict[str, set] = defaultdict(set)
    for e in groupe:
        f = _suite_reussie(e, par_session)
        if f and (f.get("ref") or "").startswith(("K", "S", "U")):
            refs[f["ref"]] += 1
            sessions_ref[f["ref"]].add(e.get("session_id"))
    if refs:
        ref, _ = refs.most_common(1)[0]
        if len(sessions_ref[ref]) >= s.apprentissage_min_sessions:
            representative = min((e["question"] for e in groupe), key=len)
            candidats.append({"type": "formulation", "cle": representative.strip()[:300], "cible": ref, "lang": lang,
                              "nb_sessions": len(sessions_ref[ref]), "preuves": preuves, "exemples": exemples,
                              "origine": "reformulation"})
    return candidats


# ------------------------------------------------------------------------------------------------ 3. contrôler
def _questions_jeux() -> list[dict]:
    qs: list[dict] = []
    for p in _JEUX:
        if not p.exists():
            continue
        d = yaml.safe_load(p.read_text(encoding="utf-8"))
        for sc in d.get("scenarios", []):
            for q in sc["questions"]:
                qs.append({"texte": q["texte"], "lang": q["lang"], "script": q.get("script"),
                           "intention": sc["attendu"].get("intention"), "gouv": sc["attendu"].get("gouvernorat"),
                           "ambigu": q.get("ambigu")})
        for q in d.get("questions", []):
            qs.append({"texte": q["t"], "lang": q["lang"], "script": None, "intention": q.get("intention"),
                       "gouv": q.get("gouv"), "ambigu": False})
    return qs


def _bonnes_reponses(qs: list[dict]) -> dict[str, int]:
    """Compréhension rejouée (langue, écriture, intention, lieu) : bonnes réponses par langue."""
    from app.nlp.comprehension import analyser
    par_lang: Counter = Counter()
    for q in qs:
        a = analyser(q["texte"], indice_lang=q["lang"] if q["ambigu"] else None)
        ok = a.lang == q["lang"] and (not q["script"] or a.script == q["script"]) \
            and (not q["intention"] or a.intention == q["intention"]) and (not q["gouv"] or q["gouv"] in a.gouvernorats)
        par_lang[q["lang"]] += ok
    return dict(par_lang)


def _comprises(questions: list[str]) -> int:
    from app.nlp.comprehension import analyser
    return sum(analyser(q).intention not in ("hors_perimetre", "connaissance") for q in questions)


def controler(c: dict, reference: dict[str, int], qs: list[dict]) -> tuple[bool, dict]:
    from app.metier.recherche_texte import index_connaissances
    from app.nlp.lexique import CONCEPTS
    controle: dict = {"le": registre.maintenant()}
    if c["type"] == "synonyme":
        if c["cible"] not in CONCEPTS:
            return False, {**controle, "motif": "concept inexistant"}
        if _MONTANT.search(c["cle"]) or len(c["cle"]) < 3:
            return False, {**controle, "motif": "forme refusée (nombre ou trop courte)"}
    elif c["type"] == "formulation":
        from app.metier.recherche_texte import index_sources
        refs = {d.id for d in index_connaissances().docs} | {d.id for d in index_sources().docs}
        if c["cible"] not in refs:
            return False, {**controle, "motif": "fiche ou source inexistante"}
    avant = _comprises(c["exemples"])
    with registre.BacASable({**c, "id": None}):
        apres_jeux = _bonnes_reponses(qs)
        apres = _comprises(c["exemples"])
    pertes = {l: reference.get(l, 0) - apres_jeux.get(l, 0) for l in reference if apres_jeux.get(l, 0) < reference.get(l, 0)}
    controle.update({"jeux_avant": reference, "jeux_apres": apres_jeux, "groupe_avant": avant, "groupe_apres": apres})
    if pertes:
        return False, {**controle, "motif": f"régression du jeu de test : {pertes}"}
    if c["type"] == "synonyme" and apres <= avant:
        return False, {**controle, "motif": "aucun gain sur les questions du groupe"}
    return True, controle


# ------------------------------------------------------------------------------------------------ 4. cycle
def executer(depuis_jours: int | None = 30) -> dict:
    """Un cycle complet ; renvoie un compte rendu (affiché dans le back-office)."""
    if not _verrou_cycle.acquire(blocking=False):
        return {"en_cours": True}
    try:
        t0 = time.perf_counter()
        r = reperer(depuis_jours)
        par_session: dict[str, list[dict]] = defaultdict(list)
        for e in r["echanges"]:
            par_session[e.get("session_id") or ""].append(e)
        connus = _vocabulaire_connu()
        qs = _questions_jeux()
        reference = _bonnes_reponses(qs)
        publies, rejetes, ignores = [], [], 0
        candidats = [c for mot, membres in groupes_par_mot_inconnu(r["rates"], connus).items()
                     if (c := proposer_synonyme(mot, membres, par_session))]
        for groupe in r["groupes"]:
            if _sessions_valides(groupe):
                candidats += proposer(groupe, par_session, connus)
        for c in candidats:
            if True:
                if registre.deja_traite(c["type"], c["cle"], c["cible"]):
                    ignores += 1  # déjà publié, rejeté ou annulé : jamais réappris automatiquement (BF21)
                    continue
                ok, controle = controler(c, reference, qs)
                if ok:
                    version = registre.prochaine_version()
                    c["id"] = registre.enregistrer(c, "publie", controle, version)
                    registre.appliquer()
                    reference = controle["jeux_apres"]
                    publies.append({**c, "version": version})
                else:
                    c["id"] = registre.enregistrer(c, "rejete", controle, None)
                    rejetes.append({**c, "motif": controle.get("motif")})
        compte_rendu = {"le": registre.maintenant(), "duree_s": round(time.perf_counter() - t0, 1),
                        "questions_journal": len(r["echanges"]), "questions_ratees": len(r["rates"]),
                        "groupes": len(r["groupes"]), "publies": publies, "rejetes": rejetes, "deja_traites": ignores}
        log.info("Apprentissage : %s publié(s), %s rejeté(s)", len(publies), len(rejetes))
        return compte_rendu
    finally:
        _verrou_cycle.release()


def ajout_manuel(forme: str, concept: str, exemples: list[str]) -> dict:
    """Synonyme ajouté par l'agent de l'AFI (UC 13) : mêmes garde-fous que l'apprentissage, sans exiger 3 visiteurs
    puisqu'un agent l'a décidé ; publié dans une nouvelle version, annulable comme les autres ajouts."""
    from app.nlp.normalise import normalise
    c = {"type": "synonyme", "cle": normalise(forme), "cible": concept, "lang": None, "nb_sessions": 0,
         "preuves": ["agent AFI"], "exemples": exemples or [forme]}
    if not _verrou_cycle.acquire(timeout=60):
        return {"publie": False, "motif": "un cycle d'apprentissage est en cours, réessayez"}
    try:
        qs = _questions_jeux()
        reference = _bonnes_reponses(qs)
        ok, controle = controler(c, reference, qs)
        if not ok and controle.get("motif") == "aucun gain sur les questions du groupe":
            ok = True  # exemple facultatif : l'agent n'a pas à prouver un gain, seulement l'absence de régression
        if ok:
            version = registre.prochaine_version()
            c["id"] = registre.enregistrer(c, "publie", controle, version)
            registre.appliquer()
            return {"publie": True, "id": c["id"], "version": version}
        registre.enregistrer(c, "rejete", controle, None)
        return {"publie": False, "motif": controle.get("motif")}
    finally:
        _verrou_cycle.release()


def demarrer_auto() -> None:
    """Tâche de fond : un cycle par période (24 h par défaut), le premier une heure après le démarrage."""
    def boucle():
        time.sleep(3600)
        while True:
            try:
                if get_settings().apprentissage_auto:  # peut être coupé depuis le back-office (Paramètres)
                    executer()
            except Exception:
                log.exception("Cycle d'apprentissage interrompu")
            time.sleep(max(1, s.apprentissage_periode_heures) * 3600)
    threading.Thread(target=boucle, name="apprentissage-auto", daemon=True).start()
