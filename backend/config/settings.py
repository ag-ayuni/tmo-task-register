"""
Django settings for the Task Register.

Every environment-specific or secret value comes from environment variables
(see the repository's .env.example). Defaults are safe for production:
DEBUG is off and secure cookies are on unless explicitly relaxed.

Security notes reference the OWASP Top 10 (2021) category each setting addresses; SECURITY.md
lists every control.
"""

import os
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent

env = environ.Env(
    DJANGO_DEBUG=(bool, False),
    DJANGO_ALLOWED_HOSTS=(list, ["localhost", "127.0.0.1"]),
    DJANGO_CSRF_TRUSTED_ORIGINS=(list, []),
    DJANGO_SECURE_COOKIES=(bool, True),
    DJANGO_SECURE_SSL_REDIRECT=(bool, False),
    DJANGO_HSTS_SECONDS=(int, 0),
    DJANGO_HSTS_PRELOAD=(bool, False),
    DJANGO_NUM_PROXIES=(int, 0),
    # Rate limits (1.34.2): off by default, so sign-ins and visits are never refused because many people
    # share one office address. Set e.g. THROTTLE_LOGIN=30/min to turn one on. Password guessing is stopped
    # per account by the sign-in lockout (System settings), which these do not replace.
    THROTTLE_ANON=(str, "off"),
    THROTTLE_USER=(str, "off"),
    THROTTLE_LOGIN=(str, "off"),
    THROTTLE_LOGIN_CODE=(str, "off"),
    API_DOCS_ENABLED=(bool, True),
    SYSTEM_EVENT_RETENTION_DAYS=(int, 90),
    DJANGO_LOG_LEVEL=(str, "INFO"),
    EMAIL_HOST=(str, ""),
    EMAIL_PORT=(int, 587),
    EMAIL_HOST_USER=(str, ""),
    EMAIL_HOST_PASSWORD=(str, ""),
    EMAIL_USE_TLS=(bool, True),
    EMAIL_USE_SSL=(bool, False),
    EMAIL_TIMEOUT=(int, 15),
    DEFAULT_FROM_EMAIL=(str, "TMO Task Register <no-reply@localhost>"),
    EMAIL_BACKEND=(str, ""),
    APP_PUBLIC_URL=(str, ""),
)

DEBUG = env("DJANGO_DEBUG")
SECRET_KEY = env("DJANGO_SECRET_KEY", default="insecure-dev-key-only" if DEBUG else None)
if not SECRET_KEY:
    raise RuntimeError("DJANGO_SECRET_KEY must be set when DEBUG is off.")

ALLOWED_HOSTS = env("DJANGO_ALLOWED_HOSTS")
# Render gives each web service its public host name at run time (e.g. ayn-tmo-task-register-api.onrender.com).
if render_host := env("RENDER_EXTERNAL_HOSTNAME", default=""):
    ALLOWED_HOSTS.append(render_host)
CSRF_TRUSTED_ORIGINS = env("DJANGO_CSRF_TRUSTED_ORIGINS")
# A refused CSRF check under /api/ answers in JSON with the reason, so the web app can show it.
CSRF_FAILURE_VIEW = "apps.core.errors.csrf_failure"

APP_VERSION = "1.59.0"

# Every planned date in the register (tasks, activities, proposed dates) must fall in this range.
REGISTER_DATE_MIN = env.str("REGISTER_DATE_MIN", default="2024-01-01")
REGISTER_DATE_MAX = env.str("REGISTER_DATE_MAX", default="2035-12-31")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    "apps.core",
    "apps.accounts",
    "apps.masterdata",
    "apps.register",
    "apps.backup",
    "apps.integrations",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "apps.core.middleware.AdminSiteSwitchMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "apps.core.middleware.CsrfTokenHeaderMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.core.audit.RequestContextMiddleware",
    "apps.core.middleware.SessionLifetimeMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

# --- Database -------------------------------------------------------------
# Either DATABASE_URL, or the separate DB_* variables (used by Docker Compose). The separate variables
# take the password exactly as written, so special characters (@ : / # % ?) need no URL-encoding.
if env("DATABASE_URL", default=""):
    DATABASES = {"default": env.db("DATABASE_URL")}
elif env("DB_HOST", default=""):
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": env("DB_HOST"),
            "PORT": env("DB_PORT", default="5432"),
            "NAME": env("DB_NAME", default="task_register"),
            "USER": env("DB_USER", default="task_register"),
            # Read directly: django-environ would treat a password starting with "$" as a variable reference.
            "PASSWORD": os.environ.get("DB_PASSWORD", ""),
            "OPTIONS": {"sslmode": env("DB_SSLMODE", default="prefer")},
        }
    }
else:
    DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
