"""Configuración de Django para la plataforma de escurrimiento superficial."""

import os
from pathlib import Path

from django.contrib.messages import constants as niveles_mensaje
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

# --- Seguridad ---
# En desarrollo (DJANGO_DEBUG=1) basta con los valores por defecto.
# Con DJANGO_DEBUG=0 la llave secreta es obligatoria y debe venir del .env.
DEBUG = os.environ.get("DJANGO_DEBUG", "1") == "1"

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if not DEBUG:
        raise ImproperlyConfigured("Define DJANGO_SECRET_KEY en .env cuando DJANGO_DEBUG=0.")
    SECRET_KEY = "llave-solo-para-desarrollo"

ALLOWED_HOSTS = os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",")

# --- Aplicaciones ---
# Las apps del proyecto van en orden alfabético y una por línea:
# así dos PR que agregan apps distintas casi nunca chocan.
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "apps.comun",
    "apps.cuentas",
    "apps.escenarios",
    "apps.lluvia",
    "apps.parcelas",
    "apps.reportes",
    "apps.simulacion",
    "apps.suelos",
    "apps.terreno",
    "simple_history",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "simple_history.middleware.HistoryRequestMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.parcelas.activa.contexto",
            ],
        },
    },
]

# --- Base de datos ---
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Usuarios y sesión (RF-11.1) ---
# El usuario personalizado debe existir desde la primera migración:
# Django no permite cambiar AUTH_USER_MODEL después.
AUTH_USER_MODEL = "cuentas.Usuario"
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "inicio"
LOGOUT_REDIRECT_URL = "login"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# --- Idioma y hora ---
LANGUAGE_CODE = "es"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

# --- Archivos estáticos y mensajes ---
STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]

# --- Fuentes de datos externas ---
# Carpeta donde motor.fuentes guarda las descargas, para no repetirlas y para que la demo
# funcione sin internet. Está en .gitignore.
DATOS_CACHE_DIR = BASE_DIR / "datos_cache"

# Django llama "error" a lo que Bootstrap llama "danger".
MESSAGE_TAGS = {niveles_mensaje.ERROR: "danger"}
