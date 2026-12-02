"""
Configurações do projeto ZapPro - SaaS de Autoresposta WhatsApp.
Preparado para futura integração com Mercado Pago e WhatsApp API Oficial.
"""

from pathlib import Path
import os

from django.core.exceptions import ImproperlyConfigured
from cryptography.fernet import Fernet

BASE_DIR = Path(__file__).resolve().parent.parent


def _env_bool(name, default=False):
    value = os.environ.get(name)
    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ImproperlyConfigured(f"{name} must be a boolean value.")


def _env_list(name, default=()):
    value = os.environ.get(name)
    if value is None:
        return list(default)
    return [item.strip() for item in value.split(",") if item.strip()]


def _load_dotenv():
    """Carrega .env local sem depender de python-dotenv."""
    env_path = BASE_DIR / ".env"
    if not env_path.exists():
        return
    try:
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                os.environ.setdefault(key, value)
    except OSError:
        pass


_load_dotenv()

DEBUG = _env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "").strip()
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "local-development-only-not-for-production"
    else:
        raise ImproperlyConfigured("Set DJANGO_SECRET_KEY to a strong random value.")
if not DEBUG and len(SECRET_KEY) < 50:
    raise ImproperlyConfigured("DJANGO_SECRET_KEY must have at least 50 characters.")

ALLOWED_HOSTS = _env_list(
    "DJANGO_ALLOWED_HOSTS",
    ("localhost", "127.0.0.1") if DEBUG else (),
)
CSRF_TRUSTED_ORIGINS = _env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

_ngrok_url = os.environ.get("NGROK_URL", "").rstrip("/")
if _ngrok_url:
    CSRF_TRUSTED_ORIGINS.append(_ngrok_url)
    # Também aceita http do mesmo host
    if DEBUG and _ngrok_url.startswith("https://"):
        CSRF_TRUSTED_ORIGINS.append("http://" + _ngrok_url[len("https://"):])

SECURE_SSL_REDIRECT = _env_bool("DJANGO_SECURE_SSL_REDIRECT", not DEBUG)
SECURE_PROXY_SSL_HEADER = (
    ("HTTP_X_FORWARDED_PROTO", "https")
    if _env_bool("DJANGO_TRUST_X_FORWARDED_PROTO", not DEBUG)
    else None
)
SECURE_HSTS_SECONDS = int(
    os.environ.get("DJANGO_SECURE_HSTS_SECONDS", "31536000" if not DEBUG else "0")
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = _env_bool(
    "DJANGO_SECURE_HSTS_INCLUDE_SUBDOMAINS", False
)
SECURE_HSTS_PRELOAD = _env_bool("DJANGO_SECURE_HSTS_PRELOAD", False)
SESSION_COOKIE_SECURE = _env_bool("DJANGO_SESSION_COOKIE_SECURE", not DEBUG)
CSRF_COOKIE_SECURE = _env_bool("DJANGO_CSRF_COOKIE_SECURE", not DEBUG)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Apps ZapPro
    "accounts",
    "dashboard",
    "whatsapp",
    "subscriptions",
    "autorespostas",
    "reports",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "subscriptions.middleware.SubscriptionMiddleware",
]

ROOT_URLCONF = "zappro.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.debug",
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "subscriptions.context_processors.subscription_context",
            ],
        },
    },
]

WSGI_APPLICATION = "zappro.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": BASE_DIR / "db.sqlite3",
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
WHITENOISE_USE_FINDERS = DEBUG
WHITENOISE_AUTOREFRESH = DEBUG
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Autenticação
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "dashboard:landing"

