# Livrables — agent Dalila (phase 6)

Ce document regroupe le tableau de mesures final, la liste des API et modèles avec leur licence et leur coût, et la
note sur les limites. L'installation est décrite dans `README.md` (développement) et `docs/deploiement.md` (serveur) ;
l'intégration dans la carte dans `docs/integration_laravel.md` ; le scénario de démonstration dans
`docs/scenario_demo.md`.

## 1. Tableau de mesures final

Régénéré par `python scripts/evaluer.py` (écrit) et `python scripts/evaluer_voix.py` (voix). Détail par langue et par
scénario : `docs/mesures.md` et `docs/mesures_voix.md`.

| Indicateur | Résultat | Cible | Jeu |
|---|---|---|---|
| Langue et écriture détectées (BF1, BF3) | 100 % | — | 121 questions, 8 langues + arabizi |
| Intention comprise (BF4, BF22) | 100 % | — | idem |
| Exactitude des chiffres (BNF1) | 100 % | 100 % | idem |
| Zones et balises attendues (BF5) | 100 % | — | idem |
| Cohérence entre langues (BNF13) | 100 % des scénarios | 100 % | 11 scénarios |
| Temps de réponse écrit, médian / max (BNF2) | 3,4 ms / 85 ms | ≤ 35 s | idem |
| Questions nouvelles comprises (généralisation) | 42 / 42 | — | `tests/jeu_nouvelles_questions.yaml` (jamais utilisé pour régler) |
| Reconnaissance vocale : erreurs de mots (WER) | 2,9 % | — | 5 enregistrements (voix de synthèse) |
| Reconnaissance vocale : durée médiane / max (BNF3) | 2,0 s / 3,8 s | ≤ 4 s | idem |
| Question dictée → bonne réponse (BF7) | 100 % | — | idem |
| Apprentissage : question mal comprise puis comprise (BF18, BNF17) | oui, sans perte sur les jeux | aucune perte | `tests/test_phase4.py` |
| Tests automatiques | 179 réussis (+ 21 voix, 12 sautés sans modèles) | 100 % | `pytest -q` |
| Vulnérabilités connues des dépendances | 0 | 0 | `python scripts/audit_securite.py` |

**Mesure de référence restante** : le jeu du jury (écrit et voix), et des enregistrements de vrais locuteurs
tunisiens, algériens et libyens — les mesures de voix ci-dessus n'utilisent que des voix de synthèse.

## 2. API, modèles et bibliothèques : licences et coûts

### Services externes (seuls appels sortants)

| Service | Usage | Coût | Données |
|---|---|---|---|
| Google Gemini API (modèles « flash ») | traduction des textes officiels (une fois, puis cache) ; compréhension des questions que les règles ne savent pas traiter ; choix du concept d'un mot inconnu (apprentissage) | **Offre gratuite** : limitée en nombre de requêtes par jour et par modèle. **Offre payante** (ex. gemini-3.8-flash : 0,75 $ / million de jetons en entrée et 3,75 $ en sortie jusqu'au 31/12/2026, puis 1,50 $ et 7,50 $) | Offre gratuite : Google indique que les contenus peuvent servir à améliorer ses produits ; offre payante : non. Les questions sont **anonymisées** avant l'envoi (téléphones, e-mails, CIN, RNE). Aucun chiffre ni réponse n'est demandé à Gemini. |
| Azure Speech (facultatif, désactivé par défaut) | voix `ar-TN` si une clé est fournie | payant à l'usage | audio envoyé à Microsoft |
| Sites configurés (`config/sources.yaml`) | lecture de pages publiques (AFI, APII, TIA…) | gratuit | aucune donnée envoyée |

Ordre de grandeur (estimation, prix ci-dessus) : une compréhension par Gemini ≈ 1 500 jetons en entrée et 100 en
sortie, soit ≈ 0,0015 $ ; 2 000 questions difficiles par mois ≈ 3 $. Pré-traduction complète (85 fiches + 1 617
articles, 4 langues) ≈ 10 $ une fois. Avec l'offre gratuite : 0 $, mais quota limité (adapté à une démonstration).

### Modèles locaux (téléchargés une fois, exécutés sur le serveur)

