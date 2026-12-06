"""El proyecto arranca en modo de despliegue y los archivos del servidor concuerdan."""

import os
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
DESPLIEGUE = RAIZ / "despliegue"


def _correr_en_modo_servidor(*argumentos, **variables):
    entorno = {
        **os.environ,
        "DJANGO_DEBUG": "0",
        "DJANGO_SECRET_KEY": "x" * 60,
        "DJANGO_ALLOWED_HOSTS": "3.15.20.10",
        "DJANGO_CSRF_TRUSTED_ORIGINS": "http://3.15.20.10",
        **variables,
    }
    return subprocess.run(
        [sys.executable, "manage.py", *argumentos],
        cwd=RAIZ, env=entorno, capture_output=True, text=True, timeout=120,
    )


def test_check_deploy_sin_errores():
    resultado = _correr_en_modo_servidor("check", "--deploy", "--fail-level", "ERROR")
    assert resultado.returncode == 0, resultado.stderr


def test_con_https_se_activan_las_cookies_seguras():
    codigo = (
        "from django.conf import settings as s;"
        "print(s.DEBUG, s.SESSION_COOKIE_SECURE, s.CSRF_COOKIE_SECURE,"
        " s.SECURE_SSL_REDIRECT, s.CSRF_TRUSTED_ORIGINS)"
    )
    resultado = _correr_en_modo_servidor("shell", "-c", codigo, DJANGO_HTTPS="1")
    assert resultado.stdout.strip().splitlines()[-1] == "False True True True ['http://3.15.20.10']"


def test_sin_llave_secreta_no_arranca():
    resultado = _correr_en_modo_servidor("check", DJANGO_SECRET_KEY="")
    assert resultado.returncode != 0 and "DJANGO_SECRET_KEY" in resultado.stderr


def test_nginx_y_gunicorn_usan_las_mismas_rutas_y_puerto():
    nginx = (DESPLIEGUE / "nginx-rainwash.conf").read_text(encoding="utf-8")
    servicio = (DESPLIEGUE / "rainwash.service").read_text(encoding="utf-8")
    assert "--bind 127.0.0.1:8000" in servicio and "proxy_pass http://127.0.0.1:8000;" in nginx
    assert "alias /srv/rainwash/staticfiles/;" in nginx
    assert "WorkingDirectory=/srv/rainwash" in servicio


def test_el_servidor_instala_gunicorn_y_postgresql():
    requisitos = (RAIZ / "requirements-servidor.txt").read_text(encoding="utf-8")
    assert "-r requirements-postgres.txt" in requisitos and "gunicorn==" in requisitos


def test_los_scripts_del_servidor_son_bash_valido():
    for nombre in ("actualizar.sh", "verificar.sh"):
        resultado = subprocess.run(
            ["bash", "-n", str(DESPLIEGUE / nombre)], capture_output=True, text=True
        )
        assert resultado.returncode == 0, resultado.stderr
