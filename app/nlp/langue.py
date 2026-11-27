"""Détection de la langue et de l'écriture (BF1, BF2).

Méthode rapide et explicable (< 1 ms) :
1. Écriture : lettres arabes, arabizi (chiffres 2/3/5/7/9 dans les mots : « n7eb », « 3andi ») ou latin.
2. Arabe et arabizi : marqueurs lexicaux propres au tunisien, à l'algérien, au libyen et à l'arabe standard.
   En l'absence de marqueur, on retient la langue de l'interface si c'est un dialecte, sinon le tunisien
   (langue prioritaire du cahier des charges) pour l'arabizi et l'arabe standard pour les lettres arabes.
3. Latin : mots outils et lettres propres au français, à l'anglais, à l'allemand et au turc.
"""
import re
from dataclasses import dataclass, field

from app.nlp.normalise import ar_ratio, normalise

# Marqueurs dialectaux (formes normalisées : ة -> ه, sans voyelles).
MARQUEURS_AR: dict[str, set[str]] = {
    "tn": {"نحب", "نحبو", "برشا", "شنوه", "شنيه", "شنوا", "اشنوه", "قداش", "بقداش", "متاع", "متاعي", "متاعك", "متاعنا",
           "ياسر", "فما", "فمه", "هوني", "علاش", "زاده", "خاطر", "موش", "ماهوش", "يزي", "عسلامه", "تنجم", "تنجموا", "نجم",
           "نجموا", "توه", "باهي", "تعطيوني", "نحكي", "برشه", "الخدامه"},
    "dz": {"راني", "راك", "راهي", "راه", "واش", "بزاف", "شحال", "تاع", "نتاع", "درك", "دروك", "نحوس", "كاين", "ماكانش",
           "بصح", "هاد", "هادي", "هادو", "خويا", "حنا", "الزونه", "بنكه", "البنكه", "ناخذ", "نديرو", "مليح"},
    "ly": {"نبي", "نبو", "تبي", "شن", "شنو", "هلبا", "عشان", "علشان", "زي", "قاعد", "هكي", "بكم", "نبيك", "كيفن", "تو",
           "مش", "نتواصلوا", "معاهم", "غادي", "شغل"},
    "ar": {"ابحث", "اريد", "هل", "يمكن", "يمكنني", "يمكنكم", "لدي", "التي", "الذي", "ما", "هي", "من", "اجل", "الي", "لكي",
           "ليس", "سوف", "كيف", "كم", "ماهي", "مني", "ان", "عن", "منح"},
}
# Mots dialectaux communs aux trois dialectes (absents de l'arabe standard, qui dit « لدي », « هناك »…).
PAN_DIALECTE = {"عندي", "عندك", "عندنا", "ماعنديش", "باش", "كيفاش", "فما", "نجم", "تقدروا", "توا", "برا", "ياخي"}

# Poids : les marqueurs de l'arabe standard sont faibles (ils apparaissent aussi en dialecte).
POIDS_AR = {"tn": 1.0, "dz": 1.0, "ly": 1.0, "ar": 0.4}

MARQUEURS_ARABIZI: dict[str, set[str]] = {
    "tn": {"n7eb", "nheb", "n7ebb", "n7abb", "barcha", "barsha", "chnowa", "chnoua", "chnia", "chnya", "9addech", "9adech",
           "bkadech", "tawa", "taw", "mte3", "mte3i", "mta3", "mta3i", "bech", "kifech", "kifeh", "yesser", "fama", "famma",
           "3lech", "mouch", "moch", "zeda", "5atr", "khatr", "aslema", "tnajem", "tnajmou", "nejem", "nnajem", "ta3tiwni",
           "chhedet", "tetkallef", "wadh3iya", "bel", "lel", "3al", "khaddema", "khedma", "nitassel", "a9reb"},
    "dz": {"rani", "rak", "rahi", "wach", "wesh", "bezzaf", "bzaf", "ch7al", "chhal", "ta3", "ntaa", "nta3", "derk", "drok",
           "n7aws", "n7awes", "kayen", "makach", "bessah", "bsah", "hadi", "hadou", "khouya", "nedi", "n9der", "t9edrou",
           "kifach", "nconnecti", "tswa", "chahadet", "khedamin", "tlbat", "li", "la", "le"},
    "ly": {"nebi", "nabi", "nbi", "tebi", "shen", "shin", "shino", "halba", "3shan", "3ashan", "zay", "hakki", "gaddesh",
           "tegdro", "tegder", "bkam", "3agariya", "chahadat", "masraf", "sulfa", "shoghol", "noumrou", "m3ahom", "kif",
           "nitwasal", "a9rab", "mante9a", "metr"},
}

