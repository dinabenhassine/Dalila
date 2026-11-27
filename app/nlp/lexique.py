"""Lexique multilingue des concepts métier de l'AFI (8 langues, lettres arabes et arabizi).

C'est la graine de l'ontologie (phase 2) : chaque concept porte ses formes dans toutes les langues.
« terrain », « plot », « أرض », « 9at3a », « Grundstück », « arsa » mènent au même concept Lot (BF17).

Les formes sont écrites telles qu'on les tape ; elles sont normalisées au chargement.
Les mots ajoutés ici n'ont pas besoin de déclinaisons arabes : les préfixes و ب ل ف ال sont gérés.
"""
import re
from functools import lru_cache

from app.nlp.normalise import AR_LETTERS, normalise

# ---------------------------------------------------------------------------
# Concepts (famille/identifiant -> formes)
# ---------------------------------------------------------------------------
CONCEPTS: dict[str, list[str]] = {
    # --- Objet foncier ---
    "Lot": ["terrain", "terrains", "lot", "lots", "parcelle", "foncier", "plot", "plots", "land", "site industriel",
            "أرض", "ارض", "قطعة أرض", "قطعة", "مقسم", "مقاسم", "عقار", "9at3a", "9at3et", "9ata3", "ard", "ar9", "terain",
            "grundstuck", "grundstucks", "grundstuckes", "gelande", "industriegrundstuck", "arsa", "arsasi", "parsel", "sanayi arsasi"],
    "Zone": ["zone industrielle", "zone", "zones", "zi", "industrial zone", "industrial park", "منطقة صناعية", "المنطقة الصناعية",
             "زونة", "منطقة", "mante9a", "manti9a", "industriezone", "industriegebiet", "gewerbegebiet", "sanayi bolgesi", "osb"],

    # --- Commodités et proximité ---
    "Commodite/port": ["port", "ports", "harbour", "harbor", "seaport", "ميناء", "مرسى", "بور", "البور", "mina", "marsa",
                       "hafen", "liman", "limana"],
    "Commodite/aeroport": ["aeroport", "airport", "مطار", "matar", "flughafen", "havalimani", "havaalani"],
    "Commodite/gare": ["gare", "chemin de fer", "voie ferree", "railway", "train station", "محطة القطار", "سكة حديد", "ترينو",
                       "قطار", "bahnhof", "istasyon", "tren", "demiryolu"],
    "Commodite/autoroute": ["autoroute", "highway", "motorway", "طريق سيارة", "الطريق السيارة", "otoroute", "autobahn", "otoyol"],
    "Commodite/gaz": ["gaz naturel", "gaz", "natural gas", "غاز", "الغاز", "erdgas", "dogalgaz"],

    # --- Services de l'AFI (cahier des charges §IV.6) ---
    "Service/hypotheque": ["hypotheque", "insertion d hypotheque", "mortgage", "رهن", "ترسيم رهن", "hypothek", "ipotek"],
    "Service/mainlevee": ["mainlevee", "main levee", "levee d hypotheque", "release of mortgage", "mortgage release", "mortgage discharge", "lift the mortgage", "رفع الرهن", "رفع اليد",
                          "loschung", "ipotek kaldirma", "ipotek kaldirmak", "ipotegi kaldirmak", "ipotek fekki"],
    "Service/situation_fonciere": ["situation fonciere", "certificat foncier", "land status", "land certificate",
                                   "الوضعية العقارية", "شهادة في الوضعية العقارية", "wadh3iya el 3a9ariya",
                                   "wad3iya el 3a9ariya", "wad3iya el 3agariya", "chhedet el wadh3iya", "chahadet el wad3iya",
                                   "chahadat el wad3iya",
                                   "grundstuckssituation", "grundbuch", "arsa durum", "tapu durumu"],
    "Service/acte_precision": ["acte de precision", "contrat final", "acte definitif", "titre foncier", "final contract",
                               "title deed", "عقد نهائي", "عقد التحديد", "رسم عقاري", "endgultiger vertrag", "tapu senedi"],
    "Service/autorisation_vente": ["leasing", "credit bail", "autorisation de vente", "ليزينغ", "إيجار مالي", "اذن بالبيع",
                                   "leasinggesellschaft", "finansal kiralama"],
    "Service/copie_conforme": ["copie conforme", "copie du contrat", "duplicata", "certified copy", "نسخة مطابقة", "نسخة",
                               "beglaubigte kopie", "onayli kopya"],
    "Service/enchere": ["enchere", "encheres", "vente aux encheres", "adjudication", "auction", "auctions", "بتة", "البتة",
                        "مزاد", "betta", "versteigerung", "auktion", "ihale", "acik artirma", "muzayede"],
    "Service/acquisition": ["acquisition", "acquerir", "acheter", "achat", "reserver", "reservation", "demande d acquisition",
                            "buy", "purchase", "acquire", "apply for a plot", "application", "ma demande", "deposer la demande",
                            "deposer une demande", "مطلب", "تقديم الطلب", "matlab", "antrag", "basvuru",
                            "شراء", "اقتناء", "نشري", "نشريو", "nechri", "nechri", "nichri", "kaufen", "kauf", "erwerben",
                            "erwerb", "satin almak", "satin al"],

    # --- Thèmes juridiques et administratifs ---
    "Theme/documents": ["documents", "document", "pieces", "piece", "dossier", "papiers", "papier", "justificatifs",
                        "documents required", "paperwork", "papers", "وثائق", "الوثائق", "وثيقة", "اوراق", "ورقة", "ورقه", "مستندات",
                        "ملف", "war9a", "war9et", "awra9", "ewra9", "unterlagen", "dokumente", "dokument", "belge", "belgeler",
                        "evrak", "dosya"],
    "Theme/etapes": ["etapes", "etape", "procedure", "procedures", "demarche", "demarches", "comment faire", "steps", "process",
                     "procedure", "how to", "إجراءات", "اجراءات", "خطوات", "مراحل", "كيفاش", "kifech", "kifach", "kif", "schritte",
                     "verfahren", "ablauf", "adimlar", "surec", "prosedur", "nasil"],
    "Theme/conditions": ["conditions", "condition", "criteres", "eligibilite", "requirements", "criteria", "eligible", "شروط",
                         "الشروط", "معايير", "chrout", "voraussetzungen", "bedingungen", "kosullar", "sartlar"],
    "Theme/delais": ["delai", "delais", "combien de temps", "duree", "how long", "deadline", "time limit", "مدة", "آجال", "اجال",
                     "قداش من وقت", "9addech mn wa9t", "wa9t", "وقت", "مهلة", "how much time", "wie lange", "wie viel zeit", "frist", "ne kadar surer", "sure", "suresi",
                     "surem"],
    "Theme/prix": ["prix", "cout", "coute", "combien", "tarif", "frais", "price", "cost", "costs", "how much", "fee", "fees",
                   "سعر", "ثمن", "كلفة", "تكلفة", "معاليم", "قداش", "بقداش", "شحال", "بكم", "9addech", "bkadech", "ch7al", "bkam",
                   "preis", "kosten", "kostet", "gebuhr", "fiyat", "ucret", "ne kadar", "tutuyor"],
    "Theme/obligations": ["obligations", "obligation", "decheance", "engagement", "cloture", "construire", "delai de construction",
                          "obligations of the buyer", "forfeiture", "build", "construction deadline", "changement d activite", "changer d activite", "changer l activite",
                          "revendre", "revente", "vendre mon lot", "change of activity", "change activity", "resell",
                          "تغيير النشاط", "تغيير نشاط", "تبديل النشاط", "نبدل النشاط", "بيع المقسم", "نبيع المقسم",
                          "tbaddel en nachat", "nbi3 el ma9sem", "tatigkeitsanderung", "weiterverkaufen",
                          "faaliyet degisikligi", "yeniden satmak", "نبني", "البناء بعد", "اجال البناء", "nebni", "bauen", "insa etmek",
                          "insa", "التزامات", "واجبات", "سقوط الحق", "pflichten", "verpflichtungen",
                          "yukumlulukler", "zorunluluk"],
    "Theme/urbanisme": ["cos", "cuf", "hauteur", "retrait", "recul", "parking", "espaces verts", "regles de construction",
                        "permis de batir", "reglement d urbanisme", "building rules", "building permit", "height",
                        "رخصة بناء", "قواعد البناء", "الارتفاع", "bauvorschriften", "baugenehmigung", "yapi ruhsati", "imar"],
    "Theme/reseaux": ["reseaux", "viabilisation", "eau potable", "electricite", "assainissement", "rejets", "bruit", "steg",
                      "onas", "sonede", "kva", "utilities", "electricity", "water supply", "sewage", "الكهرباء", "الماء",
                      "التطهير", "الشبكات", "strom", "wasser", "abwasser", "elektrik", "kanalizasyon"],
    "Theme/incitations": ["avantages", "avantage", "incitations", "incitation", "subvention", "subventions", "prime", "primes",
                          "exoneration", "aide de l etat", "aides", "incentives", "incentive", "subsidy", "subsidies", "grant",
                          "tax exemption", "حوافز", "امتيازات", "منحة", "دعم", "اعفاء", "حوافز جبائية", "imtiyazat",
                          "7awafez", "mon7a", "foerderung", "forderung", "forderungen", "foerderungen", "zuschuss", "subvention", "steuerbefreiung", "tesvik",
                          "tesvikler", "hibe", "muafiyet", "destek"],
    "Theme/developpement_regional": ["developpement regional", "zone de developpement regional", "regional development",
                                     "التنمية الجهوية", "مناطق التنمية الجهوية", "regionalentwicklung", "bolgesel kalkinma"],
    "Theme/contact": ["contact", "contacter", "joindre", "telephone", "adresse", "siege", "email", "contact us", "phone",
                      "address", "اتصال", "نتصل", "الاتصال", "هاتف", "عنوان", "تليفون", "نتواصل", "nitassel", "nconnecti",
                      "nitwasal", "kontakt", "kontaktieren", "telefon", "adresse", "iletisim", "iletisime", "adres"],
    "Theme/fonds_propres": ["fonds propres", "apport personnel", "autofinancement", "capitaux propres", "equity", "own funds",
                            "تمويل ذاتي", "الأموال الذاتية", "eigenkapital", "oz sermaye"],
    "Theme/disponibilite": ["disponible", "disponibles", "libre", "libres", "available", "vacant", "متوفر", "متوفرة", "شاغرة",
                            "فاضية", "mawjoud", "verfugbar", "frei", "musait", "mevcut", "bos"],
    "Theme/activites_autorisees": ["interdit", "interdite", "interdites", "interdits", "autorise", "autorisee", "autorisees",
                                   "permis", "admis", "admise", "compatible", "incompatible", "vocation", "allowed", "permitted",
                                   "forbidden", "prohibited", "not allowed", "ممنوع", "ممنوعة", "مسموح", "مسموحة", "يجوز", "مرخص",
                                   "mamnou3", "masmou7", "erlaubt", "verboten", "zulassig", "yasak", "izin", "izinli"],
    "Theme/declaration_projet": ["declaration", "declarer", "apii", "attestation de depot", "register project",
                                 "تصريح", "التصريح بالاستثمار", "anmeldung", "beyan"],

    # --- Organismes ---
    "Organisme/AFI": ["afi", "agence fonciere industrielle", "agence fonciere", "l agence", "الوكالة العقارية الصناعية",
                      "الوكالة العقارية", "wakala el 3a9ariya", "el wakala el 3a9ariya", "wakala el 3agariya", "agence"],
    "Theme/presentation": ["role", "mission", "missions", "objectifs", "qui etes vous", "c est quoi", "presentation",
                           "what is", "who are you", "role of", "دور", "مهام", "مهمة", "شنوة هي", "dawr", "mahem", "rolle",
                           "aufgabe", "aufgaben", "wer ist", "gorev", "gorevi", "gorevleri", "nedir"],
    "Organisme/APII": ["apii", "api", "agence de promotion de l industrie", "وكالة النهوض بالصناعة"],
    "Organisme/APIA": ["apia", "investissement agricole", "وكالة النهوض بالاستثمارات الفلاحية"],
    "Organisme/TIA": ["tia", "instance tunisienne de l investissement", "الهيئة التونسية للاستثمار"],
    "Organisme/FIPA": ["fipa", "investintunisia"],
    "Organisme/ANPE": ["anpe", "environnement", "etude d impact", "الوكالة الوطنية لحماية المحيط", "umwelt", "cevre"],
    "Banque": ["banque", "bank", "banka", "pret", "credit", "loan", "kredit", "darlehen", "kredim", "kredisi", "بنك", "البنك",
               "بنكة", "البنكة", "مصرف", "المصرف", "قرض", "كريدي", "الكريدي", "سلفة", "السلفة", "sulfa", "bnk"],

    # --- Projet et secteurs (ConseilProjet::NATURES) ---
    "Projet": ["projet", "mon projet", "un projet", "creer", "creation", "usine", "unite", "investir", "project", "factory",
               "plant", "invest", "مشروع", "مصنع", "وحدة", "نستثمر", "mashrou3", "machrou3", "projet", "projekt", "fabrik",
               "investieren", "proje", "fabrika", "yatirim"],
    "Secteur/peche": ["peche", "poisson", "sardine", "sardines", "thon", "fishing", "fish", "seafood", "صيد", "سمك", "حوت",
                      "سردين", "sardin", "7out", "fischerei", "fisch", "sardinen", "sardinenkonserven", "fischkonserven", "balik", "balikcilik", "sardalya"],
    "Secteur/agroalimentaire": ["agroalimentaire", "huile d olive", "olive", "dattes", "lait", "fromage", "conserve", "conserverie",
                                "food", "olive oil", "dates", "dairy", "canning", "صناعات غذائية", "زيت زيتون", "زيت الزيتون", "تمر",
                                "حليب", "تعليب", "zit", "zitoun", "lebensmittel", "olivenol", "konserve", "gida", "zeytinyagi"],
    "Secteur/textile": ["textile", "habillement", "confection", "vetements", "clothing", "garment", "نسيج", "ملابس", "خياطة",
                        "textil", "bekleidung", "tekstil", "giyim"],
    "Secteur/mecanique": ["mecanique", "metallurgie", "metallique", "automobile", "aeronautique", "mechanical", "metal",
                          "ميكانيك", "معادن", "mechanik", "metall", "makine", "metal", "otomotiv"],
    "Secteur/plastique": ["plastique", "plastic", "بلاستيك", "kunststoff", "plastik"],
    "Secteur/electronique": ["electronique", "electrique", "cablage", "electronics", "الكترونيك", "كهربائية", "elektronik"],
    "Secteur/chimie": ["chimie", "chimique", "chemical", "كيمياء", "كيميائية", "chemie", "kimya"],
    "Secteur/pharmaceutique": ["pharmaceutique", "medicament", "pharmaceutical", "ادوية", "pharma", "ilac"],
    "Secteur/materiaux": ["ciment", "beton", "brique", "ceramique", "marbre", "materiaux de construction", "cement", "concrete",
                          "اسمنت", "ياجور", "رخام", "zement", "beton", "cimento", "seramik"],
    "Secteur/bois": ["bois", "menuiserie", "meuble", "meubles", "wood", "furniture", "خشب", "اثاث", "نجارة", "5achab", "holz",
                     "mobel", "ahsap", "mobilya"],
    "Secteur/logistique": ["logistique", "entrepot", "stockage", "depot", "logistics", "warehouse", "مخزن", "تخزين", "lager",
                           "logistik", "depo", "lojistik"],
    "Secteur/recyclage": ["recyclage", "dechets", "recycling", "waste", "رسكلة", "نفايات", "recycling", "abfall", "geri donusum",
                          "atik"],
    "Secteur/energie": ["solaire", "photovoltaique", "energie renouvelable", "solar", "renewable", "طاقة شمسية", "طاقات متجددة",
                        "erneuerbare", "gunes enerjisi", "yenilenebilir"],
    "Secteur/artisanat": ["artisanat", "artisan", "petits metiers", "craft", "handicraft", "حرف", "صناعات تقليدية", "صنايعي",
                          "handwerk", "zanaat", "el sanatlari"],

    # --- Actes de dialogue ---
    "Acte/recherche": ["cherche", "recherche", "besoin", "veux", "voudrais", "souhaite", "trouver", "looking for", "look for",
                       "need", "want", "find", "search", "نحب", "نحوس", "نلوج", "نبي", "ابحث", "اريد", "احتاج", "حاجتي", "n7eb",
                       "nheb", "n7ab", "n7aws", "n7awes", "nlawej", "nebi", "nabi", "suche", "brauche", "mochte", "ariyorum",
                       "istiyorum", "ihtiyacim", "lazim"],
    "Acte/proximite": ["proche", "pres", "a cote", "plus proche", "proximite", "near", "close to", "nearest", "closest", "next to",
                       "قريب", "قريبة", "الاقرب", "اقرب", "حذا", "9rib", "9riba", "a9reb", "a9rab", "nahe", "nachsten", "nahe",
                       "yakin", "en yakin", "yakininda"],
    "Acte/comparer": ["comparer", "comparaison", "compare", "versus", "difference", "moins cher", "cheapest", "قارن", "مقارنة",
                      "ارخص", "رخيص", "pas cher", "bon marche", "moins couteux", "cheap", "cheaper", "rkhis", "ar5es", "arkhes",
                     "vergleichen", "gunstigste", "gunstig", "karsilastir", "en ucuz", "ucuz"],
    "Acte/salutation": ["bonjour", "bonsoir", "salut", "hello", "hi", "good morning", "السلام عليكم", "سلام", "عسلامة", "اهلا",
                        "مرحبا", "salam", "aslema", "ahla", "mar7ba", "hallo", "guten tag", "merhaba", "selam"],
    "Acte/merci": ["merci", "thanks", "thank you", "شكرا", "يعطيك الصحة", "بارك الله فيك", "y3aychek", "ya3tik sa7a", "saha",
                   "danke", "tesekkur", "tesekkurler", "sagol", "mercii", "merciii", "mrc", "thx", "choukran", "chokran", "3aychek",
                   "y3aychek", "barcha mercii", "merci beaucoup"],
    "Acte/donnees_tiers": ["nom des promoteurs", "noms des promoteurs", "nom du promoteur", "promoteurs", "proprietaire",
                           "proprietaires", "qui a achete", "liste des acquereurs", "acquereurs", "owner", "owners",
                           "who bought", "names of investors", "اسم المستثمر", "اسماء المستثمرين", "شكون شرا", "صاحب المقسم",
                           "chkoun chra", "eigentumer", "kaufer", "sahibi", "kim aldi"],
}

