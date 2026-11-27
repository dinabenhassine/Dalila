"""Normalisation du texte pour la comparaison (pas pour l'affichage).

- minuscules, accents latins retirés (é -> e), « ß » conservé ;
- arabe : suppression des voyelles brèves et du tatwil, unification des alifs, ة -> ه, ى -> ي ;
- ponctuation remplacée par des espaces ; chiffres conservés (ils portent l'arabizi : 3 = ع, 7 = ح, 9 = ق).
"""
import re
import unicodedata

_AR_DIACRITICS = re.compile(r"[ؐ-ًؚ-ٰٟۖ-ۭـ]")
_AR_MAP = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ؤ": "و", "ئ": "", "ء": "",  # hamza omise ou mal placée : « اجراات » = « إجراءات », « وثاءق » = « وثائق »
                        
                         "٠": "0", "١": "1", "٢": "2", "٣": "3", "٤": "4", "٥": "5", "٦": "6", "٧": "7", "٨": "8", "٩": "9",
                         "،": " ", "؟": " ", "؛": " "})
_TR_MAP = str.maketrans({"ı": "i", "İ": "i", "ş": "s", "ğ": "g", "ç": "c", "ö": "o", "ü": "u", "ä": "a"})
_PUNCT = re.compile(r"[^\w\s².]", re.UNICODE)
_SPACES = re.compile(r"\s+")

AR_LETTERS = re.compile(r"[؀-ۿ]")
LATIN_LETTERS = re.compile(r"[A-Za-zÀ-ÿĞğİıŞşÇçÖöÜü]")


def strip_latin_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn" or AR_LETTERS.match(c))


def normalise(text: str) -> str:
    s = text.lower().replace("’", "'").replace("'", " ")
    s = _AR_DIACRITICS.sub("", s).translate(_AR_MAP).translate(_TR_MAP)
    s = strip_latin_accents(s)
    s = s.replace("m²", " m2 ").replace("²", "2")
    # Nombres : séparateur de milliers (« 3.000 », « 1,500 ») retiré ; décimale (« 1.5 », « 2,5 ») gardée en « 1.5 ».
    # Avant, la ponctuation était retirée partout : « 1.5 million » devenait « 1 5 million » (= 5 millions).
    s = re.sub(r"(?<![\d.,])\d{1,3}(?:[.,]\d{3})+(?![\d]|[.,]\d)", lambda m: re.sub(r"[.,]", "", m.group(0)), s)
    s = re.sub(r"(\d)[.,](\d)", r"\1.\2", s)
    s = _PUNCT.sub(" ", s)
    s = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", s)
    # Sépare les nombres collés aux unités : « 3000m2 » -> « 3000 m2 », « 3000متر » -> « 3000 متر »
    # (uniquement devant une unité, pour ne pas casser l'arabizi : « n7eb », « 3andi »)
    s = re.sub(r"(\d)(m2|m|ha|hec|km|dt|tnd|mdt|md|متر|م|هكتار|كلم|د)(?=\s|$)", r"\1 \2", s)
    s = re.sub(r"([؀-ۿ])(\d)", r"\1 \2", s)
    # Sépare l'arabe collé au latin : « الـCOS » -> « ال cos », « بالـAFI » -> « بال afi »
    s = re.sub(r"([؀-ۿ])([a-z])", r"\1 \2", s)
    s = re.sub(r"([a-z])([؀-ۿ])", r"\1 \2", s)
    return _SPACES.sub(" ", s).strip()


def ar_ratio(text: str) -> float:
    ar, lat = len(AR_LETTERS.findall(text)), len(LATIN_LETTERS.findall(text))
    return ar / (ar + lat) if ar + lat else 0.0
