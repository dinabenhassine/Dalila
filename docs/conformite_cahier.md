# Conformité au cahier des charges — agent Dalila

Vérification exigence par exigence du cahier des charges du hackathon (§IV.4 besoins fonctionnels, §V cas
d'utilisation, §VI.5 besoins non fonctionnels, §VI.7 livrables). Les exemples « Comment le vérifier » du cahier sont
rejoués automatiquement dans `tests/test_cahier.py`, `tests/test_phase5.py` et le jeu `tests/jeu_de_test.yaml`.

Légende : ✅ fait et testé · ⚠️ fait, mais la preuve demandée dépend d'un élément extérieur (Laravel, serveur, vrais locuteurs).

## Besoins fonctionnels

| Réf. | Exigence (vérification du cahier) | État | Où |
|---|---|---|---|
| BF1 | « n7eb terrain f Sfax » reconnu comme tunisien | ✅ | `app/nlp/langue.py` ; test_cahier |
| BF2 | « 3andi projet sardine » = « عندي مشروع سردين » | ✅ mêmes lots | test_cahier |
| BF3 | arabizi → réponse en arabizi | ✅ | gabarits `*_az` |
| BF4 | recherche, proximité, qualification, procédure, étude de projet dans les 8 langues | ✅ | jeu de test 8 langues ; étude guidée |
| BF5 | liens et boutons gardés après reformulation | ✅ | garde-fous des balises |
| BF6 | information manquante : aucune invention, contact AFI | ✅ | scénario S07 |
| BF7 | question dictée → bonne zone, texte reconnu affiché | ✅ | `app/voix/`, `docs/voix.md` |
| BF8 | lecture dans la langue ; dialecte sans voix → arabe signalé ; chiffres et zones bien prononcés | ✅ | `app/voix/lecture.py` |
| BF9 | micro et lecture activables à tout moment | ✅ | boutons 🎤 / 🔊 |
| BF10 | « … m² près d'un port, moins cher possible » | ✅ recherche + proximité + comparaison | test_cahier |
| BF11 | formulaire prérempli confirmé par le promoteur | ✅ ; ⚠️ dépôt officiel dans Laravel | `app/demandes.py`, action `ouvrir_demande` |
| BF12 | liste des questions en dialecte mal comprises | ✅ | back-office : Questions sans réponse, Besoins, taux par langue |
| BF13 | trois tours enchaînés à la voix | ✅ relance auto, arrêt bouton/Échap/mot-clé | bouton 🗣 |
| BF14 | URL de la configuration → réponse, sans code ; données AFI prioritaires | ✅ | `config/sources.yaml` |
| BF15 | URL en panne visible, relance | ✅ | `/admin/sources` |
| BF16 | 9 familles OWL/RDF reliées aux données | ✅ | `data/ontologie.ttl` |
| BF17 | « terrain », « plot », « أرض », « 9at3a » → même concept ; reformulation → même connaissance | ✅ | lexique + recherche par le sens |
| BF18 | question mal comprise bien traitée après apprentissage | ✅ | démo « blassa » |
| BF19 | ajout sans source / incohérent / qui dégrade le jeu de test rejeté et journalisé | ✅ | `app/apprentissage/moteur.py` |
| BF20 | pêche → APIA + zones proches d'un port, avec l'explication | ✅ | SPARQL |
| BF21 | ajout annulé plus utilisé | ✅ | onglet Apprentissage |
| BF22 | « La banque me demande un papier pour mon prêt » → attestation d'hypothèque, 8 langues | ✅ | test_cahier (9 variantes) |
| BF23 | 8 services : conditions, pièces, frais de la source, lieu, lien | ✅ | `app/agent.py` service_afi |
| BF24 | service hors liste → contact AFI, ajouté à l'analyse des besoins | ✅ | intention `service_non_couvert` ; test_cahier |

## Cas d'utilisation (§V)

| Cas | État |
|---|---|
| 1 à 6, 8, 9 : poser une question, parler, écouter, questions guidées, chercher une zone ou un lot, décrire son projet, avis, service de l'AFI | ✅ |
| 7 : étude de projet (10 questions + PDF) | ✅ `/etude/<ref>.pdf` |
| 10 : suivre ses demandes et reprendre son projet (demandes, favoris, conversations précédentes) | ✅ mémoire du projet du promoteur connecté, reprise de l'étude, favoris, demandes ; ⚠️ l'état officiel des dossiers reste dans Laravel |
| 11 : préparer une demande d'acquisition | ✅ ; ⚠️ dépôt dans Laravel |
| 12 : superviser l'apprentissage | ✅ onglet Apprentissage |
| 13 : gérer les connaissances et l'ontologie (ajouter, désactiver, revenir à une version) | ✅ synonymes contrôlés, annulation, retour de version ; fiches gérées dans `chatbot_connaissances` (Laravel) puis rechargées |
| 14 : gérer les sources | ✅ API `/admin/sources` |
| 15 : consulter les besoins (profil, intention, stade, sentiment, questions sans réponse) | ✅ onglet Besoins |
| 16 : paramétrer (moteurs, langues actives, droits) sans modifier le code | ✅ onglet Paramètres ; ADMIN_TOKEN / AGENT_TOKEN |

## Besoins non fonctionnels

| Réf. | Cible | État |
|---|---|---|
| BNF1 exactitude | 100 % | ✅ 100 % |
| BNF2 temps écrit | ≤ 35 s | ✅ ≈ 4 ms (médiane) |
| BNF3 voix → texte | ≤ 4 s | ⚠️ mesuré sur voix de synthèse ; à mesurer sur de vrais locuteurs |
| BNF4 panne d'API | aucun message d'erreur brut | ✅ |
| BNF5 non-régression fr/en/ar | 0 régression | ✅ |
| BNF6 ordinateur, tablette, téléphone, RTL | démontré sur 3 formats | ⚠️ page adaptative ; démonstration à faire sur les 3 appareils |
| BNF7 réponse vocale aussi en texte | toutes | ✅ |
| BNF8 consentement micro, audio non conservé | visible | ✅ |
| BNF9 clés hors code, HTTPS, aucune donnée personnelle externe | aucune clé | ✅ (audit) ; ⚠️ HTTPS au déploiement |
| BNF10 moteurs interchangeables | sans code | ✅ configuration et onglet Paramètres |
| BNF11 Laravel 8 / service Python | démarrage documenté | ✅ |
| BNF12 licences et coûts | liste complète | ✅ `docs/livrables.md` |
| BNF13 cohérence entre langues | 100 % | ✅ |
| BNF14 sources web sûres | page piégée sans effet | ✅ |
| BNF15 ajouts versionnés | retour possible | ✅ |
| BNF16 anonymisation | aucun nom, téléphone, CIN, RNE | ✅ |
| BNF17 mesure de l'apprentissage | avant/après par langue | ✅ |
| BNF18 sûreté de l'apprentissage | un seul visiteur ne suffit pas | ✅ |
| BNF19 standards OWL 2 / RDF / SPARQL 1.1 / Turtle | sans erreur | ✅ |

## Livrables (§VI.7)
1. Dépôt avec fichier d'installation, sans clé ni donnée personnelle : ✅ `README.md`, `scripts/audit_securite.py`.
2. Démonstration écrit et voix dans les 8 langues : ✅ `docs/scenario_demo.md`.
3. Tableau de mesures : ✅ `docs/mesures.md` ; ⚠️ erreurs de reconnaissance vocale à remesurer sur de vrais enregistrements.
4. API et modèles, licence et coût : ✅ `docs/livrables.md`.
5. Note d'une page sur les limites : ✅ `docs/livrables.md` §3.
