#!/usr/bin/env bash
# Publica en el servidor lo último de main. Se corre en el servidor:
#   bash /srv/rainwash/despliegue/actualizar.sh
set -euo pipefail
cd /srv/rainwash

echo "1/5 Respaldo antes de actualizar"
.venv/bin/python manage.py respaldar

echo "2/5 Código nuevo"
git pull --ff-only

echo "3/5 Dependencias"
.venv/bin/pip install -q -r requirements-servidor.txt

echo "4/5 Base de datos y estáticos"
.venv/bin/python manage.py migrate --noinput
.venv/bin/python manage.py collectstatic --noinput -v0

echo "5/5 Reinicio"
sudo systemctl restart rainwash
systemctl is-active rainwash
