# Voix (phase 3) — BF7, BF8, BF9, BNF3, BNF7, BNF8, BNF10

## Parcours
1. Le visiteur clique sur 🎤. La première fois, la page demande son **consentement** (BNF8) : « l'enregistrement est transformé en texte puis effacé ».
2. La page enregistre (`MediaRecorder`, WebM/Opus) et s'arrête seule après ~1,6 s de silence, ou sur un second clic, ou à 30 s.
3. L'audio est envoyé à `POST /voix/transcrire?lang=…` (langue de l'interface, sinon langue détectée de la conversation). Le serveur le décode **en mémoire** (ffmpeg par tuyaux), le transcrit, ne l'écrit jamais sur disque.
4. Le **texte reconnu s'affiche** dans la conversation (« 🎤 … ») avant d'être traité comme une question écrite (BF7).
5. Si la lecture vocale est activée (bouton « Lecture vocale », BF9), la réponse est lue ; chaque réponse a aussi un bouton « 🔊 Écouter ». La réponse reste toujours en texte (BNF7).

## Reconnaissance (`app/voix/stt.py`)
| Langue | Moteur (local, sans clé) | Repli |
|---|---|---|
| tunisien, algérien, libyen | Whisper-small affiné sur le tunisien (`TheBiggyBang/whisper-small-tunisian-derja-ct2`, 239 Mo, Apache-2.0) | navigateur |
| français, anglais, allemand, turc, arabe standard | Whisper-small multilingue (`Systran/faster-whisper-small`, 486 Mo, MIT) | navigateur |
| langue inconnue | modèle multilingue avec détection de la langue ; si c'est de l'arabe, nouvelle passe par le modèle tunisien | — |
| toutes | Azure Speech REST si `STT_PROVIDER=azure` et clé renseignée | — |

- **Niveau du micro** : la page affiche une barre de niveau pendant l'enregistrement et propose le choix du micro ; un flux muet n'est pas envoyé (message : micro coupé, autre micro, ou ouvrir la page dans Chrome/Edge). Le serveur mesure la crête du signal : en dessous de −60 dBFS, réponse claire « silence » au lieu d'un texte vide.
- **Voix faible** : le signal est amplifié (jusqu'à +30 dB) avant la reconnaissance ; une phrase à −41 dBFS est reconnue sans erreur.
- **Filtre de parole** : si le filtre écarte tout alors qu'il y a du signal, nouvelle passe sans filtre en ne gardant que les segments sûrs (pas de phrase inventée sur du silence).
- **Après reconnaissance** : nombres dictés en toutes lettres convertis (« trois mille » → 3000, « ثلاثة آلاف » → 3000), lieux recollés ou rapprochés (« s fax », « suffax », « Asfax » → Sfax).
- **Mesure** (`python scripts/evaluer_voix.py` → `docs/mesures_voix.md`) : 2,9 % d'erreurs de mots en moyenne, 1,9 à 3,8 s par question (cible ≤ 4 s), 100 % de questions dictées menant à la bonne réponse — sur 5 enregistrements de synthèse (français, anglais, dont un très faible au format WebM du navigateur). L'allemand, le turc, l'arabe et les dialectes n'ont pas pu être enregistrés sur ce poste (aucune voix de synthèse installée) : **il faut des enregistrements de vrais locuteurs** pour les mesurer. Le modèle tunisien annonce 30,4 % d'erreurs de mots sur le corpus LinTO.
- Si un modèle ou ffmpeg manque, le serveur répond 503 et la page bascule sur la reconnaissance du navigateur ; l'écrit reste toujours possible (BNF4).

### « Je n'ai rien entendu » : diagnostic
Le journal du serveur indique pour chaque audio sa durée et sa crête (`Audio reçu : 5.2 s, crête -240 dBFS`). Une crête très basse signifie que le navigateur a transmis un flux muet : micro coupé dans Windows, mauvais micro sélectionné, ou navigateur intégré qui ne transmet pas le micro. Dans ce cas, ouvrir `http://localhost:8001` dans Chrome ou Edge.

## Tests dans un vrai navigateur
`python scripts/tester_micro_navigateur.py` (service démarré) : Edge piloté avec un **micro simulé** par un fichier audio
(`--use-file-for-fake-audio-capture`) ; la page fait tout comme avec un vrai micro (consentement, enregistrement,
arrêt sur silence, envoi, transcription, réponse, lecture). Résultat : **10/10** — français (dont voix très faible),
anglais (dont langue détectée), arabe, allemand, turc, tunisien, et micro muet (message clair). Les enregistrements
arabe, allemand, turc et tunisien sont produits par les voix Piper (aller-retour synthèse → reconnaissance).

**Navigateur intégré à l'application Claude** : il bloque le micro. La page l'indique et propose d'ouvrir
`http://localhost:8001` dans Chrome ou Edge, ou d'envoyer un fichier audio (bouton 📁).

## Lecture (`app/voix/lecture.py`)
- La réponse est transformée en texte « à dire » : boutons et liens retirés, zones lues par leur nom arabe pour une voix arabe, unités en toutes lettres (« 38 dinars le mètre carré », « 38 دينار للمتر المربع »), sources non lues, textes officiels restés en français non lus par une voix d'une autre langue.
- **Arabizi** : la réponse est relue dans sa version en lettres arabes (mêmes gabarits) ; les mots arabizi restants sont convertis (`app/voix/arabizi.py`).
- Voix demandée : `ar-TN`, `ar-DZ`, `ar-LY`, `ar-SA`, `fr-FR`, `en-US`, `de-DE`, `tr-TR`. Sans voix du dialecte sur le poste, lecture en arabe standard **signalée** au visiteur (BF8).
- **Voix du serveur, toutes langues** (`TTS_PROVIDER=piper`, par défaut) : Piper local (`app/voix/tts_piper.py`, voix `ar_JO-kareem`, `fr_FR-siwis`, `en_US-amy`, `de_DE-kerstin`, `tr_TR-dfki`, ≈ 1 s par phrase). Tunisien, algérien et libyen lus avec la voix arabe (voyelles brèves ajoutées automatiquement), **signalé** au visiteur. Le navigateur ne sert plus qu'en repli : sur ce poste, Edge n'a que des voix françaises.
- **Lecture courte** : environ 380 caractères (le début de la réponse), puis « la suite est affichée à l'écran », puis la question finale pour que le dialogue continue.
- Azure (`TTS_PROVIDER=azure` + clé) : `POST /voix/lire` renvoie un MP3 avec les voix neuronales tunisienne (`ar-TN-ReemNeural`), algérienne, libyenne…

## Contraintes
- Le micro exige HTTPS (sauf `localhost`) : en production, Nginx en HTTPS devant le service.
- `ffmpeg` doit être installé sur le serveur (`apt install ffmpeg`).
- Aucune clé n'est nécessaire pour la configuration par défaut ; Azure s'active par `.env` sans modifier le code (BNF10).
