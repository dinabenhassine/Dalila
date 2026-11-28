"""Chaîne de traitement d'une question (cahier des charges §III.2, étapes 2 à 7).

    comprendre (langue, arabizi, intention, entités, contexte)  ->  décider (intention -> outil)
    ->  chercher les faits (données AFI, cahiers des charges, connaissances, sources)
    ->  rédiger (gabarits multilingues ; textes officiels traduits sous contrôle)  ->  journaliser

Règle de robustesse (BNF4) : si une étape échoue, on répond quand même en texte,
avec le contact de l'AFI, jamais avec un message d'erreur brut.
"""
import logging
import re
import time

from app import agent, journal
from app.config import get_settings
from app.nlp.comprehension import analyser
from app.nlp.langue import Detection, detecter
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
# Question hors du métier de l'AFI (météo, sport…) : Dalila dit qu'elle n'est pas conçue pour y répondre.
_HORS_SUJET = {
    "fr": "Je n'ai pas cette information : je suis Dalila, l'assistante de l'AFI, et je ne suis pas conçue pour répondre à ce type de question. Je peux vous aider pour les terrains industriels : lots disponibles, prix, zones, incitations, démarches et services de l'AFI. Pour toute autre demande :",
    "en": "I don't have that information: I'm Dalila, AFI's assistant, and I'm not designed to answer this type of question. I can help you with industrial land: available plots, prices, zones, incentives, procedures and AFI services. For anything else:",
    "de": "Diese Information habe ich nicht: Ich bin Dalila, die Assistentin der AFI, und ich bin nicht für diese Art von Fragen gedacht. Ich helfe Ihnen bei Industriegrundstücken: verfügbare Grundstücke, Preise, Zonen, Förderungen, Verfahren und Dienste der AFI. Für alles andere:",
    "tr": "Bu bilgiye sahip değilim: Ben AFI'nin asistanı Dalila'yım ve bu tür soruları yanıtlamak için tasarlanmadım. Sanayi arsaları konusunda yardımcı olabilirim: müsait arsalar, fiyatlar, bölgeler, teşvikler, işlemler ve AFI hizmetleri. Diğer talepleriniz için:",
    "ar": "لا تتوفر لديّ هذه المعلومة: أنا دليلة، مساعدة الوكالة العقارية الصناعية، ولستُ مصمَّمة للإجابة عن هذا النوع من الأسئلة. يمكنني مساعدتك في كل ما يخص الأراضي الصناعية: المقاسم المتوفرة، الأسعار، المناطق، الحوافز، الإجراءات وخدمات الوكالة. لأي طلب آخر:",
    "tn": "ما عنديش المعلومة هاذي: أنا دليلة، المساعدة متاع الوكالة العقارية الصناعية، وما نجاوبش على النوع هذا من الأسئلة. نجم نعاونك في الأراضي الصناعية: المقاسم المتوفرة، الأسوام، المناطق، الحوافز، الإجراءات وخدمات الوكالة. لأي حاجة أخرى:",
    "dz": "ما عنديش هاد المعلومة: أنا دليلة، المساعدة تاع الوكالة العقارية الصناعية، وما رانيش مصممة باش نجاوب على هاد النوع من الأسئلة. نقدر نعاونك في الأراضي الصناعية: المقاسم، الأسعار، المناطق، الحوافز، الإجراءات وخدمات الوكالة. لأي حاجة أخرى:",
    "ly": "ما عنديش المعلومة هذي: أنا دليلة، مساعدة الوكالة العقارية الصناعية، ومش مصممة باش نرد على النوع هذا من الأسئلة. نقدر نعاونك في الأراضي الصناعية: المقاسم، الأسعار، المناطق، الحوافز، الإجراءات وخدمات الوكالة. لأي حاجة ثانية:",
    "tn_az": "Ma 3andich el ma3louma hedhi: ena Dalila, el mosa3da mta3 el AFI, w ma nejweb ch 3al naw3 hedha mel as2ila. Nnajem n3awnek fel aradhi es-sina3iya: el ma9asem el mawjoudin, el aswem, el manate9, el 7awafez, el ijra2at w khadamet el AFI. L ay 7aja o5ra:",
    "dz_az": "Ma 3andich had el ma3louma: ana Dalila, el mosa3da ta3 AFI, w ma rani ch msamma bach njawb 3la had el naw3 ta3 el as2ila. N9der n3awnek fel aradi es-sina3iya: el ma9asem, les prix, les zones, el 7awafez w el ijra2at. L ay 7aja okhra:",
    "ly_az": "Ma 3andich el ma3louma hadhi: ana Dalila, mosa3dat el AFI, w mosh msamma bash nrod 3ala el naw3 hadha mel as2ila. Nagder n3awnek fel aradi es-sina3iya: el ma9asem, el as3ar, el manate9, el 7awafez w el ijra2at. L ay 7aja thanya:",
}
_SCRIPT_PAR_LANG = {"ar": "arabe", "tn": "arabe", "dz": "arabe", "ly": "arabe"}

