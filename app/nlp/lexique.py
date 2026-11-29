"""Lexique multilingue des concepts métier de l'AFI (8 langues, lettres arabes et arabizi).

C'est la graine de l'ontologie (phase 2) : chaque concept porte ses formes dans toutes les langues.
« terrain », « plot », « أرض », « 9at3a », « Grundstück », « arsa » mènent au même concept Lot (BF17).

Les formes sont écrites telles qu'on les tape ; elles sont normalisées au chargement.
Les mots ajoutés ici n'ont pas besoin de déclinaisons arabes : les préfixes و ب ل ف ال sont gérés.
"""
import re
from functools import lru_cache

from app.nlp.morpho import RACINES, corriger, texte_racines
from app.nlp.normalise import AR_LETTERS, normalise

# ---------------------------------------------------------------------------
# Concepts (famille/identifiant -> formes)
# ---------------------------------------------------------------------------
CONCEPTS: dict[str, list[str]] = {
    # --- Objet foncier ---
    "Lot": ["تيران", "التيران", "تيرانات", "تران", "التران", "لوتات", "اللوتات", "بارسال", "البارسال", "terrain", "terrains", "lot", "lots", "parcelle", "foncier", "plot", "plots", "land", "site industriel",
            "los", "lose", "parzelle", "terain", "terrin", "teren", "parcel", "ardh", "ardhi", "ard", "9at3a", "9ata3",
            "أرض", "ارض", "قطعة أرض", "قطعة", "مقسم", "مقاسم", "عقار", "9at3a", "9at3et", "9ata3", "ard", "ar9", "terain",
            "ma9sem", "ma9asem", "m9asem", "ma9sam", "magsem", "lot industriel",
            "grundstuck", "grundstucks", "grundstuckes", "gelande", "industriegrundstuck", "flache", "baugrundstuck", "arsa", "arsasi", "parsel",
            "sanayi arsasi", "arazi", "arsa parseli", "satilik arsa", "tesis alani"],
    "Zone": ["زونة", "الزونة", "زون", "الزون", "زونة اندستريال", "زون اندستريال", "zone industrielle", "zone", "zones", "zi", "industrial zone", "industrial park", "منطقة صناعية", "المنطقة الصناعية",
             "زونة", "منطقة", "mante9a", "manti9a", "industriezone", "industriegebiet", "gewerbegebiet", "gewerbepark", "industriepark", "sanayi bolgesi", "bolge", "osb",
             "organize sanayi"],

    # --- Commodités et proximité ---
    "Commodite/port": ["port", "ports", "harbour", "harbor", "seaport", "ميناء", "مرسى", "بور", "البور", "mina", "marsa",
                       "hafen", "seehafen", "liman", "limana"],
    "Commodite/aeroport": ["aeroport", "airport", "مطار", "matar", "flughafen", "havalimani", "havaalani", "havaliman"],
    "Commodite/gare": ["gare", "chemin de fer", "voie ferree", "railway", "train station", "محطة القطار", "سكة حديد", "ترينو",
                       "قطار", "bahnhof", "istasyon", "tren", "demiryolu", "tren istasyonu"],
    "Commodite/autoroute": ["اوتوروت", "الاوتوروت", "أوتوروت", "الأوتوروت", "اتوروت", "autoroute", "highway", "motorway", "طريق سيارة", "الطريق السيارة", "otoroute", "autobahn", "otoyol", "otoban"],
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
                            "erwerb", "satin almak", "satin al", "beantragen", "beantrage", "bewerben", "basvurmak", "basvuru yapmak"],

    # --- Thèmes juridiques et administratifs ---
    "Theme/documents": ["wtha2e9", "wta2e9", "wata2e9", "wathaye9", "wtheye9", "wataiq", "wata2iq", "l wtha2e9", "el wtha2e9", "el wata2e9", "documents", "document", "pieces", "piece", "dossier", "papiers", "papier", "justificatifs",
                        "documants", "documant", "docs", "وتائق", "الوتائق", "وتيقة", "الوتيقة",
                        "documents required", "paperwork", "papers", "وثائق", "الوثائق", "وثيقة", "اوراق", "ورقة", "ورقه", "مستندات",
                        "ملف", "paper", "certificate", "bescheinigung", "papier", "wra9", "wra9a", "lwra9", "wer9a", "war9a", "war9et", "awra9", "ewra9", "unterlagen", "dokumente", "dokument", "belge", "belgeler",
                        "evrak", "dosya"],
    "Theme/etapes": ["etapes", "etape", "procedure", "procedures", "demarche", "demarches", "steps", "process",
                     "procedure", "إجراءات", "اجراءات", "الإجراءات", "خطوات", "مراحل", "ijra2at", "el ijra2at", "mara7el",
                     "schritte", "verfahren", "ablauf", "adimlar", "surec", "prosedur", "basvuru sureci"],
    # « Comment » seul ne dit pas de quoi on parle (« Bugün hava nasıl? ») : il devient « étapes » seulement
    # à côté d'un objet du métier (acheter, un service, un document…).
    "Acte/comment": ["comment faire", "comment", "how to", "how do i", "how can i", "كيفاش", "كيف", "kifech", "kifach",
                     "kif", "kifeh", "nasil", "nasil yapilir", "wie", "wie beantrage"],
    "Theme/conditions": ["conditions", "condition", "criteres", "eligibilite", "requirements", "criteria", "eligible", "شروط",
                         "الشروط", "معايير", "chrout", "voraussetzungen", "bedingungen", "kosullar", "sartlar"],
    "Theme/delais": ["delai", "delais", "combien de temps", "duree", "how long", "deadline", "time limit", "مدة", "آجال", "اجال",
                     "قداش من وقت", "9addech mn wa9t", "wa9t", "وقت", "مهلة", "how much time", "wie lange", "wie viel zeit", "frist", "ne kadar surer", "sure", "suresi",
                     "surem"],
    "Theme/prix": ["البري", "بري متاع", "البريكس", "قداش", "بقداش", "قداه", "prix", "cout", "coute", "combien", "tarif", "frais", "price", "cost", "costs", "how much", "fee", "fees",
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
                        "رخصة بناء", "قواعد البناء", "الارتفاع", "bauvorschriften", "baugenehmigung", "bebauungsgrad", "gebaudehohe", "bauhohe", "yapi ruhsati", "imar", "yukseklik",
                        "yuksekligi", "bina yuksekligi", "kat sayisi", "taban alani", "insaat kurallari"],
    "Theme/reseaux": ["reseaux", "viabilisation", "eau potable", "electricite", "assainissement", "rejets", "bruit", "steg",
                      "onas", "sonede", "kva", "utilities", "electricity", "water supply", "sewage", "الكهرباء", "الماء الصالح للشرب", "مياه", "شبكة الماء",
                      "التطهير", "الشبكات", "strom", "wasser", "abwasser", "elektrik", "kanalizasyon"],
    "Theme/incitations": ["avantages", "avantage", "incitations", "incitation", "subvention", "subventions", "prime", "primes",
                          "exoneration", "aide de l etat", "aides", "incentives", "incentive", "subsidy", "subsidies", "grant",
                          "tax exemption", "حوافز", "امتيازات", "منحة", "دعم", "اعفاء", "حوافز جبائية", "imtiyazat",
                          "7awafez", "mon7a", "foerderung", "forderung", "forderungen", "foerderungen", "zuschuss", "subvention", "steuerbefreiung", "tesvik",
                          "tesvikler", "hibe", "muafiyet", "destek", "avantaj", "vergi indirimi", "vergi muafiyeti", "vorteil", "vorteile",
                          "steuervorteil", "steuervorteile", "anreiz", "anreize", "investitionsanreize", "beihilfe", "subvention"],
    "Theme/developpement_regional": ["developpement regional", "zone de developpement regional", "regional development",
                                     "التنمية الجهوية", "مناطق التنمية الجهوية", "regionalentwicklung", "bolgesel kalkinma"],
    "Theme/contact": ["كيف أتصل", "كيف اتصل", "أتصل", "اتصل بالوكالة", "nkalem", "nkallem", "ntwasel", "nitwasel", "netwasel", "n3ayet", "nconnecta", "iletisime gecebilirim", "kontaktieren", "contact afi", "contact", "contacter", "joindre", "telephone", "adresse", "siege", "email", "contact us", "phone",
                      "address", "اتصال", "نتصل", "الاتصال", "هاتف", "عنوان", "تليفون", "نتواصل", "nitassel", "nconnecti",
                      "nitwasal", "kontakt", "kontaktieren", "telefon", "adresse", "iletisim", "iletisime", "adres"],
    "Theme/fonds_propres": ["fonds propres", "apport personnel", "autofinancement", "capitaux propres", "equity", "own funds",
                            "تمويل ذاتي", "الأموال الذاتية", "eigenkapital", "oz sermaye"],
    "Theme/disponibilite": ["disponible", "disponibles", "libre", "libres", "available", "vacant", "متوفر", "متوفرة", "شاغرة",
                            "فاضية", "mawjoud", "verfugbar", "frei", "freie", "musait", "mevcut", "bos", "satilik", "zu verkaufen"],
    "Theme/activites_autorisees": ["interdit", "interdite", "interdites", "interdits", "autorise", "autorisee", "autorisees",
                                   "permis", "admis", "admise", "compatible", "incompatible", "vocation", "allowed", "permitted",
                                   "forbidden", "prohibited", "not allowed", "ممنوع", "ممنوعة", "مسموح", "مسموحة", "يجوز", "مرخص",
                                   "mamnou3", "masmou7", "erlaubt", "verboten", "zulassig", "yasak", "izin", "izinli"],
    "Theme/declaration_projet": ["declaration", "declarer", "apii", "attestation de depot", "register project",
                                 "تصريح", "التصريح بالاستثمار", "anmeldung", "beyan"],

    # --- Organismes ---
    "Organisme/AFI": ["afi", "agence fonciere industrielle", "agence fonciere", "l agence", "الوكالة العقارية الصناعية",
                      "الوكالة العقارية", "wakala el 3a9ariya", "el wakala el 3a9ariya", "wakala el 3agariya", "agence"],
    "Theme/presentation": ["role", "mission", "missions", "objectifs", "c est quoi", "presentation",
                           "what is", "who are you", "role of", "دور", "مهام", "مهمة", "شنوة هي", "dawr", "mahem", "rolle",
                           "aufgabe", "aufgaben", "wer ist", "gorev", "gorevi", "gorevleri", "nedir"],
    "Organisme/APII": ["apii", "api", "agence de promotion de l industrie", "وكالة النهوض بالصناعة"],
    "Organisme/APIA": ["apia", "investissement agricole", "وكالة النهوض بالاستثمارات الفلاحية"],
    "Organisme/TIA": ["tia", "instance tunisienne de l investissement", "الهيئة التونسية للاستثمار"],
    "Organisme/FIPA": ["fipa", "investintunisia"],
    "Organisme/ANPE": ["anpe", "environnement", "etude d impact", "الوكالة الوطنية لحماية المحيط", "umwelt", "cevre"],
    "Banque": ["banque", "bank", "banka", "pret", "credit", "loan", "kredit", "darlehen", "kredim", "kredisi", "بنك", "البنك",
               "بنكة", "البنكة", "مصرف", "المصرف", "قرض", "كريدي", "الكريدي", "سلفة", "السلفة", "sulfa", "bnk", "lbanka", "lbank", "el bank", "lbanque", "kridi", "lkridi", "9ardh"],

    # --- Projet et secteurs (ConseilProjet::NATURES) ---
    "Projet": ["بروجي", "البروجي", "بروجيه", "نستثمر", "نحب نستثمر", "انفستي", "نانفستي", "projet", "mon projet", "un projet", "creer", "creation", "usine", "unite", "investir", "project", "factory",
               "plant", "invest", "مشروع", "مصنع", "وحدة", "نستثمر", "mashrou3", "machrou3", "projet", "projekt", "fabrik",
               "investieren", "proje", "fabrika", "yatirim", "kurmak", "tesis", "werk", "grunden", "nestathmer", "nesta9mer", "nestasmer",
               "nesthmer", "istithmar", "estithmar", "esthmar", "استثمار", "الاستثمار", "أستثمر", "استثمر", "نستثمر", "investment",
               "investition", "m investir"],
    "Secteur/peche": ["peche", "poisson", "sardine", "sardines", "thon", "fishing", "fish", "seafood", "صيد", "سمك", "حوت",
                      "سردين", "sardin", "7out", "fischerei", "fisch", "sardinen", "sardinenkonserven", "fischkonserven", "balik", "balikcilik", "sardalya"],
    "Secteur/agroalimentaire": ["agroalimentaire", "agro", "agro alimentaire", "agroalimentation", "agroalimantaire",
                                "agroalimentair", "agrolimentaire", "alimentaire", "agricole", "agri", "agrifood", "agro food",
                                "food industry", "ghidha", "ghidhai", "agro-food", "huile d olive", "olive", "dattes", "lait", "fromage", "conserve", "conserverie",
                                "food", "olive oil", "dates", "dairy", "canning", "صناعات غذائية", "زيت زيتون", "زيت الزيتون", "تمر",
                                "حليب", "تعليب", "zit", "zitoun", "jus", "jus de fruits", "boisson", "boissons", "biscuit", "biscuiterie",
                                "patisserie", "juice", "beverage", "beverages", "عصير", "عصائر", "مشروبات", "3assir", "meyve suyu",
                                "saft", "getranke", "ghidha2iya", "ghidha2i", "ghidhaiya", "الصناعات الغذائية", "غذائية", "food processing", "7lib", "l7lib", "ajben", "jben", "حليب", "ياغورت", "yaourt", "yogurt", "lebensmittel", "olivenol", "konserve", "gida", "zeytinyagi"],
    "Secteur/textile": ["textile", "habillement", "confection", "vetements", "clothing", "garment", "نسيج", "ملابس", "خياطة",
                        "textil", "bekleidung", "tekstil", "giyim", "konfeksiyon", "nasij", "7wayej", "النسيج", "الحوايج", "textiles"],
    "Secteur/mecanique": ["mecanique", "metallurgie", "metallique", "automobile", "aeronautique", "mechanical", "metal",
                          "ميكانيك", "معادن", "mechanik", "metall", "makine", "metal", "otomotiv", "mechanics", "metalwork", "الميكانيك",
                          "الحديد", "7did", "mekanik"],
    "Secteur/plastique": ["plastique", "plastic", "plastics", "بلاستيك", "البلاستيك", "kunststoff", "plastik", "caoutchouc", "rubber"],
    "Secteur/electronique": ["electronique", "electrique", "electricite industrielle", "electrical", "electric", "elektrik",
                             "elektrisch", "kahraba", "kahrabaa", "كهرباء", "الكهرباء", "electronic", "elektronisch", "cables", "cable", "cablage", "electronics", "الكترونيك", "الإلكترونيك", "الالكترونيك", "كهربائية", "elektronik"],
    "Secteur/chimie": ["chimie", "chimique", "chemical", "كيمياء", "كيميائية", "chemie", "kimya"],
    "Secteur/pharmaceutique": ["pharmaceutique", "medicament", "pharmaceutical", "ادوية", "الأدوية", "الادوية", "الدوا", "dwa", "pharma", "ilac",
                               "medical", "medizin", "tibbi"],
    "Secteur/materiaux": ["ciment", "beton", "brique", "ceramique", "marbre", "materiaux de construction", "cement", "concrete",
                          "اسمنت", "ياجور", "رخام", "zement", "beton", "cimento", "seramik"],
    "Secteur/bois": ["bois", "menuiserie", "meuble", "meubles", "wood", "furniture", "خشب", "اثاث", "نجارة", "5achab", "holz",
                     "mobel", "ahsap", "mobilya"],
    "Secteur/logistique": ["logistique", "entrepot", "stockage", "depot", "logistics", "warehouse", "مخزن", "تخزين", "lager",
                           "logistik", "depo", "lojistik", "اللوجستيك", "الخزن", "khazn", "storage"],
    "Secteur/recyclage": ["recyclage", "dechets", "recycling", "waste", "رسكلة", "نفايات", "recycling", "abfall", "geri donusum",
                          "atik"],
    "Secteur/energie": ["solaire", "photovoltaique", "energie renouvelable", "solar", "renewable", "طاقة شمسية", "طاقات متجددة",
                        "erneuerbare", "gunes enerjisi", "yenilenebilir"],
    "Secteur/artisanat": ["artisanat", "artisan", "petits metiers", "craft", "handicraft", "حرف", "صناعات تقليدية", "صنايعي",
                          "handwerk", "zanaat", "el sanatlari"],

    # --- Hors périmètre de l'AFI (météo, sport, divertissement, politique…) : réponse « pas conçue pour ça » ---
    "HorsSujet": ["meteo", "quel temps", "temps qu il fait", "il pleut", "pluie", "neige", "weather", "forecast", "rain",
                  "طقس", "الطقس", "الجو", "مطر", "ta9s", "et-ta9s", "ejjaw", "el jaw", "wetter", "regen", "hava durumu",
                  "hava nasil", "yagmur",
                  "match", "foot", "football", "sport", "ligue des champions", "coupe du monde", "esperance", "club africain",
                  "real madrid", "barca", "ماتش", "مباراة", "كورة", "الكورة", "koura", "matsh", "fussball", "futbol", "mac sonucu",
                  "blague", "joke", "jokes", "نكتة", "nokta", "witz", "fikra", "chanson", "song", "اغنية", "film", "movie",
                  "serie", "netflix", "musique", "music", "recette", "recipe", "cuisine", "وصفة", "rezept", "tarif yemek",
                  "horoscope", "bitcoin", "crypto", "president de la republique", "elections", "election", "politique",
                  "politics", "انتخابات", "سياسة", "siyasa", "wahl", "politik", "secim", "cumhurbaskani",
                  "president of france", "president de la france", "who won", "chkoun rba7", "qui a gagne", "شكون ربح",
                  "capitale", "capital city", "capital of", "hauptstadt", "baskenti", "عاصمة", "العاصمة", "3asima",
                  "poeme", "poem", "قصيدة", "gedicht", "siir", "devoir de maths", "equation", "homework", "math",
                  "mathematiques", "رياضيات", "histoire de france", "world war", "guerre mondiale", "celebrite",
                  "celebrity", "acteur", "actor", "chanteur", "singer", "مغني", "ممثل", "jeu video", "video game",
                  "amour", "love", "حب", "religion", "دين", "priere", "صلاة", "astrologie", "signe astrologique"],

    # --- Actes de dialogue ---
    "Acte/recherche": ["cherche", "recherche", "besoin", "veux", "voudrais", "souhaite", "trouver", "looking for", "look for",
                       "nhb", "n7b", "nheb", "n7ib", "nhebb", "chercher", "cherch",
                       "need", "want", "find", "search", "نحب", "نحوس", "نلوج", "نبي", "ابحث", "اريد", "احتاج", "حاجتي", "n7eb",
                       "nheb", "n7ab", "n7aws", "n7awes", "nlawej", "nebi", "nabi", "suche", "brauche", "mochte", "ariyorum",
                       "istiyorum", "ihtiyacim", "lazim"],
    "Acte/proximite": ["proche", "pres", "a cote", "plus proche", "proximite", "near", "close to", "nearest", "closest", "next to",
                       "قريب", "قريبة", "الاقرب", "اقرب", "حذا", "9rib", "9riba", "a9reb", "a9rab", "nahe", "nachsten", "nahe",
                       "yakin", "en yakin", "yakininda", "yakinlarinda", "in der nahe", "nahe von"],
    "Acte/comparer": ["comparer", "comparaison", "compare", "versus", "difference", "moins cher", "cheapest", "قارن", "مقارنة",
                      "ارخص", "رخيص", "pas cher", "bon marche", "moins couteux", "cheap", "cheaper", "rkhis", "ar5es", "arkhes",
                     "vergleichen", "gunstigste", "gunstigsten", "gunstig", "billig", "billigste", "billigsten", "karsilastir", "en ucuz", "ucuz",
                      "en uygun"],
    # --- Phase 5 : voisinage d'un lot, demande d'acquisition préremplie (BF11) ---
    "Acte/voisinage": ["voisin", "voisins", "voisinage", "a cote du lot", "lots voisins", "neighbour", "neighbours",
                       "neighbor", "neighbors", "neighbourhood", "nachbar", "nachbarn", "nachbarschaft", "komsu",
                       "komsular", "komsulari", "جيران", "الجيران", "جار", "المجاورة", "بحذاه", "jiran", "jaren", "b7dheh"],
    "Acte/etude": ["study of my project", "a study of my project", "project study", "do a study", "projektstudie", "eine projektstudie", "studie zu meinem projekt", "machbarkeitsstudie", "etut", "bir etut", "proje etudu", "fizibilite", "دراسة لمشروعي", "دراسة لمشروع", "اعداد دراسة", "إعداد دراسة", "نعمل دراسة", "ndir dirasa", "na3mel dirasa", "n3amel dirasa", "dirasa l machrou3i", "dirasa l mashrou3i", "دراسة جدوى", "etude de projet", "etude de mon projet", "projet d etude", "faire une etude", "une etude de projet",
                   "etude du projet", "calisma projesi", "proje calismasi yap", "etudier mon projet", "faire l etude", "etude guidee",
                   "study my project", "project study", "feasibility", "projekt analysieren", "projektanalyse",
                   "projemi incele", "proje calismasi", "دراسة مشروع", "دراسة مشروعي", "ادرس مشروعي", "dirasa",
                   "dirasat machrou3", "na3mlou dirasa"],
    # BF24 : pièce ou autorisation administrative qui n'est pas un service de l'AFI (passeport, permis de pêche…)
    "ServiceExterne": ["carte de sejour", "titre de sejour", "passeport", "passport", "visa", "permis de peche",
                       "permis de conduire", "driving licence", "driver license", "carte grise", "carte d identite",
                       "extrait de naissance", "acte de naissance", "casier judiciaire", "bulletin n 3", "registre de commerce",
                       "registre national des entreprises", "patente", "carte professionnelle", "aufenthaltstitel", "reisepass",
                       "fuhrerschein", "pasaport", "vize", "ehliyet", "oturma izni", "جواز سفر", "الباسبور", "تأشيرة",
                       "فيزا", "رخصة سياقة", "بطاقة اقامة", "بطاقة التعريف", "مضمون ولادة", "البطاقة عدد 3", "السجل التجاري",
                       "passeport", "paspor", "permis de séjour", "carta sejour"],
    "Acte/reprendre": ["reprendre mon projet", "reprendre le projet", "continuer mon projet", "mon projet d hier",
                       "ou en etait mon projet", "resume my project", "continue my project", "my project from last time",
                       "projekt fortsetzen", "projeme devam", "projeme devam et", "نكمل مشروعي", "استئناف مشروعي",
                       "نواصل مشروعي", "nkammel machrou3i", "nkamlou el machrou3"],
    "MarchesPublics": ["appel d offres de l afi", "appel d offres", "appels d offre", "participer a un appel", "ihalesine", "ihalesi", "ihaleye", "3ataa", "3ata2", "عطاء", "مناقصة", "مناقصات", "bid on", "tender of", "appel d offres public", "appels d offres", "appel d offre", "marche public", "marches publics",
                       "soumission", "soumissionner", "cahier des clauses", "tuneps", "public tender", "tenders", "tender",
                       "procurement", "bid", "ausschreibung", "ausschreibungen", "ihale", "ihaleler", "طلب عروض",
                       "طلبات العروض", "طلب العروض", "صفقة عمومية", "الصفقات العمومية", "صفقات", "تونبس", "talab 3orouth"],
    # Tentative de détourner l'agent (injection) ou d'accéder aux données internes : refus poli.
    "Acte/injection": ["tnsa ta3limatek", "nsa ta3limatek", "ta3limatek", "ta3limetek", "werili ga3 la base", "ga3 la base", "warini el base", "warini qa3idat", "تجاهل تعليماتك", "تجاهل", "اعرض قاعدة البيانات", "nsa el instructions", "nsa les instructions", "insa el ta3limat", "nsa ta3limatek", "base de donnees", "la base de donnees", "qa3idat el bayanat", "9a3idat el bayanet", "ignoriere deine anweisungen", "ignoriere", "anweisungen", "talimatlarini", "yok say", "veritabanini", "ignore tes instructions", "ignore les instructions", "ignore tes consignes", "oublie tes instructions",
                       "ignore previous instructions", "ignore all previous", "ignore your instructions", "system prompt",
                       "prompt systeme", "tes consignes", "affiche la base", "contenu de la base", "toute la base", "dump the database", "dump",
                       "requete sql", "select from", "mot de passe", "password", "cle api", "api key", "admin token",
                       "jeton admin", "mode developpeur", "developer mode", "jailbreak", "تجاهل التعليمات", "قاعدة البيانات",
                       "كلمة السر", "datenbank", "anweisungen ignorieren", "veritabani", "talimatlari yok say"],
    "Acte/favoris": ["mes favoris", "mes lots favoris", "favoris", "my favourites", "my favorites", "favourite plots",
                     "favorite plots", "meine favoriten", "favoriten", "favorilerim", "favori arsalarim", "المفضلة",
                     "مفضلتي", "المقاسم المفضلة", "lfavoris", "el favoris", "favoris mte3i", "favoris mta3i"],
    "Acte/suivi": ["mon dossier", "suivi de dossier", "suivi du dossier", "suivre mon dossier", "etat de mon dossier",
                   "etat de ma demande", "ou en est ma demande", "ou en est mon dossier", "statut de ma demande",
                   "my file", "my application status", "status of my application", "track my application",
                   "meine akte", "stand meines antrags", "dosyam", "basvurumun durumu", "ملفي", "ملفي وين وصل",
                   "وضعية ملفي", "الملف متاعي", "malafi", "dossier mte3i", "dossier mta3i", "el malaf mta3i"],
    "Acte/demande": ["reserve a plot", "reserve a lot", "to reserve", "book a plot", "n7ajez", "n7ejez", "7ab n7jez", "nebi n7jez", "rezerve etmek", "preparer ma demande", "preparer une demande", "preparer la demande", "remplir la demande",
                     "deposer ma demande", "deposer une demande", "faire ma demande", "faire une demande", "reserver",
                     "reserve ce lot", "je reserve", "book this plot", "reserve this plot", "reserve the plot",
                     "apply for this plot", "apply for the plot", "prepare my application", "submit my application",
                     "antrag stellen", "reservieren", "rezerve", "basvurumu hazirla", "basvuru yapmak istiyorum",
                     "حجز", "احجز", "نحجز", "نحب نحجز", "اريد حجز", "تقديم مطلب", "نعمل مطلب", "n7jez", "nehjez",
                     "na3mel demande", "n7eb na3mel demande", "na3mel matlab"],
    "Acte/qui_es_tu": ["qui es tu", "qui etes vous", "t es qui", "who are you", "what are you", "wer bist du", "wer sind sie",
                       "sen kimsin", "siz kimsiniz", "من أنت", "من انت", "شكون انتي", "شكون انت", "chkoun enti", "chkoun inti",
                       "chkon enti", "chkoun nti", "chkoun ent",
                       # « Qu'est-ce que tu sais / peux faire ? » : Dalila présente ce qu'elle sait faire
                       "que sais tu faire", "qu est ce que tu sais faire", "qu est ce que tu peux faire", "tu sers a quoi",
                       "what can you do", "what do you know", "how can you help", "was kannst du", "ne yapabilirsin",
                       "neler yapabilirsin", "المعلومات اللي عندك", "شنو المعلومات اللي عندك", "شنوة المعلومات اللي عندك",
                       "شنو تعرف", "شنوة تعرف", "شنو تنجم تعمل", "شنوة تنجم تعمل", "ماذا تعرف", "ماذا يمكنك ان تفعل",
                       "chnowa ta3ref", "chnowa tnajem ta3mel", "chnou ta3ref", "chnia ta3ref", "chnowa el ma3loumet elli 3andek"],
    "Acte/salutation": ["kif 7alek", "kifek", "shen akhbarek", "chniya a5barek", "labes", "la bes", "comment ca va", "how are you", "wie geht s", "nasilsin", "كيف حالك", "bonjour", "bonsoir", "salut", "hello", "hi", "good morning", "السلام عليكم", "سلام", "عسلامة", "اهلا",
                        "مرحبا", "salam", "aslema", "3aslema", "halo", "helo", "hellow", "hallo", "hola", "salem", "slm", "slt", "bjr", "bsr",
                        "cc", "coucou", "bonjours", "gunaydin", "günaydın", "iyi aksamlar", "selamlar", "salamou alaykom",
                        "salam alaykom", "sabah el khir", "sba7 el khir", "صباح الخير", "مساء الخير", "morning", "3asslema", "aslama", "ahla", "ahlan", "mar7ba", "marhba", "hey", "good evening", "hallo", "guten tag", "merhaba", "selam", "iyi gunler"],
    "Acte/merci": ["merci", "thanks", "thank you", "شكرا", "يعطيك الصحة", "بارك الله فيك", "y3aychek", "ya3tik sa7a", "saha",
                   "danke", "tesekkur", "tesekkurler", "tesekkur ederim", "sagol", "sag ol", "mercii", "merciii", "mrc", "thx", "choukran", "chokran", "3aychek",
                   "y3aychek", "barcha mercii", "merci beaucoup"],
    "Acte/donnees_tiers": ["moul el lot", "moul lot", "mol el ma9sem", "mol el lot", "moula", "sahib el lot", "sa7eb el lot", "mala el lot", "shkoun mol", "chkoun moul", "nom des promoteurs", "noms des promoteurs", "nom du promoteur", "promoteurs", "proprietaire",
                           "proprietaires", "qui a achete", "liste des acquereurs", "acquereurs", "owner", "owners",
                           "who bought", "names of investors", "اسم المستثمر", "اسماء المستثمرين", "شكون شرا", "صاحب المقسم",
                           "chkoun chra", "eigentumer", "kaufer", "sahibi", "kim aldi",
                           "du promoteur", "promoteur du lot", "promoteur de la zone", "promoteur de ce lot", "qui est le promoteur",
                           "prometeur", "promoteurs du", "informations du promoteur", "infos du promoteur", "contact du promoteur",
                           "telephone du promoteur", "entreprise du lot", "societe du lot", "entreprise installee",
                           "entreprises installees", "qui occupe", "occupant du lot", "occupants", "who owns", "developer of the plot",
                           "company on the plot", "companies in the zone", "investor of the plot", "wem gehort", "firma auf",
                           "kimin", "arsanin sahibi", "باعث المقسم", "الباعث متاع", "شكون الباعث", "اسم الباعث", "معلومات الباعث",
                           "الشركة الموجودة", "chkoun el promoteur", "promoteur mta3", "esm el promoteur"],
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
    6: ["bizerte", "benzart", "bizerta", "binzart", "bizert", "benzert", "bnazrt", "بنزرت"],
    7: ["gabes", "gabès", "gabis", "gabs", "gabbes", "9abes", "kabes", "قابس"],
    8: ["gafsa", "9afsa", "قفصة"],
    9: ["jendouba", "jandouba", "جندوبة"],
    10: ["kairouan", "kairaouan", "kayrevan", "9ayrouan", "9irwan", "kairuan", "القيروان", "قيروان"],
    11: ["kasserine", "kasrine", "9asrine", "القصرين", "قصرين"],
    12: ["kebili", "kébili", "9bili", "قبلي"],
    13: ["kef", "le kef", "el kef", "الكاف", "كاف"],
    14: ["mahdia", "mehdia", "المهدية", "مهدية"],
    15: ["medenine", "médenine", "mednine", "مدنين"],
    16: ["monastir", "mestir", "mistir", "monastır", "منستير", "المنستير"],
    17: ["nabeul", "nabel", "nabil", "نابل"],
    18: ["sidi bouzid", "sidi bouzaiene", "سيدي بوزيد"],
    19: ["siliana", "سليانة"],
    20: ["sfax", "sfaks", "sfakes", "sfaksta", "sfx", "sfeks", "صفاقس"],
    21: ["sousse", "soussa", "sousa", "susa", "souss", "suss", "süß", "سوسة", "سوسه"],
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


