"""API de la carte interactive React (frontend repris de dalila-afi-master, servi à /app).

Ce module traduit les appels de cette interface vers le backend Dalila : la compréhension, les données et les règles
restent celles de Dalila (pipeline, référentiel AFI, voisinage, étude, demandes) ; rien n'est dupliqué. Seuls les
formats d'entrée et de sortie sont adaptés (ChatResponse → message + action pour la carte, zones en GeoJSON…).
Aucun nom d'entreprise ni de promoteur n'est exposé : pour un lot, seule l'activité est donnée (comme `voisinage`).
"""
from __future__ import annotations

import re
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from pydantic import BaseModel, Field

from app.metier.donnees import GOUVERNORATS, Zone, referentiel
from app.pipeline import traiter
from app.schemas import ChatRequest, Contexte

router = APIRouter()
_SCRIPT = {"arabe": "arabic", "latin": "latin", "arabizi": "arabizi"}
_LANGS = ("tn", "fr", "en", "ar", "dz", "ly", "de", "tr")


# ------------------------------------------------------------------ zones et lots
def _dispo_ids() -> set[int]:
    return {l.id for z in referentiel().zones.values() for l in z.lots_disponibles}


def _zone_resume(z: Zone) -> dict:
    from app.metier import voisinage
    lots = voisinage._lots_par_zone().get(z.id, [])
    return {
        "code_zone": z.id, "name_fr": z.nom, "name_ar": z.nom_ar or None, "gouv_id": z.gouv_id,
        "governorate": z.gouvernorat, "lat": z.lat, "lng": z.lng, "price_m2": z.prix_m2 or 0,
        "is_zdr": z.dev_regional, "available_lots": len(z.lots_disponibles), "total_lots": len(lots),
        "has_kml": any(l.points for l in lots),
        "has_cahier_charges": any("cahier" in (d[0] or "").lower() for d in z.documents),
        "commodities": [{"code": fam, "label_fr": lib or fam, "distance": km, "unit": "km"}
                        for fam, (lib, km) in z.commodites.items()],
    }


@router.get("/api/zones")
def zones(gouv_id: int | None = None, visible_only: bool = True, zdr_only: bool = False, max_price: int | None = None,
          min_available: int | None = None, search: str | None = None) -> list[dict]:
    from app.nlp.normalise import normalise
    res = []
    for z in referentiel().zones.values():
        if gouv_id is not None and z.gouv_id != gouv_id:
            continue
        if zdr_only and not z.dev_regional:
            continue
        if max_price is not None and z.prix_m2 and z.prix_m2 > max_price:
            continue
        if min_available is not None and len(z.lots_disponibles) < min_available:
            continue
        if search and normalise(search) not in normalise(f"{z.nom} {z.nom_ar} {z.gouvernorat}"):
            continue
        res.append(_zone_resume(z))
    return sorted(res, key=lambda x: (x["governorate"], x["name_fr"]))


@router.get("/api/zones/compare")
def comparer(ids: str = "") -> list[dict]:
    cibles = [int(x) for x in re.findall(r"\d+", ids)][:6]
    return [_zone_resume(referentiel().zones[i]) for i in cibles if i in referentiel().zones]


@router.get("/api/zones/{code_zone}")
def zone(code_zone: int) -> dict:
    from app.db import fetch_all
    z = referentiel().zones.get(code_zone)
    if not z:
        raise HTTPException(404, "Zone introuvable")
    services = [{"categorie": r["categorie"], "nom": r["nom"], "lat": r["lat"], "lng": r["lng"],
                 "distance_km": r["distance_km"]}
                for r in fetch_all("SELECT categorie, nom, lat, lng, distance_km FROM zone_services WHERE code_zone = :z "
                                   "ORDER BY distance_km LIMIT 40", z=code_zone)]
    docs = [{"id": i, "type": t, "fichier": f, "nom_original": n} for i, (t, f, n) in enumerate(z.documents, 1)]
    return {**_zone_resume(z), "zone_sup_total": z.surface_totale, "zone_sup_amenager": None,
            "services": services, "documents": docs, "cahier_charges": None}


