"""Préparation de la lecture à voix haute d'une réponse (BF8, BNF7).

La réponse reste toujours disponible en texte ; la lecture en est une version « à dire » :
- balises retirées (boutons non lus, liens et PDF omis), zones lues par leur nom arabe pour une voix arabe ;
- unités en toutes lettres (« DT/m² » -> « dinars le mètre carré », « م² » -> « متر مربع »…) ;
- paragraphes dans une autre langue que la voix (textes officiels restés en français) non lus ;
- mots arabizi restants convertis en lettres arabes ;
- voix demandée par langue (ar-TN pour le tunisien) ; s'il n'en existe pas, lecture en arabe standard, signalée.
"""
import re

from app.config import get_settings
from app.nlp.langue import detecter
from app.voix import arabizi

VOIX_NAVIGATEUR = {"tn": "ar-TN", "dz": "ar-DZ", "ly": "ar-LY", "ar": "ar-SA", "fr": "fr-FR", "en": "en-US",
                   "de": "de-DE", "tr": "tr-TR"}
ARABE = {"ar", "tn", "dz", "ly"}

UNITES = {
    "fr": [("DT/m²", " dinars le mètre carré"), ("m²", " mètres carrés"), ("MDT", " millions de dinars"),
           ("DT", " dinars"), ("km", " kilomètres"), ("%", " pour cent")],
    "en": [("DT/m²", " dinars per square metre"), ("m²", " square metres"), ("MTND", " million dinars"),
           ("TND", " dinars"), ("DT", " dinars"), ("km", " kilometres"), ("%", " percent")],
    "de": [("DT/m²", " Dinar pro Quadratmeter"), ("m²", " Quadratmeter"), ("Mio. TND", " Millionen Dinar"),
           ("TND", " Dinar"), ("DT", " Dinar"), ("km", " Kilometer"), ("%", " Prozent")],
    "tr": [("DT/m²", " dinar metrekare"), ("m²", " metrekare"), ("milyon TND", " milyon dinar"), ("TND", " dinar"),
           ("DT", " dinar"), ("km", " kilometre"), ("%", " yüzde")],
    "ar": [("DT/m²", " دينار للمتر المربع"), ("م²", " متر مربع"), ("m²", " متر مربع"), ("م.د", " مليون دينار"),
           ("MDT", " مليون دينار"), ("DT", " دينار"), ("كلم", " كيلومتر"), ("km", " كيلومتر"), ("%", " بالمائة")],
}
MOT_LOT = {"fr": "lot", "en": "plot", "de": "Grundstück", "tr": "parsel", "ar": "المقسم"}
NOTE_REPLI = {
    "tn": "قراءة بالعربية الفصحى: ما فماش صوت تونسي في المتصفح هذا.",
    "dz": "قراءة بالعربية الفصحى: ما كانش صوت جزائري في هاد المتصفح.",
    "ly": "قراءة بالعربية الفصحى: ما فيش صوت ليبي في المتصفح هذا.",
}


def _famille(lang: str) -> str:
    return "ar" if lang in ARABE else lang


def _zone(m: re.Match, lang: str) -> str:
    if lang in ARABE:
        from app.metier.donnees import referentiel
        z = referentiel().zones.get(int(m.group(1)))
        if z and z.nom_ar:
            return z.nom_ar
    return m.group(2)