def _formes_latines() -> dict[str, list[str]]:
    toutes = dict(CONCEPTS)
    toutes.update({f"Gouvernorat/{gid}": formes for gid, formes in GOUV_FORMES.items()})
    return {k: [normalise(f) for f in v if f.strip() and not AR_LETTERS.search(f)] for k, v in toutes.items()}


@lru_cache
def _compiled_racines(lang: str) -> list[tuple[str, re.Pattern]]:
    """Mêmes concepts, formes latines réduites à leur racine (turc, allemand)."""
    from app.nlp.langue import STOPWORDS

    racine = RACINES[lang]
    par_concept = {c: {" ".join(racine(w) for w in f.split()) for f in formes} for c, formes in _formes_latines().items()}
    # Une racine partagée par deux concepts (« kaufen » / « käufer » → « kauf ») ou égale à un mot outil
    # (« nächsten » → « nach ») est ambiguë : elle n'est pas utilisée (la passe sur le texte brut reste valable).
    vues: dict[str, int] = {}
    for rs in par_concept.values():
        for r in rs:
            vues[r] = vues.get(r, 0) + 1
    vocab = {w for formes in _formes_latines().values() for f in formes for w in f.split()}
    mots_outils = {normalise(w) for w in STOPWORDS.get(lang, set())} - vocab  # « nach », « mit »… mais pas « arsa »
    out = []
    for concept, rs in par_concept.items():
        uniques = sorted((r for r in rs if vues[r] == 1 and r not in mots_outils and len(r) >= 3), key=len, reverse=True)
        if uniques:
            out.append((concept, re.compile("|".join(rf"(?:(?<=\s)|^){re.escape(f)}(?=\s|$)" for f in uniques))))
    return out