# Concept -> mots-clés français (pour interroger la base de connaissances, rédigée en français).
EXPANSION_FR: dict[str, str] = {
    "Lot": "lot terrain industriel", "Zone": "zone industrielle",
    "Service/hypotheque": "attestation insertion hypothèque prêt bancaire",
    "Service/mainlevee": "attestation mainlevée", "Service/situation_fonciere": "attestation situation foncière",
    "Service/acte_precision": "acte de précision contrat final", "Service/autorisation_vente": "autorisation de vente leasing",
    "Service/copie_conforme": "copie conforme contrat", "Service/enchere": "vente aux enchères",
    "Service/acquisition": "acquisition lot industriel", "Theme/documents": "documents requis pièces",
    "Theme/etapes": "étapes procédure", "Theme/conditions": "conditions critères", "Theme/delais": "délai",
    "Theme/prix": "prix frais", "Theme/obligations": "obligations acquéreur délai construction clôture déchéance",
    "Theme/urbanisme": "règlement urbanisme COS hauteur retrait parking", "Theme/reseaux": "réseaux viabilisation rejets bruit",
    "Theme/incitations": "incitations avantages primes subventions", "Theme/developpement_regional": "développement régional",
    "Theme/contact": "contacter AFI téléphone siège",
    "Theme/presentation": "missions objectifs rôle présentation", "Organisme/AFI": "Agence Foncière Industrielle AFI", "Theme/fonds_propres": "fonds propres prime investissement",
    "Theme/declaration_projet": "déclaration projet APII", "Banque": "prêt bancaire hypothèque",
    "Theme/activites_autorisees": "activités interdites autorisées vocation incompatibles établissements classés",
    "Secteur/peche": "poisson pêche conserverie", "Secteur/agroalimentaire": "agroalimentaire alimentaire huilerie",
    "Secteur/textile": "textile habillement", "Secteur/mecanique": "mécanique métallique", "Secteur/plastique": "plastique",
    "Secteur/electronique": "électronique électrique", "Secteur/chimie": "chimique produits chimiques dangereux",
    "Secteur/pharmaceutique": "pharmaceutique", "Secteur/materiaux": "matériaux construction carrière centrale béton",
    "Secteur/bois": "bois menuiserie", "Secteur/logistique": "dépôt stockage entrepôt", "Secteur/recyclage": "déchets ferrailles recyclage dépôts",
    "Secteur/energie": "énergie", "Secteur/artisanat": "artisanat petits métiers",
}

