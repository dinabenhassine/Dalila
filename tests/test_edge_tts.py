"""edge-tts : voix en ligne ; hors ligne, repli automatique sur Piper puis sur le navigateur."""
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.voix import edge, tts_piper


def test_edge_puis_repli(monkeypatch):
    monkeypatch.setattr(get_settings(), "tts_provider", "edge")
    monkeypatch.setattr(edge, "_pause_jusqu_a", 0.0)
    monkeypatch.setattr(edge, "synthetiser", lambda texte, lang: b"ID3-mp3")
    c = TestClient(app)
    r = c.post("/voix/lire", json={"texte": "Bonjour", "lang": "tn"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.headers["x-tts-voice"] == "ar-TN-ReemNeural"

    def hors_ligne(texte, lang):
        raise OSError("pas de réseau")
    monkeypatch.setattr(edge, "synthetiser", hors_ligne)
    monkeypatch.setattr(tts_piper, "synthetiser", lambda *a: (_ for _ in ()).throw(AssertionError("Piper chargé")))
    assert c.post("/voix/lire", json={"texte": "Bonjour", "lang": "fr"}).status_code == 204   # le navigateur lit, pas Piper