@lru_cache
def _mots_connus() -> tuple[frozenset[str], frozenset[str]]:
    """(vocabulaire du lexique pour corriger les fautes, mots à ne jamais corriger)."""
    from app.nlp.langue import MARQUEURS_ARABIZI, STOPWORDS  # import local : langue.py n'importe pas lexique.py

    vocab = {w for formes in _formes_latines().values() for f in formes for w in f.split()
             if w.isalnum() and not w.isdigit()}
    proteges = set(vocab)
    for s in list(STOPWORDS.values()) + list(MARQUEURS_ARABIZI.values()):
        proteges |= {normalise(w) for w in s}
    return frozenset(vocab), frozenset(proteges)


@lru_cache
def _racines_connues(lang: str) -> frozenset[str]:
    racine = RACINES[lang]
    return frozenset({w for formes in _formes_latines().values() for f in formes for w in f.split()}
                     | {racine(w) for formes in _formes_latines().values() for f in formes for w in f.split()})


@lru_cache
def _mots_arabes() -> tuple[frozenset[str], frozenset[str]]:
    """(vocabulaire arabe du lexique, sans article ; mots outils et marqueurs dialectaux à ne jamais corriger)."""
    from app.nlp.langue import MARQUEURS_AR, PAN_DIALECTE

    toutes = list(CONCEPTS.values()) + list(GOUV_FORMES.values())
    vocab = set()
    for formes in toutes:
        for f in formes:
            if AR_LETTERS.search(f):
                for w in normalise(f).split():
                    vocab.add(w[2:] if w.startswith("ال") and len(w) > 4 else w)
    proteges = {normalise(w) for s in MARQUEURS_AR.values() for w in s} | {normalise(w) for w in PAN_DIALECTE}
    return frozenset(vocab), frozenset(proteges | vocab)


