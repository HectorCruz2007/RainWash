#!/usr/bin/env bash
# Revisa en qué punto va el despliegue y a quién le toca seguir. Se corre en el servidor:
#   bash /srv/rainwash/despliegue/verificar.sh
# No cambia nada; solo comprueba.
cd /srv/rainwash 2>/dev/null || { echo "✘ No existe /srv/rainwash: falta la parte 1."; exit 1; }
PY=.venv/bin/python
siguiente=""

revisar() {  # revisar "parte" "descripción" comando...
    local parte=$1 texto=$2; shift 2
    if "$@" >/dev/null 2>&1; then
        echo "  ✔ $texto"
    else
        echo "  ✘ $texto"
        [ -z "$siguiente" ] && siguiente=$parte
    fi
}

echo "Parte 1 (Hector): servidor, base de datos y código"
revisar 1 "Memoria de intercambio activa" grep -q swapfile /proc/swaps
revisar 1 "PostgreSQL corriendo" systemctl is-active --quiet postgresql
revisar 1 "Entorno virtual con dependencias" "$PY" -c "import django, gunicorn, psycopg"
revisar 1 "Archivo .env con DJANGO_DEBUG=0" grep -q "^DJANGO_DEBUG=0" .env
revisar 1 "Django se conecta a PostgreSQL" "$PY" manage.py shell -c \
    "from django.db import connection; connection.ensure_connection()"
revisar 1 "Migraciones aplicadas" "$PY" manage.py migrate --check
revisar 1 "Existe un administrador" "$PY" manage.py shell -c \
    "from django.contrib.auth import get_user_model as u; assert u().objects.filter(is_superuser=True).exists()"

echo "Parte 2 (Abimael): back con Gunicorn"
revisar 2 "Estáticos reunidos en staticfiles/" test -f staticfiles/js/mapa_base.js
revisar 2 "Servicio rainwash activo" systemctl is-active --quiet rainwash
revisar 2 "Django responde en 127.0.0.1:8000" curl -sf -o /dev/null http://127.0.0.1:8000/cuentas/entrar/
revisar 2 "Respaldo diario programado" systemctl is-enabled --quiet rainwash-respaldo.timer
revisar 2 "Demo cargada (usuario demo_c)" "$PY" manage.py shell -c \
    "from django.contrib.auth import get_user_model as u; assert u().objects.filter(username='demo_c').exists()"

echo "Parte 3 (Daniela): front con Nginx"
revisar 3 "Nginx corriendo" systemctl is-active --quiet nginx
revisar 3 "Sitio rainwash habilitado" test -L /etc/nginx/sites-enabled/rainwash
revisar 3 "La página responde por el puerto 80" curl -sf -o /dev/null http://localhost/cuentas/entrar/
revisar 3 "Nginx sirve los estáticos" curl -sf -o /dev/null http://localhost/static/js/mapa_base.js

echo
case $siguiente in
    "") echo "✔ Despliegue completo. Abre http://$(curl -s -m 3 https://checkip.amazonaws.com || echo IP_PUBLICA)" ;;
    1) echo "→ Falta terminar la parte 1 (Hector)." ;;
    2) echo "→ Parte 1 lista. Sigue la parte 2 (Abimael)." ;;
    3) echo "→ Partes 1 y 2 listas. Sigue la parte 3 (Daniela)." ;;
esac
