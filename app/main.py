"""Service HTTP de l'agent Dalila (module communication).

L'application Laravel de la carte appelle POST /chat depuis sa route /carte/chatbot.
Lancement : uvicorn app.main:app --reload --port 8001
"""
import logging
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware

from app import db, journal, sources
from app.config import get_settings
from app.pipeline import prechauffer, traiter
from app.referentiel import LANGUES
from app.schemas import AvisRequest, ChatRequest, ChatResponse, ReclamationRequest
from app.securite import Securite, verifier_admin

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Agent Dalila — AFI", version="0.1.0")
app.add_middleware(Securite)  # débit par IP, en-têtes de sécurité (phase 6)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-Admin-Token"],
)


@app.on_event("startup")
def _prechauffer() -> None:
    """Charge le référentiel et les index en mémoire au démarrage : les questions n'attendent jamais un chargement."""
    sources.synchroniser_configuration()
    from app import parametres
    parametres.charger()  # choix de l'administrateur (back-office > Paramètres) par-dessus .env
    if db.ping():
        prechauffer()
    if get_settings().sources_lecture_auto:
        sources.demarrer_lecture_auto()
    from app.apprentissage import moteur
    moteur.demarrer_auto()  # un cycle d'apprentissage par période (APPRENTISSAGE_AUTO, 24 h par défaut)
    from app.voix import stt, tts_piper
    stt.prechauffer_en_fond()
    import threading
    threading.Thread(target=tts_piper.prechauffer, name="piper-chargement", daemon=True).start()


@app.get("/health")
def health() -> dict:
    """État du service et de la base (utilisé par Laravel pour décider du repli)."""
    ok = db.ping()
    stats = {}
    if ok:
        stats = db.fetch_all(
            "SELECT (SELECT COUNT(*) FROM zones WHERE zone_show = 1) AS zones_visibles, "
            "(SELECT COUNT(*) FROM lots) AS lots, "
            "(SELECT COUNT(*) FROM chatbot_connaissances WHERE actif = 1) AS connaissances, "
            "(SELECT COUNT(*) FROM chatbot_sources) AS sources"
        )[0]
    return {"status": "ok" if ok else "degrade", "database": ok, **stats}


@app.get("/langues")
def langues() -> dict:
    actives = get_settings().langues_actives
    return {code: info for code, info in LANGUES.items() if code in actives}


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    return traiter(req)


# Carte interactive React (frontend repris de dalila-afi-master, déjà compilé : aucun Node.js nécessaire) — /app
from fastapi.staticfiles import StaticFiles  # noqa: E402

from app import api_carte  # noqa: E402

app.include_router(api_carte.router)
_CARTE = Path(__file__).parent / "static" / "carte"
if (_CARTE / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=_CARTE / "assets"), name="carte-assets")