def preparer(message: str, lang: str) -> dict:
    fam = _famille(lang)
    t = re.sub(r"\[\[CHOIX:[^\]]*\]\]\n?", "", message)
    t = re.sub(r"\[\[PDF:[^\]]*\]\]\n?", "", t)
    t = re.sub(r"\[\[ZONE:(\d+):([^\]]+)\]\]", lambda m: _zone(m, lang), t)
    t = re.sub(r"\[\[LOT:\d+:(?:Lot\s*)?([^\]]+)\]\]", lambda m: f"{MOT_LOT.get(fam, 'lot')} {m.group(1)}", t)
    t = re.sub(r"https?://\S+|www\.\S+", "", t)
    t = t.replace("**", "").replace("—", ",").replace(" ", "").replace("•", "")
    paragraphes = []
    for p in re.split(r"\n\s*\n", t):
        p = p.strip()
        if not p or re.match(r"^\(?\s*(Source|Quelle|Kaynak|المصدر|El masdar)\b", p):
            continue  # les sources sont citées à l'écrit, pas lues
        lignes = [l for l in p.splitlines() if not re.match(r"^\(?\s*(Source|Quelle|Kaynak|المصدر)\s*:", l.strip())]
        p = "\n".join(lignes).strip()
        if not p:
            continue
        d = detecter(p)
        if fam == "ar" and d.script == "latin" and d.lang == "fr":
            continue  # texte officiel en français : affiché, pas lu par une voix arabe
        if fam in ("en", "de", "tr") and d.lang == "fr" and d.script == "latin":
            continue
        paragraphes.append(p)
    t = "\n".join(paragraphes)
    if fam == "ar":  # noms de zones restés en latin dans une phrase arabe -> nom arabe de la base
        from app.metier.donnees import referentiel
        for z in sorted(referentiel().zones.values(), key=lambda z: -len(z.nom)):
            if z.nom_ar and z.nom in t:
                t = t.replace(z.nom, z.nom_ar)
    for u, dit in UNITES.get(fam, []):
        t = re.sub(rf"(?<=\d)\s*{re.escape(u)}", dit, t)
        t = t.replace(u, dit.strip())
    if fam == "ar" and re.search(r"[A-Za-z]*[235789][A-Za-z]+|[a-z]{3,}", t):
        t = arabizi.convertir(t)
    t = re.sub(r"[ \t]+", " ", re.sub(r"^\s*-\s*", "", t, flags=re.M)).strip()
    t = _resumer(t, lang)
    moteur = moteur_lecture(lang)
    return {"texte": t, "lang": lang, "voix": VOIX_NAVIGATEUR.get(lang, "fr-FR"), "repli": "ar" if lang in ARABE else None,
            "note_repli": NOTE_REPLI.get(lang), "moteur": moteur}


SUITE_ECRAN = {"fr": "La suite est affichée à l'écran.", "en": "The rest is shown on screen.",
               "de": "Der Rest steht auf dem Bildschirm.", "tr": "Devamı ekranda.", "ar": "وبقية التفاصيل على الشاشة.",
               "tn": "والباقي مكتوب على الشاشة.", "dz": "والباقي مكتوب في الشاشة.", "ly": "والباقي مكتوب على الشاشة."}
LONGUEUR_LUE = 380  # environ 25 s de parole : au-delà, on lit l'essentiel et on renvoie à l'écran


def _resumer(t: str, lang: str) -> str:
    """Lit le début (jusqu'à ~380 caractères, coupé en fin de ligne), renvoie à l'écran pour le reste,
    et garde la question finale (« Voulez-vous la liste des pièces ? ») pour que le dialogue continue."""
    if len(t) <= LONGUEUR_LUE:
        return t
    lignes, garde, total = t.splitlines(), [], 0
    for l in lignes:
        if garde and total + len(l) > LONGUEUR_LUE:
            break
        garde.append(l)
        total += len(l)
    question = next((l for l in reversed(lignes) if l.rstrip().endswith(("?", "؟"))), None)
    fin = [SUITE_ECRAN.get(lang, SUITE_ECRAN["fr"])]
    if question and question not in garde:
        fin.append(question)
    return "\n".join(garde + fin)


def moteur_lecture(lang: str) -> str:
    """Azure si configuré, edge-tts si choisi (en ligne), sinon Piper local si une voix existe, sinon le navigateur."""
    s = get_settings()
    from app.voix import azure, edge, tts_piper
    if s.tts_provider == "azure" and azure.disponible():
        return "azure"
    if s.tts_provider == "edge":
        return "edge" if edge.disponible() else "navigateur"  # edge en pause : le navigateur lit (Piper non chargé)
    if s.tts_provider in ("piper", "azure") and tts_piper.disponible(lang):
        return "piper"
    return "navigateur"