# Appels d'offres / marchés publics de l'AFI : sujet interne, traité par un autre agent réservé aux agents de l'AFI.
# Dalila (visiteurs, investisseurs, promoteurs) n'en donne aucune donnée : elle oriente le fournisseur vers TUNEPS.
_APPELS_OFFRES = re.compile(
    r"appels? d'?offres?|march(e|é)s? publics?|\btuneps\b|soumissionn|soumettre une offre|avenant|penalit(e|é)s? de retard|"
    r"cahier des charges (du|d'un) march|commission des march|passation|march(e|é)s? (les plus )?critiques?|(pr(e|é)parer|lancer) (ce|un|le) march(e|é)\b|"
    r"public procurement|\btenders?\b|call for (tenders|bids)|\bbidd(ing|er)|ausschreibung|ihale|"
    r"صفق|طلبات? (ال)?عروض|الشراءات العمومية|تونبس|\bsafa9a|\bsafqa", re.I)
_REPONSE_APPELS_OFFRES = {
    "fr": "Je suis Dalila, l'assistante des investisseurs et des promoteurs de l'AFI : je ne traite pas les marchés publics "
          "de l'Agence. Les appels d'offres de l'AFI sont publiés sur la plateforme nationale TUNEPS (www.tuneps.tn), où "
          "les entreprises consultent les dossiers et déposent leurs offres. Pour toute autre question :",
    "en": "I'm Dalila, AFI's assistant for investors and developers: I don't handle the Agency's public procurement. AFI's "
          "calls for tenders are published on the national TUNEPS platform (www.tuneps.tn), where companies can download "
          "the documents and submit bids. For anything else:",
    "de": "Ich bin Dalila, die Assistentin der AFI für Investoren und Projektträger: Öffentliche Aufträge der Agentur "
          "bearbeite ich nicht. Die Ausschreibungen der AFI werden auf der nationalen Plattform TUNEPS (www.tuneps.tn) "
          "veröffentlicht. Für alles andere:",
    "tr": "Ben AFI'nin yatırımcı ve proje sahiplerine yönelik asistanı Dalila'yım: Ajansın kamu ihalelerini ele almıyorum. "
          "AFI ihaleleri ulusal TUNEPS platformunda (www.tuneps.tn) yayımlanır. Diğer talepleriniz için:",
    "ar": "أنا دليلة، مساعدة المستثمرين والباعثين لدى الوكالة العقارية الصناعية، ولا أتولى الصفقات العمومية للوكالة. "
          "تُنشر طلبات العروض الخاصة بالوكالة على المنظومة الوطنية للشراء العمومي تونبس (www.tuneps.tn) حيث تطّلع "
          "المؤسسات على الملفات وتودع عروضها. لأي استفسار آخر:",
    "tn": "أنا دليلة، نعاون المستثمرين والباعثين متاع الوكالة العقارية الصناعية، وما نتعاملش مع الصفقات العمومية متاع "
          "الوكالة. طلبات العروض متاع الوكالة تتنشر على منظومة تونبس (www.tuneps.tn) وغادي تلقى الملفات وتحط عرضك. "
          "لأي حاجة أخرى:",
    "tn_az": "Ena Dalila, n3awen el mostathmrin wel ba3thin mta3 el AFI, w ma nets3amel ch m3a es-safa9at el 3moumiya mta3 "
             "el wekala. Talabat el 3roudh mta3 el AFI tetnchar 3la TUNEPS (www.tuneps.tn), ghadi tal9a el melaffet w t7ot "
             "3ardhek. L ay 7aja o5ra:",
}


def reponse_secours(lang: str, script: str | None = None, intention: str | None = None) -> ChatResponse:
    lang = lang if lang in ("fr", "en", "ar", "tn", "dz", "ly", "de", "tr") else "fr"
    script = script or _SCRIPT_PAR_LANG.get(lang, "latin")
    v = variante(lang, script)
    if intention == "service_non_couvert":  # BF24 : service hors liste → contact AFI, sans démarche inventée
        from app.redaction.textes import t
        texte = t("service_non_couvert", v)
    else:
        table = _HORS_SUJET if intention == "hors_perimetre" else _SECOURS
        texte = table.get(v, table[lang])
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
    # Liste des modèles Gemini chargée en arrière-plan : la première question confiée à Gemini n'attend pas cet appel.
    import threading
    from app import llm
    if llm.disponible():
        threading.Thread(target=lambda: _silencieux(llm._liste_modeles), daemon=True).start()


def _silencieux(f) -> None:
    try:
        f()
    except Exception:  # réseau absent : on retentera à la première question
        log.info("Préchargement de la liste des modèles Gemini impossible")