# Forme précise -> mots-clés français, pour viser le bon article d'un cahier des charges (« cos » -> COS).
FORME_FR: dict[str, str] = {
    "cos": "coefficient occupation sol", "cuf": "coefficient utilisation fonciere", "hauteur": "hauteur maximale",
    "height": "hauteur maximale", "الارتفاع": "hauteur maximale", "retrait": "retrait implantation voies",
    "recul": "retrait implantation voies", "parking": "stationnement parking", "espaces verts": "espaces verts plantes",
    "cloture": "cloture clotures", "decheance": "decheance delai", "bruit": "bruit nuisances", "rejets": "rejets eaux usees",
    "electricite": "electricite kva", "eau potable": "eau potable", "assainissement": "assainissement eaux usees",
}

# ---------------------------------------------------------------------------
# Gouvernorats : variantes d'écriture (le code est celui de zones.gouv_id)
# ---------------------------------------------------------------------------
GOUV_FORMES: dict[int, list[str]] = {
    1: ["tunis", "tounes", "tunus", "تونس", "grand tunis"],
    2: ["ariana", "aryana", "أريانة", "اريانة", "اريانه"],
    3: ["ben arous", "benarous", "bin arous", "بن عروس"],
    4: ["manouba", "mannouba", "منوبة"],
    5: ["beja", "béja", "baja", "باجة", "باجه"],
    6: ["bizerte", "benzart", "bizerta", "بنزرت"],
    7: ["gabes", "gabès", "9abes", "kabes", "قابس"],
    8: ["gafsa", "9afsa", "قفصة"],
    9: ["jendouba", "jandouba", "جندوبة"],
    10: ["kairouan", "kairaouan", "9ayrouan", "9irwan", "kairuan", "القيروان", "قيروان"],
    11: ["kasserine", "kasrine", "9asrine", "القصرين", "قصرين"],
    12: ["kebili", "kébili", "9bili", "قبلي"],
    13: ["kef", "le kef", "el kef", "الكاف", "كاف"],
    14: ["mahdia", "mehdia", "المهدية", "مهدية"],
    15: ["medenine", "médenine", "mednine", "مدنين"],
    16: ["monastir", "mestir", "منستير", "المنستير"],
    17: ["nabeul", "nabel", "نابل"],
    18: ["sidi bouzid", "sidi bouzaiene", "سيدي بوزيد"],
    19: ["siliana", "سليانة"],
    20: ["sfax", "sfaks", "sfakes", "sfaksta", "صفاقس"],
    21: ["sousse", "soussa", "sousa", "سوسة", "سوسه"],
    22: ["tataouine", "tataouin", "تطاوين"],
    23: ["tozeur", "touzer", "توزر"],
    24: ["zaghouan", "zaghwan", "زغوان"],
}