@router.get("/api/zones/{code_zone}/lots")
def lots(code_zone: int) -> dict:
    from app.metier import voisinage
    z = referentiel().zones.get(code_zone)
    if not z:
        raise HTTPException(404, "Zone introuvable")
    dispo = _dispo_ids()
    features, sans_contour = [], []
    for lc in voisinage._lots_par_zone().get(code_zone, []):
        libre = lc.lot_id in dispo
        props = {"lot_id": lc.lot_id, "lot_num": str(lc.numero), "surface_m2": lc.surface or 0,
                 "status": "available" if libre else "occupied", "is_available": libre,
                 "price_m2": z.prix_m2 or 0,
                 "estimated_price_dt": (z.prix_m2 * lc.surface) if (z.prix_m2 and lc.surface) else None,
                 "neighbor_sector": lc.secteur}  # activité du lot, jamais le nom de l'entreprise
        if lc.points and len(lc.points) >= 3:
            anneau = [[x, y] for (x, y) in lc.points]
            if anneau[0] != anneau[-1]:
                anneau.append(anneau[0])
            features.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [anneau]},
                             "properties": props})
        else:
            sans_contour.append({**props, "fallback_lat": z.lat, "fallback_lng": z.lng})
    return {"type": "FeatureCollection", "features": features, "unmapped_lots": sans_contour}