# E-mail
EMAIL_BACKEND = os.environ.get(
    "DJANGO_EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend"
    if DEBUG
    else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.environ.get("DJANGO_EMAIL_HOST", "")
EMAIL_PORT = int(os.environ.get("DJANGO_EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("DJANGO_EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("DJANGO_EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = _env_bool("DJANGO_EMAIL_USE_TLS", True)
EMAIL_USE_SSL = _env_bool("DJANGO_EMAIL_USE_SSL", False)
EMAIL_TIMEOUT = 10
DEFAULT_FROM_EMAIL = "ZapPro <noreply@zappro.com.br>"

# Serviço WhatsApp (Baileys Node.js)
# API_SECRET do serviço Node deve ser igual a WHATSAPP_SERVICE_SECRET.
WHATSAPP_SERVICE_URL = os.environ.get("WHATSAPP_SERVICE_URL", "http://127.0.0.1:3001")
WHATSAPP_SERVICE_SECRET = os.environ.get("WHATSAPP_SERVICE_SECRET", "").strip()
if not WHATSAPP_SERVICE_SECRET:
    if DEBUG:
        WHATSAPP_SERVICE_SECRET = "local-development-whatsapp-secret"
    else:
        raise ImproperlyConfigured(
            "Set WHATSAPP_SERVICE_SECRET to a random value of at least 32 characters."
        )
if not DEBUG and len(WHATSAPP_SERVICE_SECRET) < 32:
    raise ImproperlyConfigured("WHATSAPP_SERVICE_SECRET must have at least 32 characters.")
WHATSAPP_SESSIONS_DIR = BASE_DIR / "sessoes"

# Autoresposta — atraso e "digitando..." (fixo, leve, anti-bloqueio)
AUTORESPOSTA_DELAY_SEGUNDOS = 7
AUTORESPOSTA_DELAY_VARIACAO_SEGUNDOS = 5
AUTORESPOSTA_MOSTRAR_DIGITANDO = True
BOAS_VINDAS_INTERVALO_MINUTOS = 20
# Proteções contra rajadas e repetição. Podem ser ajustadas no .env.
AUTORESPOSTA_COOLDOWN_CONTATO_SEGUNDOS = int(
    os.environ.get("AUTORESPOSTA_COOLDOWN_CONTATO_SEGUNDOS", "15")
)
AUTORESPOSTA_REPETIDA_INTERVALO_MINUTOS = int(
    os.environ.get("AUTORESPOSTA_REPETIDA_INTERVALO_MINUTOS", "5")
)
AUTORESPOSTA_MAX_POR_CONTATO_HORA = int(
    os.environ.get("AUTORESPOSTA_MAX_POR_CONTATO_HORA", "10")
)

# Contato do administrador para assinaturas
ADMIN_WHATSAPP = "5531986427264"
ADMIN_WHATSAPP_DISPLAY = "(31) 98642-7264"

# Cakto — pagamento (use variáveis de ambiente em produção)
CAKTO_CLIENT_ID = os.environ.get("CAKTO_CLIENT_ID", "")
CAKTO_CLIENT_SECRET = os.environ.get("CAKTO_CLIENT_SECRET", "")
CAKTO_CHECKOUT_URL = os.environ.get(
    "CAKTO_CHECKOUT_URL",
    "https://pay.cakto.com.br/h4c46wm_1021071",
)
# Configure the same random secret in the Cakto webhook settings.
CAKTO_WEBHOOK_SECRET = os.environ.get("CAKTO_WEBHOOK_SECRET", "").strip()
if CAKTO_WEBHOOK_SECRET and not DEBUG and len(CAKTO_WEBHOOK_SECRET) < 32:
    raise ImproperlyConfigured("CAKTO_WEBHOOK_SECRET must have at least 32 characters.")
CAKTO_PLAN_DAYS = int(os.environ.get("CAKTO_PLAN_DAYS", "30"))
# True = tenta embutir o checkout em iframe na página do ZapPro
CAKTO_EMBED_IFRAME = os.environ.get("CAKTO_EMBED_IFRAME", "1") not in ("0", "false", "False")

# Assistente de IA (Groq — cota gratuita) https://console.groq.com
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
GROQ_FALLBACK_MODEL = os.environ.get("GROQ_FALLBACK_MODEL", "llama-3.1-8b-instant")

# Criptografia dos tokens individuais da Meta
WHATSAPP_TOKEN_ENCRYPTION_KEY = os.environ.get(
    "WHATSAPP_TOKEN_ENCRYPTION_KEY", ""
)
if not DEBUG and not WHATSAPP_TOKEN_ENCRYPTION_KEY:
    raise ImproperlyConfigured(
        "Set WHATSAPP_TOKEN_ENCRYPTION_KEY to a Fernet key in production."
    )
if WHATSAPP_TOKEN_ENCRYPTION_KEY:
    try:
        Fernet(WHATSAPP_TOKEN_ENCRYPTION_KEY.encode("ascii"))
    except (UnicodeEncodeError, ValueError) as exc:
        raise ImproperlyConfigured(
            "WHATSAPP_TOKEN_ENCRYPTION_KEY must be a valid Fernet key."
        ) from exc

# Vers�o da Graph API da Meta (preencher conforme a vers�o vigente)
META_GRAPH_API_VERSION = os.environ.get("META_GRAPH_API_VERSION", "")

# Webhook oficial WhatsApp Cloud API - Meta
META_APP_SECRET = os.environ.get("META_APP_SECRET", "")
META_WEBHOOK_VERIFY_TOKEN = os.environ.get("META_WEBHOOK_VERIFY_TOKEN", "")