def traiter(req: ChatRequest) -> ChatResponse:
    """Point d'entrée unique de l'agent. Ne lève jamais d'exception vers l'appelant.

    Exactitude (BNF1) : les chiffres des gabarits viennent des données ; ceux des textes officiels traduits
    sont protégés par des jetons et vérifiés à la traduction (garde_fous) : une traduction altérée est rejetée.
    """
    t0 = time.perf_counter()
    historique = [h.model_dump() for h in req.history]
    try:
        if _APPELS_OFFRES.search(req.message):
            # Marchés publics internes de l'AFI : hors du rôle de Dalila, aucune donnée interne communiquée.
            det = detecter(req.message, req.lang)
            v = variante(det.lang, det.script)
            from app.redaction.textes import _repli
            texte = next((_REPONSE_APPELS_OFFRES[x] for x in _repli(v) if x in _REPONSE_APPELS_OFFRES),
                         _REPONSE_APPELS_OFFRES["fr"])
            sortie = ChatResponse(message=f"{texte}\n{get_settings().afi_contact}", lang=det.lang, script=det.script,
                                  source="secours", intention="marches_publics_hors_role")
            return _journaliser(req, sortie, t0)
        a = analyser(req.message, historique, req.lang)
        # Contexte de la conversation pour les outils qui en ont besoin (lot choisi sur la carte, brouillon de demande).
        a.session_id, a.contexte, a.historique = req.session_id, req.contexte, historique
        v = variante(a.lang, a.script)
        from app.parametres import langue_active
        if not langue_active(a.lang):  # langue désactivée dans le back-office : réponse en français
            a.detection = Detection("fr", "latin", 1.0)
            v = "fr"
        kwargs = {}
        choix = agent.action_choix(req.message)
        if req.session_id and (not choix or choix[0] == "peu_importe"):
            from app import etude
            en_cours = etude.en_cours(req.session_id)
            if en_cours and (choix or agent.dans_etude(a)):
                # Réponse à la question de l'étude guidée : réponse courte ou bouton → langue de l'étude.
                a.intention = "etude_projet"
                if len(req.message.split()) <= 3 and en_cours.get("lang"):
                    v = en_cours["lang"]
                    lang = v.removesuffix("_az")
                    a.detection = Detection(lang, "arabizi" if v.endswith("_az") else
                                            ("arabe" if lang in ("ar", "tn", "dz", "ly") else "latin"), 1.0)
                choix = ("etude_projet", {})
        if choix:
            # Bouton [[CHOIX:…]] cliqué : on répond dans la langue de la conversation, pas celle du libellé.
            intention, params = choix
            prec = next((m["content"] for m in reversed(historique) if m["role"] == "user"), None)
            if prec and not (intention == "etude_projet" and a.intention == "etude_projet"):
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
        if not choix and _a_reformuler(a, rep):
            # Les règles ne savent pas répondre : Gemini traduit la question en demande structurée (intention,
            # lieu, superficie, secteur…), puis les outils métier répondent avec les données de l'AFI.
            from app.nlp import comprehension_llm
            d = comprehension_llm.comprendre(req.message, historique)
            if d and d["intention"] != a.intention:
                comprehension_llm.appliquer(a, d)
                handler = agent.HANDLERS.get(a.intention, agent.connaissance)
                rep_llm = handler(a, v, **kwargs)
                if rep_llm.source != "secours" and rep_llm.message:
                    rep = rep_llm
                elif d["intention"] == "hors_perimetre":
                    rep = rep_llm
        ref = rep.ref
        if req.contexte and req.contexte.promoteur_id:  # mémoire du projet du promoteur connecté (F03)
            from app import promoteur
            promoteur.retenir(req.contexte.promoteur_id, a)
        if rep.source == "secours" or not rep.message:
            sortie = reponse_secours(a.lang, a.script, a.intention)
        else:
            from app.redaction.format import adapter  # « sous forme de tableau », « en bref » : la forme suit la demande
            sortie = ChatResponse(message=adapter(rep.message, req.message), lang=a.lang, script=a.script,
                                  source=rep.source, action=rep.action, intention=a.intention, ref=rep.ref)
        if req.voix:
            sortie.lecture = _lecture(sortie, a, handler, kwargs)
    except Exception:  # BNF4 : aucune panne ne doit bloquer une réponse en texte
        log.exception("Échec du traitement, réponse de secours")
        numero = _noter_erreur(req.message)
        sortie, ref = reponse_secours(req.lang or "fr", intention="erreur_interne"), numero
    return _journaliser(req, sortie, t0, ref)


def _a_reformuler(a, rep) -> bool:
    """Réponse de secours, ou « hors périmètre » sans sujet manifestement étranger (météo, sport…)."""
    if a.intention == "service_non_couvert":
        return False
    if rep.source == "secours" or not rep.message:
        return "HorsSujet" not in a.concepts
    return False


def _noter_erreur(question: str) -> str:
    """Trace complète dans data/erreurs.log (question anonymisée) : une panne se corrige sur preuve, pas au jugé."""
    import traceback
    from datetime import datetime
    from pathlib import Path

    from app.journal import anonymiser
    numero = "E" + datetime.now().strftime("%Y%m%d-%H%M%S-%f")[:-3]
    try:
        fichier = Path(get_settings().agent_db).parent / "erreurs.log"
        with fichier.open("a", encoding="utf-8") as f:
            f.write(f"\n===== {numero}\nQuestion : {anonymiser(question)}\n{traceback.format_exc()}")
    except OSError:
        pass
    return numero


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