| Modèle | Usage | Licence |
|---|---|---|
| `TheBiggyBang/whisper-small-tunisian-derja-ct2` (dérivé d'`openai/whisper-small`) | reconnaissance du tunisien, de l'algérien, du libyen | Apache-2.0 ; données d'entraînement LinTO (linagora) sous CC-BY-4.0 : **citer la source** |
| `Systran/faster-whisper-small` | reconnaissance fr, en, de, tr, arabe standard | MIT |
| `Qdrant/paraphrase-multilingual-MiniLM-L12-v2-onnx-Q` (sentence-transformers) | recherche par le sens | Apache-2.0 |
| Voix Piper `rhasspy/piper-voices` (ar_JO kareem, fr_FR siwis, en_US amy, de_DE kerstin, tr_TR dfki) | lecture à voix haute | dépôt sous MIT ; **vérifier la fiche de chaque voix** (certaines voix ont des conditions propres) |

### Bibliothèques Python principales

| Bibliothèque | Licence | Remarque |
|---|---|---|
| FastAPI, Starlette, Pydantic, SQLAlchemy, PyYAML, PyMySQL, faster-whisper, CTranslate2, onnxruntime | MIT | — |
| Uvicorn, httpx, rdflib | BSD-3-Clause | — |
| fastembed, playwright (tests seulement) | Apache-2.0 | — |
| owlrl | W3C Software License | — |
| **PyMuPDF** | **AGPL-3.0** (ou licence commerciale Artifex) | utilisé pour lire les PDF (sources, cahiers) : si le service est modifié et offert à des tiers, le code doit être publié sous AGPL, sinon acheter la licence commerciale ou remplacer par `pypdf` (BSD) |
| **piper-tts** | **GPL-3.0** | moteur de lecture : mêmes précautions en cas de distribution ; alternative : voix du navigateur ou Azure |

### Hébergement

Serveur Ubuntu 24.04, 8 vCPU, 16 Go de RAM, sans GPU (dimensionnement du rapport). Mémoire utilisée : ≈ 1,5 à
3 Go avec les modèles de voix et de recherche par le sens chargés.

## 3. Limites et travail restant (note d'une page)

**Ce qui est solide** : réponses construites uniquement à partir des données de l'AFI (aucun chiffre inventé) ;
8 langues et l'arabizi, mélanges de langues, fautes de frappe ; réponse en quelques millisecondes ; journal anonymisé ;
apprentissage contrôlé et annulable ; réponse de secours en cas de panne.

**Limites connues**
- **Compréhension** : les règles couvrent les questions du métier ; les formulations imprévues dépendent de Gemini
  (internet, quota gratuit limité) et de la recherche par le sens (désactivée si le modèle ne se charge pas).
- **Traductions** : 22 fiches principales traduites et vérifiées ; les autres fiches et les 1 617 articles des
  cahiers sont traduits par Gemini (pré-traduction ou à la demande) — **à faire relire par l'AFI** avant production.
- **Dialectes** : les phrases en tunisien, algérien, libyen et arabizi doivent être relues par des locuteurs natifs.
- **Voix** : mesurée sur des voix de synthèse seulement ; le micro exige HTTPS ; la reconnaissance du navigateur
  dépend de Chrome / Edge et de la langue choisie avant de parler.
- **Données à confirmer par l'AFI** : signification de `LOT_ETAT` et `zone_type`, unité et date des prix, adresse des
  PDF, distances à 0 km dans `zone_commodites`.
- **Cahiers des charges** : 23 sur 63 disponibles ; 4 mal découpés en articles (OCR).
- **Réclamations** : enregistrées et visibles dans le back-office, mais **pas encore transmises** automatiquement
  (e-mail ou back-office Laravel à brancher).
- **Voisinage** : seuls 379 lots sur 4 218 ont une activité reconnaissable dans les données (intitulé du projet) ; quand
  les voisins ne sont pas renseignés, Dalila le dit et renvoie vers l'AFI. Les règles d'incompatibilité (agroalimentaire
  et pharmaceutique contre chimie, recyclage, matériaux) sont à valider par l'AFI.
- **Demande d'acquisition** : préparée et confirmée dans Dalila, mais le dépôt réel passe par le formulaire officiel de
  Laravel (identité, pièces) — à brancher sur l'action `ouvrir_demande`.
- **Groq et edge-tts** : gratuits mais en ligne, avec quotas (Groq) et sans garantie de service (edge-tts) ; Dalila
  continue sans eux (règles, Piper, voix du navigateur). Licence d'edge-tts (LGPL/GPL v3) à valider.
- **Interface carte** : reprise de dalila-afi-master (React, Leaflet BSD-2, fond de carte Esri : conditions
  d'utilisation d'Esri à respecter en production).
- **Licences** : PyMuPDF (AGPL) et piper-tts (GPL) à valider par l'AFI ; attribution CC-BY des données LinTO.

**Travail restant**
1. Intégration effective dans le code Laravel de la carte (`docs/integration_laravel.md`) et branchement du back-office AdminLTE.
2. Déploiement sur le serveur de l'AFI avec HTTPS (`docs/deploiement.md`).
3. Mesure sur le jeu du jury et sur de vrais enregistrements de dialecte.
4. Relecture des traductions et des gabarits dialectaux.
5. Phase 5 (souhaitée) : demande d'acquisition préremplie (BF11), voisinage du lot, promoteur connecté, conversation vocale continue (BF13), étude de projet guidée.
