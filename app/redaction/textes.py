"""Gabarits de réponse multilingues (BF3, BF5, BNF1, BNF13).

Les chiffres, prix, noms de zones et balises sont insérés par le code : aucun moteur d'IA ne les réécrit,
donc la même question donne les mêmes zones et les mêmes chiffres dans toutes les langues.

Variantes : fr, en, de, tr, ar (arabe standard), tn / dz / ly (lettres arabes), tn_az / dz_az / ly_az (arabizi).
Repli si une phrase manque : dialecte en lettres arabes -> ar ; arabizi -> tn_az ; autre -> fr.
À FAIRE : faire relire les variantes tn, dz, ly et arabizi par des locuteurs natifs.
"""

M: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------------ recherche de lots
    "lots_entete": {
        "fr": "Lots disponibles pour votre recherche ({critere}) :",
        "en": "Available plots matching your search ({critere}):",
        "de": "Verfügbare Grundstücke für Ihre Suche ({critere}):",
        "tr": "Aramanıza uygun müsait arsalar ({critere}):",
        "ar": "المقاسم المتوفرة حسب بحثك ({critere}):",
        "tn": "هاذم المقاسم المتوفرة اللي يناسبوك ({critere}):",
        "dz": "هادو المقاسم لي كاينين ويناسبوك ({critere}):",
        "ly": "هذي المقاسم المتوفرة اللي تناسبك ({critere}):",
        "tn_az": "Hethom el ma9asem el mawjoudin elli ynasbouk ({critere}):",
        "dz_az": "Hadou el ma9asem li kaynin w ynasbouk ({critere}):",
        "ly_az": "Hadhi el ma9asem el mawjouda elli tnasbek ({critere}):",
    },
    "prix_sur_demande": {
        "fr": "prix sur demande", "en": "price on request", "de": "Preis auf Anfrage", "tr": "fiyat talep üzerine",
        "ar": "السعر عند الطلب", "tn": "السوم كي تطلبو", "dz": "السعر كي تطلبو", "ly": "السعر عند الطلب",
        "tn_az": "essoum ki totelbou", "dz_az": "es-si3r ki tetlbou", "ly_az": "es-si3r 3and et-talab",
    },
    "toute_tunisie": {
        "fr": "toute la Tunisie", "en": "all of Tunisia", "de": "ganz Tunesien", "tr": "tüm Tunus", "ar": "كامل تونس",
        "tn": "تونس الكل", "tn_az": "tounes el kol", "dz_az": "tounes kamla", "ly_az": "tounes kamla",
    },
    "environ_m2": {
        "fr": "environ {surface} m²", "en": "about {surface} m²", "de": "ca. {surface} m²", "tr": "yaklaşık {surface} m²",
        "ar": "حوالي {surface} م²", "tn": "قريب {surface} متر مربع", "tn_az": "9rib {surface} m²", "dz_az": "ta9riban {surface} m²",
        "ly_az": "ta9riban {surface} m²",
    },
    "aucun_lot": {
        "fr": "Je ne trouve aucun lot disponible pour ce critère dans les données de l'AFI.",
        "en": "I can't find any available plot matching this criterion in AFI's data.",
        "de": "In den Daten der AFI finde ich kein verfügbares Grundstück für dieses Kriterium.",
        "tr": "AFI verilerinde bu kritere uygun müsait arsa bulamadım.",
        "ar": "لا يوجد في معطيات الوكالة أي مقسم متوفر يستجيب لهذا المعيار.",
        "tn": "ما لقيت حتى مقسم متوفر بالشرط هذا في معطيات الوكالة.",
        "tn_az": "Ma l9it 7atta ma9sem mawjoud bel chart hedha fi mo3tayet el AFI.",
        "dz_az": "Ma l9it hatta ma9sem kayen b had ech-chart fi les données ta3 AFI.",
        "ly_az": "Ma lgit 7atta ma9sem metwaffer b ech-chart hadha fi bayanat el AFI.",
    },
    "plus_proches_surface": {
        "fr": "Aucun lot n'a exactement cette superficie ; voici les plus proches.",
        "en": "No plot has exactly this size; here are the closest ones.",
        "de": "Kein Grundstück hat genau diese Größe; hier die nächstliegenden.",
        "tr": "Tam bu büyüklükte arsa yok; en yakın olanlar şunlar.",
        "ar": "لا يوجد مقسم بهذه المساحة بالضبط، وهذه أقرب المساحات.",
        "tn": "ما فماش مقسم بالمساحة هاذي بالضبط، هاذم الأقرب ليها.",
        "tn_az": "Ma famech ma9sem bel mesa7a hedhi bel dhabt, hethom el a9reb liha.",
    },
    "dr_note": {
        "fr": "En zone de développement régional : {zones}. L'aide de l'État y est déduite du prix du terrain et des primes à l'investissement sont prévues.",
        "en": "In a regional development zone: {zones}. State aid is deducted from the land price there, and investment grants apply.",
        "de": "Im Regionalentwicklungsgebiet: {zones}. Die staatliche Hilfe wird dort vom Grundstückspreis abgezogen, und es gibt Investitionsprämien.",
        "tr": "Bölgesel kalkınma bölgesinde: {zones}. Devlet desteği arsa fiyatından düşülür ve yatırım teşvikleri uygulanır.",
        "ar": "في منطقة تنمية جهوية: {zones}. تُطرح منحة الدولة من ثمن الأرض وتُمنح حوافز للاستثمار.",
        "tn": "في منطقة تنمية جهوية: {zones}. الدولة تنقص من سوم الأرض وفما منح للاستثمار.",
        "tn_az": "Fi mante9a tanmia jahawiya: {zones}. Ed-dawla tna99es men soum el ardh w famma mna7 lel istithmar.",
    },
    "avertissement_prix": {
        "fr": "Prix et disponibilités issus des données de l'AFI, à titre indicatif : l'attribution est décidée par la commission d'attribution de l'AFI.",
        "en": "Prices and availability come from AFI's data and are indicative: plots are allocated by AFI's allocation committee.",
        "de": "Preise und Verfügbarkeit stammen aus den Daten der AFI und sind unverbindlich: Über die Vergabe entscheidet die Vergabekommission der AFI.",
        "tr": "Fiyatlar ve müsaitlik AFI verilerinden alınmıştır ve bilgi amaçlıdır: Tahsis kararını AFI tahsis komisyonu verir.",
        "ar": "الأسعار والتوفر مأخوذة من معطيات الوكالة وهي للإعلام فقط: لجنة الإسناد بالوكالة هي التي تقرر الإسناد.",
        "tn": "الأسوام والتوفر من معطيات الوكالة وهوما للإعلام برك: لجنة الإسناد هي اللي تقرر.",
        "tn_az": "El aswem w et-tawaffor men mo3tayet el AFI w houma lel i3lem bark: lajnet el isned hiya elli t9arrer.",
    },
    "proposer_pieces": {
        "fr": "Voulez-vous la liste des pièces à fournir et les délais ?",
        "en": "Would you like the list of required documents and the deadlines?",
        "de": "Möchten Sie die Liste der erforderlichen Unterlagen und die Fristen?",
        "tr": "Gerekli belgelerin listesini ve süreleri ister misiniz?",
        "ar": "هل تريد قائمة الوثائق المطلوبة والآجال؟",
        "tn": "تحب قائمة الوثائق المطلوبة والآجال؟",
        "tn_az": "T7eb lista mta3 el wtha2e9 el matlouba w el 2ajel?",
        "dz_az": "T7eb la liste ta3 el wata2i9 w el 2ajal?",
        "ly_az": "Tebi 9a2imat el wtha2e9 w el 2ajal?",
    },
    "choix_pieces": {"fr": "Pièces et délais", "en": "Documents and deadlines", "de": "Unterlagen und Fristen",
                     "tr": "Belgeler ve süreler", "ar": "الوثائق والآجال", "tn": "الوثائق والآجال",
                     "tn_az": "el wtha2e9 w el 2ajel", "dz_az": "el wata2i9 w el 2ajal", "ly_az": "el wtha2e9 w el 2ajal"},
    "choix_avantages": {"fr": "Avantages et primes", "en": "Incentives and grants", "de": "Förderungen und Prämien",
                        "tr": "Teşvikler ve hibeler", "ar": "الحوافز والمنح", "tn": "الامتيازات والمنح",
                        "tn_az": "el imtiyazat w el mna7", "dz_az": "el imtiyazat w el mina7", "ly_az": "el 7awafez w el mina7"},
    # ------------------------------------------------------------------ questions guidées
    "question_lieu": {
        "fr": "Dans quelle région souhaitez-vous vous implanter ?",
        "en": "In which region would you like to set up?",
        "de": "In welcher Region möchten Sie sich ansiedeln?",
        "tr": "Hangi bölgeye yerleşmek istiyorsunuz?",
        "ar": "في أي ولاية تريد إقامة مشروعك؟",
        "tn": "في أنا ولاية تحب تعمل مشروعك؟",
        "dz": "في واش من ولاية تحب دير مشروعك؟",
        "ly": "في أي ولاية تبي تدير مشروعك؟",
        "tn_az": "Fi ena wileya t7eb ta3mel machrou3ek?",
        "dz_az": "Fi wach men wilaya t7eb dir machrou3ek?",
        "ly_az": "Fi ay wilaya tebi tdir mashrou3ek?",
    },
    "question_surface": {
        "fr": "Quelle superficie de terrain vous faut-il ?",
        "en": "What plot size do you need?",
        "de": "Welche Grundstücksgröße benötigen Sie?",
        "tr": "Ne büyüklükte bir arsaya ihtiyacınız var?",
        "ar": "ما هي مساحة الأرض التي تحتاجها؟",
        "tn": "قداش تستحق مساحة؟",
        "dz": "شحال تحتاج من مساحة؟",
        "ly": "قداش تبي مساحة؟",
        "tn_az": "9addech testa7a9 mesa7a?",
        "dz_az": "Ch7al t7taj men mesa7a?",
        "ly_az": "Gaddesh tebi mesa7a?",
    },
    "peu_importe": {"fr": "Peu importe", "en": "No preference", "de": "Egal", "tr": "Fark etmez", "ar": "لا يهم",
                    "tn": "كيف كيف", "tn_az": "kif kif", "dz_az": "kima tji", "ly_az": "kif kif"},
    "choix_service_question": {
        "fr": "Je vais vous orienter vers le bon service de l'AFI. De quoi avez-vous besoin exactement ?",
        "en": "I'll direct you to the right AFI service. What exactly do you need?",
        "de": "Ich leite Sie zum richtigen Dienst der AFI. Was genau benötigen Sie?",
        "tr": "Sizi doğru AFI hizmetine yönlendireceğim. Tam olarak neye ihtiyacınız var?",
        "ar": "سأوجهك إلى الخدمة المناسبة بالوكالة. ما الذي تحتاجه بالضبط؟",
        "tn": "باش نوجهك للخدمة الصحيحة متاع الوكالة. شنوة تستحق بالضبط؟",
        "dz": "راح نوجهك للخدمة الصحيحة تاع الوكالة. واش تحتاج بالضبط؟",
        "ly": "باش نوجهك للخدمة الصح متاع الوكالة. شن تبي بالضبط؟",
        "tn_az": "Bech nwajhek lel khedma es-s7i7a mta3 el AFI. Chnowa testa7a9 bel dhabt?",
        "dz_az": "Ra7 nwajhek lel khedma es-s7i7a ta3 AFI. Wach t7taj bel dhabt?",
        "ly_az": "Bash nwajhek lel khedma es-sa7 mta3 el AFI. Shen tebi bel dhabt?",
    },
    "autre_besoin": {"fr": "Autre besoin", "en": "Something else", "de": "Etwas anderes", "tr": "Başka bir şey",
                     "ar": "حاجة أخرى", "tn": "حاجة أخرى", "tn_az": "7aja okhra", "dz_az": "7aja khra", "ly_az": "7aja thanya"},
    # ------------------------------------------------------------------ services de l'AFI
    "frais": {"fr": "Frais : {frais} DT", "en": "Fee: {frais} TND", "de": "Gebühr: {frais} TND", "tr": "Ücret: {frais} TND",
              "ar": "المعاليم: {frais} د", "tn": "المعاليم: {frais} د", "tn_az": "El ma3alim: {frais} DT"},
    "frais_par_copie": {"fr": "Frais : {frais} DT par copie", "en": "Fee: {frais} TND per copy",
                        "de": "Gebühr: {frais} TND pro Kopie", "tr": "Ücret: kopya başına {frais} TND",
                        "ar": "المعاليم: {frais} د عن كل نسخة", "tn": "المعاليم: {frais} د على كل نسخة",
                        "tn_az": "El ma3alim: {frais} DT 3la kol nos5a"},
    "depot": {
        "fr": "Où déposer : bureau d'ordre central de l'AFI (9 et 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère) ou délégations régionales, demande adressée au PDG de l'AFI.",
        "en": "Where to apply: AFI's central registry office (9 & 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère) or regional offices, with a request addressed to AFI's CEO.",
        "de": "Einreichung: Zentrales Eingangsbüro der AFI (9 & 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère) oder Regionalvertretungen, Antrag an den Generaldirektor der AFI.",
        "tr": "Başvuru yeri: AFI merkez evrak bürosu (9 & 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère) veya bölge temsilcilikleri; dilekçe AFI Genel Müdürü'ne hitaben.",
        "ar": "مكان الإيداع: مكتب الضبط المركزي للوكالة (9 و13 نهج شط مريم، مونبليزير، 1002 تونس البلفدير) أو الإدارات الجهوية، بمطلب باسم الرئيس المدير العام للوكالة.",
        "tn": "وين تحط الملف: مكتب الضبط المركزي متاع الوكالة (9 و13 نهج شط مريم، مونبليزير، 1002 تونس البلفدير) ولا الإدارات الجهوية، بمطلب باسم الرئيس المدير العام.",
        "tn_az": "Win t7ott el malaf: mekteb edh-dhabt el markazi mta3 el AFI (9 w 13 nahj Chott Mariem, Montplaisir, 1002 Tunis Belvédère) wala el idarat el jahawiya, b matlab b esm el PDG.",
    },
    "texte_officiel": {
        "fr": "Texte officiel :", "en": "Official text:", "de": "Amtlicher Text:",
        "tr": "Resmî metin:", "ar": "النص الرسمي:", "tn": "النص الرسمي:",
        "tn_az": "En-nass er-rasmi:", "dz_az": "En-nass er-rasmi:", "ly_az": "En-nass er-rasmi:",
    },
    "source": {"fr": "Source", "en": "Source", "de": "Quelle", "tr": "Kaynak", "ar": "المصدر", "tn": "المصدر",
               "tn_az": "El masdar", "dz_az": "El masdar", "ly_az": "El masdar"},
    # ------------------------------------------------------------------ proximité
    "proximite_entete": {
        "fr": "Zones industrielles les plus proches d'un {commodite} (distances des données de l'AFI) :",
        "en": "Industrial zones closest to a {commodite} (distances from AFI's data):",
        "de": "Industriezonen am nächsten an einem {commodite} (Entfernungen laut AFI-Daten):",
        "tr": "{commodite} en yakın sanayi bölgeleri (mesafeler AFI verilerinden):",
        "ar": "المناطق الصناعية الأقرب إلى {commodite} (المسافات من معطيات الوكالة):",
        "tn": "المناطق الصناعية الأقرب لل{commodite} (المسافات من معطيات الوكالة):",
        "tn_az": "El manate9 es-sina3iya el a9reb lel {commodite} (el masafet men mo3tayet el AFI):",
        "dz_az": "Les zones industrielles li 9rib lel {commodite} (el masafat men les données ta3 AFI):",
        "ly_az": "El manate9 es-sina3iya el a9rab lel {commodite} (el masafat men bayanat el AFI):",
    },
    "lots_dispo_n": {"fr": "{n} lots disponibles", "en": "{n} plots available", "de": "{n} verfügbare Grundstücke",
                     "tr": "{n} müsait arsa", "ar": "{n} مقاسم متوفرة", "tn": "{n} مقاسم متوفرة",
                     "tn_az": "{n} ma9asem mawjoudin", "dz_az": "{n} ma9asem kaynin", "ly_az": "{n} ma9asem metwaffra"},
    "a_km": {"fr": "à {km} km", "en": "{km} km away", "de": "{km} km entfernt", "tr": "{km} km uzaklıkta",
             "ar": "على بعد {km} كلم", "tn": "على {km} كلم", "tn_az": "3la {km} km", "dz_az": "3la {km} km", "ly_az": "3la {km} km"},
    # ------------------------------------------------------------------ fiche zone
    "zone_gouv": {"fr": "Gouvernorat : {gouv}", "en": "Governorate: {gouv}", "de": "Gouvernorat: {gouv}", "tr": "Vilayet: {gouv}",
                  "ar": "الولاية: {gouv}", "tn": "الولاية: {gouv}", "tn_az": "El wileya: {gouv}"},
    "zone_prix": {"fr": "Prix : {prix}", "en": "Price: {prix}", "de": "Preis: {prix}", "tr": "Fiyat: {prix}",
                  "ar": "السعر: {prix}", "tn": "السوم: {prix}", "tn_az": "Es-soum: {prix}"},
    "zone_dispo": {"fr": "Disponibilité : {n} lots disponibles, {surface} m² au total",
                   "en": "Availability: {n} plots available, {surface} m² in total",
                   "de": "Verfügbarkeit: {n} Grundstücke, insgesamt {surface} m²",
                   "tr": "Müsaitlik: {n} arsa, toplam {surface} m²",
                   "ar": "التوفر: {n} مقاسم متوفرة، بمساحة جملية {surface} م²",
                   "tn": "التوفر: {n} مقاسم متوفرة، في الكل {surface} م²",
                   "tn_az": "Et-tawaffor: {n} ma9asem mawjoudin, fel kol {surface} m²"},
    "zone_dr": {"fr": "Zone de développement régional (groupe {g})", "en": "Regional development zone (group {g})",
                "de": "Regionalentwicklungsgebiet (Gruppe {g})", "tr": "Bölgesel kalkınma bölgesi ({g}. grup)",
                "ar": "منطقة تنمية جهوية (المجموعة {g})", "tn": "منطقة تنمية جهوية (المجموعة {g})",
                "tn_az": "Mante9a tanmia jahawiya (el majmou3a {g})"},
    "zone_littoral": {"fr": "Zone littorale / Grand Tunis (hors développement régional)",
                      "en": "Coastal / Greater Tunis zone (not a regional development zone)",
                      "de": "Küstengebiet / Groß-Tunis (kein Regionalentwicklungsgebiet)",
                      "tr": "Kıyı / Büyük Tunus bölgesi (bölgesel kalkınma dışı)",
                      "ar": "منطقة ساحلية / تونس الكبرى (خارج التنمية الجهوية)",
                      "tn": "منطقة ساحلية / تونس الكبرى (موش تنمية جهوية)",
                      "tn_az": "Mante9a sa7iliya / Tounes el kobra (moch tanmia jahawiya)"},
    "zone_acces": {"fr": "Accès", "en": "Access", "de": "Anbindung", "tr": "Ulaşım", "ar": "النفاذ", "tn": "الطرقات والنفاذ",
                   "tn_az": "El wousoul"},
    "zone_docs": {"fr": "Cahier des charges et plan de lotissement", "en": "Specifications and subdivision plan",
                  "de": "Lastenheft und Parzellierungsplan", "tr": "Şartname ve parselasyon planı",
                  "ar": "كراس الشروط ومثال التقسيم", "tn": "كراس الشروط ومثال التقسيم", "tn_az": "Korras ech-chorout w el mithel"},
    # ------------------------------------------------------------------ commodités
    "c_port": {"fr": "port", "en": "port", "de": "Hafen", "tr": "limana", "ar": "ميناء", "tn": "ميناء", "tn_az": "port",
               "dz_az": "port", "ly_az": "mina"},
    "c_aeroport": {"fr": "aéroport", "en": "airport", "de": "Flughafen", "tr": "havalimanına", "ar": "مطار", "tn": "مطار",
                   "tn_az": "matar", "dz_az": "matar", "ly_az": "matar"},
    "c_gare": {"fr": "gare", "en": "railway station", "de": "Bahnhof", "tr": "tren istasyonuna", "ar": "محطة قطار",
               "tn": "محطة ترينو", "tn_az": "gare", "dz_az": "gare", "ly_az": "ma7attat 9tar"},
    "c_autoroute": {"fr": "autoroute", "en": "motorway", "de": "Autobahn", "tr": "otoyola", "ar": "طريق سيارة",
                    "tn": "أوتوروت", "tn_az": "autoroute", "dz_az": "autoroute", "ly_az": "tari9 sarie3"},
    "c_gaz": {"fr": "réseau de gaz", "en": "gas network", "de": "Gasnetz", "tr": "doğalgaz şebekesine", "ar": "شبكة غاز",
              "tn": "شبكة غاز", "tn_az": "réseau gaz", "dz_az": "réseau gaz", "ly_az": "chabakat ghaz"},
    # ------------------------------------------------------------------ incitations
    "dr_incitations": {
        "fr": "Zone de développement régional, groupe {g} — avantages prévus par la loi n° 2016-71 : prime d'investissement de {p} % (plafond {pl} MDT) ; prise en charge de {i} % des travaux d'infrastructure (dans la limite de 10 % du coût du projet, plafond {ip} MDT) ; exonération totale de l'impôt sur les sociétés pendant {is} ans, puis {tx} % ; exonération des charges patronales de sécurité sociale pendant {cn} ans. Le total des primes ne peut dépasser le tiers du coût de l'investissement (plafond 5 MDT).",
        "en": "Regional development zone, group {g} — incentives under Law No. 2016-71: investment grant of {p}% (cap {pl} MTND); {i}% of infrastructure works covered (within 10% of project cost, cap {ip} MTND); full corporate tax exemption for {is} years, then {tx}%; employer social-security contributions exempted for {cn} years. Total grants may not exceed one third of the investment cost (cap 5 MTND).",
        "de": "Regionalentwicklungsgebiet, Gruppe {g} — Vorteile nach Gesetz Nr. 2016-71: Investitionsprämie von {p} % (Obergrenze {pl} Mio. TND); Übernahme von {i} % der Infrastrukturarbeiten (max. 10 % der Projektkosten, Obergrenze {ip} Mio. TND); vollständige Körperschaftsteuerbefreiung für {is} Jahre, danach {tx} %; Befreiung von Arbeitgeberbeiträgen zur Sozialversicherung für {cn} Jahre. Alle Prämien zusammen höchstens ein Drittel der Investitionskosten (max. 5 Mio. TND).",
        "tr": "Bölgesel kalkınma bölgesi, {g}. grup — 2016-71 sayılı Kanun kapsamındaki teşvikler: %{p} yatırım hibesi (üst sınır {pl} milyon TND); altyapı işlerinin %{i}'i (proje maliyetinin %10'u ile sınırlı, üst sınır {ip} milyon TND); {is} yıl boyunca kurumlar vergisinden tam muafiyet, ardından %{tx}; {cn} yıl işveren sosyal güvenlik primi muafiyeti. Toplam hibeler yatırım maliyetinin üçte birini geçemez (üst sınır 5 milyon TND).",
        "ar": "منطقة تنمية جهوية، المجموعة {g} — الحوافز حسب القانون عدد 71 لسنة 2016: منحة استثمار بنسبة {p}% (سقف {pl} م.د)؛ تكفل بـ {i}% من أشغال البنية التحتية (في حدود 10% من كلفة المشروع، سقف {ip} م.د)؛ إعفاء كلي من الضريبة على الشركات لمدة {is} سنوات ثم {tx}%؛ إعفاء من المساهمة الأعرافية في الضمان الاجتماعي لمدة {cn} سنوات. لا يتجاوز مجموع المنح ثلث كلفة الاستثمار (سقف 5 م.د).",
        "tn": "منطقة تنمية جهوية، المجموعة {g} — الامتيازات حسب القانون عدد 71 لسنة 2016: منحة استثمار {p}% (السقف {pl} مليون دينار)؛ الدولة تخلص {i}% من أشغال البنية التحتية (في حدود 10% من كلفة المشروع، السقف {ip} مليون)؛ ما تخلصش الضريبة على الشركات {is} سنين ومن بعد {tx}%؛ ما تخلصش مساهمة الأعراف في الكنام/الضمان الاجتماعي {cn} سنين. المنح الكل ما يفوتوش ثلث كلفة الاستثمار (السقف 5 مليون).",
        "tn_az": "Mante9a tanmia jahawiya, el majmou3a {g} — el imtiyazat 7asb el 9anoun 2016-71: mon7et istithmar {p}% (es-sa9f {pl} malyoun dinar); ed-dawla tkhalles {i}% men achghal el bonya et-ta7tiya (fi 7doud 10% men kolfet el machrou3, es-sa9f {ip} malyoun); ma tkhallasch ed-dariba 3al charikat {is} snin w ba3d {tx}%; ma tkhallasch mousahmet el a3raf fel CNSS {cn} snin. El mna7 el kol ma yfoutouch thoulth kolfet el istithmar (es-sa9f 5 malyoun).",
    },
    "littoral_incitations": {
        "fr": "Zone littorale / Grand Tunis : pas de prime de développement régional ni de réduction du prix du terrain. D'autres incitations restent possibles selon le projet (secteur prioritaire, performance économique, développement durable, recherche et développement).",
        "en": "Coastal / Greater Tunis zone: no regional development grant and no land-price reduction. Other incentives may apply depending on the project (priority sector, economic performance, sustainable development, R&D).",
        "de": "Küstengebiet / Groß-Tunis: keine Regionalentwicklungsprämie und keine Ermäßigung des Grundstückspreises. Je nach Projekt sind andere Förderungen möglich (prioritärer Sektor, wirtschaftliche Leistung, nachhaltige Entwicklung, F&E).",
        "tr": "Kıyı / Büyük Tunus bölgesi: bölgesel kalkınma hibesi ve arsa fiyatı indirimi yok. Projeye göre başka teşvikler mümkündür (öncelikli sektör, ekonomik performans, sürdürülebilir kalkınma, Ar-Ge).",
        "ar": "منطقة ساحلية / تونس الكبرى: لا منحة تنمية جهوية ولا تخفيض في ثمن الأرض. تبقى حوافز أخرى ممكنة حسب المشروع (قطاع ذو أولوية، الأداء الاقتصادي، التنمية المستدامة، البحث والتطوير).",
        "tn": "منطقة ساحلية / تونس الكبرى: ما فماش منحة تنمية جهوية ولا تنقيص في سوم الأرض. أما تنجم تاخو امتيازات أخرى حسب المشروع (قطاع أولوية، الأداء الاقتصادي، التنمية المستدامة، البحث والتطوير).",
        "tn_az": "Mante9a sa7iliya / Tounes el kobra: ma famech mon7et tanmia jahawiya wala tna9is fi soum el ardh. Ama tnajjem takhou imtiyazat okhra 7asb el machrou3 (9ita3 awlawiya, el ada2 el i9tisadi, et-tanmia el mustadama, el ba7th).",
    },
    "secteur_prioritaire": {
        "fr": "Votre activité relève d'un secteur prioritaire ({libelle}) : prime de 15 % de l'augmentation de la valeur ajoutée (plafond 1 MDT).",
        "en": "Your activity is a priority sector ({libelle}): 15% value-added grant (cap 1 MTND).",
        "de": "Ihre Tätigkeit gehört zu einem prioritären Sektor ({libelle}): Prämie von 15 % (Obergrenze 1 Mio. TND).",
        "tr": "Faaliyetiniz öncelikli bir sektördür ({libelle}): %15 katma değer hibesi (üst sınır 1 milyon TND).",
        "ar": "نشاطك ضمن القطاعات ذات الأولوية ({libelle}): منحة بنسبة 15% (سقف 1 م.د).",
        "tn": "النشاط متاعك من القطاعات ذات الأولوية ({libelle}): منحة 15% (السقف 1 مليون).",
        "tn_az": "En-nachat mta3ek men el 9ita3at dhat el awlawiya ({libelle}): mon7a 15% (es-sa9f 1 malyoun).",
    },
    "secteur_exclu_dr": {
        "fr": "Attention : « {libelle} » fait partie des activités exclues des avantages du développement régional (liste TIA). La première transformation (conserves, huile d'olive, conditionnement…) relève de l'APIA et reste éligible à sa prime de développement régional.",
        "en": "Note: “{libelle}” is excluded from regional development incentives (TIA list). First processing (canning, olive oil, packaging…) falls under APIA and remains eligible for its regional development grant.",
        "de": "Hinweis: „{libelle}“ ist von den Vorteilen der Regionalentwicklung ausgeschlossen (TIA-Liste). Die Erstverarbeitung (Konserven, Olivenöl, Verpackung…) fällt unter die APIA und bleibt für deren Regionalentwicklungsprämie förderfähig.",
        "tr": "Dikkat: “{libelle}” bölgesel kalkınma teşviklerinden hariçtir (TIA listesi). İlk işleme (konserve, zeytinyağı, paketleme…) APIA kapsamındadır ve onun bölgesel kalkınma hibesinden yararlanabilir.",
        "ar": "تنبيه: «{libelle}» من الأنشطة المستثناة من امتيازات التنمية الجهوية (قائمة الهيئة التونسية للاستثمار). أما التحويل الأولي (تعليب، زيت الزيتون، تكييف…) فهو من مشمولات وكالة النهوض بالاستثمارات الفلاحية ويبقى منتفعًا بمنحتها للتنمية الجهوية.",
        "tn": "رد بالك: «{libelle}» مستثنى من امتيازات التنمية الجهوية (قائمة TIA). أما التحويل الأولي (تعليب، زيت زيتون، تكييف…) تابع للـAPIA ويبقى ينجم ياخو منحة التنمية الجهوية متاعها.",
        "tn_az": "Redd belek: « {libelle} » mostathna men imtiyazat et-tanmia el jahawiya (lista TIA). Ama et-ta7wil el awwali (ta3lib, zit zitoun…) tebe3 lel APIA w yab9a ynajjem yekhou mon7et et-tanmia el jahawiya mte3ha.",
    },
    "organisme": {
        "fr": "Organisme compétent pour déclarer votre projet et demander les primes : {sigle} — {nom}{url}.",
        "en": "Competent body to declare your project and apply for grants: {sigle} — {nom}{url}.",
        "de": "Zuständige Stelle für die Anmeldung Ihres Projekts und die Prämien: {sigle} — {nom}{url}.",
        "tr": "Projenizi beyan etmek ve hibelere başvurmak için yetkili kurum: {sigle} — {nom}{url}.",
        "ar": "الهيكل المختص للتصريح بمشروعك وطلب المنح: {sigle} — {nom}{url}.",
        "tn": "الهيكل اللي تصرح عندو بالمشروع وتطلب المنح: {sigle} — {nom}{url}.",
        "tn_az": "El haykel elli tsarra7 3andou bel machrou3 w totlob el mna7: {sigle} — {nom}{url}.",
    },
    "fonds_propres": {
        "fr": "Fonds propres exigés pour les primes : au moins {min} % du coût d'investissement, {petit} % si le coût ne dépasse pas {seuil} MDT (décret n° 2024-182).",
        "en": "Own funds required for grants: at least {min}% of the investment cost, {petit}% if the cost does not exceed {seuil} MTND (Decree No. 2024-182).",
        "de": "Erforderliches Eigenkapital für Prämien: mindestens {min} % der Investitionskosten, {petit} % bis {seuil} Mio. TND (Dekret Nr. 2024-182).",
        "tr": "Hibeler için gereken öz sermaye: yatırım maliyetinin en az %{min}'u; maliyet {seuil} milyon TND'yi aşmıyorsa %{petit} (2024-182 sayılı Kararname).",
        "ar": "الأموال الذاتية المطلوبة للانتفاع بالمنح: {min}% على الأقل من كلفة الاستثمار، و{petit}% إذا لم تتجاوز الكلفة {seuil} م.د (الأمر عدد 182 لسنة 2024).",
        "tn": "التمويل الذاتي المطلوب باش تاخو المنح: {min}% على الأقل من كلفة الاستثمار، و{petit}% كان الكلفة ما تفوتش {seuil} مليون (الأمر 2024-182).",
        "tn_az": "Et-tamwil edh-dhati el matloub bech takhou el mna7: {min}% 3al a9al men kolfet el istithmar, w {petit}% ken el kolfa ma tfoutech {seuil} malyoun (decret 2024-182).",
    },
    "meilleures_incitations": {
        "fr": "Les avantages les plus élevés sont ceux des zones de développement régional du groupe 2 : prime d'investissement de {p2} % (contre {p1} % en groupe 1), prise en charge de {i2} % des travaux d'infrastructure (contre {i1} %), exonération d'impôt sur les sociétés pendant {is2} ans (contre {is1} ans). Zones du groupe 2 qui ont des lots disponibles :",
        "en": "The highest incentives are in group 2 regional development zones: {p2}% investment grant (vs {p1}% in group 1), {i2}% of infrastructure works covered (vs {i1}%), corporate tax exemption for {is2} years (vs {is1}). Group 2 zones with available plots:",
        "de": "Die höchsten Vorteile bieten Regionalentwicklungsgebiete der Gruppe 2: Investitionsprämie {p2} % (statt {p1} % in Gruppe 1), {i2} % der Infrastrukturarbeiten (statt {i1} %), Körperschaftsteuerbefreiung für {is2} Jahre (statt {is1}). Zonen der Gruppe 2 mit verfügbaren Grundstücken:",
        "tr": "En yüksek teşvikler 2. grup bölgesel kalkınma bölgelerindedir: %{p2} yatırım hibesi (1. grupta %{p1}), altyapı işlerinin %{i2}'i (1. grupta %{i1}), {is2} yıl kurumlar vergisi muafiyeti (1. grupta {is1}). Müsait arsası olan 2. grup bölgeler:",
        "ar": "أعلى الامتيازات هي امتيازات مناطق التنمية الجهوية من المجموعة 2: منحة استثمار {p2}% (مقابل {p1}% في المجموعة 1)، تكفل بـ{i2}% من أشغال البنية التحتية (مقابل {i1}%)، إعفاء من الضريبة على الشركات لمدة {is2} سنوات (مقابل {is1}). مناطق المجموعة 2 التي فيها مقاسم متوفرة:",
        "tn": "أكبر الامتيازات هي متاع مناطق التنمية الجهوية في المجموعة 2: منحة استثمار {p2}% (عوض {p1}% في المجموعة 1)، الدولة تخلص {i2}% من أشغال البنية التحتية (عوض {i1}%)، وما تخلصش الضريبة على الشركات {is2} سنين (عوض {is1}). مناطق المجموعة 2 اللي فيها مقاسم متوفرة:",
        "tn_az": "Akber el imtiyazat houma mta3 manate9 et-tanmia el jahawiya fel majmou3a 2: mon7et istithmar {p2}% (3wedh {p1}% fel majmou3a 1), ed-dawla tkhalles {i2}% men achghal el bonya et-ta7tiya (3wedh {i1}%), w ma tkhallasch ed-dariba 3al charikat {is2} snin (3wedh {is1}). Manate9 el majmou3a 2 elli fihom ma9asem mawjoudin:",
    },
    "prime_courte": {
        "fr": "prime d'investissement de {p} % (plafond {pl} MDT)", "en": "investment grant of {p}% (cap {pl} MTND)",
        "de": "Investitionsprämie {p} % (max. {pl} Mio. TND)", "tr": "%{p} yatırım hibesi (üst sınır {pl} milyon TND)",
        "ar": "منحة استثمار {p}% (سقف {pl} م.د)", "tn": "منحة استثمار {p}% (السقف {pl} مليون)",
        "tn_az": "mon7et istithmar {p}% (es-sa9f {pl} malyoun)",
    },
    "zone_inconnue_incitations": {
        "fr": "Les avantages dépendent de la zone : en zone de développement régional, l'aide de l'État est déduite du prix du terrain et des primes (groupe 1 ou 2) s'ajoutent. Indiquez-moi une zone ou une région pour un calcul précis.",
        "en": "Incentives depend on the zone: in a regional development zone, State aid is deducted from the land price and grants (group 1 or 2) apply. Tell me a zone or region for precise figures.",
        "de": "Die Vorteile hängen von der Zone ab: In Regionalentwicklungsgebieten wird die staatliche Hilfe vom Grundstückspreis abgezogen, dazu kommen Prämien (Gruppe 1 oder 2). Nennen Sie mir eine Zone oder Region.",
        "tr": "Teşvikler bölgeye bağlıdır: bölgesel kalkınma bölgesinde devlet desteği arsa fiyatından düşülür ve hibeler (1. veya 2. grup) eklenir. Kesin bilgi için bir bölge belirtin.",
        "ar": "تختلف الامتيازات حسب المنطقة: في مناطق التنمية الجهوية تُطرح منحة الدولة من ثمن الأرض وتُضاف منح (المجموعة 1 أو 2). أعطني منطقة أو ولاية لتفاصيل دقيقة.",
        "tn": "الامتيازات تتبدل حسب المنطقة: في التنمية الجهوية الدولة تنقص من سوم الأرض وتزيد منح (المجموعة 1 ولا 2). قلي على منطقة ولا ولاية باش نعطيك التفاصيل.",
        "tn_az": "El imtiyazat tetbaddel 7asb el mante9a: fi et-tanmia el jahawiya ed-dawla tna99es men soum el ardh w tzid mna7 (majmou3a 1 wala 2). 9olli 3la mante9a wala wileya bech na3tik et-tafasil.",
    },
    # ------------------------------------------------------------------ délais
    "delais_titre": {"fr": "Étapes et délais après l'attribution :", "en": "Steps and deadlines after allocation:",
                     "de": "Schritte und Fristen nach der Zuteilung:", "tr": "Tahsisten sonraki adımlar ve süreler:",
                     "ar": "المراحل والآجال بعد الإسناد:", "tn": "المراحل والآجال بعد الإسناد:",
                     "tn_az": "El mra7el w el 2ajel ba3d el isned:"},
    "delai_paiement_dr": {
        "fr": "Zone de développement régional : {mois} mois après la lettre d'affectation pour fournir les pièces, payer, faire le piquetage puis signer le contrat.",
        "en": "Regional development zone: {mois} months after the allocation letter to provide documents, pay, stake out the plot and sign the contract.",
        "de": "Regionalentwicklungsgebiet: {mois} Monate nach dem Zuteilungsschreiben für Unterlagen, Zahlung, Absteckung und Vertragsunterzeichnung.",
        "tr": "Bölgesel kalkınma bölgesi: tahsis yazısından sonra belgeler, ödeme, parsel işaretleme ve sözleşme için {mois} ay.",
        "ar": "منطقة تنمية جهوية: {mois} أشهر بعد رسالة الإسناد لتقديم الوثائق والخلاص والتحديد ثم إمضاء العقد.",
        "tn": "منطقة تنمية جهوية: عندك {mois} شهر بعد جواب الإسناد باش تجيب الوثائق، تخلص، يعملولك التحديد وتمضي العقد.",
        "tn_az": "Mante9a tanmia jahawiya: 3andek {mois} chhar ba3d jweb el isned bech tjib el wtha2e9, tkhalles, ya3mloulek et-ta7did w temdhi el 39ed.",
    },
    "delai_paiement_littoral": {
        "fr": "Zone littorale / Grand Tunis : {jours} jours après la lettre d'attribution pour payer le prix du lot.",
        "en": "Coastal / Greater Tunis zone: {jours} days after the allocation letter to pay the plot price.",
        "de": "Küstengebiet / Groß-Tunis: {jours} Tage nach dem Zuteilungsschreiben zur Zahlung des Preises.",
        "tr": "Kıyı / Büyük Tunus bölgesi: tahsis yazısından sonra arsa bedelini ödemek için {jours} gün.",
        "ar": "منطقة ساحلية / تونس الكبرى: {jours} يومًا بعد رسالة الإسناد لخلاص ثمن المقسم.",
        "tn": "منطقة ساحلية / تونس الكبرى: {jours} يوم بعد جواب الإسناد باش تخلص سوم المقسم.",
        "tn_az": "Mante9a sa7iliya / Tounes el kobra: {jours} youm ba3d jweb el isned bech tkhalles soum el ma9sem.",
    },
    "delais_suite": {
        "fr": "Puis : piquetage dans le mois qui suit la signature du contrat ; clôture du terrain sous {cloture} mois ; bâtiments réalisés sous {construction} mois ; entrée en production sous {production} ans au plus, sous peine de déchéance.",
        "en": "Then: staking within one month of signing; fence the plot within {cloture} months; complete buildings within {construction} months; start production within {production} years at most, or rights are forfeited.",
        "de": "Danach: Absteckung innerhalb eines Monats nach Vertragsunterzeichnung; Einzäunung binnen {cloture} Monaten; Gebäude binnen {construction} Monaten; Produktionsbeginn spätestens nach {production} Jahren, sonst Verlust der Rechte.",
        "tr": "Sonra: sözleşmeden sonraki bir ay içinde parsel işaretleme; {cloture} ay içinde arsanın çevrilmesi; {construction} ay içinde binaların tamamlanması; en geç {production} yıl içinde üretime başlama, aksi halde hak kaybı.",
        "ar": "ثم: التحديد في الشهر الموالي لإمضاء العقد؛ تسييج الأرض في أجل {cloture} أشهر؛ إنجاز البناءات في أجل {construction} شهرًا؛ الدخول في الإنتاج في أجل أقصاه {production} سنوات وإلا سقط الحق.",
        "tn": "ومن بعد: التحديد في الشهر اللي بعد إمضاء العقد؛ تسكر الأرض بسور في {cloture} شهر؛ تبني في {construction} شهر؛ وتدخل في الإنتاج في {production} سنين على الأكثر، وإلا تخسر حقك في المقسم.",
        "tn_az": "W men ba3d: et-ta7did fi ech-chhar elli ba3d emdha el 39ed; tsakker el ardh b sour fi {cloture} chhar; tebni fi {construction} chhar; w tod5ol fel intej fi {production} snin 3al aktar, w ella tekhser 7a99ek fel ma9sem.",
    },
    # ------------------------------------------------------------------ réglementation (cahier des charges)
    "reglementation_entete": {
        "fr": "Ce que prévoit le cahier des charges de la zone {zone} :",
        "en": "What the specifications of the {zone} zone provide:",
        "de": "Was das Lastenheft der Zone {zone} vorsieht:",
        "tr": "{zone} bölgesi şartnamesinin öngördüğü:",
        "ar": "ما ينص عليه كراس شروط منطقة {zone}:",
        "tn": "شنوة يقول كراس الشروط متاع منطقة {zone}:",
        "tn_az": "Chnowa y9oul korras ech-chorout mta3 mante9et {zone}:",
    },
    "reglementation_generale": {
        "fr": "Règles types des cahiers des charges de l'AFI (chaque zone a le sien, qui fait foi) :",
        "en": "Standard rules of AFI specifications (each zone has its own, which prevails):",
        "de": "Standardregeln der AFI-Lastenhefte (jede Zone hat ihr eigenes, das maßgeblich ist):",
        "tr": "AFI şartnamelerinin standart kuralları (her bölgenin geçerli olan kendi şartnamesi vardır):",
        "ar": "القواعد النموذجية لكراسات شروط الوكالة (لكل منطقة كراسها وهو المرجع):",
        "tn": "القواعد العامة متاع كراسات شروط الوكالة (كل منطقة عندها كراسها وهو المرجع):",
        "tn_az": "El 9awa3ed el 3amma mta3 korrasat ech-chorout (kol mante9a 3andha korrasha w houwa el marja3):",
    },
    "fait_foi": {
        "fr": "Le cahier des charges signé avec le contrat de vente fait foi ; je ne remplace pas les textes officiels.",
        "en": "The specifications signed with the sale contract prevail; I do not replace official texts.",
        "de": "Maßgeblich ist das mit dem Kaufvertrag unterzeichnete Lastenheft; ich ersetze keine amtlichen Texte.",
        "tr": "Satış sözleşmesiyle imzalanan şartname geçerlidir; resmî metinlerin yerini tutmam.",
        "ar": "كراس الشروط الممضى مع عقد البيع هو المرجع، ولا أعوّض النصوص الرسمية.",
        "tn": "كراس الشروط اللي تمضيه مع عقد البيع هو المرجع، وأنا ما نعوضش النصوص الرسمية.",
        "tn_az": "Korras ech-chorout elli temdhih m3a 39ed el bi3 houwa el marja3, w ana ma n3awwedhch en-nousous er-rasmiya.",
    },
    "choisir_zone_cahier": {
        "fr": "Pour quelle zone voulez-vous le cahier des charges ?",
        "en": "For which zone would you like the specifications?",
        "de": "Für welche Zone möchten Sie das Lastenheft?",
        "tr": "Hangi bölgenin şartnamesini istiyorsunuz?",
        "ar": "لأي منطقة تريد كراس الشروط؟", "tn": "كراس الشروط متاع أنا منطقة تحب؟",
        "tn_az": "Korras ech-chorout mta3 ena mante9a t7eb?",
    },
    # ------------------------------------------------------------------ qualification de projet
    "projet_intro": {
        "fr": "Pour votre projet, voici ce que je vous conseille d'après les données de l'AFI :",
        "en": "For your project, here is my advice based on AFI's data:",
        "de": "Für Ihr Projekt empfehle ich auf Grundlage der AFI-Daten:",
        "tr": "Projeniz için AFI verilerine dayalı önerim:",
        "ar": "بالنسبة لمشروعك، هذا ما أنصحك به حسب معطيات الوكالة:",
        "tn": "بالنسبة للمشروع متاعك، هاذا شنوة ننصحك بيه حسب معطيات الوكالة:",
        "tn_az": "Bel nesba lel machrou3 mta3ek, hedha chnowa nonsa7ek bih 7asb mo3tayet el AFI:",
    },
    "etapes_suivantes": {
        "fr": "Prochaines étapes : 1) déclarer le projet auprès de l'{org} ; 2) déposer la demande d'acquisition à l'AFI ; 3) obtenir l'avis de l'ANPE (environnement) si l'activité l'exige.",
        "en": "Next steps: 1) declare the project to {org}; 2) submit the acquisition request to AFI; 3) obtain ANPE's (environment) approval if the activity requires it.",
        "de": "Nächste Schritte: 1) Projekt bei der {org} anmelden; 2) Erwerbsantrag bei der AFI einreichen; 3) ggf. Zustimmung der ANPE (Umwelt) einholen.",
        "tr": "Sonraki adımlar: 1) projeyi {org}'ye beyan edin; 2) AFI'ye edinim başvurusu yapın; 3) faaliyet gerektiriyorsa ANPE (çevre) onayını alın.",
        "ar": "الخطوات الموالية: 1) التصريح بالمشروع لدى {org}؛ 2) إيداع مطلب الاقتناء لدى الوكالة؛ 3) الحصول على موافقة الوكالة الوطنية لحماية المحيط إن اقتضى النشاط ذلك.",
        "tn": "الخطوات الجاية: 1) صرح بالمشروع عند {org}؛ 2) حط مطلب الاقتناء في الوكالة؛ 3) خوذ موافقة الـANPE (البيئة) كان النشاط يستحقها.",
        "tn_az": "El 5otowat ej-jeya: 1) sarra7 bel machrou3 3and {org}; 2) 7ott matlab el i9tina2 fel AFI; 3) khoudh mouwaf9et el ANPE (el bi2a) ken en-nachat yesta7a99ha.",
    },
    # ------------------------------------------------------------------ dialogue
    "pourquoi": {
        "fr": "Pourquoi ce conseil : {chaine}.", "en": "Why this advice: {chaine}.", "de": "Warum diese Empfehlung: {chaine}.",
        "tr": "Bu önerinin nedeni: {chaine}.", "ar": "لماذا هذه النصيحة: {chaine}.", "tn": "علاش ننصحك هكا: {chaine}.",
        "tn_az": "3lech nonsa7ek hakka: {chaine}.",
    },
    "pq_organisme": {
        "fr": "le secteur « {secteur} » relève de l'{org}", "en": "the “{secteur}” sector falls under {org}",
        "de": "der Sektor „{secteur}“ fällt unter die {org}", "tr": "“{secteur}” sektörü {org} kapsamındadır",
        "ar": "قطاع «{secteur}» من مشمولات {org}", "tn": "قطاع «{secteur}» تابع للـ{org}",
        "tn_az": "9ita3 « {secteur} » tebe3 lel {org}",
    },
    "pq_prioritaire": {
        "fr": "c'est un secteur prioritaire", "en": "it is a priority sector", "de": "es ist ein prioritärer Sektor",
        "tr": "öncelikli bir sektördür", "ar": "وهو قطاع ذو أولوية", "tn": "وهو قطاع أولوية", "tn_az": "w houwa 9ita3 awlawiya",
    },
    "pq_exclu": {
        "fr": "il est exclu des avantages du développement régional, sauf la première transformation",
        "en": "it is excluded from regional development incentives, except first processing",
        "de": "es ist von den Regionalentwicklungsvorteilen ausgeschlossen, außer der Erstverarbeitung",
        "tr": "ilk işleme hariç bölgesel kalkınma teşviklerinden hariçtir",
        "ar": "وهو مستثنى من امتيازات التنمية الجهوية باستثناء التحويل الأولي",
        "tn": "ومستثنى من امتيازات التنمية الجهوية كان التحويل الأولي", "tn_az": "w mostathna men imtiyazat et-tanmia el jahawiya ken et-ta7wil el awwali",
    },
    "pq_commodite": {
        "fr": "il a besoin d'un {commodite} : les lots proposés sont classés par distance au {commodite}",
        "en": "it needs a {commodite}: the plots are ranked by distance to the {commodite}",
        "de": "er braucht einen {commodite}: die Grundstücke sind nach Entfernung zum {commodite} sortiert",
        "tr": "{commodite} yakınlığı gerekir: arsalar {commodite} uzaklığına göre sıralanmıştır",
        "ar": "ويحتاج إلى {commodite}: المقاسم مرتبة حسب البعد عن {commodite}",
        "tn": "ويستحق {commodite}: المقاسم مرتبة حسب البعد على ال{commodite}",
        "tn_az": "w yesta7a9 {commodite}: el ma9asem mrattba 7asb el bo3d 3al {commodite}",
    },
    "salutation": {
        "fr": "Bonjour, je suis Dalila, l'assistante de l'Agence Foncière Industrielle. Je peux vous aider à trouver un terrain industriel, comprendre les avantages et préparer vos démarches. Que cherchez-vous ?",
        "en": "Hello, I'm Dalila, the assistant of the Agence Foncière Industrielle. I can help you find an industrial plot, understand incentives and prepare your procedures. What are you looking for?",
        "de": "Guten Tag, ich bin Dalila, die Assistentin der Agence Foncière Industrielle. Ich helfe Ihnen, ein Industriegrundstück zu finden, Förderungen zu verstehen und Ihre Formalitäten vorzubereiten. Was suchen Sie?",
        "tr": "Merhaba, ben Dalila, Agence Foncière Industrielle'in asistanıyım. Sanayi arsası bulmanıza, teşvikleri anlamanıza ve işlemlerinizi hazırlamanıza yardımcı olabilirim. Ne arıyorsunuz?",
        "ar": "مرحبًا، أنا دليلة، مساعدة الوكالة العقارية الصناعية. يمكنني مساعدتك في إيجاد أرض صناعية وفهم الامتيازات وتحضير إجراءاتك. عمّا تبحث؟",
        "tn": "عسلامة، أنا دليلة، المساعدة متاع الوكالة العقارية الصناعية. نجم نعاونك تلقى أرض صناعية، تفهم الامتيازات وتحضر الإجراءات متاعك. شنوة تلوج عليه؟",
        "dz": "مرحبا، أنا دليلة، المساعدة تاع الوكالة العقارية الصناعية. نقدر نعاونك تلقى أرض صناعية، تفهم الامتيازات وتحضر الإجراءات تاعك. واش راك تحوس؟",
        "ly": "مرحبا، أنا دليلة، مساعدة الوكالة العقارية الصناعية. نقدر نعاونك تلقى أرض صناعية، تفهم الحوافز وتجهز إجراءاتك. شن تبي؟",
        "tn_az": "Aslema, ana Dalila, el mousa3da mta3 el AFI. Nnajjem n3awnek tal9a ardh sina3iya, tefhem el imtiyazat w t7adher el ijra2at mte3ek. Chnowa tlawej 3lih?",
        "dz_az": "Mar7ba, ana Dalila, el mousa3ida ta3 AFI. N9der n3awnek tal9a ardh sina3iya, tefhem el imtiyazat w t7adher el ijra2at ta3ek. Wach rak t7aws?",
        "ly_az": "Mar7ba, ana Dalila, mousa3dat el AFI. Nagder n3awnek tilga ardh sina3iya, tefhem el 7awafez w tjahhez ijra2atek. Shen tebi?",
    },
    "confidentialite": {
        "fr": "Je ne communique aucune information sur les autres investisseurs ni sur les acquéreurs des lots : ces données sont confidentielles. Je peux en revanche vous indiquer le secteur d'activité d'une zone ou d'un voisinage.",
        "en": "I do not share any information about other investors or plot buyers: this data is confidential. I can, however, tell you the business sectors present in a zone.",
        "de": "Ich gebe keine Informationen über andere Investoren oder Grundstückskäufer weiter: Diese Daten sind vertraulich. Ich kann Ihnen aber die Branchen in einer Zone nennen.",
        "tr": "Diğer yatırımcılar veya arsa alıcıları hakkında bilgi paylaşmıyorum: bu veriler gizlidir. Ancak bir bölgedeki faaliyet sektörlerini belirtebilirim.",
        "ar": "لا أقدّم أي معلومة عن المستثمرين الآخرين أو عن مقتني المقاسم، فهذه المعطيات سرية. يمكنني في المقابل أن أذكر قطاعات النشاط في منطقة ما.",
        "tn": "ما نعطيش حتى معلومة على المستثمرين الأخرين ولا على شكون شرا المقاسم: المعطيات هاذي سرية. أما نجم نقلك شنية القطاعات الموجودة في المنطقة.",
        "tn_az": "Ma na3tich 7atta ma3louma 3al moustathmrin lokhrin wala 3la chkoun chra el ma9asem: el mo3tayet hedhi sirriya. Ama nnajjem n9ollek chnowa el 9ita3at el mawjouda fel mante9a.",
    },
    "merci": {
        "fr": "Avec plaisir ! N'hésitez pas si vous avez d'autres questions.",
        "en": "You're welcome! Feel free to ask if you have other questions.",
        "de": "Gern geschehen! Fragen Sie gern, wenn Sie weitere Fragen haben.",
        "tr": "Rica ederim! Başka sorunuz olursa çekinmeyin.", "ar": "بكل سرور! لا تتردد إن كانت لديك أسئلة أخرى.",
        "tn": "يعيشك! كان عندك أسئلة أخرى ما تترددش.", "dz": "صحيت! إلا عندك أسئلة أخرى ما تحشمش.",
        "ly": "العفو! لو عندك أسئلة ثانية تفضل.", "tn_az": "Y3aychek! Ken 3andek as2ila okhra ma tetraddedch.",
        "dz_az": "Sa77it! Ila 3andek as2ila okhra ma t7chemch.", "ly_az": "El 3afw! Law 3andek as2ila thanya tfaddal.",
    },
    "contact_intro": {"fr": "Pour contacter l'AFI :", "en": "To contact AFI:", "de": "So erreichen Sie die AFI:",
                      "tr": "AFI ile iletişim:", "ar": "للاتصال بالوكالة العقارية الصناعية:", "tn": "باش تتصل بالوكالة:",
                      "dz": "باش تتصل بالوكالة:", "ly": "باش تتواصل مع الوكالة:", "tn_az": "Bech tetsel bel AFI:",
                      "dz_az": "Bach tetsel b AFI:", "ly_az": "Bash titwasal m3a el AFI:"},
    "relais_humain": {
        "fr": "Un conseiller de l'AFI peut vous répondre :", "en": "An AFI advisor can answer you:",
        "de": "Ein Berater der AFI kann Ihnen antworten:", "tr": "Bir AFI danışmanı size yanıt verebilir:",
        "ar": "يمكن لمستشار من الوكالة أن يجيبك:", "tn": "مستشار من الوكالة ينجم يجاوبك:",
        "tn_az": "Moustachar men el AFI ynajjem yjewbek:", "dz_az": "Moustachar men AFI y9der yjawbek:",
        "ly_az": "Moustachar men el AFI yagder yrad 3lik:",
    },
    "traduction_note": {
        "en": "(Translation of the official AFI text; the French text prevails.)",
        "de": "(Übersetzung des amtlichen AFI-Textes; maßgeblich ist der französische Text.)",
        "tr": "(AFI resmî metninin çevirisi; Fransızca metin esastır.)",
        "ar": "(ترجمة للنص الرسمي للوكالة؛ النص الفرنسي هو المرجع.)",
        "tn": "(ترجمة بالعربية للنص الرسمي متاع الوكالة؛ النص بالفرنسية هو المرجع.)",
        "dz": "(ترجمة بالعربية للنص الرسمي تاع الوكالة؛ النص بالفرنسية هو المرجع.)",
        "ly": "(ترجمة بالعربية للنص الرسمي متاع الوكالة؛ النص بالفرنسي هو المرجع.)",
        "tn_az": "(Tarjma bel 3arbiya lel nass er-rasmi mta3 el AFI; en-nass bel francais houwa el marja3.)",
        "dz_az": "(Tarjma bel 3arbiya lel nass er-rasmi ta3 AFI; en-nass bel francais houwa el marja3.)",
        "ly_az": "(Tarjma bel 3arbiya lel nass er-rasmi mta3 el AFI; en-nass bel faransi houwa el marja3.)",
    },
    "traduction_indisponible": {
        "en": "(Official AFI text, in French.)", "de": "(Amtlicher Text der AFI, auf Französisch.)",
        "tr": "(AFI'nin resmî metni, Fransızca.)", "ar": "(نص الوكالة الرسمي، بالفرنسية.)",
        "tn": "(النص الرسمي متاع الوكالة، بالفرنسية.)", "tn_az": "(En-nass er-rasmi mta3 el AFI, bel francais.)",
    },
}

