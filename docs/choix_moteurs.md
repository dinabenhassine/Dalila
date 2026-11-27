# Choix des moteurs (BNF10, BNF12)

Chaque moteur se change dans `.env`, sans toucher au code. Les choix ci-dessous sont un **point de départ** : ils seront confirmés ou remplacés selon nos propres mesures (`tests/jeu_de_test.yaml`). Le cahier des charges rappelle que les taux publiés viennent de corpus différents et ne se comparent pas entre eux.

| Brique | Choix de départ | Alternative / secours | Licence | Coût | Raison |
|---|---|---|---|---|---|
| Moteur d'IA (traduction des textes officiels uniquement) | Gemini (déjà utilisé par Dalila) | Aucun : texte officiel en français (Ollama `llama3.2` mesuré : contresens en tunisien, 11 s) | Commerciale | À relever sur la grille Google | Déjà intégré par l'AFI ; le chemin principal de l'agent n'appelle aucune IA, il répond donc sans Internet |
| Tunisien écrit (compréhension et rédaction) | Lexique multilingue et gabarits maison (déterministes, ≈ 6 ms) | ESPRIT-Derja-Qwen3-8B-v2 (forme uniquement) | Code du projet / Apache-2.0 | 0 | Rapide, explicable, chiffres jamais réécrits ; la fiche d'ESPRIT-Derja déconseille de s'en servir pour les faits |
| Arabizi → arabe | Table de translittération maison + dictionnaire | TArC | — / CC BY-NC-SA 4.0 | 0 | TArC est non commercial : utilisable pour les tests, pas en production |
| Reconnaissance vocale tunisien | **whisper-tn-ct2 local** (`TheBiggyBang/whisper-small-tunisian-derja-ct2`, 239 Mo, faster-whisper int8) — en service | Azure Speech `ar-TN` (activé par clé) ; navigateur | Apache-2.0 / Commerciale | 0 (local) | Mesuré : 1,9 à 2,9 s pour 4 à 5 s de parole ; tunisien avec français mêlé ; aucun audio envoyé à l'extérieur |
| Reconnaissance vocale autres langues | **Whisper-small multilingue local** (`Systran/faster-whisper-small`, 486 Mo) pour `fr`, `en`, `de`, `tr`, `ar` — en service | Azure Speech (clé) ; navigateur | MIT / Commerciale | 0 (local) | Mesuré en français et anglais : 0 à 14 % d'erreurs de mots, ≈ 2 s par phrase |
| Synthèse vocale | **Piper local** (voix `ar_JO-kareem`, `fr_FR-siwis`, `en_US-amy`, `de_DE-kerstin`, `tr_TR-dfki`) — en service ; Azure (`ar-TN-ReemNeural`…) dès qu'une clé est fournie | Voix du navigateur | Moteur piper-tts **GPL-3.0** (service séparé), voix MIT / Commerciale | 0 sans Azure | Toutes les langues sur tout poste (Edge n'a ici que des voix françaises) ; pas de voix tunisienne locale : voix arabe, signalée |
| Recherche par le sens | Embeddings multilingues (ex. `bge-m3`) | — | MIT | Local | Couvre l'arabe, le français, l'allemand et le turc |
| Graphe de connaissances | `rdflib` (dev), Apache Jena Fuseki (prod) | — | BSD / Apache-2.0 | 0 | OWL 2, Turtle, SPARQL 1.1 (BNF19) |

**À faire avant la démo** : remplir la colonne « Coût » avec les grilles tarifaires officielles du jour, et ajouter nos mesures (taux d'erreurs de mots, latence) au tableau de mesures.
