"""Sécurité du service HTTP (phase 6 — §VI.4 à §VI.7, BNF9).

- Limitation de débit par adresse IP (fenêtre glissante, en mémoire) : /chat, /reclamation, /avis, /voix/*, /admin/*.
  Derrière Nginx, lancer uvicorn avec --proxy-headers --forwarded-allow-ips=127.0.0.1 : l'adresse vue est celle du
  visiteur, pas celle du proxy.
- Back-office : jeton comparé en temps constant ; jeton trop court refusé ; adresse bloquée 15 min après 10 échecs.
- En-têtes de sécurité sur toutes les réponses ; politique de contenu (CSP) sur les pages HTML ; HSTS en HTTPS.
"""
from __future__ import annotations

import hmac
import threading
from contextvars import ContextVar
import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from app.config import get_settings

_verrou = threading.Lock()
_fenetres: dict[tuple[str, str], deque] = defaultdict(deque)
_echecs_admin: dict[str, deque] = defaultdict(deque)
JETON_MIN = 12
ip_courante: ContextVar[str] = ContextVar("ip_courante", default="inconnue")  # posée par le middleware


def _groupe(chemin: str) -> str | None:
    if chemin.startswith(("/voix/transcrire", "/voix/lire", "/api/voice/")):
        return "voix"
    if chemin in ("/chat", "/reclamation", "/avis", "/carte/chatbot") or chemin.startswith(
            ("/carte/chatbot/", "/api/study/", "/api/acquisition/")):
        return "chat"
    if chemin.startswith("/admin/"):
        return "admin"
    return None


def _limite(groupe: str) -> int:
    s = get_settings()
    return {"chat": s.debit_chat_par_minute, "voix": s.debit_voix_par_minute, "admin": s.debit_admin_par_minute}[groupe]


def ip(request: Request) -> str:
    return request.client.host if request.client else "inconnue"


def autoriser(cle_ip: str, groupe: str, maintenant: float | None = None) -> bool:
    """Fenêtre glissante d'une minute : True si la requête passe."""
    t = maintenant if maintenant is not None else time.monotonic()
    with _verrou:
        f = _fenetres[(cle_ip, groupe)]
        while f and t - f[0] > 60:
            f.popleft()
        if len(f) >= _limite(groupe):
            return False
        f.append(t)
        return True


def reinitialiser() -> None:
    with _verrou:
        _fenetres.clear()
        _echecs_admin.clear()


def verifier_admin(jeton: str | None, cle_ip: str | None = None, role: str = "agent") -> str:
    """Droits d'accès : ADMIN_TOKEN donne tout ; AGENT_TOKEN (facultatif) donne la supervision à l'agent de l'AFI
    (journal, apprentissage, connaissances, besoins, réclamations, demandes) mais pas les paramètres de l'agent."""
    cle_ip = cle_ip or ip_courante.get()
    agent = get_settings().agent_token or ""
    if role == "agent" and jeton and len(agent) >= JETON_MIN and hmac.compare_digest(jeton.encode(), agent.encode()):
        return "agent"
    attendu = get_settings().admin_token or ""
    if not attendu:
        raise HTTPException(503, "Administration désactivée : définir ADMIN_TOKEN dans .env")
    if len(attendu) < JETON_MIN:
        raise HTTPException(503, f"ADMIN_TOKEN trop court : au moins {JETON_MIN} caractères")
    t = time.monotonic()
    with _verrou:
        echecs = _echecs_admin[cle_ip]
        while echecs and t - echecs[0] > 900:
            echecs.popleft()
        if len(echecs) >= 10:
            raise HTTPException(429, "Trop d'essais de jeton : réessayez dans 15 minutes")
    if not jeton or not hmac.compare_digest(jeton.encode(), attendu.encode()):
        with _verrou:
            _echecs_admin[cle_ip].append(t)
        raise HTTPException(401, "Jeton d'administration invalide")
    return "admin"


def _csp(chemin: str = "/") -> str:
    cadres = " ".join(o for o in get_settings().cors_origins if o.startswith("http"))
    carte = chemin.startswith("/app")  # interface React : fond de carte Esri et polices Google
    images = "'self' data: blob:" + (" https://server.arcgisonline.com" if carte else "")
    styles = "'self' 'unsafe-inline'" + (" https://fonts.googleapis.com" if carte else "")
    polices = "'self'" + (" https://fonts.gstatic.com" if carte else "")
    return (f"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src {styles}; font-src {polices}; "
            f"img-src {images}; media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
            f"form-action 'self'; frame-ancestors 'self' {cadres}".strip())


class Securite(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        ip_courante.set(ip(request))
        groupe = _groupe(request.url.path)
        if groupe and request.method != "OPTIONS" and not autoriser(ip(request), groupe):
            reponse = JSONResponse({"detail": "Trop de requêtes : patientez une minute."}, status_code=429,
                                   headers={"Retry-After": "60"})
        else:
            reponse = await call_next(request)
        h = reponse.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "microphone=(self), camera=(), geolocation=()")
        h.setdefault("Cross-Origin-Opener-Policy", "same-origin")
        if (h.get("content-type") or "").startswith("text/html"):
            h.setdefault("Content-Security-Policy", _csp(request.url.path))
        if request.url.scheme == "https" or request.headers.get("x-forwarded-proto") == "https":
            h.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
        if request.url.path.startswith("/admin"):
            h["Cache-Control"] = "no-store"
        return reponse