# ------------------------------------------------------------------ chat
class _Hist(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class _Ctx(BaseModel):
    page: str | None = None
    gouv_id: int | None = None
    zone_id: int | None = None
    lot_id: int | None = None
    favoris: list[int] = Field(default_factory=list)


class CarteChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    history: list[_Hist] = Field(default_factory=list, max_length=60)
    lang: str = "auto"  # « auto » : langue détectée ; un code (fr, en, tn…) : langue choisie dans le menu, imposée
    script: str | None = None  # écriture choisie dans le menu : latin | arabic | arabizi
    session_id: str | None = Field(default=None, max_length=100)
    contexte: _Ctx = Field(default_factory=_Ctx)


def _carte(lot_id: int | None, z: Zone) -> dict:
    from app.metier import voisinage
    lc = voisinage.lot(lot_id) if lot_id else None
    hl = []
    if z.dev_regional and z.groupe:
        hl.append(f"Zone de développement régional (groupe {z.groupe})")
    for fam in ("port", "autoroute", "aeroport"):
        km = z.commodites.get(fam, ("", None))[1]
        if km is not None and km <= 30:
            hl.append(f"{fam.capitalize()} {km:g} km")
    return {"code_zone": z.id, "zone_name": z.nom, "governorate": z.gouvernorat, "price_m2": z.prix_m2 or 0,
            "available_lots": len(z.lots_disponibles), "is_zdr": z.dev_regional,
            "lot_id": lc.lot_id if lc else None, "lot_num": str(lc.numero) if lc else None,
            "surface_m2": lc.surface if lc else None, "highlights": hl[:3]}


def _action(message: str, action: str | None, texte_visiteur: str) -> dict:
    """Action pour la carte, déduite des balises de la réponse (mêmes ids que la base de l'AFI)."""
    from app.metier import voisinage
    vide = {"type": "none", "gouv_id": None, "zone_ids": [], "lot_ids": [], "cards": [], "prefill": None}
    if action == "effacer_historique":
        return {**vide, "type": "clear_history"}
    if action and action.startswith(("ouvrir_demande:", "demande_brouillon:")):
        from app import demandes
        d = demandes.lire(action.split(":", 1)[1])
        if d and d.get("zone_id"):
            return {**vide, "type": "prefill_acquisition", "zone_ids": [d["zone_id"]],
                    "lot_ids": [d["lot_id"]] if d.get("lot_id") else [],
                    "prefill": {"code_zone": d["zone_id"], "lot_ids": [d["lot_id"]] if d.get("lot_id") else [],
                                "project_sector": d.get("secteur"), "estimated_investment": d.get("investissement"),
                                "jobs_planned": d.get("emplois"), "surface_requested": d.get("superficie")}}
    lot_ids = [int(x) for x in re.findall(r"\[\[LOT:(\d+):", message)]
    zone_ids = list(dict.fromkeys(int(x) for x in re.findall(r"\[\[ZONE:(\d+):", message)))
    ref = referentiel()
    if action and action.startswith("ouvrir_lot:"):
        lot_ids = [int(action.split(":")[1])] + lot_ids
    if action and action.startswith("ouvrir_zone:"):
        zone_ids = [int(action.split(":")[1])] + zone_ids
    if lot_ids:
        cartes, zs = [], []
        for lid in dict.fromkeys(lot_ids):
            lc = voisinage.lot(lid)
            if lc and lc.zone_id in ref.zones:
                zs.append(lc.zone_id)
                if len(cartes) < 6:
                    cartes.append(_carte(lid, ref.zones[lc.zone_id]))
        zs = list(dict.fromkeys(zs))
        return {**vide, "type": "highlight_lots", "zone_ids": zs, "lot_ids": list(dict.fromkeys(lot_ids)), "cards": cartes}
    if zone_ids:
        zone_ids = [z for z in zone_ids if z in ref.zones]
        return {**vide, "type": "fly_to_zone" if len(zone_ids) == 1 else "compare_zones", "zone_ids": zone_ids,
                "cards": [_carte(None, ref.zones[z]) for z in zone_ids[:6]]}
    from app.nlp.comprehension import extraire
    gouvs = extraire(texte_visiteur).get("gouvernorats") or []
    if len(gouvs) == 1:
        return {**vide, "type": "fly_to_governorate", "gouv_id": gouvs[0]}
    return vide


@router.post("/carte/chatbot")
async def chatbot(req: CarteChatRequest) -> dict:
    t0 = time.perf_counter()
    ctx = req.contexte
    zone_id = ctx.zone_id
    if not zone_id and ctx.gouv_id:
        zone_id = None  # le gouvernorat seul ne fixe pas de zone : Dalila le reçoit par la question
    demande = ChatRequest(message=req.message, history=[h.model_dump() for h in req.history if h.role in ("user", "assistant")],
                          lang=None, session_id=req.session_id,
                          contexte=Contexte(page=ctx.page, zone_id=zone_id, lot_id=ctx.lot_id, favoris=ctx.favoris),
                          voix=True)
    from app.nlp.langue import Detection
    from app.pipeline import langue_imposee
    jeton = None
    if req.lang in _LANGS:
        if req.lang in ("fr", "en", "de", "tr"):
            ecriture = "latin"
        elif req.lang == "ar":
            ecriture = "arabe"
        else:  # tunisien, algérien, libyen : lettres arabes ou latines (arabizi) selon le choix du menu
            ecriture = "arabizi" if req.script in ("arabizi", "latin") else "arabe"
        jeton = langue_imposee.set(Detection(req.lang, ecriture, 1.0))
    try:
        r = await run_in_threadpool(traiter, demande)
    finally:
        if jeton is not None:
            langue_imposee.reset(jeton)
    texte_lu = (r.lecture or {}).get("texte") or r.message
    return {"message": r.message, "log_id": r.log_id or 0, "source": r.source, "detected_lang": r.lang,
            "script": _SCRIPT.get(r.script, "latin"), "tts_text": texte_lu, "tts_stream_id": None,
            "action": _action(r.message, r.action, req.message),
            "reasoning_trace": [f"Langue : {r.lang} ({r.script})", f"Intention : {r.intention}",
                                f"Source : {r.source}" + (f" ({r.ref})" if r.ref else "")],
            "latency_ms": round((time.perf_counter() - t0) * 1000)}


class _Avis(BaseModel):
    avis: int
    commentaire: str | None = Field(default=None, max_length=500)


@router.post("/carte/chatbot/{log_id}/avis")
def avis(log_id: int, corps: _Avis) -> dict:
    from app import journal
    ok = journal.enregistrer_avis(log_id, corps.avis > 0, corps.commentaire)
    return {"ok": bool(ok), "learning_triggered": corps.avis < 0}


# ------------------------------------------------------------------ voix
@router.post("/api/voice/stt")
async def stt(request: Request, hint_lang: str | None = None) -> dict:
    from app.voix import stt as moteur
    audio = await request.body()
    if not audio:
        raise HTTPException(422, "audio absent")
    if len(audio) > 8 * 1024 * 1024:
        raise HTTPException(413, "audio trop volumineux")
    t0 = time.perf_counter()
    try:
        t = await run_in_threadpool(moteur.transcrire, audio, hint_lang if hint_lang in moteur.LANGUE_WHISPER else None)
    except moteur.AudioInvalide as exc:
        raise HTTPException(422, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(503, "reconnaissance vocale indisponible") from exc
    lang = t.langue if t.langue in _LANGS else (hint_lang or "fr")
    return {"text": t.texte, "detected_lang": lang, "provider": t.moteur, "latency_ms": round((time.perf_counter() - t0) * 1000)}


async def _audio(texte: str, lang: str) -> Response:
    from app.main import voix_lire
    return await voix_lire({"texte": texte[:1500], "lang": lang if lang in _LANGS else "fr"})


class _Tts(BaseModel):
    text: str = Field(max_length=3000)
    lang: str = "fr"
    script: str = "latin"


@router.post("/api/voice/tts")
async def tts(corps: _Tts) -> Response:
    return await _audio(corps.text, corps.lang)


@router.get("/api/voice/tts/stream")
async def tts_flux(text: str = "", lang: str = "fr", script: str = "latin") -> Response:
    r = await _audio(text, lang)
    if r.status_code == 204:
        raise HTTPException(404, "aucune voix serveur")  # l'interface bascule sur POST /api/voice/tts puis le navigateur
    return r


@router.get("/api/voice/tts/stream/{flux_id}")
def tts_flux_id(flux_id: str) -> Response:
    raise HTTPException(404, "flux inconnu")


# ------------------------------------------------------------------ étude de projet (fenêtre de l'interface)
def _etat_etude(e: dict, v: str) -> dict:
    from app import agent, etude
    from app.redaction.textes import M, t
    i = etude.prochaine(e) if e["statut"] == "en_cours" else None
    question = None
    if i is not None:
        q = etude.QUESTIONS[i]
        options = [t(k, v) for k in q.get("choix", [])]
        if q["cle"] == "lieu":
            options = [GOUVERNORATS[g][0] for g in sorted(GOUVERNORATS)] + [t("et_a_egal", v)]
        question = {"step": i + 1, "key": q["cle"], "label": t("et_q_" + q["cle"], v),
                    "input_type": "select" if options else ("number" if q["champ"] in ("surface_m2", "emplois", "budget_dt") else "text"),
                    "options": options or None}
    reco, incitations = [], []
    if e["statut"] == "terminee":
        from app.metier.recommandation import recommander
        r = e["reponses"]
        gouvs = r["gouvernorats"] if isinstance(r.get("gouvernorats"), list) else []
        for x in recommander(r.get("secteur"), gouvs, [], r.get("surface_m2"), r.get("budget_dt"),
                             r.get("commodite") if r.get("commodite") not in (None, "egal") else None):
            reco.append({"code_zone": x.zone.id, "zone_name": x.zone.nom, "governorate": x.zone.gouvernorat,
                         "price_m2": x.zone.prix_m2 or 0, "available_lots": len(x.zone.lots_disponibles),
                         "is_zdr": x.zone.dev_regional, "score": x.note,
                         "reasons": [agent._raison_reco(c, val, v) for c, val in x.raisons]})
    lignes = agent.lignes_etude(e, v)
    return {"id": e["ref"], "session_id": e.get("session_id") or "", "lang": v.split("_")[0], "current_step": (i + 1) if i is not None else 10,
            "total_steps": 10, "status": "completed" if e["statut"] == "terminee" else "in_progress",
            "current_question": question, "answers": {k: val for k, val in lignes},
            "recommendations": reco, "incentives": incitations,
            "next_steps": [], "pdf_url": f"/etude/{e['ref']}.pdf" if e["statut"] == "terminee" else None,
            "created_at": e.get("cree_le")}


class _Debut(BaseModel):
    session_id: str = Field(max_length=100)
    lang: str = "fr"


@router.post("/api/study/start")
def etude_debut(corps: _Debut) -> dict:
    from app import etude
    v = corps.lang if corps.lang in _LANGS else "fr"
    e = etude.commencer(corps.session_id, v)
    return _etat_etude(e, v)


class _Reponse(BaseModel):
    step: int
    answer: str | int | float | list[str]


@router.post("/api/study/{ref}/answer")
def etude_reponse(ref: str, corps: _Reponse) -> dict:
    from app import etude
    e = etude.lire(ref)
    if not e or not e.get("session_id"):
        raise HTTPException(404, "Étude introuvable")
    texte = ", ".join(corps.answer) if isinstance(corps.answer, list) else str(corps.answer)
    traiter(ChatRequest(message=texte[:500] or "Passer", session_id=e["session_id"], lang=e.get("lang", "fr").split("_")[0]
                        if e.get("lang", "fr").split("_")[0] in _LANGS else None))
    e = etude.lire(ref)
    return _etat_etude(e, e.get("lang") or "fr")


@router.get("/api/study/{ref}/pdf")
def etude_pdf(ref: str) -> Response:
    from app.main import etude_pdf as pdf
    return pdf(ref)


# ------------------------------------------------------------------ demande d'acquisition (fenêtre de l'interface)
class _Brouillon(BaseModel):
    session_id: str = Field(max_length=100)
    code_zone: int
    lot_ids: list[int] = Field(default_factory=list, max_length=10)
    zone_name: str | None = None
    promoter_name: str | None = None  # non enregistré : l'identité se saisit dans le formulaire officiel de l'AFI
    project_sector: str | None = Field(default=None, max_length=60)
    estimated_investment: float | None = None
    jobs_planned: int | None = None
    surface_requested: int | None = None


def _brouillon_sortie(d: dict) -> dict:
    z = referentiel().zones.get(d.get("zone_id") or 0)
    return {"id": d["ref"], "session_id": d.get("session_id") or "", "code_zone": d.get("zone_id") or 0,
            "lot_ids": [d["lot_id"]] if d.get("lot_id") else [], "zone_name": z.nom if z else None,
            "promoter_name": None, "project_sector": d.get("secteur"), "estimated_investment": d.get("investissement"),
            "jobs_planned": d.get("emplois"), "surface_requested": d.get("superficie"),
            "status": "confirmed" if d["statut"] in ("confirmee", "transmise") else "draft",
            "confirmed_at": d.get("modifie_le") if d["statut"] != "brouillon" else None, "created_at": d.get("cree_le")}


@router.post("/api/acquisition/draft")
def demande_brouillon(corps: _Brouillon) -> dict:
    from app import demandes
    d = demandes.enregistrer_brouillon(corps.session_id, "fr", {
        "lot_id": corps.lot_ids[0] if corps.lot_ids else None, "zone_id": corps.code_zone,
        "superficie": corps.surface_requested, "secteur": corps.project_sector, "emplois": corps.jobs_planned,
        "investissement": corps.estimated_investment})
    return _brouillon_sortie(d)


class _Confirmation(BaseModel):
    confirmed: bool = True


@router.post("/api/acquisition/{ref}/confirm")
def demande_confirmation(ref: str, corps: _Confirmation) -> dict:
    from app import demandes
    d = demandes.lire(ref)
    if not d:
        raise HTTPException(404, "Demande introuvable")
    if corps.confirmed and d["statut"] == "brouillon":
        d = demandes.confirmer(d["session_id"]) or d
    return _brouillon_sortie(d)
