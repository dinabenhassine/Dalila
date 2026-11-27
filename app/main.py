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
from app.schemas import AvisRequest, ChatRequest, ChatResponse

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Agent Dalila — AFI", version="0.1.0")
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
    if db.ping():
        prechauffer()
    if get_settings().sources_lecture_auto:
        sources.demarrer_lecture_auto()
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


# ------------------------------------------------------------------ back-office : sources (BF15, CU14)
def _admin(jeton: str | None) -> None:
    attendu = get_settings().admin_token
    if not attendu:
        raise HTTPException(503, "Administration désactivée : définir ADMIN_TOKEN dans .env")
    if jeton != attendu:
        raise HTTPException(401, "Jeton d'administration invalide")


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
    from app.voix import azure, tts_piper
    from app.voix.lecture import moteur_lecture
    texte, lang = (corps.get("texte") or "")[:3000], corps.get("lang") or "fr"
    moteur = moteur_lecture(lang) if texte else "navigateur"
    try:
        if moteur == "azure":
            return Response(await run_in_threadpool(azure.synthetiser, texte, lang), media_type="audio/mpeg")
        if moteur == "piper":
            return Response(await run_in_threadpool(tts_piper.synthetiser, texte, lang), media_type="audio/wav")
    except Exception:
        logging.getLogger("dalila.voix").exception("Synthèse vocale")
    return Response(status_code=204)