SERVICES_NOMS: dict[str, dict[str, str]] = {
    "acquisition": {"fr": "Acquisition d'un lot industriel", "en": "Purchase of an industrial plot",
                    "de": "Erwerb eines Industriegrundstücks", "tr": "Sanayi arsası edinimi", "ar": "اقتناء مقسم صناعي",
                    "tn": "شراء مقسم صناعي", "tn_az": "Chra ma9sem sina3i", "dz_az": "Chra ma9sem sina3i", "ly_az": "Chira ma9sem sina3i"},
    "enchere": {"fr": "Vente aux enchères publiques", "en": "Public auction", "de": "Öffentliche Versteigerung",
                "tr": "Açık artırma ile satış", "ar": "البيع بالمزاد العلني", "tn": "البيع بالبتة العمومية",
                "tn_az": "El bi3 bel betta", "dz_az": "El bi3 bel mazad", "ly_az": "El bi3 bel mazad"},
    "situation_fonciere": {"fr": "Attestation de situation foncière", "en": "Land status certificate",
                           "de": "Bescheinigung über die Grundstückssituation", "tr": "Arsa durum belgesi",
                           "ar": "شهادة في الوضعية العقارية", "tn": "شهادة في الوضعية العقارية",
                           "tn_az": "Chhedet el wadh3iya el 3a9ariya", "dz_az": "Chahadet el wad3iya el 3a9ariya",
                           "ly_az": "Chahadat el wad3iya el 3agariya"},
    "hypotheque": {"fr": "Attestation d'insertion d'hypothèque (prêt bancaire)", "en": "Mortgage registration certificate (bank loan)",
                   "de": "Bescheinigung zur Eintragung einer Hypothek (Bankkredit)", "tr": "İpotek tesis belgesi (banka kredisi)",
                   "ar": "شهادة ترسيم رهن (قرض بنكي)", "tn": "شهادة ترسيم رهن (قرض من البنك)",
                   "tn_az": "Chhedet tarsim rahn (crédit mel bank)", "dz_az": "Chahadet tarsim rahn (crédit men la banque)",
                   "ly_az": "Chahadat tarsim rahn (sulfa men el masraf)"},
    "mainlevee": {"fr": "Attestation de mainlevée (prêt remboursé)", "en": "Mortgage release certificate (loan repaid)",
                  "de": "Löschungsbescheinigung (Kredit zurückgezahlt)", "tr": "İpotek kaldırma belgesi (kredi ödendi)",
                  "ar": "شهادة رفع اليد (بعد خلاص القرض)", "tn": "شهادة رفع اليد (بعد ما خلصت القرض)",
                  "tn_az": "Chhedet raf3 el yed (ba3d ma khallast el crédit)", "dz_az": "Chahadet raf3 el yed (ba3d ma khallast le crédit)",
                  "ly_az": "Chahadat raf3 el yed (ba3d ma sadadt es-sulfa)"},
    "acte_precision": {"fr": "Acte de précision ou contrat final (titre foncier)", "en": "Specification deed or final contract (land title)",
                       "de": "Präzisierungsurkunde oder Endvertrag (Grundbuchtitel)", "tr": "Kesin sözleşme (tapu)",
                       "ar": "عقد تحديد أو عقد نهائي (رسم عقاري)", "tn": "عقد تحديد ولا عقد نهائي (رسم عقاري)",
                       "tn_az": "39ed ta7did wala 39ed nihe2i (rasm 3a9ari)"},
    "autorisation_vente": {"fr": "Autorisation de vente (société de leasing)", "en": "Sale authorisation (leasing company)",
                           "de": "Verkaufsgenehmigung (Leasinggesellschaft)", "tr": "Satış izni (finansal kiralama şirketi)",
                           "ar": "إذن بالبيع (شركة إيجار مالي)", "tn": "إذن بالبيع (شركة ليزينغ)", "tn_az": "Idhn bel bi3 (leasing)"},
    "copie_conforme": {"fr": "Copie conforme du contrat ou de l'acte", "en": "Certified copy of the contract or deed",
                       "de": "Beglaubigte Kopie des Vertrags oder der Urkunde", "tr": "Sözleşme veya senedin onaylı kopyası",
                       "ar": "نسخة مطابقة للأصل من العقد", "tn": "نسخة مطابقة للأصل من العقد", "tn_az": "Nos5a mtab9a lel 39ed"},
}


