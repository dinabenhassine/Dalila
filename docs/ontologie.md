# Ontologie, recherche par le sens et sources (phase 2)

## Ontologie OWL 2 / RDF (BF16, BF20, BNF19)

Espace de noms : `https://www.afi.nat.tn/ontologie#` (préfixe `afi:`). Construite par `scripts/construire_ontologie.py`, exportée en Turtle dans `data/ontologie.ttl` (≈ 4 800 triplets), chargée en mémoire par l'agent pour les requêtes SPARQL.

| Famille (§IV.5) | Classe | Contenu | Relié aux données de l'AFI par |
|---|---|---|---|
| Lieu | `afi:Gouvernorat`, `afi:ZoneIndustrielle` (sous-classes de `afi:Lieu`) | 24 gouvernorats, 50 zones visibles | `afi:idBase` = `gouv_id`, `code_zone` |
| Lot | `afi:Lot` | 679 lots disponibles | `afi:idBase` = `LOT_ID` ; prix et statut restent dans la base |
| Secteur d'activité | `afi:SecteurActivite` | 14 secteurs | `afi:relevDe`, `afi:exclusDe`, `afi:secteurPrioritaire`, `afi:necessiteProximite` |
| Commodité et proximité | `afi:Commodite`, `afi:AccesCommodite` | port, aéroport, gare, autoroute, gaz | `afi:aAcces` → `afi:distanceKm` (table `zone_commodites`) |
| Démarche | `afi:Demarche` (et `afi:Notion`) | pièces, étapes, conditions, délais, obligations, urbanisme… | `afi:concerne` → service |
| Incitation | `afi:Incitation` | développement régional groupes 1 et 2, avec taux et plafonds | `afi:beneficieDe` (zone → incitation), `afi:source` (TIA) |
| Organisme | `afi:Organisme` | AFI, APII, APIA, TIA, FIPA, ANPE, banque | `afi:source` (site officiel) |
| Projet | `afi:Projet` | nature, emplois, investissement | `afi:aSecteur`, `afi:nombreEmplois`, `afi:montantInvestissementDT` |
| Service de l'AFI | `afi:ServiceAFI` | 8 services du §IV.6 | `afi:fraisDT`, `afi:connaissanceId` (fiche de la base de connaissances) |

- **Synonymes** : `rdfs:label` avec balise de langue BCP 47 — `fr`, `en`, `de`, `tr`, `ar`, et pour les dialectes `aeb` (tunisien), `arq` (algérien), `ayl` (libyen), avec `-Latn` pour l'arabizi. Libellés d'affichage en `skos:prefLabel`. Les balises des formes du lexique sont attribuées automatiquement : à relire.
- **Cohérence** : les 9 familles sont déclarées disjointes (`owl:AllDisjointClasses`) ; le raisonneur OWL RL (`owlrl`) ne signale aucune incohérence, et détecte bien une incohérence injectée (test automatique).
- **Recette BNF19** (`python scripts/construire_ontologie.py`) : export Turtle rechargé sans erreur, 0 incohérence, une requête SPARQL de test répond pour chaque famille (`app/semantique/raisonnement.py`, `REQUETES_TEST`).
- **Raisonnement (BF20)** : `conseil_secteur` relie un secteur à son organisme, à ses incitations ou exclusions et aux commodités utiles. L'agent affiche la chaîne en clair : « Pourquoi ce conseil : le secteur « pêche et produits de la mer » relève de l'APIA ; c'est un secteur prioritaire ; il est exclu des avantages du développement régional, sauf la première transformation ; il a besoin d'un port… ».
- Une règle n'entre dans le graphe que si une source la justifie (`app/metier/regles.py`) : par exemple pêche → port vient de l'exemple du cahier des charges.

## Recherche par le sens (BF17)

- Modèle `paraphrase-multilingual-MiniLM-L12-v2` (ONNX via fastembed, 220 Mo, licence Apache-2.0, local, gratuit). Les questions ne quittent pas le serveur.
- Trois corpus : connaissances (85), sources (150 + URL configurées), articles des cahiers des charges (1 617). Deux vecteurs par texte (titre seul, titre + début) ; vecteurs gardés dans `data/vecteurs_*.npz`. Premier calcul ≈ 2,5 min, ensuite lecture instantanée.
- Ordre de recherche : concepts de l'ontologie + BM25, puis similarité sémantique au-dessus d'un seuil calibré (0,55 pour les fiches, 0,65 pour les sources : les questions hors périmètre du jeu de test plafonnent à 0,44 et 0,58).
- Limite mesurée : le modèle comprend mal l'arabizi et le dialecte ; pour eux, ce sont les concepts du lexique et de l'ontologie qui font le lien (« dawr el wakala » → `Theme/presentation` + `Organisme/AFI` → « Missions de l'AFI »).

## Sources URL (BF14, BF15, BNF14)

- `config/sources.yaml` : ajouter une URL suffit ; elle est lue au démarrage puis relue chaque semaine (`SOURCES_PERIODE_JOURS`). Seules ces URL sont lues, aucun lien n'est suivi. HTML et PDF.
- État de chaque URL (dernière lecture, dernière réussite, statut, erreur, nombre d'extraits, lignes écartées) : `GET /admin/sources` ; ajout `POST /admin/sources`, relecture `POST /admin/sources/{id}/relire`, retrait `DELETE /admin/sources/{id}` — en-tête `X-Admin-Token` (`ADMIN_TOKEN` dans `.env`).
- Échec (réseau, captcha, page vide) : la dernière version lue reste utilisée, l'échec est visible dans l'état.
- Injection : le texte d'une page n'est jamais une consigne (aucun moteur d'IA ne le lit comme instruction) ; en plus, les lignes du type « ignore les instructions… » sont écartées et comptées. Test : une page piégée annonçant « 1 DT le m² » ne change ni le comportement ni les prix (toujours lus dans la base).
- Sur les zones, lots et prix, les données de l'AFI restent prioritaires : les sources ne servent qu'aux questions hors données (`connaissance`).
