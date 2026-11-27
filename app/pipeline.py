"""Chaîne de traitement d'une question (cahier des charges §III.2, étapes 2 à 7).

    comprendre (langue, arabizi, intention, entités, contexte)  ->  décider (intention -> outil)
    ->  chercher les faits (données AFI, cahiers des charges, connaissances, sources)
    ->  rédiger (gabarits multilingues ; textes officiels traduits sous contrôle)  ->  journaliser

Règle de robustesse (BNF4) : si une étape échoue, on répond quand même en texte,
avec le contact de l'AFI, jamais avec un message d'erreur brut.
"""
import logging
import time

from app import agent, journal
from app.config import get_settings
from app.nlp.comprehension import analyser
from app.nlp.langue import detecter
from app.redaction.textes import variante
from app.schemas import ChatRequest, ChatResponse

log = logging.getLogger("dalila.pipeline")

# Message de repli, dans chaque langue (BF6, BF24). Le contact est ajouté tel quel, non traduit.
_SECOURS = {
    "fr": "Je n'ai pas encore d'information fiable pour répondre à cette question. Vous pouvez contacter l'AFI :",
    "en": "I don't have reliable information to answer this question yet. You can contact AFI:",
    "ar": "لا تتوفر لديّ بعد معلومة موثوقة للإجابة عن هذا السؤال. يمكنك الاتصال بالوكالة العقارية الصناعية:",
    "tn": "ما عنديش توّا معلومة مضبوطة باش نجاوبك على السؤال هذا. تنجم تتصل بالوكالة العقارية الصناعية:",
    "dz": "ما عنديش درك معلومة مضمونة باش نجاوبك على هاد السؤال. تقدر تتصل بالوكالة العقارية الصناعية:",
    "ly": "ما عنديش توا معلومة مضمونة باش نرد على السؤال هذا. تقدر تتواصل مع الوكالة العقارية الصناعية:",
    "de": "Für diese Frage liegen mir noch keine verlässlichen Informationen vor. Sie können die AFI kontaktieren:",
    "tr": "Bu soruyu yanıtlamak için henüz güvenilir bir bilgim yok. AFI ile iletişime geçebilirsiniz:",
    "tn_az": "Ma 3andich tawa ma3louma madhbouta bech njewbek 3al so2al hedha. Tnajjem tetsel bel AFI:",
    "dz_az": "Ma 3andich derk ma3louma madmouna bach njawbek 3la had es-so2al. T9der tetsel b AFI:",
    "ly_az": "Ma 3andich tawa ma3louma madmouna bash nrod 3ala es-so2al hadha. Tagder titwasal m3a el AFI:",
}
_SCRIPT_PAR_LANG = {"ar": "arabe", "tn": "arabe", "dz": "arabe", "ly": "arabe"}


def reponse_secours(lang: str, script: str | None = None, intention: str | None = None) -> ChatResponse:
    lang = lang if lang in ("fr", "en", "ar", "tn", "dz", "ly", "de", "tr") else "fr"
    script = script or _SCRIPT_PAR_LANG.get(lang, "latin")
    v = variante(lang, script)
    texte = _SECOURS.get(v, _SECOURS[lang])
    return ChatResponse(message=f"{texte}\n{get_settings().afi_contact}", lang=lang, script=script,
                        source="secours", intention=intention)


def prechauffer() -> None:
    """Charge le référentiel et les index en mémoire (au démarrage du service) : aucune question n'attend un chargement."""
    from app.metier.donnees import referentiel
    from app.metier.recherche_texte import index_cahiers, index_connaissances, index_sources
    referentiel(), index_connaissances(), index_sources(), index_cahiers()
    analyser("n7eb terrain f Sfax 3000 m")  # compile les expressions du lexique
    from app.semantique import sens
    from app.semantique.ontologie import graphe
    graphe()  # ontologie (export Turtle) en mémoire pour les requêtes SPARQL
    sens.index("connaissances", lambda: index_connaissances().docs)  # vecteurs (calculés une fois, puis lus sur disque)
    sens.index("sources", lambda: index_sources().docs)
    sens.index("cahiers", lambda: index_cahiers().docs)


def traiter(req: ChatRequest) -> ChatResponse:
    """Point d'entrée unique de l'agent. Ne lève jamais d'exception vers l'appelant.

    Exactitude (BNF1) : les chiffres des gabarits viennent des données ; ceux des textes officiels traduits
    sont protégés par des jetons et vérifiés à la traduction (garde_fous) : une traduction altérée est rejetée.
    """
    t0 = time.perf_counter()
    historique = [h.model_dump() for h in req.history]
    try:
        a = analyser(req.message, historique, req.lang)
        v = variante(a.lang, a.script)
        kwargs = {}
        choix = agent.action_choix(req.message)
        if choix:
            # Bouton [[CHOIX:…]] cliqué : on répond dans la langue de la conversation, pas celle du libellé.
            intention, params = choix
            prec = next((m["content"] for m in reversed(historique) if m["role"] == "user"), None)
            if prec:
                a.detection = detecter(prec, req.lang)
                v = variante(a.lang, a.script)
            if intention == "peu_importe":  # « peu importe » : on cherche sans la contrainte demandée
                intention, kwargs["forcer"] = "recherche_terrain", True
            if "themes" in params:
                a.themes = params["themes"]
            if "services" in params:
                kwargs["services"] = params["services"]
            a.intention = intention
        handler = agent.HANDLERS.get(a.intention, agent.connaissance)
        rep = handler(a, v, **kwargs)
        ref = rep.ref
        if rep.source == "secours" or not rep.message:
            sortie = reponse_secours(a.lang, a.script, a.intention)
        else:
            sortie = ChatResponse(message=rep.message, lang=a.lang, script=a.script, source=rep.source,
                                  action=rep.action, intention=a.intention, ref=rep.ref)
        if req.voix:
            sortie.lecture = _lecture(sortie, a, handler, kwargs)
    except Exception:  # BNF4 : aucune panne ne doit bloquer une réponse en texte
        log.exception("Échec du traitement, réponse de secours")
        sortie, ref = reponse_secours(req.lang or "fr"), None
    return _journaliser(req, sortie, t0, ref)


def _lecture(sortie: ChatResponse, a, handler, kwargs) -> dict | None:
    """Version à lire de la réponse (BF8). En arabizi, on lit la même réponse rédigée en lettres arabes."""
    from app.voix import lecture
    try:
        texte = sortie.message
        if a.script == "arabizi":
            if sortie.source == "secours":
                texte = reponse_secours(a.lang, "arabe").message
            else:
                texte = handler(a, a.lang, **kwargs).message or texte
        return lecture.preparer(texte, a.lang)
    except Exception:  # la lecture ne doit jamais empêcher la réponse écrite (BNF4, BNF7)
        log.exception("Préparation de la lecture")
        return None


def _journaliser(req: ChatRequest, sortie: ChatResponse, t0: float, ref: str | None = None) -> ChatResponse:
    duree = (time.perf_counter() - t0) * 1000
    sortie.duree_ms = round(duree, 1)
    sortie.log_id = journal.enregistrer(req.session_id, req.message, sortie.lang, sortie.script,
                                        sortie.intention or "", sortie.source, sortie.message, duree, ref)
    return sortie