DATABASES["default"]["CONN_MAX_AGE"] = env.int("DB_CONN_MAX_AGE", default=60)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# --- Passwords (OWASP A02 / A07) ------------------------------------------
# Argon2id, a memory-hard hash; PBKDF2 stays only to read older hashes, which are upgraded at next sign-in.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    # The length is set on the System settings page (12 by default; the rule can be switched off).
    {"NAME": "apps.accounts.validators.ConfiguredMinimumLengthValidator"},
    # Upper and lower case, a digit and a special character (System settings, on by default; 1.31).
    {"NAME": "apps.accounts.validators.ConfiguredComplexityValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

# The model backend with account lockout (apps/accounts/lockout.py): it also guards the Django admin sign-in.
AUTHENTICATION_BACKENDS = ["apps.accounts.backends.LockoutModelBackend"]
# The lockout rules (5 failed sign-ins, 24 hours by default) are set on the System settings page.

# --- Internationalisation -------------------------------------------------
LANGUAGE_CODE = "en-us"
TIME_ZONE = "Asia/Riyadh"
USE_I18N = True
USE_TZ = True

# --- Static files (Django admin only; the React app is served by Nginx) ---
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# --- Security (OWASP A02 Cryptographic Failures, A05 Misconfiguration, A07 Authentication) ---
_secure = env("DJANGO_SECURE_COOKIES")
SESSION_COOKIE_SECURE = _secure
CSRF_COOKIE_SECURE = _secure
# On HTTPS the cookies get the "__Host-" prefix: browsers then accept them only when Secure, for the
# whole site and with no Domain, so a neighbouring sub-domain cannot set or overwrite them.
SESSION_COOKIE_NAME = "__Host-sessionid" if _secure else "sessionid"
CSRF_COOKIE_NAME = "__Host-csrftoken" if _secure else "csrftoken"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
# HttpOnly (1.38.1, Qualys QID 150123): scripts cannot read the cookie. The React app gets the token from the
# X-CSRFToken response header instead (apps.core.middleware.CsrfTokenHeaderMiddleware) and keeps it in memory.
CSRF_COOKIE_HTTPONLY = True
# The sign-out rules (after inactivity, 60 minutes by default, and at the latest after so many hours, 10 by
# default) are on the System settings page and enforced by SessionLifetimeMiddleware; the cookie age is
# renewed on every request, and the server keeps a session at most 8 days in any case.
SESSION_COOKIE_AGE = 8 * 24 * 3600
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = env("DJANGO_SECURE_SSL_REDIRECT")
SECURE_HSTS_SECONDS = env("DJANGO_HSTS_SECONDS")
SECURE_HSTS_INCLUDE_SUBDOMAINS = SECURE_HSTS_SECONDS > 0
SECURE_HSTS_PRELOAD = env("DJANGO_HSTS_PRELOAD") and SECURE_HSTS_SECONDS >= 31536000
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
SECURE_CROSS_ORIGIN_OPENER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
# Request size limits (OWASP A04): ordinary requests up to 2 MB; only the restore upload is larger.
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
DATA_UPLOAD_MAX_NUMBER_FIELDS = 2000
FILE_UPLOAD_MAX_MEMORY_SIZE = 10 * 1024 * 1024  # larger backup uploads go to a temporary file


# --- REST framework -------------------------------------------------------
def _rate(name: str) -> str | None:
    """A rate such as "30/min" from the environment; "off", "none", "0" or empty means no limit."""
    value = (env(name) or "").strip()
    return None if value.lower() in ("", "off", "none", "0", "false", "unlimited") else value


REST_FRAMEWORK = {
    # Session for people in the app; Bearer access tokens for other systems (API access, 1.45).
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "apps.integrations.authentication.BearerTokenAuthentication",
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
        "rest_framework.throttling.ScopedRateThrottle",
    ],
    # Rate limits (OWASP A04 / A07), off unless set (None = no limit): see THROTTLE_* above. When one is on
    # behind a reverse proxy, set DJANGO_NUM_PROXIES (1 for the Docker nginx) so it counts each client, not
    # the proxy's single address. Browser error reports keep a limit: they are not part of using the app,
    # and it stops one broken page from flooding System errors.
    "DEFAULT_THROTTLE_RATES": {
        "anon": _rate("THROTTLE_ANON"),
        "user": _rate("THROTTLE_USER"),
        "login": _rate("THROTTLE_LOGIN"),
        "login_code": _rate("THROTTLE_LOGIN_CODE"),
        "client_errors": "30/hour",
        "api_token": "30/minute",
    },
    "NUM_PROXIES": env("DJANGO_NUM_PROXIES") or None,
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Task Register API",
    "DESCRIPTION": "API of the Al-Ayuni TMO Task Register.",
    "VERSION": APP_VERSION,
    # The API description lists every endpoint and field: only Administrators may read it (OWASP A01).
    "SERVE_PERMISSIONS": ["apps.core.permissions.IsAdministrator"],
    # One name for the approve / reject / pending choice used by tasks and partner rows.
    "ENUM_NAME_OVERRIDES": {"DecisionEnum": "apps.register.models.Decision"},
}

