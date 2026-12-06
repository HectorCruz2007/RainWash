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

# Direcciones completas (con http:// o https://) desde las que se envían formularios.
# En el servidor: la IP pública o el dominio, por ejemplo http://3.15.20.10
CSRF_TRUSTED_ORIGINS = [
    origen for origen in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if origen
]

# Con DJANGO_HTTPS=1 (cuando el servidor ya tiene certificado) las cookies solo viajan
# cifradas y todo se redirige a https. Nginx avisa a Django si la petición llegó cifrada.
HTTPS = os.environ.get("DJANGO_HTTPS", "0") == "1"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = SECURE_SSL_REDIRECT = HTTPS
SECURE_CONTENT_TYPE_NOSNIFF = True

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
# SQLite por omisión (desarrollo y pruebas). Para PostgreSQL basta con definir
# DB_MOTOR=postgresql y los datos de conexión en el .env (ver .env.example) e
# instalar requirements-postgres.txt.
DB_MOTOR = os.environ.get("DB_MOTOR", "sqlite").lower()
if DB_MOTOR == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
elif DB_MOTOR == "postgresql":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": os.environ.get("DB_NOMBRE", "rainwash"),
            "USER": os.environ.get("DB_USUARIO", "rainwash"),
            "PASSWORD": os.environ.get("DB_CONTRASENA", ""),
            "HOST": os.environ.get("DB_HOST", "localhost"),
            "PORT": os.environ.get("DB_PUERTO", "5432"),
            "CONN_MAX_AGE": 60,
        }
    }
else:
    raise ImproperlyConfigured("DB_MOTOR debe ser 'sqlite' o 'postgresql'.")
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
# Carpeta donde `collectstatic` junta los estáticos para que Nginx los sirva en el servidor.
STATIC_ROOT = BASE_DIR / "staticfiles"

# --- Fuentes de datos externas ---
# Carpeta donde motor.fuentes guarda las descargas, para no repetirlas y para que la demo
# funcione sin internet. Está en .gitignore.
DATOS_CACHE_DIR = BASE_DIR / "datos_cache"

# --- Respaldos (RF-11.7) ---
# Carpeta donde `python manage.py respaldar` guarda los respaldos, y cuántos conserva.
RESPALDOS_DIR = Path(os.environ.get("RESPALDOS_DIR") or BASE_DIR / "respaldos")
RESPALDOS_A_CONSERVAR = int(os.environ.get("RESPALDOS_A_CONSERVAR", "14"))

# Django llama "error" a lo que Bootstrap llama "danger".
MESSAGE_TAGS = {niveles_mensaje.ERROR: "danger"}