_AR_PREFIX = r"(?:و|ف|ب|ل|ك)?(?:ال|لل)?"


def _pattern(forme: str) -> str:
    f = re.escape(normalise(forme))
    if AR_LETTERS.search(forme):
        # Préfixes arabes optionnels, et article éventuellement déjà présent dans la forme.
        f = f.replace("ال", "(?:ال)?", 1) if f.startswith("ال") else f
        return rf"(?:(?<=\s)|^){_AR_PREFIX}{f}(?=\s|$)"
    return rf"(?:(?<=\s)|^){f}(?=\s|$)"


@lru_cache
def _compiled() -> list[tuple[str, re.Pattern]]:
    out = []
    from app.apprentissage.registre import formes_apprises  # synonymes appris et publiés (BF18)
    appris = formes_apprises()
    tous = {c: list(f) + appris.get(c, []) for c, f in CONCEPTS.items()}
    for concept, formes in tous.items():
        uniques = sorted({normalise(f) for f in formes if f.strip()}, key=len, reverse=True)
        pats = [_pattern(f) for f in uniques]
        out.append((concept, re.compile("|".join(pats))))
    for gid, formes in GOUV_FORMES.items():
        formes = list(formes) + appris.get(f"Gouvernorat/{gid}", [])
        pats = [_pattern(f) for f in sorted(formes, key=len, reverse=True)]
        out.append((f"Gouvernorat/{gid}", re.compile("|".join(pats))))
    return out


def concepts(texte_normalise: str) -> dict[str, str]:
    """Concepts présents dans le texte -> forme trouvée."""
    found = {}
    for concept, pat in _compiled():
        m = pat.search(texte_normalise)
        if m:
            found[concept] = m.group(0).strip()
    return found
