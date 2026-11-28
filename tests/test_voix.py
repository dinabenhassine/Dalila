"""Tests de la phase 3 : voix (BF7, BF8, BF9, BNF3, BNF4, BNF7, BNF8)."""
import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.pipeline import traiter
from app.schemas import ChatRequest
from app.voix import arabizi, lecture, stt

client = TestClient(app)
VOIX = Path(__file__).parent / "voix"


# --- après la reconnaissance ------------------------------------------------------------------------------------------
@pytest.mark.parametrize("brut, attendu", [
    ("je cherche un terrain de trois mille mètres carré s fax", "je cherche un terrain de 3000 mètres carré Sfax"),
    ("deux mille cinq cents mètres à kai rouan", "2500 mètres à Kairouan"),
    ("نحب قطعة أرض ثلاثة آلاف متر في صفاقس", "نحب قطعة أرض 3000 متر في صفاقس"),
    ("un terrain à Sousse", "un terrain à Sousse"),  # « un » reste un article
    ("de 3000 mètres carrés Asfax.", "de 3000 mètres carrés à Sfax"),
    ("un terrain à suffax", "un terrain à Sfax"),
    ("in Esfax.", "in Sfax"),
    ("Ich suche Bauland in S.Fargs.", "Ich suche Bauland in Sfakes"),
    ("Which region gives me the best incentives?", "Which region gives me the best incentives?"),  # pas « Gabes »
])
def test_post_traitement(brut, attendu):
    assert stt.post_traitement(brut) == attendu


def test_arabizi_vers_arabe():
    assert arabizi.convertir("n7eb ma9sem w machrou3") == "نحب مقسم و مشروع"
    assert arabizi.convertir("la pêche") == "la pêche"  # le français reste tel quel


# --- lecture (BF8, BNF7) ------------------------------------------------------------------------------------------------
def test_lecture_sans_balises_et_avec_unites():
    r = traiter(ChatRequest(message="Je cherche un terrain de 3000 m² à Sfax", voix=True))
    l = r.lecture
    assert l["voix"] == "fr-FR" and "[[" not in l["texte"] and "dinars le mètre carré" in l["texte"]
    assert "[[ZONE:" in r.message  # la réponse écrite reste complète


def test_lecture_arabizi_en_lettres_arabes_avec_voix_tunisienne():
    r = traiter(ChatRequest(message="n7eb terrain f Sfax 3000 m", voix=True))
    assert r.script == "arabizi" and r.lecture["voix"] == "ar-TN" and r.lecture["repli"] == "ar"
    assert re.search(r"[؀-ۿ]", r.lecture["texte"]) and "منزل شاكر" in r.lecture["texte"]
    assert r.lecture["note_repli"]  # dialecte sans voix adaptée : lecture en arabe, signalée


def test_sans_voix_pas_de_lecture():
    assert traiter(ChatRequest(message="Bonjour")).lecture is None


def test_textes_officiels_francais_non_lus_par_une_voix_arabe():
    # Fiche traduite (traductions validées) : affichée et lue en arabe, jamais en français.
    r = traiter(ChatRequest(message="ما هي الوثائق المطلوبة لتقديم الطلب؟", voix=True))
    assert "الوثائق المطلوبة" in r.message and "Documents requis" not in r.message
    assert "Documents requis" not in r.lecture["texte"]


# --- API -----------------------------------------------------------------------------------------------------------------
def test_configuration_voix():
    c = client.get("/voix/config").json()
    assert c["voix"]["tn"] == "ar-TN" and set(c["stt"]) == {"tn", "dz", "ly", "ar", "fr", "en", "de", "tr"}


def test_toutes_les_langues_reconnues_sur_le_serveur():
    stt_ = client.get("/voix/config").json()["stt"]
    assert all(m == "whisper" for m in stt_.values()), stt_


def test_dialectes_vers_modele_tunisien_autres_vers_multilingue():
    from app.config import get_settings
    s = get_settings()
    assert set(s.whisper_langues_dialecte) == {"tn", "dz", "ly"}
    assert set(s.whisper_langues) == {"tn", "dz", "ly", "ar", "fr", "en", "de", "tr"}


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_micro_muet_message_clair():
    r = client.post("/voix/transcrire?lang=fr", content=(VOIX / "muet.webm").read_bytes())
    assert r.status_code == 422 and r.json()["detail"].startswith("silence")


def test_audio_invalide_refuse_proprement():
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg absent")
    assert client.post("/voix/transcrire?lang=fr", content=b"ceci n'est pas de l'audio").status_code == 422


@pytest.mark.parametrize("lang, texte", [("fr", "Bonjour"), ("en", "Hello"), ("de", "Guten Tag"), ("tr", "Merhaba"),
                                         ("ar", "مرحبا"), ("tn", "عسلامة"), ("dz", "مرحبا"), ("ly", "مرحبا")])
def test_lecture_par_le_serveur_dans_les_8_langues(lang, texte):  # BF8 : voix Piper locales
    from app.voix import tts_piper
    if not tts_piper.disponible(lang):
        pytest.skip("voix Piper non installée")
    r = client.post("/voix/lire", json={"texte": texte, "lang": lang})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav" and r.content[:4] == b"RIFF"


def test_lecture_texte_vide_repond_204():
    assert client.post("/voix/lire", json={"texte": "", "lang": "fr"}).status_code == 204


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
def test_question_dictee_obtient_la_bonne_zone():  # recette BF7, BNF3
    try:
        r = client.post("/voix/transcrire?lang=fr", content=(VOIX / "fr_terrain_sfax.wav").read_bytes())
    except Exception:
        pytest.skip("modèle de reconnaissance indisponible")
    if r.status_code == 503:
        pytest.skip("modèle de reconnaissance indisponible")
    j = r.json()
    assert r.status_code == 200 and "3000" in j["texte"] and "Sfax" in j["texte"]
    assert j["duree_ms"] < 8000  # cible BNF3 : 4 s en production (8 vCPU) ; marge pour un poste de test
    rep = client.post("/chat", json={"message": j["texte"]}).json()
    zones = {int(z) for z in re.findall(r"\[\[ZONE:(\d+):", rep["message"])}
    assert rep["intention"] == "recherche_terrain" and zones <= {931005, 931006, 931009, 931011} and zones


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg absent")
@pytest.mark.parametrize("fichier, lang, intention", [
    ("fr_terrain_sfax_faible.webm", "fr", "recherche_terrain"),   # micro très faible, format du navigateur
    ("en_plot_port.wav", "en", "recherche_terrain"),
    ("en_incentives.wav", None, "incitations"),                    # langue détectée automatiquement
])
def test_reconnaissance_multilingue(fichier, lang, intention):
    r = client.post("/voix/transcrire" + (f"?lang={lang}" if lang else ""), content=(VOIX / fichier).read_bytes())
    if r.status_code == 503:
        pytest.skip("modèle de reconnaissance indisponible")
    assert r.status_code == 200, r.json()
    assert client.post("/chat", json={"message": r.json()["texte"]}).json()["intention"] == intention


def test_script_de_la_page_sans_erreur_de_syntaxe(tmp_path):
    """Une erreur de syntaxe désactive toute la page (micro compris) : on la détecte avant la démo."""
    import subprocess
    node = shutil.which("node")
    if not node:
        pytest.skip("node absent")
    page = (Path(__file__).parents[1] / "app" / "static" / "index.html").read_text(encoding="utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, script in enumerate(scripts):
        f = tmp_path / f"page{i}.js"
        f.write_text(script, encoding="utf-8")
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
