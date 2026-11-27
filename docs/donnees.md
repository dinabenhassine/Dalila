# Cartographie des données et règles métier

## Sources utilisées (dossier du hackathon)

| Source | Contenu | Usage dans l'agent |
|---|---|---|
| `afi.sql` | Dump MariaDB (13 tables) | Importé en SQLite (`scripts/import_dump.py`), référentiel en mémoire |
| `cahier_charges/*.pdf` (23 PDF scannés, 876 pages) | Cahiers des charges de lotissement par zone | OCR Windows fr-FR (`scripts/ocr_cahiers.py`) → 1 617 articles indexés, cités avec article et page |
| `DALILA.pptx` | Présentation du cas d'usage | Règles de réponse (lots réels, avantages, prochaine étape, source), personas, limites de l'assistant |
| Cahier des charges du hackathon | Besoins BF1–BF24, BNF1–BNF19 | Référence des tests |
| `Cérémonie d'ouverture…pdf` | Chiffres AFI, sources web institutionnelles | Contexte |
| Dossier « Cycle de vie des marchés publics » | Cas d'usage 2 (agents internes de l'AFI) | Hors périmètre de Dalila (investisseurs) : non traité |

Le code Laravel de Dalila n'est pas fourni : les modules (`RechercheTerrain`, `RechercheProximite`…) sont réimplémentés en Python à partir des données et des réponses de l'ancienne Dalila conservées dans `chatbot_logs`.

## Tables

| Table | Lignes | Usage par l'agent |
|---|---|---|
| `zones` | 185 (50 visibles, `zone_show = 1`) | Lieu, prix au m², développement régional, coordonnées |
| `lots` | 6 579 (679 disponibles dans les zones visibles) | Superficie, disponibilité |
| `zone_commodites` | 1 501 | Distances (aéroport, port, gare, autoroute, route) et réseaux |
| `zone_services` | 1 628 | Services proches (banque, hôpital, poste…, source OSM) |
| `zone_documents` | 106 | Liens `[[PDF:…]]` vers les cahiers des charges et plans de lotissement |
| `chatbot_connaissances` | 85 | Fiches validées par l'AFI (services 12 à 25, obligations 88 à 90…) |
| `chatbot_sources` | 150 | Extraits TIA, APII, APIA, FIPA, SICAD (incitations, activités couvertes) |
| `chatbot_logs` | 214 | Réponses de l'ancienne Dalila : ont permis de retrouver la règle de disponibilité |

## Règles retrouvées dans les données

| Règle | Preuve | Statut |
|---|---|---|
| Lot **disponible** = `LOT_ETAT = 1` et `LOT_ETAPE = 1` dans une zone visible | Les 15 lots présentés « disponibles » par l'ancienne Dalila (`chatbot_logs`, source `lots`) ont tous ces valeurs | Établie à partir des logs — à confirmer par l'AFI |
| Prix = `zones.prixunitaire` en DT/m² ; 0 → « prix sur demande » | Mêmes réponses de l'ancienne Dalila (« 20 DT/m² », « prix sur demande ») | Établie |
| `zone_devReg = 1` → zone de développement régional | Libellés, et l'ancienne Dalila (« bénéficie de la subvention au développement régional ») | Établie |
| `zone_type` (1 ou 2) en zone DR → **groupe** d'incitations (TIA « zone 1 / zone 2 », APIA « groupe 1 / 2 ») | Kasserine, Tataouine, Kef = 2 ; El Hencha, Menzel Chaker (Sfax) = 1 | Déduite — à confirmer |
| `gouv_id` : 1 Tunis, 2 Ariana, 3 Ben Arous, 4 Manouba, puis ordre alphabétique | Noms des zones de chaque code | Déduite — à confirmer |
| `com_id` : 1 aéroport, 2 port, 3 gare, 4 autoroute, 5 route, 6 électricité, 7 eau, 8 gaz, 10 GMG, 11 téléphone, 12 assainissement | Libellés et unités | Déduite |

## Règles juridiques et métier (avec source) — `app/metier/regles.py`

- **Incitations du développement régional** (loi n° 2016-71, TIA) : groupe 1 → prime 15 % (plafond 1,5 MDT), infrastructure 65 %, IS exonéré 5 ans ; groupe 2 → 30 % (3 MDT), 85 %, 10 ans. Total des primes ≤ 1/3 du coût (plafond 5 MDT).
- **Activités exclues** des avantages DR (liste TIA) : agriculture, pêche et aquaculture, transport, petits métiers… ; mais la **première transformation** (conserves, huile d'olive) relève de l'APIA et reste éligible (APIA, groupes 1 et 2).
- **Organisme compétent** : APIA (agriculture, pêche, première transformation), TIA (investissement ≥ 15 MDT), APII sinon.
- **Délais** : paiement 30 jours (littoral) / 4 mois (DR, présentation Dalila) ; piquetage dans le mois ; clôture 6 mois ; bâtiments 18 mois ; production 3 ans sous peine de déchéance.
- **Fonds propres** : 30 % minimum, 10 % si coût ≤ 1 MDT (décret n° 2024-182).
- **Frais des services** : situation foncière 50 DT, hypothèque 50 DT, mainlevée 50 DT, acte de précision 150 DT, copie conforme 15 DT par copie.
- **Limites** (présentation, diapositive 13) : ne décide pas de l'attribution, ne garantit aucun prix, ne divulgue aucune donnée personnelle, ne remplace pas les textes officiels.

## Données personnelles

`lots.LOT_PROMOTEUR` n'est **jamais chargé** par l'agent (test automatique : aucun nom de promoteur dans les réponses). Les questions sont anonymisées dans le journal `data/agent.db` (téléphone, e-mail, CIN, RNE).

## Limites connues des données

- 4 cahiers des charges sont mal découpés en articles par l'OCR (Sbeitla, Ariana Aéroport, Ghezala, M'ghira 1) : leur texte est indexé mais avec peu d'articles distincts.
- Seuls 23 cahiers sur 63 (page « Documents » de l'AFI) sont dans le dossier : pour les autres zones, l'agent cite les règles types (connaissances 88 à 90).
- Distances à 0 km dans `zone_commodites` (ex. Gabès, port) : valeur réelle ou donnée manquante, à vérifier.
- Base des liens PDF (`DOCUMENTS_BASE_URL`) supposée `https://carte.afi.nat.tn/` : à confirmer.
