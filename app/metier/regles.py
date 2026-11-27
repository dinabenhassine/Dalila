"""Règles métier et juridiques, chacune rattachée à sa source officielle.

Aucune valeur ici n'est inventée : chaque chiffre est recopié d'une source de la base (chatbot_sources,
chatbot_connaissances) ou du dossier du hackathon, dont la référence est donnée dans `SOURCES`.
Quand l'AFI met à jour un texte, on modifie ce fichier (phase 4 : le module d'apprentissage le fera seul).
"""

SOURCES = {
    "tia_incitations": ("TIA — Package d'incitations", "https://tia.gov.tn/fr/pourquoi-la-tunisie/package-dincitation-general/"),
    "apia_incitations": ("APIA — Incitations financières", "https://www.apia.com.tn/incitations-financieres-2.html"),
    "apia_activites": ("APIA — Activités couvertes par le code", "https://www.apia.com.tn/activites-couvertes-par-le-code.html"),
    "tia_parcours": ("TIA — Parcours de l'investisseur", "https://tia.gov.tn/fr/guide-de-linvestisseur/parcours-de-linvestisseur/"),
    "apii_declaration": ("APII — Déclaration en ligne d'un projet", "https://www.tunisieindustrie.nat.tn/fr/declaration.asp"),
    "afi_services": ("AFI — Nos services", "https://www.afi.nat.tn/fr/nos-services/"),
    "afi_documents": ("AFI — Documents (cahiers des charges, demande d'acquisition)", "https://www.afi.nat.tn/fr/documents/"),
    "afi_dalila": ("AFI — Présentation Dalila (hackathon, novembre 2026)", None),
}

# --- Incitations du développement régional (loi n° 2016-71 et décrets d'application) ---------------------------
# Source : TIA « Liste des incitations de la zone 1 / zone 2 » ; APIA « prime de développement régional, groupes 1 et 2 ».
INCITATIONS_DR = {
    1: {
        "prime_investissement_pct": 15, "prime_plafond_mdt": 1.5,
        "infrastructure_pct": 65, "infrastructure_plafond_mdt": 1,
        "exoneration_is_ans": 5, "exoneration_cnss_ans": 5,
    },
    2: {
        "prime_investissement_pct": 30, "prime_plafond_mdt": 3,
        "infrastructure_pct": 85, "infrastructure_plafond_mdt": 1,
        "exoneration_is_ans": 10, "exoneration_cnss_ans": 10,
    },
}
CUMUL_PRIMES = {"part_max": "1/3", "plafond_mdt": 5}  # TIA : total des primes ≤ 1/3 du coût, plafond 5 MDT
IS_APRES_EXONERATION_PCT = 10
CNSS_TAUX_PCT = 16.57

# Activités exclues des avantages du développement régional (TIA, liste officielle).
EXCLUES_DR = {
    "Secteur/peche": "L'agriculture, la pêche et l'aquaculture",
    "Secteur/logistique": "Le transport",
    "Secteur/artisanat": "L'artisanat non structuré (moins de cinq employés) et les services des petits métiers",
}
# Mais : la première transformation des produits agricoles et de la pêche relève de l'APIA et bénéficie de la prime
# de développement régional (APIA, groupes 1 et 2), ex. conserves de poisson, extraction d'huile d'olive.

# Secteurs prioritaires (TIA) : prime de 15 % de l'augmentation de la valeur ajoutée, plafond 1 MDT.
SECTEURS_PRIORITAIRES = {
    "Secteur/peche": "Activités de première transformation des produits de l'agriculture et de la pêche",
    "Secteur/agroalimentaire": "Activités de première transformation des produits de l'agriculture et de la pêche",
    "Secteur/textile": "Textile et habillement",
    "Secteur/electronique": "Industries électroniques",
    "Secteur/plastique": "Plastique technique et produits composés",
    "Secteur/mecanique": "Industries automobiles, aéronautiques, maritimes et ferroviaires, et composantes",
    "Secteur/pharmaceutique": "Industries pharmaceutiques et dispositifs médicaux",
    "Secteur/recyclage": "Valorisation, transformation et traitement des déchets solides et liquides",
    "Secteur/energie": "Production des énergies renouvelables",
    "Secteur/logistique": "Services logistiques prêtés dans les zones logistiques",
}