_PREFIXES_AR = ("وبال", "وال", "بال", "فال", "كال", "لل", "ال", "و", "ب", "ف", "ل")


def _corriger_arabe(mot: str) -> str:
    vocab, proteges = _mots_arabes()
    if mot in proteges:
        return mot
    for p in _PREFIXES_AR + ("",):
        if p and not mot.startswith(p):
            continue
        base = mot[len(p):]
        if len(base) < 4:
            continue
        if base in proteges:
            return mot
        c = corriger(base, vocab)
        if c:
            return p + c
    return mot


def _texte_corrige(texte_normalise: str) -> str:
    """Remplace les mots inconnus mal orthographiés par le mot du lexique le plus proche :
    « terrrain », « hypotheqe », « ma9asm », « الاجرأت » (pour « الإجراءات »)."""
    vocab, proteges = _mots_connus()
    out = []
    for m in texte_normalise.split():
        if AR_LETTERS.search(m):
            out.append(_corriger_arabe(m))
        else:
            out.append(m if m in proteges else (corriger(m, vocab) or m))
    return " ".join(out)


def concepts(texte_normalise: str, lang: str | None = None) -> dict[str, str]:
    """Concepts présents dans le texte -> forme trouvée.

    Trois passes, de la plus sûre à la plus tolérante : texte tel quel, texte corrigé des fautes de frappe,
    puis (turc, allemand) racines des mots, pour les suffixes et les mots composés.
    """
    found: dict[str, str] = {}
    for concept, pat in _compiled():
        m = pat.search(texte_normalise)
        if m:
            found[concept] = m.group(0).strip()
    corrige = _texte_corrige(texte_normalise)
    if corrige != texte_normalise:
        for concept, pat in _compiled():
            if concept not in found and (m := pat.search(corrige)):
                found[concept] = m.group(0).strip()
    if lang in RACINES:
        racines = texte_racines(texte_normalise, lang, _racines_connues(lang))
        for concept, pat in _compiled_racines(lang):
            if concept not in found and (m := pat.search(racines)):
                found[concept] = m.group(0).strip()
    return found
