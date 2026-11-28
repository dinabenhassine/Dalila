# Agent Dalila — AFI

Agent IA multilingue (tunisien, français, anglais, arabe, algérien, libyen, allemand, turc), à l'écrit et à la voix, au service des investisseurs de l'Agence Foncière Industrielle.

C'est un service Python (FastAPI) appelé par l'application Laravel de la carte (`POST /carte/chatbot` → `POST /chat`), comme le permet le cahier des charges (BNF11).

## Installation (Windows / Linux)

```bash
python -m venv .venv
.venv/Scripts/activate          # Linux : source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env            # puis compléter les clés
```

### Données
Le dump de l'AFI n'est **jamais** versionné. Importez-le en SQLite pour le développement :

```bash
python scripts/import_dump.py "/chemin/vers/afi.sql" data/afi.db
```

Ou utilisez MariaDB 10.11 (même version qu'en production) :

```bash
AFI_SQL_DUMP=/chemin/vers/afi.sql docker compose up -d
# puis dans .env : DATABASE_URL=mysql+pymysql://dalila:dalila@localhost:3306/afi?charset=utf8mb4
```

Cahiers des charges de lotissement (PDF scannés) → texte par article, avec l'OCR intégré à Windows (fr-FR) :

```bash
pip install -r requirements-ocr.txt
python scripts/ocr_cahiers.py "/chemin/vers/cahier_charges" data/cahiers
```

Ontologie (OWL/RDF, export Turtle, contrôle de cohérence) et modèle de recherche par le sens (220 Mo, téléchargé une fois dans `data/modeles` au premier démarrage) :

```bash
python scripts/construire_ontologie.py
```

Optionnel, avec une clé Gemini dans `.env` : pré-traduire les fiches officielles dans les 10 variantes (cache `data/traductions.json`) :

```bash
python scripts/traduire_connaissances.py
```

La voix demande `ffmpeg` (Windows : `choco install ffmpeg` ; Ubuntu : `apt install ffmpeg`). Le modèle de reconnaissance tunisien (239 Mo) est téléchargé une fois dans `data/modeles`.

## Lancer

```bash
uvicorn app.main:app --port 8001
```

- `GET /health` : état du service et de la base
- `GET /langues` : langues actives
- `POST /chat` : `{"message": "...", "lang": "tn", "history": [], "contexte": {}, "session_id": "..."}`
  → `{"message", "lang", "script", "source", "action", "intention", "log_id", "duree_ms"}`
- `POST /avis` : `{"log_id": 12, "utile": false, "commentaire": "..."}`
- `GET/POST /admin/sources`, `POST /admin/sources/{id}/relire`, `DELETE /admin/sources/{id}` : URL lues par l'agent (en-tête `X-Admin-Token`)
- `GET /voix/config`, `POST /voix/transcrire?lang=tn` (corps : audio), `POST /voix/lire` : voix
- `POST /reclamation` : `{"type": "reclamation"|"mauvaise_reponse", "message", "log_id", "contact", "consentement_contact"}`
- `GET /admin` : back-office (jeton `ADMIN_TOKEN`) — tableau de bord, questions sans réponse, réclamations, apprentissage (lancer, annuler), erreurs ; API : `/admin/tableau`, `/admin/questions-sans-reponse`, `/admin/reclamations`, `/admin/apprentissage`, `/admin/apprentissage/lancer`, `/admin/apprentissage/{id}/annuler`, `/admin/apprentissage/retour/{version}`, `/admin/erreurs`
- `GET /` : page de démonstration (exemples cliquables, boutons de choix, micro, lecture vocale)
- Documentation interactive : http://localhost:8001/docs

## Tests et mesures

```bash
pytest -q
python scripts/evaluer.py      # régénère docs/mesures.md (tableau de mesures des livrables)
python scripts/evaluer_voix.py # régénère docs/mesures_voix.md (erreurs de reconnaissance, durée)
```

`tests/jeu_de_test.yaml` : 11 scénarios × 8 langues (arabe et arabizi pour tn, dz, ly), soit 121 questions dont les valeurs attendues viennent de la base de l'AFI.

## Comment l'agent répond

```
question ─► langue + écriture (tn/dz/ly/ar/fr/en/de/tr, arabe/arabizi/latin)      app/nlp/langue.py
         ─► concepts multilingues, entités (lieu, zone, m², budget, secteur…)      app/nlp/lexique.py, comprehension.py
         ─► contexte (lieu, superficie, secteur repris des messages précédents)
         ─► intention ─► outil métier sur les données de l'AFI                       app/agent.py, app/metier/
              + ontologie OWL/RDF interrogée en SPARQL (« pourquoi ce conseil »)       app/semantique/
              + recherche par le sens (plongements multilingues) et sources URL        app/semantique/sens.py, app/sources.py
              recherche de lots · proximité · comparaison · fiche zone · conseil projet · incitations
              · cahier des charges de la zone (article + page) · services AFI · procédure · contact
         ─► rédaction par gabarits dans la langue et l'écriture du visiteur           app/redaction/textes.py
              (chiffres et balises insérés par le code ; textes officiels traduits sous garde-fous)
         ─► journal anonymisé + avis                                                  app/journal.py
```

Principes : **rien n'est inventé** (chiffres issus des données, sources citées, réponse de secours avec le contact de l'AFI sinon) ; **rapide** (≈ 6 ms par question, tout est en mémoire, aucun appel d'IA dans le chemin principal) ; **confidentiel** (aucun nom de promoteur n'est chargé) ; **robuste** (une panne d'un outil donne une réponse de secours, jamais une erreur brute).

## Structure

```
app/
  main.py               module communication (API HTTP)
  pipeline.py           chaîne de traitement, repli garanti (BNF4)
  agent.py              une fonction par intention + boutons [[CHOIX:…]]
  nlp/                  normalisation, détection de langue, lexique multilingue, compréhension
  metier/               référentiel en mémoire, outils, règles juridiques sourcées, recherche plein texte (BM25)
  redaction/            gabarits multilingues, garde-fous des chiffres
  semantique/           ontologie OWL/RDF, SPARQL et raisonneur, recherche par le sens
  sources.py            URL configurées : lecture, état, PDF, anti-injection
  llm.py                traduction des textes officiels (Gemini), avec cache
  journal.py            journal anonymisé et avis
config/sources.yaml     URL lues par l'agent
scripts/                import du dump, OCR des cahiers, ontologie, évaluation, pré-traduction
docs/                   données et règles métier, ontologie, choix des moteurs, tableau de mesures
tests/                  jeu de test 8 langues et tests automatiques
```

## Avancement

- [x] **Phase 0** : mise en place, import des données, contrat d'API, configuration, jeu de test initial
- [x] **Phase 1** : socle multilingue écrit — détection des 8 langues et des dialectes, compréhension de l'arabizi, outils métier, cahiers des charges, incitations, guidage vers les services, rédaction multilingue, garde-fous, journal, évaluation
- [x] **Phase 2** : ontologie OWL/RDF (9 familles, synonymes balisés, raisonneur OWL RL, SPARQL), raisonnement « pourquoi » (BF20), recherche par le sens (BF17), sources URL configurables avec état, PDF et anti-injection (BF14, BF15, BNF14) — voir `docs/ontologie.md`
- [x] **Phase 3** : voix — micro avec consentement, reconnaissance locale du tunisien (Whisper CTranslate2), repli navigateur, lecture à voix haute dans la langue du visiteur (arabizi relu en lettres arabes), Azure activable par clé — voir `docs/voix.md`
- [x] **Phase 4** : apprentissage automatique et back-office — questions ratées repérées et regroupées, synonymes et formulations proposés (reformulation du visiteur ou Gemini, toujours vers un concept ou une fiche existants), contrôle automatique (≥ 3 visiteurs, jeu de test rejoué sans perte, aucun chiffre), publication versionnée et annulable ; avis 👍/👎 avec commentaire et réclamations ; compréhension des questions difficiles par Gemini (intention et entités seulement) ; back-office `/admin` ; erreurs internes tracées dans `data/erreurs.log`
- [x] **Phase 5** : services avancés — voisinage du lot (activité des lots voisins d'après la carte de l'AFI, compatibilité avec le projet : agroalimentaire / pharmaceutique à côté d'une chimie ou d'un recyclage → déconseillé avec un autre lot proposé ; jamais de nom d'entreprise) ; demande d'acquisition préremplie (BF11) : récapitulatif, correction, confirmation explicite, remise à Laravel (`GET /admin/demandes`), rien n'est déposé sans le formulaire officiel ; étude de projet guidée en 10 questions avec synthèse et PDF (`/etude/<ref>.pdf`) ; conversation vocale continue (BF13, bouton 🗣) ; promoteur connecté : réponse honnête sur le suivi de dossier (pas d'accès aux dossiers de l'AFI)
- [x] **Phase 6** : sécurité (limite de débit par IP, en-têtes et CSP, jeton admin en temps constant avec verrouillage, historique borné, tests d'injection, questions anonymisées avant Gemini, dépendances sans vulnérabilité connue — `scripts/audit_securite.py`) ; intégration Laravel (`docs/integration_laravel.md`) ; déploiement systemd + Nginx HTTPS + MariaDB (`deploy/`, `docs/deploiement.md`) ; livrables : mesures finales, licences et coûts, limites (`docs/livrables.md`) ; scénario de démonstration (`docs/scenario_demo.md`)

### Interface carte (React) — http://localhost:8000/app
Carte interactive (zones, lots, contours), chat, voix continue, étude de projet et demande d'acquisition, reprise
de dalila-afi-master et branchée sur ce backend (`app/api_carte.py`). Déjà compilée (`app/static/carte/`) : rien à
installer. Sources dans `frontend/`. La page de démonstration simple reste sur http://localhost:8000/.

### LLM et voix (tous gratuits)
- **Gemini** puis **Groq** (`GROQ_API_KEY`, gratuite sur console.groq.com) : dès qu'une clé Gemini est saturée, Dalila
  passe à Groq sans attendre ; ils servent seulement à comprendre, traduire et aux commandes « explique / résume ».
- Lecture à voix haute : **edge-tts** (`TTS_PROVIDER=edge`, gratuit, en ligne, voix tunisienne), repli **Piper**
  hors ligne, puis la voix du navigateur.

### Commandes de conversation
« traduis en anglais », « j'ai pas compris », « résume », « répète », « efface la conversation », « corrige : … » :
Dalila les exécute (`app/commandes.py`). Traduire une réponse dans une des 8 langues rejoue la question (aucune
invention) ; reformuler ou résumer passe par le LLM avec les garde-fous (aucun chiffre ajouté). Le hors-sujet
(météo, capitale…) reste refusé.

### Recommandation de lots par facteurs
« j'ai un projet agroalimentaire, proposez-moi un lot » : note sur 100 par lot (besoins de l'activité, voisinage,
zone de développement régional, prix, superficie, services) — `app/metier/recommandation.py`.

Conformité au cahier des charges, exigence par exigence : `docs/conformite_cahier.md` (rejouée par `tests/test_cahier.py`).

### Limites connues de la phase 1
- Sans clé Gemini, les **textes officiels** (fiches de services, articles des cahiers) restent en français, précédés d'une mention dans la langue du visiteur ; tout le reste (lots, prix, incitations, délais, questions guidées) est rédigé dans la langue du visiteur. Ollama `llama3.2` a été mesuré : contresens en tunisien, 11 s → désactivé pour la traduction.
- Les gabarits en tunisien, algérien, libyen et arabizi doivent être relus par des locuteurs natifs ; quelques phrases algériennes et libyennes reprennent l'arabe standard ou le tunisien en arabizi.