def variante(lang: str, script: str) -> str:
    return f"{lang}_az" if script == "arabizi" and lang in ("tn", "dz", "ly") else lang


def _repli(v: str) -> list[str]:
    if v.endswith("_az"):
        return [v, "tn_az", "fr"]
    if v in ("tn", "dz", "ly"):
        return [v, "ar", "fr"]  # jamais un autre dialecte : l'arabe standard est compris partout
    return [v, "fr"]


def t(cle: str, v: str, **kw) -> str:
    table = M[cle]
    for x in _repli(v):
        if x in table:
            return table[x].format(**kw)
    raise KeyError(cle)


def nom_service(service: str, v: str) -> str:
    table = SERVICES_NOMS[service]
    for x in _repli(v):
        if x in table:
            return table[x]
    return table["fr"]


def nombre(n: float | int, v: str) -> str:
    """Format des nombres selon la langue (les chiffres restent toujours occidentaux)."""
    if isinstance(n, float) and not n.is_integer():
        s = f"{n:,.2f}".rstrip("0").rstrip(".")
    else:
        s = f"{int(n):,}"
    if v == "en":
        return s
    if v in ("de", "tr"):
        return s.replace(",", "X").replace(".", ",").replace("X", ".")
    return s.replace(",", " ").replace(".", ",")  # espace fine insécable (fr, arabe, dialectes)
