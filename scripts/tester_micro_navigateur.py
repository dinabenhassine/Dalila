"""Test de bout en bout de la voix dans un vrai navigateur, avec un micro simulé par un fichier audio.

Usage : python scripts/tester_micro_navigateur.py [--url http://localhost:8001] [--navigateur msedge|chrome]

Edge/Chrome remplacent le micro par un fichier WAV (`--use-file-for-fake-audio-capture`) : la page fait exactement
ce qu'elle ferait avec un vrai micro (autorisation, consentement, enregistrement MediaRecorder, arrêt sur silence,
envoi, transcription, réponse, lecture). Le service doit être démarré.
"""
import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

RACINE = Path(__file__).resolve().parents[1]
CAS = [  # fichier, langue de l'interface, ce que la réponse doit contenir, intention attendue
    ("fr_terrain_sfax.wav", "fr", "Sfax", "recherche_terrain"),
    ("fr_situation_fonciere.wav", "fr", "50", "service_afi"),
    ("fr_faible.wav", "fr", "Sfax", "recherche_terrain"),
    ("en_plot_port.wav", "en", "port", "recherche_terrain"),
    ("en_incentives.wav", "", "30", "incitations"),  # langue détectée automatiquement
    ("piper_ar.wav", "ar", "صفاقس", "recherche_terrain"),  # voix de synthèse Piper (arabe)
    ("piper_de.wav", "de", "Sfax", "recherche_terrain"),     # allemand
    ("piper_tr.wav", "tr", "Sfax", "recherche_terrain"),     # turc
    ("piper_tn.wav", "tn", "صفاقس", "recherche_terrain"),    # tunisien (lu avec la voix arabe)
    ("muet.wav", "fr", None, None),                   # micro muet : message clair, rien n'est envoyé
]


def tester(p, navigateur: str, url: str, fichier: str, lang: str, attendu: str | None, intention: str | None) -> dict:
    audio = RACINE / "tests" / "voix" / "micro" / fichier
    b = p.chromium.launch(channel=navigateur, headless=True, args=[
        "--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
        f"--use-file-for-fake-audio-capture={audio}%noloop", "--autoplay-policy=no-user-gesture-required"])
    page = b.new_page()
    erreurs = []
    page.on("console", lambda m: m.type == "error" and erreurs.append(m.text))
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(url)
    if lang:
        page.select_option("#lang", lang)
    page.click("#lecture")  # lecture vocale activée : la réponse doit être lue (son joué par la page)
    t0 = time.time()
    page.click("#micro")
    page.click("#consentement .accepter")
    res = {"fichier": fichier, "lang": lang or "auto", "erreurs_js": erreurs}
    if attendu is None:
        page.wait_for_function("document.getElementById('etat-texte').className === 'alerte'", timeout=20000)
        res["etat"] = page.inner_text("#etat-texte")
        res["ok"] = "aucun son" in res["etat"] and page.locator(".msg.user").count() == 0
    else:
        page.wait_for_selector(".msg.user", timeout=45000)
        page.wait_for_function("document.querySelectorAll('.msg.bot').length >= 2", timeout=45000)
        res["reconnu"] = page.inner_text(".msg.user >> nth=-1")
        rep = page.inner_text(".msg.bot >> nth=-1")
        res["meta"] = rep.splitlines()[-1]
        res["etat"] = page.inner_text("#etat-texte")
        res["ok"] = res["reconnu"].startswith("🎤") and attendu in rep and intention in res["meta"]
        res["ecouter"] = page.locator(".msg.bot >> nth=-1").locator(".relire").count() == 1
        res["duree_s"] = round(time.time() - t0, 1)
        try:  # la lecture a démarré : un audio du serveur joue (ou la voix du navigateur parle)
            page.wait_for_function("(window._audio && window._audio.currentTime > 0.3) || speechSynthesis.speaking",
                                   timeout=20000)
            res["lu"] = page.evaluate("window._audio ? 'serveur ' + window._audio.duration.toFixed(1) + ' s' : 'navigateur'")
        except Exception:
            res["lu"] = "NON"
        res["ok"] = res["ok"] and res["lu"] != "NON"
    b.close()
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://localhost:8001/")
    ap.add_argument("--navigateur", default="msedge")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    ok = 0
    with sync_playwright() as p:
        for cas in CAS:
            try:
                r = tester(p, args.navigateur, args.url, *cas)
            except Exception as exc:
                r = {"fichier": cas[0], "ok": False, "exception": str(exc)[:300]}
            ok += r["ok"]
            print(("OK   " if r["ok"] else "ÉCHEC"), r)
    print(f"\n{ok}/{len(CAS)} cas réussis")
    sys.exit(0 if ok == len(CAS) else 1)


if __name__ == "__main__":
    main()
