"""Nombres dits en toutes lettres et noms de villes mal entendus (repris et étendu de dalila-afi-master).

Utile à l'écrit (« deux mille mètres carrés ») et surtout après la reconnaissance vocale, qui écrit souvent les
nombres en lettres ou déforme les noms (« جابس » pour قابس, « في سوس » pour سوسة, « sfaks » pour Sfax).
Tout se fait par règles, en local.
"""
import re

_UNITES = {
    # français
    "zero": 0, "un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8,
    "neuf": 9, "dix": 10, "onze": 11, "douze": 12, "treize": 13, "quatorze": 14, "quinze": 15, "seize": 16,
    "vingt": 20, "trente": 30, "quarante": 40, "cinquante": 50, "soixante": 60, "cent": 100, "cents": 100,
    # anglais
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "hundred": 100,
    # derja en lettres latines
    "wa7ed": 1, "zouz": 2, "zwouz": 2, "tletha": 3, "tlatha": 3, "arb3a": 4, "arba3a": 4, "khamsa": 5, "5amsa": 5,
    "setta": 6, "sab3a": 7, "tmenya": 8, "tes3a": 9, "3achra": 10, "mya": 100, "miya": 100,
}
_MULT = {"mille": 1000, "thousand": 1000, "million": 1_000_000, "millions": 1_000_000, "alef": 1000, "alf": 1000,
         "elf": 1000, "alaf": 1000, "eleph": 1000, "malyoun": 1_000_000, "melyoun": 1_000_000}
_SEULS_INTERDITS = {"un", "une", "one", "six", "sept", "neuf", "cent", "million", "millions", "malyoun", "melyoun", "thousand"}  # « un terrain », « neuf lots » restent des mots

_AR_NOMBRES = {"واحد": 1, "زوز": 2, "اثنين": 2, "إثنين": 2, "ثلاثة": 3, "ثلاثه": 3, "ثلاث": 3, "تلاثة": 3,
               "أربعة": 4, "اربعة": 4, "اربعه": 4, "خمسة": 5, "خمسه": 5, "ستة": 6, "سته": 6, "سبعة": 7,
               "ثمانية": 8, "تسعة": 9, "عشرة": 10, "عشره": 10}
_AR_MILLE = {"آلاف": 1000, "الاف": 1000, "ألاف": 1000, "ألف": 1000, "الف": 1000, "آلف": 1000,
             "مليون": 1_000_000, "ملايين": 1_000_000, "ملاين": 1_000_000}
_AR_DUELS = {"ألفين": 2000, "الفين": 2000, "مليونين": 2_000_000}

_CORRECTIONS = (
    (re.compile(r"(?<!\w)(?:جابس|ڨابس|غابس)(?!\w)"), "قابس"),
    (re.compile(r"(?<!\w)(في|ب|ل|على|عن|من)\s+سوس(?!\w)"), r"\1 سوسة"),
    (re.compile(r"(?<!\w)صفاقص(?!\w)"), "صفاقس"),
    (re.compile(r"(?<!\w)(?:ڨفصة|جفصة)(?!\w)"), "قفصة"),
    (re.compile(r"(?<!\w)(?:ڨبلي|جبلي)(?!\w)"), "قبلي"),
    (re.compile(r"(?<!\w)ڨيروان(?!\w)"), "القيروان"),
    (re.compile(r"(?<!\w)ڨصرين(?!\w)"), "القصرين"),
    (re.compile(r"(?<!\w)نجري\s+(?:أرض|ارض|قطعة)(?!\w)"), "نشري أرض"),
    (re.compile(r"(?<!\w)(?:سناعية|سنعية|سناعين)(?!\w)"), "صناعية"),
    (re.compile(r"\bins\s+fax\b", re.I), "in Sfax"),
    (re.compile(r"\b(?:sphax|sfaxe)\b", re.I), "Sfax"),
    (re.compile(r"(?<=\s)(à|a|in|fi|f)\s+sous(?=\s|$|[?.,!])", re.I), r"\1 Sousse"),
)


def _latins(texte: str) -> str:
    mots = texte.split(" ")
    sortie, i = [], 0
    while i < len(mots):
        j, total, courant, vu = i, 0, 0, False
        while j < len(mots):
            propre = mots[j].lower().strip(",.?!;:").replace("-", " ")
            parties = propre.split()
            if parties and propre not in ("et", "and") and all(p in _UNITES or p in _MULT or p in ("et", "and") for p in parties):
                for p in parties:
                    if p in _UNITES:
                        v = _UNITES[p]
                        courant = courant * v if v == 100 and courant else courant + v
                    elif p in _MULT:
                        total += (courant or 1) * _MULT[p]
                        courant = 0
                vu = True
                j += 1
            else:
                break
        if vu and not (j - i == 1 and mots[i].lower().strip(",.?!;:") in _SEULS_INTERDITS):
            n = total + courant
            # « deux millions » reste « 2 millions » : l'unité est lue par l'extraction du budget
            sortie.append(f"{n // 1_000_000} millions" if n >= 1_000_000 and n % 1_000_000 == 0 else str(n))
            i = j
        else:
            sortie.append(mots[i])
            i += 1
    return " ".join(sortie)


def _arabes(texte: str) -> str:
    for mot, n in _AR_DUELS.items():
        texte = re.sub(rf"(?<!\w){mot}(?!\w)", str(n), texte)
    unites = "|".join(map(re.escape, sorted(_AR_NOMBRES, key=len, reverse=True)))
    milles = "|".join(map(re.escape, sorted(_AR_MILLE, key=len, reverse=True)))

    def remplacer(m: re.Match) -> str:
        n = _AR_NOMBRES.get(m.group(2), 1) if m.group(2) else (int(m.group(1)) if m.group(1) else 1)
        return str(n * _AR_MILLE[m.group(3)])
    return re.sub(rf"(?:(\d+)\s*|({unites})\s+)?({milles})(?!\w)", remplacer, texte)


def convertir(texte: str) -> str:
    """« deux mille cinq cents m2 » → « 2500 m2 » ; « ثلاثة آلاف متر » → « 3000 متر » ; « في جابس » → « في قابس »."""
    if not texte:
        return texte
    sortie = _arabes(_latins(texte))
    for motif, remplacement in _CORRECTIONS:
        sortie = motif.sub(remplacement, sortie)
    return sortie
