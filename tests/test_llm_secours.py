"""Clé Gemini saturée : on bascule tout de suite sur Groq, sans faire attendre le visiteur."""
import time

import httpx

from app import llm
from app.config import get_settings


class _Rep:
    def __init__(self, code, texte="", corps=None):
        self.status_code, self.text, self._corps = code, texte, corps or {}

    def json(self):
        return self._corps


def test_gemini_sature_bascule_sur_groq(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_ordre", ["gemini", "groq"])
    monkeypatch.setattr(s, "gemini_api_key", "cle-gemini")
    monkeypatch.setattr(s, "groq_api_key", "cle-groq")
    llm._epuises.clear()
    llm._groq_pause.clear()
    monkeypatch.setattr(llm, "_gemini_pause_jusqu_a", 0.0)
    appels = []
    monkeypatch.setattr(llm, "_liste_modeles", lambda: ["flash-a", "flash-b"])
    monkeypatch.setattr(llm, "_appel_gemini", lambda m, p, t: appels.append(m) or _Rep(429, "RESOURCE_EXHAUSTED PerDay"))
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: _Rep(200, corps={"choices": [{"message": {"content": "ok groq"}}]}))
    t0 = time.monotonic()
    texte, fournisseur = llm.generer_texte("bonjour", 5)
    assert (texte, fournisseur) == ("ok groq", "groq") and time.monotonic() - t0 < 1
    assert appels == ["flash-a", "flash-b"] and "flash-a" in llm._epuises
    appels.clear()
    assert llm.generer_texte("encore", 5) == ("ok groq", "groq") and appels == []   # Gemini en pause : pas rappelé


def test_aucun_fournisseur_reponse_none(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", None)
    monkeypatch.setattr(s, "groq_api_key", None)
    assert llm.generer_texte("x", 2) == (None, "aucun")


def test_groq_en_panne_ne_leve_pas(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", None)
    monkeypatch.setattr(s, "groq_api_key", "cle-groq")
    llm._groq_pause.clear()

    def panne(*a, **k):
        raise httpx.ConnectError("hors ligne")
    monkeypatch.setattr(llm.httpx, "post", panne)
    assert llm.generer_texte("x", 2) == (None, "aucun")


def test_gemini_lent_mis_en_pause(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "gemini_api_key", "cle-gemini")
    monkeypatch.setattr(s, "groq_api_key", None)
    monkeypatch.setattr(llm, "_gemini_pause_jusqu_a", 0.0)
    llm._epuises.clear()
    appels = []
    monkeypatch.setattr(llm, "_liste_modeles", lambda: ["flash-a", "flash-b", "flash-c"])

    def lent(m, p, t):
        appels.append(m)
        raise httpx.ReadTimeout("lent")
    monkeypatch.setattr(llm, "_appel_gemini", lent)
    assert llm.generer_texte("x", 4) == (None, "aucun") and appels == ["flash-a"]   # un seul essai
    assert llm.generer_texte("y", 4) == (None, "aucun") and appels == ["flash-a"]   # Gemini en pause : aucun appel


def test_groq_essaye_en_premier(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "llm_ordre", ["groq", "gemini"])
    monkeypatch.setattr(s, "gemini_api_key", "cle-gemini")
    monkeypatch.setattr(s, "groq_api_key", "cle-groq")
    llm._groq_pause.clear()
    monkeypatch.setattr(llm, "_appel_gemini", lambda *a: (_ for _ in ()).throw(AssertionError("Gemini appelé")))
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: _Rep(200, corps={"choices": [{"message": {"content": "rapide"}}]}))
    assert llm.generer_texte("x", 4) == ("rapide", "groq")