# Organisme compétent pour la déclaration et les primes (TIA — Parcours de l'investisseur ; APIA — activités couvertes).
SEUIL_TIA_MDT = 15
ORGANISME_SECTEUR = {
    "Secteur/peche": "APIA",
    "Secteur/agroalimentaire": "APIA",  # première transformation : conserves, huile d'olive, lait, jus…
}
ORGANISMES = {
    "APII": ("Agence de Promotion de l'Industrie et de l'Innovation", "https://www.tunisieindustrie.nat.tn"),
    "APIA": ("Agence de Promotion des Investissements Agricoles", "https://www.apia.com.tn"),
    "TIA": ("Instance Tunisienne de l'Investissement", "https://tia.gov.tn"),
    "FIPA": ("Agence de Promotion de l'Investissement Extérieur", "https://investintunisia.tn"),
    "ANPE": ("Agence Nationale de Protection de l'Environnement", None),
}


# Proximité utile à un secteur (exemple donné par le cahier des charges, BF20 : « un projet de pêche oriente vers
# l'APIA et des zones proches d'un port »). Ajouter ici une règle seulement si elle est justifiée par une source.
PROXIMITE_SECTEUR = {"Secteur/peche": "port"}


def organisme_competent(secteur: str | None, investissement_mdt: float | None = None) -> str:
    if investissement_mdt is not None and investissement_mdt >= SEUIL_TIA_MDT:
        return "TIA"
    return ORGANISME_SECTEUR.get(secteur or "", "APII")


# --- Délais légaux (AFI — Nos services ; cahiers des charges de lotissement) --------------------------------------
DELAIS = {
    "paiement_littoral_jours": 30,     # lettre d'attribution -> paiement (zones littorales / Grand Tunis), K16
    "paiement_dr_mois": 4,             # lettre d'affectation -> pièces, paiement, piquetage, contrat (zones DR), présentation Dalila
    "piquetage_mois": 1,               # piquetage dans le mois qui suit la signature, K88
    "cloture_mois": 6,                 # clôture du terrain, K88 et cahiers des charges (ex. Korba, art. 8)
    "construction_mois": 18,           # réalisation des bâtiments, K88
    "production_ans": 3,               # entrée en production, K16 / K20
    "enchere_solde_jours": 60,         # solde après adjudication, K24
    "enchere_garantie_jours": 2,       # retrait du cahier des charges et garantie, au plus tard 2 jours avant, K24
}

# --- Fonds propres (APII, décret n° 2024-182) — K54 -------------------------------------------------------------
FONDS_PROPRES = {"minimum_pct": 30, "petit_projet_pct": 10, "seuil_petit_projet_mdt": 1}

# --- Services de l'AFI (cahier des charges §IV.6) : frais et fiche de référence ---------------------------------------
SERVICES = {
    "acquisition": {"connaissances": {"dr": [13, 14], "littoral": [15, 16, 17]}, "frais_dt": None},
    "enchere": {"connaissances": [24, 25], "frais_dt": None},
    "situation_fonciere": {"connaissances": [18], "frais_dt": 50},
    "hypotheque": {"connaissances": [19], "frais_dt": 50},
    "acte_precision": {"connaissances": [20], "frais_dt": 150},
    "autorisation_vente": {"connaissances": [21], "frais_dt": None},
    "copie_conforme": {"connaissances": [22], "frais_dt": 15},  # par copie
    "mainlevee": {"connaissances": [23], "frais_dt": 50},
}
LIEU_DEPOT = "bureau d'ordre central de l'AFI (siège : 9 et 13 rue Chott Mariem, Montplaisir, 1002 Tunis Belvédère) ou délégations régionales"

# --- Ce que l'assistant ne fait pas (présentation Dalila, diapositive 13) ------------------------------------------
LIMITES = ["ne décide pas de l'affectation d'un lot", "n'engage pas l'AFI et ne garantit aucun prix",
           "ne divulgue aucune donnée personnelle", "ne remplace pas les textes officiels"]