STOPWORDS: dict[str, set[str]] = {
    "fr": {"le", "la", "les", "de", "des", "du", "un", "une", "et", "est", "je", "j", "pour", "dans", "sur", "avec", "quel",
           "quelle", "quels", "quelles", "comment", "combien", "vous", "mon", "ma", "mes", "qui", "que", "pas", "au", "aux",
           "a", "cherche", "ai", "plus", "proche", "pouvez", "me", "moi", "faut", "il", "zone", "terrain", "prix", "coute"},
    "en": {"the", "a", "an", "of", "to", "in", "for", "is", "are", "i", "m", "my", "what", "which", "how", "can", "you",
           "do", "does", "with", "near", "and", "looking", "have", "much", "closest", "me", "issue", "it", "need", "want"},
    "de": {"der", "die", "das", "ein", "eine", "einen", "ich", "ist", "und", "fur", "mit", "nach", "wie", "welche",
           "welcher", "kann", "von", "zu", "im", "am", "mein", "meine", "meinen", "suche", "habe", "viel", "kostet",
           "liegt", "einem", "uber", "sie", "konnen", "mir"},
    "tr": {"bir", "ve", "icin", "mi", "mu", "ne", "nasil", "bu", "ile", "cok", "en", "hangi", "var", "misiniz", "ariyorum",
           "kadar", "benden", "istiyor", "gecebilirim", "yakin", "projem", "verebilir", "arsasi", "ta", "te", "da", "de",
           "nedir", "nerede", "kac", "yok", "fiyati", "fiyat", "bolgesi", "bolgesinde", "bolgede", "arsa", "sanayi",
           "nasil", "hangisi", "lazim", "olarak", "gerekli", "belgeler", "teşvik", "tesvik", "yatirim", "musait"},
}
# Mots latins qui existent aussi en français/anglais : ils départagent les dialectes mais ne prouvent pas l'arabizi.
_MARQUEURS_FAIBLES = {"la", "le", "li", "kif", "bel", "lel", "metr", "taw", "rak", "had", "zay", "nabi", "shin"}
_ARABIZI_TOKEN = re.compile(r"[a-z][235679][a-z]|^[235679][a-z]{2,}|[a-z]{2,}[3579]$")
_TR_CHARS = re.compile(r"[ğışİĞŞı]")
_TR_SUFFIXE = re.compile(r"\w['’](?:in|ın|nin|nın|un|ün|nun|de|da|te|ta|den|dan|ten|tan|e|a|ye|ya|i|ı|yi|yı)\b")
_DE_CHARS = re.compile(r"[ßäÄ]")
_FR_CHARS = re.compile(r"[éèêàùâîôûœ]")


@dataclass
class Detection:
    lang: str
    script: str  # arabe | arabizi | latin
    confiance: float
    scores: dict[str, float] = field(default_factory=dict)


def _meilleur(scores: dict[str, float], defaut: str, priorite: list[str]) -> tuple[str, float]:
    total = sum(scores.values())
    if total == 0:
        return defaut, 0.3
    top = max(scores.values())
    gagnants = [k for k, v in scores.items() if v == top]
    for p in priorite:
        if p in gagnants:
            return p, top / total
    return gagnants[0], top / total


def detecter(texte: str, indice: str | None = None) -> Detection:
    """Détecte la langue du message. `indice` est la langue de l'interface (champ lang), utilisée en cas de doute."""
    norm = normalise(texte)
    tokens = norm.split()
    dialectes = ("tn", "dz", "ly")

    if ar_ratio(texte) >= 0.5:
        scores = {k: sum(POIDS_AR[k] for t in tokens if t in v or (t[:1] in "وفبل" and t[1:] in v))
                  for k, v in MARQUEURS_AR.items()}
        dialecte_max = max(scores[d] for d in dialectes)
        if dialecte_max == 0:
            pan = any(t in PAN_DIALECTE for t in tokens)
            lang = indice if indice in dialectes else ("tn" if pan else "ar")
            return Detection(lang, "arabe", 0.5 if pan or indice else 0.6, scores)
        lang, conf = _meilleur({d: scores[d] for d in dialectes}, "tn", [indice or "", "tn", "dz", "ly"])
        return Detection(lang, "arabe", conf, scores)

    arabizi_tokens = [t for t in tokens if _ARABIZI_TOKEN.search(t)]
    scores_az = {k: float(sum(1 for t in tokens if t in v)) for k, v in MARQUEURS_ARABIZI.items()}
    marqueurs_forts = sum(1 for t in tokens if t not in _MARQUEURS_FAIBLES and any(t in v for v in MARQUEURS_ARABIZI.values()))
    stop_fr_en = sum(1 for t in tokens if t in STOPWORDS["fr"] | STOPWORDS["en"])
    if arabizi_tokens or (marqueurs_forts and stop_fr_en < len(tokens) / 2):
        defaut = indice if indice in dialectes else "tn"
        lang, conf = _meilleur(scores_az, defaut, [indice or "", "tn", "dz", "ly"])
        return Detection(lang, "arabizi", conf, scores_az)

    scores = {k: float(sum(1 for t in tokens if t in v)) for k, v in STOPWORDS.items()}
    if _TR_CHARS.search(texte):
        scores["tr"] += 3
    if _TR_SUFFIXE.search(texte):  # « Sfax'ta », « AFI'nin », « Kasserine'de » : suffixe turc après un nom propre
        scores["tr"] += 2.5
    if _DE_CHARS.search(texte):  # « ö » et « ü » existent en allemand et en turc : non discriminants
        scores["de"] += 1.5
    if _FR_CHARS.search(texte):
        scores["fr"] += 1.5
    defaut = indice if indice in ("fr", "en", "de", "tr") else "fr"
    lang, conf = _meilleur(scores, defaut, [indice or "", "fr", "en", "de", "tr"])
    return Detection(lang, "latin", conf, scores)
