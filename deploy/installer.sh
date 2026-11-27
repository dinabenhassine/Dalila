#!/usr/bin/env bash
# Installation de Dalila sur Ubuntu 24.04 (8 vCPU, 16 Go) — à lancer en root depuis le dossier du dépôt.
# Usage : sudo bash deploy/installer.sh /chemin/vers/afi.sql /chemin/vers/cahiers_ocr
set -euo pipefail
DUMP=${1:?chemin du dump afi.sql}
CAHIERS=${2:-}
DEST=/opt/dalila

apt-get update
apt-get install -y python3-venv python3-pip ffmpeg nginx certbot python3-certbot-nginx mariadb-server

id dalila >/dev/null 2>&1 || useradd --system --home "$DEST" --shell /usr/sbin/nologin dalila
mkdir -p "$DEST"
rsync -a --exclude .venv --exclude data --exclude .git ./ "$DEST"/
mkdir -p "$DEST/data"

# Base de l'AFI dans MariaDB (même version qu'en production) ; utilisateur en lecture seule pour Dalila.
mysql -e "CREATE DATABASE IF NOT EXISTS afi CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
mysql afi < "$DUMP"
PASS=$(openssl rand -hex 16)
mysql -e "CREATE USER IF NOT EXISTS 'dalila'@'localhost' IDENTIFIED BY '$PASS'; GRANT SELECT ON afi.* TO 'dalila'@'localhost'; FLUSH PRIVILEGES;"

python3 -m venv "$DEST/.venv"
"$DEST/.venv/bin/pip" install --upgrade pip
"$DEST/.venv/bin/pip" install -r "$DEST/requirements.txt"

if [ ! -f "$DEST/.env" ]; then
  cp "$DEST/.env.example" "$DEST/.env"
  sed -i "s|^DATABASE_URL=.*|DATABASE_URL=mysql+pymysql://dalila:$PASS@localhost:3306/afi?charset=utf8mb4|" "$DEST/.env"
  sed -i "s|^ADMIN_TOKEN=.*|ADMIN_TOKEN=$(openssl rand -hex 24)|" "$DEST/.env"
  sed -i "s|^SOURCES_LECTURE_AUTO=.*|SOURCES_LECTURE_AUTO=true|" "$DEST/.env"
  echo "→ Compléter $DEST/.env : GEMINI_API_KEY, CORS_ORIGINS (adresse de la carte)."
fi
chmod 600 "$DEST/.env"

# Données dérivées générées au déploiement : texte OCR des cahiers, ontologie, modèles et vecteurs.
[ -n "$CAHIERS" ] && cp -r "$CAHIERS"/. "$DEST/data/cahiers/"
chown -R dalila:dalila "$DEST"
sudo -u dalila bash -c "cd $DEST && .venv/bin/python scripts/construire_ontologie.py && .venv/bin/python scripts/telecharger_modeles.py"

cp "$DEST/deploy/dalila.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now dalila

cp "$DEST/deploy/nginx-dalila.conf" /etc/nginx/sites-available/dalila
ln -sf /etc/nginx/sites-available/dalila /etc/nginx/sites-enabled/dalila
echo "→ Adapter server_name dans /etc/nginx/sites-available/dalila, puis : certbot --nginx -d <domaine> && systemctl reload nginx"
echo "→ Vérifier : curl -s http://127.0.0.1:8001/health"
