# Déploiement sur le serveur de l'AFI (phase 6)

Cible : Ubuntu 24.04, 8 vCPU, 16 Go, sans GPU ; Nginx en HTTPS devant le service ; base de l'AFI dans MariaDB.

## Installation automatique

Depuis le dossier du dépôt, sur le serveur :

```bash
sudo bash deploy/installer.sh /chemin/vers/afi.sql /chemin/vers/cahiers_ocr
```

Le script :
1. installe Python, ffmpeg, Nginx, Certbot et MariaDB ;
2. crée l'utilisateur système `dalila` et copie le code dans `/opt/dalila` (sans `data/` ni `.venv`) ;
3. importe le dump dans MariaDB et crée un utilisateur **en lecture seule** pour Dalila (la base de l'AFI n'est
   jamais modifiée ; journal, avis, réclamations et apprentissage vont dans `data/agent.db`) ;
4. crée l'environnement Python et installe `requirements.txt` ;
5. prépare `.env` (accès MariaDB, `ADMIN_TOKEN` aléatoire) — **à compléter** : `GEMINI_API_KEY`, `CORS_ORIGINS` ;
6. génère l'ontologie et télécharge les modèles (voix, recherche par le sens) ;
7. installe et démarre le service systemd `dalila`, et la configuration Nginx.

Puis :

```bash
sudo nano /etc/nginx/sites-available/dalila     # server_name = domaine réel
sudo certbot --nginx -d dalila.afi.nat.tn         # certificat HTTPS (obligatoire pour le micro)
sudo systemctl reload nginx
curl -s http://127.0.0.1:8001/health
```

## Fichiers

| Fichier | Rôle |
|---|---|
| `deploy/dalila.service` | service systemd : un processus uvicorn sur 127.0.0.1:8001, redémarrage automatique, système en lecture seule sauf `data/`, `--proxy-headers` |
| `deploy/nginx-dalila.conf` | HTTPS, redirection HTTP → HTTPS, limites de débit Nginx, taille audio 9 Mo, délai 40 s, `/admin` restreignable au réseau de l'AFI |
| `deploy/installer.sh` | installation complète décrite ci-dessus |

## Réglages de production (`/opt/dalila/.env`)

```dotenv
DATABASE_URL=mysql+pymysql://dalila:<mot_de_passe>@localhost:3306/afi?charset=utf8mb4
CORS_ORIGINS=["https://carte.afi.nat.tn"]
ADMIN_TOKEN=<au moins 12 caractères, aléatoire>
GEMINI_API_KEY=<clé ; offre payante recommandée en production (données non réutilisées par Google)>
SOURCES_LECTURE_AUTO=true
EMBEDDINGS_ACTIFS=true
STT_PROVIDER=whisper
TTS_PROVIDER=piper
# Si Laravel appelle Dalila côté serveur, toutes les requêtes viennent de la même adresse :
# la limite par visiteur se fait dans Laravel (throttle), relever celle de Dalila.
DEBIT_CHAT_PAR_MINUTE=600
```

`chmod 600 .env` ; ne jamais versionner `.env`, `data/`, `*.sql`, `*.db`.

## Exploitation

| Action | Commande |
|---|---|
| État / journaux | `systemctl status dalila` ; `journalctl -u dalila -f` |
| Redémarrer après une mise à jour | `sudo -u dalila git -C /opt/dalila pull && sudo systemctl restart dalila` |
| Erreurs internes | `/opt/dalila/data/erreurs.log` ou back-office > Erreurs |
| Sauvegarde | `/opt/dalila/data/agent.db` (journal, avis, réclamations, apprentissage) et `data/traductions.json` |
| Audit avant livraison | `.venv/bin/python scripts/audit_securite.py` |
| Mesures | `.venv/bin/python scripts/evaluer.py` ; `.venv/bin/python scripts/evaluer_voix.py` |