@app.get("/app", include_in_schema=False)
@app.get("/app/{reste:path}", include_in_schema=False)
def page_carte(reste: str = "") -> FileResponse:
    """Interface carte + chat + voix (React). Les données et les réponses viennent du backend Dalila."""
    if not (_CARTE / "index.html").exists():
        raise HTTPException(404, "Interface carte non installée")
    return FileResponse(_CARTE / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/", include_in_schema=False)
def page_demo() -> FileResponse:
    """Page de démonstration (la vraie interface reste la fenêtre de Dalila sur la carte Laravel)."""
    # no-cache : le navigateur revalide toujours la page (sinon il peut garder une ancienne version).
    return FileResponse(Path(__file__).parent / "static" / "index.html", headers={"Cache-Control": "no-cache"})


@app.post("/voix/diagnostic", include_in_schema=False)
def voix_diagnostic(corps: dict) -> dict:
    """Étapes du micro côté navigateur (clic, autorisation, niveau, envoi), pour diagnostiquer un micro « muet ».
    Aucun son ni donnée personnelle : seulement l'étape, un court détail et le type de navigateur."""
    etape = str(corps.get("etape", ""))[:40]
    detail = str(corps.get("detail", ""))[:200]
    nav = str(corps.get("navigateur", ""))[:120]
    logging.getLogger("dalila.voix").info("Micro [%s] %s | %s", etape, detail, nav)
    return {"ok": True}


@app.post("/avis")
def avis(req: AvisRequest) -> dict:
    """F06 — avis utile / pas utile ; un avis négatif alimente l'apprentissage (phase 4)."""
    return {"enregistre": journal.enregistrer_avis(req.log_id, req.utile, req.commentaire)}


@app.post("/reclamation")
def reclamation(req: ReclamationRequest) -> dict:
    """Réclamation adressée à l'AFI, ou signalement d'une mauvaise réponse (à corriger dans la base)."""
    from app import reclamations
    try:
        rid = reclamations.ajouter(req.type, req.message, req.log_id, req.session_id, req.lang, req.contact,
                                   req.consentement_contact)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if req.type == "mauvaise_reponse" and req.log_id:
        journal.enregistrer_avis(req.log_id, False, req.message)  # alimente l'apprentissage comme un 👎
    return {"enregistre": True, "id": rid}


# ------------------------------------------------------------------ back-office : sources (BF15, CU14)
def _admin(jeton: str | None, role: str = "agent") -> str:
    """Jeton comparé en temps constant ; adresse bloquée après 10 échecs (app/securite.py).
    role="agent" : ADMIN_TOKEN ou AGENT_TOKEN ; role="admin" : ADMIN_TOKEN seulement (paramètres de l'agent)."""
    return verifier_admin(jeton, role=role)


@app.get("/admin/sources")
def admin_sources(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    """État de chaque URL : dernière lecture, réussite, échec et son motif, nombre d'extraits."""
    _admin(x_admin_token)
    return sources.lister()


@app.post("/admin/sources")
def admin_ajouter_source(corps: dict, x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    try:
        sid = sources.ajouter(corps["url"], corps.get("organisme"))
    except (KeyError, ValueError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return sources.lire(sid)


@app.post("/admin/sources/{source_id}/relire")
def admin_relire_source(source_id: int, x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    try:
        return sources.lire(source_id)
    except KeyError as exc:
        raise HTTPException(404, "Source inconnue ou retirée") from exc


@app.delete("/admin/sources/{source_id}")
def admin_retirer_source(source_id: int, x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    return {"retiree": sources.retirer(source_id)}


# ------------------------------------------------------------------ voix (BF7, BF8, BF9, BNF3, BNF8)
# ------------------------------------------------------------------ back-office : apprentissage, réclamations (phase 4)
@app.get("/admin", include_in_schema=False)
def page_admin() -> FileResponse:
    return FileResponse(Path(__file__).parent / "static" / "admin.html")


@app.get("/admin/tableau")
def admin_tableau(x_admin_token: str | None = Header(default=None), jours: int = 30) -> dict:
    """Chiffres du journal : questions, part sans bonne réponse par langue et écriture (BF12), avis, réclamations."""
    _admin(x_admin_token)
    from collections import Counter
    from app import reclamations
    from app.apprentissage import moteur, registre
    r = moteur.reperer(jours)
    par_lang, rates_lang = Counter(), Counter()
    for e in r["echanges"]:
        par_lang[f"{e.get('lang')}/{e.get('script')}"] += 1
    for e in r["rates"]:
        rates_lang[f"{e.get('lang')}/{e.get('script')}"] += 1
    recs = reclamations.lister()
    return {"jours": jours, "questions": len(r["echanges"]), "sans_bonne_reponse": len(r["rates"]),
            "avis_positifs": sum(1 for e in r["echanges"] if e.get("avis") == 1),
            "avis_negatifs": sum(1 for e in r["echanges"] if e.get("avis") == -1),
            "par_langue": [{"langue": k, "questions": n, "sans_bonne_reponse": rates_lang.get(k, 0),
                            "taux": round(100 * rates_lang.get(k, 0) / n, 1)} for k, n in par_lang.most_common()],
            "reclamations_nouvelles": sum(1 for x in recs if x["statut"] == "nouvelle"),
            "appris_publies": len(registre.lister("publie")), "version": registre.version_courante()}


@app.get("/admin/questions-sans-reponse")
def admin_questions_sans_reponse(x_admin_token: str | None = Header(default=None), jours: int = 30) -> list[dict]:
    """Questions mal traitées, regroupées, les plus fréquentes d'abord : ce qu'il faut ajouter à la base (BF12)."""
    _admin(x_admin_token)
    from app.apprentissage import moteur
    out = []
    for g in moteur.reperer(jours)["groupes"][:100]:
        out.append({"nb": len(g), "sessions": len({e.get("session_id") for e in g}),
                    "langues": sorted({e.get("lang") or "?" for e in g}),
                    "exemples": [e["question"] for e in g][:5],
                    "commentaires": [e["avis_commentaire"] for e in g if e.get("avis_commentaire")][:3],
                    "dernier": max(e.get("cree_le") or "" for e in g)})
    return out


@app.get("/admin/apprentissage")
def admin_apprentissage(x_admin_token: str | None = Header(default=None), statut: str | None = None) -> list[dict]:
    """Journal de l'apprentissage : publié, rejeté (avec le motif), annulé (BF21)."""
    _admin(x_admin_token)
    from app.apprentissage import registre
    return registre.lister(statut)


@app.post("/admin/apprentissage/lancer")
def admin_apprentissage_lancer(x_admin_token: str | None = Header(default=None), jours: int = 30) -> dict:
    _admin(x_admin_token)
    from app.apprentissage import moteur
    return moteur.executer(jours)


@app.post("/admin/apprentissage/{ajout_id}/annuler")
def admin_apprentissage_annuler(ajout_id: int, corps: dict | None = None,
                                x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    from app.apprentissage import registre
    if not registre.annuler(ajout_id, (corps or {}).get("motif")):
        raise HTTPException(404, "Ajout introuvable ou déjà annulé")
    return {"annule": True}


@app.post("/admin/apprentissage/retour/{version}")
def admin_apprentissage_retour(version: int, x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    from app.apprentissage import registre
    return {"annules": registre.retour_version(version)}


@app.get("/admin/qui")
def admin_qui(x_admin_token: str | None = Header(default=None)) -> dict:
    """Rôle du jeton (le back-office masque l'onglet Paramètres à l'agent de l'AFI)."""
    return {"role": _admin(x_admin_token)}


@app.get("/admin/besoins")
def admin_besoins(x_admin_token: str | None = Header(default=None), jours: int = 30) -> dict:
    """Conversations analysées : profil, intention, stade du projet, sentiment, questions sans réponse (UC 15)."""
    _admin(x_admin_token)
    from app import besoins
    return besoins.analyser(max(1, min(jours, 365)))


@app.get("/admin/parametres")
def admin_parametres(x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token, role="admin")
    from app import parametres
    return {"valeurs": parametres.lire(), "description": {k: d for k, (_, d) in parametres.MODIFIABLES.items()},
            "langues": list(parametres.LANGUES)}


@app.post("/admin/parametres")
def admin_parametres_modifier(corps: dict, x_admin_token: str | None = Header(default=None)) -> dict:
    """Moteurs de voix, langues actives, compréhension par Gemini, apprentissage : sans modifier le code (UC 16)."""
    _admin(x_admin_token, role="admin")
    from app import parametres
    try:
        return {"valeurs": parametres.modifier(corps)}
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.post("/admin/synonymes")
def admin_synonyme(corps: dict, x_admin_token: str | None = Header(default=None)) -> dict:
    """L'agent de l'AFI ajoute un synonyme (forme → concept) ; même contrôle automatique que l'apprentissage
    (concept existant, pas de chiffre, jeu de test rejoué sans perte), publié dans une nouvelle version annulable."""
    _admin(x_admin_token)
    from app.apprentissage import moteur
    forme, concept = str(corps.get("forme", "")).strip(), str(corps.get("concept", "")).strip()
    if not forme or not concept:
        raise HTTPException(400, "forme et concept obligatoires")
    return moteur.ajout_manuel(forme, concept, [str(x) for x in corps.get("exemples", [])][:10])


@app.get("/admin/concepts")
def admin_concepts(x_admin_token: str | None = Header(default=None)) -> list[dict]:
    """Concepts de l'ontologie et leurs formes (lexique + ajouts appris), pour choisir la cible d'un synonyme."""
    _admin(x_admin_token)
    from app.apprentissage import registre
    from app.nlp.lexique import CONCEPTS
    appris = registre.formes_apprises()
    return [{"concept": c, "formes": len(f), "apprises": appris.get(c, [])} for c, f in sorted(CONCEPTS.items())]


@app.post("/admin/connaissances/recharger")
def admin_connaissances_recharger(x_admin_token: str | None = Header(default=None)) -> dict:
    """Après un ajout, une modification ou une désactivation dans chatbot_connaissances (back-office Laravel) :
    recharge l'index BM25, les vecteurs et l'ontologie, sans redémarrer."""
    _admin(x_admin_token)
    from app.apprentissage import registre
    from app.metier.recherche_texte import index_connaissances
    registre.appliquer()
    return {"connaissances_actives": len(index_connaissances().docs)}


@app.get("/etude/{ref}.pdf", include_in_schema=False)
def etude_pdf(ref: str) -> Response:
    """PDF de l'étude de projet guidée (référence aléatoire non devinable ; aucune donnée personnelle dedans)."""
    from app import agent, etude
    from app.redaction.textes import t
    e = etude.lire(ref)
    if not e or e["statut"] != "terminee":
        raise HTTPException(404, "Étude introuvable")
    v = e.get("lang") or "fr"
    contenu = etude.pdf(e, t("et_titre", v), agent.lignes_etude(e, v), e.get("synthese") or "", t("et_mention", v))
    return Response(contenu, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="etude-{ref}.pdf"'})


@app.get("/admin/demandes")
def admin_demandes(x_admin_token: str | None = Header(default=None), statut: str | None = None) -> list[dict]:
    """Demandes d'acquisition préremplies (BF11) pour l'application Laravel : elle ouvre le formulaire officiel."""
    _admin(x_admin_token)
    from app import demandes
    return demandes.lister(statut)


@app.post("/admin/demandes/{ref}")
def admin_demande_statut(ref: str, corps: dict, x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    from app import demandes
    try:
        ok = demandes.changer_statut(ref, str(corps.get("statut", "")))
    except ValueError as e:
        raise HTTPException(400, str(e))
    if not ok:
        raise HTTPException(404, "Demande introuvable")
    return {"ref": ref, "statut": corps["statut"]}


@app.get("/admin/reclamations")
def admin_reclamations(x_admin_token: str | None = Header(default=None), statut: str | None = None,
                       type: str | None = None) -> list[dict]:
    _admin(x_admin_token)
    from app import reclamations
    return reclamations.lister(statut, type)


@app.post("/admin/reclamations/{rec_id}")
def admin_reclamation_statut(rec_id: int, corps: dict, x_admin_token: str | None = Header(default=None)) -> dict:
    _admin(x_admin_token)
    from app import reclamations
    try:
        ok = reclamations.changer_statut(rec_id, corps.get("statut", ""), corps.get("note"))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    if not ok:
        raise HTTPException(404, "Réclamation introuvable")
    return {"modifie": True}


@app.get("/admin/erreurs")
def admin_erreurs(x_admin_token: str | None = Header(default=None), n: int = 20) -> list[str]:
    """Dernières erreurs internes (data/erreurs.log), les plus récentes d'abord."""
    _admin(x_admin_token)
    fichier = Path(get_settings().agent_db).parent / "erreurs.log"
    if not fichier.exists():
        return []
    blocs = [b.strip() for b in fichier.read_text(encoding="utf-8").split("=====") if b.strip()]
    return list(reversed(blocs))[:n]


@app.get("/voix/config")
def voix_config() -> dict:
    """Moteur de reconnaissance par langue et moteur de lecture, pour que la page choisisse son mode."""
    from app.voix import azure, stt
    from app.voix.lecture import VOIX_NAVIGATEUR
    s = get_settings()
    from app.voix.lecture import moteur_lecture
    return {"stt": {lang: stt.moteur_pour(lang) for lang in VOIX_NAVIGATEUR},
            "tts": {lang: moteur_lecture(lang) for lang in VOIX_NAVIGATEUR},
            "voix": VOIX_NAVIGATEUR, "audio_max_s": s.voix_audio_max_s}


@app.post("/voix/transcrire")
async def voix_transcrire(request: Request, lang: str | None = None) -> dict:
    """Corps : l'audio brut (WebM/Opus du navigateur, WAV…). L'audio est traité en mémoire et jamais conservé."""
    from app.voix import stt
    audio = await request.body()
    if not audio:
        raise HTTPException(422, "audio absent")
    if len(audio) > 8 * 1024 * 1024:
        raise HTTPException(413, "audio trop volumineux")
    lang = lang if lang in stt.LANGUE_WHISPER else None
    try:
        t = await run_in_threadpool(stt.transcrire, audio, lang)
    except NotImplementedError as exc:
        raise HTTPException(501, str(exc)) from exc  # la page bascule sur la reconnaissance du navigateur
    except stt.AudioInvalide as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:  # moteur indisponible : la page bascule sur le navigateur, l'écrit reste possible (BNF4)
        logging.getLogger("dalila.voix").exception("Reconnaissance vocale")
        raise HTTPException(503, "reconnaissance vocale indisponible") from exc
    return {"texte": t.texte, "moteur": t.moteur, "langue": t.langue, "duree_audio_s": t.duree_audio_s,
            "duree_ms": t.duree_ms, "niveau_db": t.niveau_db}


@app.post("/voix/lire")
async def voix_lire(corps: dict) -> Response:
    """Audio de la lecture (Azure MP3 ou Piper WAV) ; 204 si aucun moteur serveur : la page lit avec le navigateur."""
    from app.voix import azure, edge, tts_piper
    from app.voix.lecture import moteur_lecture
    texte, lang = (corps.get("texte") or "")[:3000], corps.get("lang") or "fr"
    moteur = moteur_lecture(lang) if texte else "navigateur"
    if moteur == "edge":
        try:
            return Response(await run_in_threadpool(edge.synthetiser, texte, lang), media_type="audio/mpeg",
                            headers={"X-TTS-Voice": edge.VOIX.get(lang, "")})
        except Exception:  # hors ligne ou service refusé : la voix du navigateur lit la réponse
            # (pas de repli Piper dans le même processus : sur certains PC Windows, Piper plante et ferme le serveur)
            logging.getLogger("dalila.voix").info("edge-tts indisponible : lecture par le navigateur")
            moteur = "navigateur"
    try:
        if moteur == "azure":
            return Response(await run_in_threadpool(azure.synthetiser, texte, lang), media_type="audio/mpeg")
        if moteur == "piper":
            return Response(await run_in_threadpool(tts_piper.synthetiser, texte, lang), media_type="audio/wav")
    except Exception:
        logging.getLogger("dalila.voix").exception("Synthèse vocale")
    return Response(status_code=204)