# --- Caching (rate limits and sign-in lockout) ----------------------------
# A table in the database (created by migration core 0003), so every server worker shares the same
# counts; a per-process memory cache would let each worker grant its own attempts.
# ---- Outgoing email (sign-in codes, delegation notices) ----------------------------------------------
# Set EMAIL_HOST (and the user, password, port) to the company's SMTP relay, for example Microsoft 365
# (smtp.office365.com, port 587, TLS). Without it no email leaves the server: in development the messages
# are printed to the console, and the email code at sign-in cannot be switched on.
# The variables keep their names; Django 6.1 reads them through MAILERS (1.56).
SMTP = {
    "host": env("EMAIL_HOST"),
    "port": env("EMAIL_PORT"),
    "username": env("EMAIL_HOST_USER"),
    "password": env("EMAIL_HOST_PASSWORD"),
    "use_tls": env("EMAIL_USE_TLS") and not env("EMAIL_USE_SSL"),
    "use_ssl": env("EMAIL_USE_SSL"),
    "timeout": env("EMAIL_TIMEOUT"),
}
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL")
EMAIL_SUBJECT_PREFIX = "[Task Register] "
_email_backend = env("EMAIL_BACKEND")
if _email_backend:
    # For tests, e.g. django.core.mail.backends.filebased.EmailBackend
    _options = {"file_path": env("EMAIL_FILE_PATH", default=str(BASE_DIR / "sent-mail"))}
    MAILERS = {
        "default": {
            "BACKEND": _email_backend,
            "OPTIONS": _options if ".filebased." in _email_backend else SMTP if ".smtp." in _email_backend else {},
        }
    }
else:
    # The SMTP server from the System settings page when it is switched on there; otherwise EMAIL_HOST
    # from the environment; otherwise the messages are only printed to the server log.
    MAILERS = {"default": {"BACKEND": "apps.accounts.mail.ConfiguredEmailBackend"}}
EMAIL_CONFIGURED = bool(SMTP["host"] or _email_backend)
# The address of the application, for links in emails (e.g. https://task-register.al-ayuni.com).
APP_PUBLIC_URL = env("APP_PUBLIC_URL").rstrip("/")

# The shared cache in the database (all workers see it); on PostgreSQL written with INSERT ... ON CONFLICT so
# simultaneous writes never log "duplicate key ... app_cache_pkey" (apps/core/cache.py).
CACHES = {"default": {"BACKEND": "apps.core.cache.UpsertDatabaseCache", "LOCATION": "app_cache"}}
API_DOCS_ENABLED = env("API_DOCS_ENABLED")
# The Django admin site at /admin/ is switched on and off on the System settings page (off by default, so no
# admin sign-in page is public: Qualys QID 150622). DJANGO_ADMIN_ENABLED fixes it from the server instead:
# true = always on, false = always off (the switch is then locked); empty = the System settings switch decides.
_admin = env.str("DJANGO_ADMIN_ENABLED", default="").strip().lower()
ADMIN_FORCED = (
    True if _admin in ("true", "1", "yes", "on") else False if _admin in ("false", "0", "no", "off") else None
)
# The authenticator app at sign-in (1.50.5), for local testing: AUTHENTICATOR_APP_ENABLED=false switches it off
# on this server whatever the System settings say: nobody is asked for the app's code (not even people who
# set one up), and the switch and the set-up are locked. Empty (as on Render): the application decides as usual.
_totp = env.str("AUTHENTICATOR_APP_ENABLED", default="").strip().lower()
AUTHENTICATOR_APP_OFF = _totp in ("false", "0", "no", "off")

# --- Logging --------------------------------------------------------------
# Everything goes to the console (the platform's log). In addition, server errors and security warnings
# are stored for the administrators' System issues page (apps/core/events.py), kept for
# SYSTEM_EVENT_RETENTION_DAYS days.
SYSTEM_EVENT_RETENTION_DAYS = env("SYSTEM_EVENT_RETENTION_DAYS")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "plain"},
        "events_errors": {"class": "apps.core.events.DatabaseEventHandler", "level": "ERROR"},
        "events_security": {"class": "apps.core.events.DatabaseEventHandler", "level": "WARNING"},
    },
    "root": {"handlers": ["console", "events_errors"], "level": env("DJANGO_LOG_LEVEL")},
    "loggers": {
        "django.security": {"handlers": ["console", "events_security"], "level": "WARNING", "propagate": False},
        # Sign-ins, failed sign-ins, lockouts, refused requests, backups (apps/core/security.py, OWASP A09).
        "security": {"handlers": ["console", "events_security"], "level": "INFO", "propagate": False},
    },
}
