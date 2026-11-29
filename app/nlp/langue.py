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

from app.nlp.normalise import AR_LETTERS, ar_ratio, normalise

# Marqueurs dialectaux (formes normalisées : ة -> ه, sans voyelles).
MARQUEURS_AR: dict[str, set[str]] = {
    "tn": {"نحب", "نحبو", "برشا", "شنو", "اللي", "شنوه", "شنيه", "شنوا", "اشنوه", "قداش", "بقداش", "متاع", "متاعي", "متاعك", "متاعنا",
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
    "tn": {"nhb", "salem", "slm", "mestir", "3aslema", "3asslema", "aslema", "fhemtech", "mafhemtech", "fhemtch", "fhemt", "3awedli", "fasarli", "fassarli", "wadhahli", "lakhasli", "n7eb", "nheb", "n7ebb", "n7abb", "barcha", "barsha", "chnowa", "chnoua", "chnia", "chnya", "9addech", "9adech",
           "bkadech", "tawa", "taw", "mte3", "mte3i", "mta3", "mta3i", "bech", "kifech", "kifeh", "yesser", "fama", "famma",
           "3lech", "mouch", "moch", "zeda", "5atr", "khatr", "aslema", "tnajem", "tnajmou", "nejem", "nnajem", "ta3tiwni",
           "chhedet", "tetkallef", "wadh3iya", "bel", "lel", "3al", "khaddema", "khedma", "nitassel", "a9reb", "enti",
           "inti", "ena", "na3ref"},
    "dz": {"rani", "rak", "rahi", "wach", "wesh", "bezzaf", "bzaf", "ch7al", "chhal", "ta3", "ntaa", "nta3", "derk", "drok",
           "n7aws", "n7awes", "kayen", "makach", "bessah", "bsah", "hadi", "hadou", "khouya", "nedi", "n9der", "t9edrou",
           "kifach", "nconnecti", "bghit", "bghina", "7ab", "moul", "ta3ek", "ta3i", "ta3kom", "fhamtch", "ma fhamtch", "ghedwa", "ntwasel", "werili", "tswa", "chahadet", "khedamin", "tlbat", "li", "la", "le"},
    "ly": {"nebi", "nabi", "nbi", "tebi", "shen", "shin", "shino", "halba", "3shan", "3ashan", "zay", "hakki", "gaddesh",
           "tegdro", "tegder", "mta3", "shkoun", "akhbarek", "mol", "fhimtish", "ikhtasarli", "3idli", "imsa7", "ta3limat", "bi", "7alek", "bkam", "3agariya", "chahadat", "masraf", "sulfa", "shoghol", "noumrou", "m3ahom", "kif",
           "nitwasal", "a9rab", "mante9a", "metr"},
}

STOPWORDS: dict[str, set[str]] = {
    "fr": {"bjr", "bsr", "slt", "coucou", "cc", "le", "la", "les", "de", "des", "du", "un", "une", "et", "est", "je", "j", "pour", "dans", "sur", "avec", "quel",
           "quelle", "quels", "quelles", "comment", "combien", "vous", "mon", "ma", "mes", "qui", "que", "pas", "au", "aux",
           "a", "cherche", "ai", "plus", "proche", "pouvez", "me", "moi", "faut", "il", "zone", "terrain", "prix", "coute"},
    "en": {"hello", "hi", "hey", "thanks", "thank", "please", "morning", "evening", "good",
           "the", "a", "an", "of", "to", "in", "for", "is", "are", "i", "m", "my", "what", "which", "how", "can", "you",
           "do", "does", "with", "near", "and", "looking", "have", "much", "closest", "me", "issue", "it", "need", "want"},
    "de": {"in", "der", "die", "das", "ein", "eine", "einen", "ich", "ist", "und", "fur", "mit", "nach", "wie", "welche",
           "welcher", "kann", "von", "zu", "im", "am", "mein", "meine", "meinen", "suche", "habe", "viel", "kostet",
           "liegt", "einem", "uber", "sie", "konnen", "mir", "gibt", "es", "sind", "des", "dem", "den", "bei", "nahe",
           "hallo", "danke", "grundstuck", "grundstucke", "freie", "mochte", "gibt es", "welches", "wo", "bitte", "auch"},
    "tr": {"gunaydin", "selamlar", "aksamlar", "bir", "ve", "icin", "mi", "mu", "ne", "nasil", "bu", "ile", "cok", "en", "hangi", "var", "misiniz", "ariyorum",
           "kadar", "benden", "istiyor", "gecebilirim", "yakin", "projem", "verebilir", "arsasi", "ta", "te", "da", "de",
           "nedir", "nerede", "kac", "yok", "merhaba", "selam", "tesekkur", "tesekkurler", "ederim", "sagol",
           "hangileri", "nelerdir", "gerekiyor", "istiyorum", "lazim", "bulabilir", "miyim", "satilik", "arazi", "fiyati", "fiyat", "bolgesi", "bolgesinde", "bolgede", "arsa", "sanayi",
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


def _arabe(tokens: list[str], indice: str | None) -> Detection:
    dialectes = ("tn", "dz", "ly")
    scores = {k: sum(POIDS_AR[k] for t in tokens if t in v or (t[:1] in "وفبل" and t[1:] in v))
              for k, v in MARQUEURS_AR.items()}
    if max(scores[d] for d in dialectes) == 0:
        pan = any(t in PAN_DIALECTE for t in tokens)
        lang = indice if indice in dialectes else ("tn" if pan else "ar")
        return Detection(lang, "arabe", 0.5 if pan or indice else 0.6, scores)
    lang, conf = _meilleur({d: scores[d] for d in dialectes}, "tn", [indice or "", "tn", "dz", "ly"])
    return Detection(lang, "arabe", conf, scores)


def _arabizi(tokens: list[str], indice: str | None) -> Detection:
    dialectes = ("tn", "dz", "ly")
    scores_az = {k: float(sum(1 for t in tokens if t in v)) for k, v in MARQUEURS_ARABIZI.items()}
    lang, conf = _meilleur(scores_az, indice if indice in dialectes else "tn", [indice or "", "tn", "dz", "ly"])
    return Detection(lang, "arabizi", conf, scores_az)


def _latin(texte: str, tokens: list[str], indice: str | None) -> Detection:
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


# Petits mots du dialecte écrit en lettres latines (articles, prépositions) : ils comptent pour l'arabizi dans le
# décompte des mots, même s'ils ne suffisent pas seuls à prouver l'arabizi (« el etapes », « fi Sfax »).
_PETITS_MOTS_ARABIZI = {"el", "fel", "fil", "wel", "mel", "men", "fi", "w", "ya", "3la", "3al", "lel", "bel", "elli", "illi",
                        "ama", "walla", "wala", "zeda", "kif", "taw", "tawa", "brabi", "chwaya", "barcha", "bach", "bech",
                        "menni", "minni", "hiya", "houa", "howa", "houma", "homa", "hedha", "hedhi", "hadi", "hada", "ana",
                        "enti", "inti", "nta", "nti", "kima", "ki", "ila", "ken", "kan", "fama", "famma", "chnowa", "wach"}
# Mots latins courants qui prouvent une langue latine (en plus des listes STOPWORDS) : salutations, verbes fréquents.
_LATIN_SURS = {"bonjour", "salut", "merci", "bonsoir", "acheter", "veux", "voudrais", "besoin", "hello", "thanks", "thank",
               "please", "buy", "hi", "danke", "bitte", "guten", "tag", "merhaba", "lutfen", "tesekkurler"}


def _est_arabizi(t: str) -> bool:
    return bool(_ARABIZI_TOKEN.search(t)) or t in _PETITS_MOTS_ARABIZI or (
        t not in _MARQUEURS_FAIBLES and any(t in v for v in MARQUEURS_ARABIZI.values()))


def votes_par_famille(tokens: list[str], texte: str = "") -> dict[str, int]:
    """Nombre de mots par famille d'écriture : lettres arabes, arabizi, langues latines (fr/en/de/tr).

    Les noms de lieux, les sigles et les nombres ne comptent pas (ils s'écrivent pareil partout). Un mot latin compte
    pour une langue latine s'il est reconnu (mot courant de fr/en/de/tr, accent français) ; un mot inconnu (« tlbat »,
    « projet », « acheter »…) peut être de l'arabizi sans chiffre : il ne compte que si le message n'a aucun arabizi.
    """
    from app.nlp.lexique import GOUV_FORMES  # import local : lexique.py importe langue.py dans ses fonctions

    neutres = {normalise(f) for formes in GOUV_FORMES.values() for f in formes} | {"afi", "apii", "anpe", "tia", "dt", "m2",
                                                                                  "km", "ha", "ok", "lot"}
    accentues = {normalise(w) for w in re.findall(r"\w+", texte.lower()) if _FR_CHARS.search(w)}
    connus = set().union(*STOPWORDS.values()) | _LATIN_SURS
    v = {"arabe": 0, "arabizi": 0, "latin": 0}
    inconnus = 0
    for i, t in enumerate(tokens):
        if t in neutres or t.replace(".", "").isdigit() or len(t) < 2:
            continue
        if t == "ma" and i + 1 < len(tokens) and tokens[i + 1].endswith("ch") and _est_arabizi(tokens[i + 1]):
            v["arabizi"] += 1  # négation tunisienne « ma …ch » (« ma fhemtech »), pas le « ma » français
            continue
        if AR_LETTERS.search(t):
            v["arabe"] += 1
        elif _est_arabizi(t):
            v["arabizi"] += 1
        elif t in connus or t in accentues:
            v["latin"] += 1
        else:
            inconnus += 1
    if not v["arabizi"]:
        v["latin"] += inconnus  # arabe + latin seulement : tout mot latin est du latin
    return v


def detecter(texte: str, indice: str | None = None) -> Detection:
    """Détecte la langue du message. `indice` est la langue de l'interface (champ lang), utilisée en cas de doute.

    Message mélangé (« bonjour, شنوة الوثائق المطلوبة pour acheter un lot ? », « salut ena n7eb les étapes ») :
    la réponse part dans la famille qui a le plus de mots (lettres arabes, arabizi ou langue latine) ; puis, dans
    cette famille, dans la langue qui a le plus de mots (fr/en/de/tr, ou le dialecte).
    """
    norm = normalise(texte)
    tokens = norm.split()

    votes = votes_par_famille(tokens, texte)
    familles = [f for f, n in votes.items() if n]
    if len(familles) >= 2:
        top = max(votes.values())
        gagnantes = [f for f, n in votes.items() if n == top]
        if len(gagnantes) == 1:
            if gagnantes[0] == "arabe":
                return _arabe([t for t in tokens if AR_LETTERS.search(t)], indice)
            if gagnantes[0] == "arabizi":
                return _arabizi(tokens, indice)
            return _latin(texte, [t for t in tokens if not AR_LETTERS.search(t)], indice)
        # Égalité : on garde les règles ci-dessous (l'arabe et l'arabizi l'emportent, plus rares par hasard).

    if ar_ratio(texte) >= 0.5 or (votes["arabe"] and votes["arabe"] >= votes["latin"] + votes["arabizi"]):
        return _arabe(tokens, indice)
    if votes["arabe"] and votes["arabe"] == max(votes.values()):
        return _arabe([t for t in tokens if AR_LETTERS.search(t)], indice)

    arabizi_tokens = [t for t in tokens if _ARABIZI_TOKEN.search(t)]
    marqueurs_forts = sum(1 for t in tokens if t not in _MARQUEURS_FAIBLES and any(t in v for v in MARQUEURS_ARABIZI.values()))
    stop_fr_en = sum(1 for t in tokens if t in STOPWORDS["fr"] | STOPWORDS["en"])
    if arabizi_tokens or (marqueurs_forts and (stop_fr_en < len(tokens) / 2 or (votes["arabizi"] and not votes["latin"]))):
        return _arabizi(tokens, indice)
    return _latin(texte, tokens, indice)
