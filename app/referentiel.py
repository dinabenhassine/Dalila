"""Référentiels qui ne sont pas dans le dump de la base.

ATTENTION : ces correspondances sont DÉDUITES des données (noms des zones par gouv_id,
libellés des commodités). Elles doivent être confirmées par l'AFI — voir docs/donnees.md.
"""

# gouv_id -> (français, arabe). Déduit : 1 Tunis, 2 Ariana, 3 Ben Arous, 4 Manouba,
# puis ordre alphabétique (zones « Sejnane, Utique » = 6 Bizerte, « Thyna, El Mahres » = 20 Sfax…).
GOUVERNORATS: dict[int, tuple[str, str]] = {
    1: ("Tunis", "تونس"),
    2: ("Ariana", "أريانة"),
    3: ("Ben Arous", "بن عروس"),
    4: ("Manouba", "منوبة"),
    5: ("Béja", "باجة"),
    6: ("Bizerte", "بنزرت"),
    7: ("Gabès", "قابس"),
    8: ("Gafsa", "قفصة"),
    9: ("Jendouba", "جندوبة"),
    10: ("Kairouan", "القيروان"),
    11: ("Kasserine", "القصرين"),
    12: ("Kébili", "قبلي"),
    13: ("Le Kef", "الكاف"),
    14: ("Mahdia", "المهدية"),
    15: ("Médenine", "مدنين"),
    16: ("Monastir", "المنستير"),
    17: ("Nabeul", "نابل"),
    18: ("Sidi Bouzid", "سيدي بوزيد"),
    19: ("Siliana", "سليانة"),
    20: ("Sfax", "صفاقس"),
    21: ("Sousse", "سوسة"),
    22: ("Tataouine", "تطاوين"),
    23: ("Tozeur", "توزر"),
    24: ("Zaghouan", "زغوان"),
}

# zone_commodites.com_id -> famille de commodité (déduit des libellés et unités).
COMMODITES: dict[int, str] = {
    1: "aeroport",          # « Tunis Carthage », en km
    2: "port",              # « La Goulette », en km
    3: "gare",              # « Grombalia », en km
    4: "autoroute",         # « A1 », en km
    5: "route_principale",  # « GP 1 » / « RN3 », en km
    6: "electricite",       # kVA/ha
    7: "eau",               # m3/j/ha
    8: "gaz",               # bar
    10: "gaz_gmg",          # « GMG », actif
    11: "telephone",        # paires
    12: "assainissement",   # « OTC »
}

LANGUES = {
    "tn": {"nom": "Tunisien", "voix": "ar-TN", "rtl": True},
    "fr": {"nom": "Français", "voix": "fr-FR", "rtl": False},
    "en": {"nom": "English", "voix": "en-US", "rtl": False},
    "ar": {"nom": "العربية", "voix": "ar-SA", "rtl": True},
    "dz": {"nom": "Algérien", "voix": "ar-DZ", "rtl": True},
    "ly": {"nom": "Libyen", "voix": "ar-LY", "rtl": True},
    "de": {"nom": "Deutsch", "voix": "de-DE", "rtl": False},
    "tr": {"nom": "Türkçe", "voix": "tr-TR", "rtl": False},
}
