"""Arabizi -> lettres arabes, avant la synthèse vocale (cahier des charges : « l'arabizi doit être converti en
lettres arabes avant la synthèse vocale »).

Les réponses de Dalila n'en ont presque pas besoin : leurs gabarits existent aussi en lettres arabes, et la lecture
utilise cette version. Cette conversion sert aux mots restants (texte libre, question du visiteur relue).
Méthode : dictionnaire des mots fréquents, puis règles (3=ع, 7=ح, 9=ق, 5=خ, 2=ء, ch=ش, gh=غ, kh=خ, ou=و…).
Les voyelles brèves internes ne s'écrivent pas en arabe : elles sont omises. Approximation à faire relire.
"""
import re

DICTIONNAIRE = {
    "el": "ال", "w": "و", "fi": "في", "f": "في", "3la": "على", "3al": "على", "mta3": "متاع", "mte3": "متاع",
    "mte3ek": "متاعك", "mta3ek": "متاعك", "bech": "باش", "bach": "باش", "bash": "باش", "chnowa": "شنوة", "chnoua": "شنوة",
    "wach": "واش", "shen": "شن", "ana": "أنا", "enti": "انتي", "inti": "انتي", "houwa": "هو", "hiya": "هي",
    "famma": "فما", "fama": "فما", "ken": "كان", "kif": "كيف", "kifech": "كيفاش",
    "9addech": "قداش", "ch7al": "شحال", "gaddesh": "قداش", "ya3tik": "يعطيك", "sa7a": "صحة", "y3aychek": "يعيشك",
    "aslema": "عسلامة", "mar7ba": "مرحبا", "t7eb": "تحب", "n7eb": "نحب", "tebi": "تبي", "nebi": "نبي",
    "terrain": "تيران", "zone": "زون", "lot": "لو", "port": "بور", "gare": "قار", "autoroute": "أوتوروت",
    "ma9sem": "مقسم", "ma9asem": "مقاسم", "machrou3": "مشروع", "mashrou3": "مشروع", "wileya": "ولاية",
    "wilaya": "ولاية", "mante9a": "منطقة", "dinar": "دينار", "dt": "دينار", "malyoun": "مليون", "chhar": "شهر",
    "snin": "سنين", "youm": "يوم", "AFI": "الوكالة العقارية الصناعية", "afi": "الوكالة العقارية الصناعية",
}

_DIGRAMMES = [("ch", "ش"), ("sh", "ش"), ("gh", "غ"), ("kh", "خ"), ("th", "ث"), ("dh", "ذ"), ("ou", "و"), ("oo", "و"),
              ("ee", "ي"), ("ii", "ي"), ("aa", "ا")]
_LETTRES = {"b": "ب", "t": "ت", "j": "ج", "d": "د", "r": "ر", "z": "ز", "s": "س", "f": "ف", "k": "ك", "l": "ل",
            "m": "م", "n": "ن", "h": "ه", "w": "و", "y": "ي", "g": "ڨ", "q": "ق", "p": "ب", "v": "ف", "c": "ك",
            "x": "كس", "2": "ء", "3": "ع", "5": "خ", "7": "ح", "8": "غ", "9": "ق", "i": "ي", "o": "و", "u": "و"}
_ARABIZI = re.compile(r"[a-z][235789][a-z]?|^[235789][a-z]|[a-z][235789]$", re.I)


def mot(m: str) -> str:
    bas = m.lower()
    if bas in DICTIONNAIRE:
        return DICTIONNAIRE[bas]
    if bas.isdigit() or not re.search(r"[a-z]", bas):
        return m
    out, i = [], 0
    while i < len(bas):
        for dg, ar in _DIGRAMMES:
            if bas.startswith(dg, i):
                out.append(ar)
                i += len(dg)
                break
        else:
            c = bas[i]
            if c in "ae":  # voyelles brèves : écrites seulement en début (alif) ou « a » en fin de mot
                if i == 0:
                    out.append("ا")
                elif c == "a" and i == len(bas) - 1:
                    out.append("ة" if out and out[-1] in "يت" else "ا")
            elif c in _LETTRES:
                if i == 0 and c in "iou":
                    out.append("ا" + _LETTRES[c] if c == "i" else "او")
                else:
                    out.append(_LETTRES[c])
            i += 1
    return "".join(out)


def est_arabizi(m: str) -> bool:
    return bool(_ARABIZI.search(m)) or m.lower() in DICTIONNAIRE


def convertir(texte: str) -> str:
    """Convertit les mots arabizi d'un texte ; les nombres, la ponctuation et les sigles (AFI, APIA) sont gardés
    sauf ceux du dictionnaire."""
    def rempl(m: re.Match) -> str:
        w = m.group(0)
        if w.isupper() and len(w) > 1 and w not in DICTIONNAIRE:
            return w
        return mot(w) if est_arabizi(w) else w  # les mots français ou anglais (libellés officiels) restent tels quels
    return re.sub(r"[A-Za-z0-9]+", rempl, texte)
