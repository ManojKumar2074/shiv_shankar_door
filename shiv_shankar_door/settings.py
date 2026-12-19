import os
import sys
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


# ── Security ──────────────────────────────────────────────
SECRET_KEY = os.environ.get('SECRET_KEY')

if not SECRET_KEY:
    raise ImproperlyConfigured(
        'The SECRET_KEY environment variable is required. '
        'Set it in Render (Environment tab) or in your local shell.'
    )

DEBUG = os.environ.get('DEBUG', 'False').lower() == 'true'

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get(
        'ALLOWED_HOSTS',
        '127.0.0.1,localhost'
    ).split(',')
    if host.strip()
]

# Number of reverse proxies in front of the app that append to X-Forwarded-For.
# 1 = the hosting load balancer only. Set 0 to ignore the header completely, or
# 2 if you also put Cloudflare in front. Verify after deploy: the IP stored in
# DashboardSession after a login must be YOUR address, not a proxy's.
TRUSTED_PROXY_COUNT = int(os.environ.get('TRUSTED_PROXY_COUNT', '1'))

# Render sets RENDER_EXTERNAL_HOSTNAME automatically on web services.
RENDER_HOST = os.environ.get('RENDER_EXTERNAL_HOSTNAME')

if RENDER_HOST and RENDER_HOST not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append(RENDER_HOST)

# ── Production HTTPS and Security ────────────────────────

ON_RENDER = (
    os.environ.get('RENDER', '').lower() == 'true'
    or bool(RENDER_HOST)
)

PRODUCTION_SECURITY = (
    os.environ.get(
        'PRODUCTION_SECURITY',
        str(ON_RENDER)
    ).lower() == 'true'
)

if PRODUCTION_SECURITY:

    # Trust HTTPS forwarded by Render's proxy.
    SECURE_PROXY_SSL_HEADER = (
        'HTTP_X_FORWARDED_PROTO',
        'https'
    )

    # Redirect HTTP requests to HTTPS.
    SECURE_SSL_REDIRECT = (
        os.environ.get('SECURE_SSL_REDIRECT', 'True').lower()
        == 'true'
    )

    # Secure session and CSRF cookies.
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True

    # Start with one hour of HSTS.
    SECURE_HSTS_SECONDS = int(
        os.environ.get('SECURE_HSTS_SECONDS', '3600')
    )

    # Trust HTTPS origins for CSRF protection.
    CSRF_TRUSTED_ORIGINS = [
        f'https://{host}'
        for host in ALLOWED_HOSTS
        if host not in ('*', 'localhost', '127.0.0.1')
        and not host.startswith('.')
    ]

# ── Applications ─────────────────────────────────────────
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'django.contrib.sitemaps',

    'core',
    'doors.apps.DoorsConfig',
    'dashboard',
]


# ── Middleware ────────────────────────────────────────────
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'core.middleware.AdminLoginThrottleMiddleware',
    'core.middleware.ContentSecurityPolicyMiddleware',
    'core.middleware.PrivateAreaNoIndexMiddleware',
]


# ── URL / WSGI ────────────────────────────────────────────
ROOT_URLCONF = 'shiv_shankar_door.urls'

WSGI_APPLICATION = 'shiv_shankar_door.wsgi.application'


# ── Templates ──────────────────────────────────────────────
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',

                'doors.context_processors.site_context',
                'dashboard.context_processors.dashboard_context',
            ],
        },
    },
]


# ── Database ──────────────────────────────────────────────
# Render:
#     DATABASE_URL → PostgreSQL
#
# Local development:
#     Falls back to SQLite (db.sqlite3)

import dj_database_url

DATABASES = {
    'default': dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}


# ── Password Validation ───────────────────────────────────
AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME':
        'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'
    },
    {
        'NAME':
        'django.contrib.auth.password_validation.MinimumLengthValidator',
        'OPTIONS': {'min_length': 12},
    },
    {
        'NAME':
        'django.contrib.auth.password_validation.CommonPasswordValidator'
    },
    {
        'NAME':
        'django.contrib.auth.password_validation.NumericPasswordValidator'
    },
]


# ── Internationalization ─────────────────────────────────
LANGUAGE_CODE = 'en-us'

TIME_ZONE = 'Asia/Kolkata'

USE_I18N = True

USE_TZ = True


# ── Static Files ──────────────────────────────────────────
STATIC_URL = '/static/'

STATICFILES_DIRS = [
    BASE_DIR / 'static'
]

STATIC_ROOT = BASE_DIR / 'staticfiles'

# Django 5.1+ ignores the old STATICFILES_STORAGE / DEFAULT_FILE_STORAGE
# settings, so both backends are declared in STORAGES.
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

# The manifest storage needs `collectstatic` to have run first. Tests (and CI)
# must not depend on that build artifact, so use plain storage while testing.
if 'test' in sys.argv:
    STORAGES['staticfiles']['BACKEND'] = 'django.contrib.staticfiles.storage.StaticFilesStorage'


# ── Media / Cloudinary ────────────────────────────────────
MEDIA_URL = '/media/'

MEDIA_ROOT = BASE_DIR / 'media'


USE_CLOUDINARY = (
    os.environ.get('USE_CLOUDINARY', 'False').lower() == 'true'
)


if USE_CLOUDINARY:

    import cloudinary  # noqa: F401
    import cloudinary_storage  # noqa: F401

    INSTALLED_APPS += [
        'cloudinary',
        'cloudinary_storage',
    ]

    CLOUDINARY_STORAGE = {
        'CLOUD_NAME': os.environ['CLOUDINARY_CLOUD_NAME'],
        'API_KEY': os.environ['CLOUDINARY_API_KEY'],
        'API_SECRET': os.environ['CLOUDINARY_API_SECRET'],
    }

    STORAGES['default'] = {
        'BACKEND': 'cloudinary_storage.storage.MediaCloudinaryStorage',
    }


# ── Django Defaults ──────────────────────────────────────
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'


# ── Business Settings ────────────────────────────────────
WHATSAPP_NUMBER = os.environ.get(
    'WHATSAPP_NUMBER',
    '917013891509'
)

BUSINESS_PHONE_1 = os.environ.get(
    'BUSINESS_PHONE_1',
    '7013891509'
)

BUSINESS_PHONE_2 = os.environ.get(
    'BUSINESS_PHONE_2',
    '9701694767'
)

BUSINESS_EMAIL = os.environ.get(
    'BUSINESS_EMAIL',
    'litheshpatel1@gmail.com'
)

MAPS_URL = os.environ.get(
    'MAPS_URL',
    'https://maps.app.goo.gl/9TuioXMNQ8v3b3RF6'
)


# ── Dashboard Authentication ─────────────────────────────
LOGIN_URL = '/dashboard/login/'

LOGIN_REDIRECT_URL = '/dashboard/'

# Staff sessions: 7 days instead of Django's 14-day default.
SESSION_COOKIE_AGE = int(os.environ.get('SESSION_COOKIE_AGE', 60 * 60 * 24 * 7))


# ── Upload handling ───────────────────────────────────────
# DATA_UPLOAD_MAX_MEMORY_SIZE caps non-file POST data. FILE_UPLOAD_MAX_MEMORY_SIZE
# is only the threshold above which an upload is streamed to a temp file; it is
# NOT a size limit. Real per-file limits are enforced in the forms
# (doors.forms.PreviewRequestForm, dashboard.forms.DoorProductForm).
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024

FILE_UPLOAD_MAX_MEMORY_SIZE = 5 * 1024 * 1024

# ── Rate limits (events per window; see core/ratelimit.py) ─
RATE_LIMITS = {
    'inquiry':        (5, 60 * 60),     # per client IP: 5 inquiries/hour
    'preview':        (6, 60 * 60),     # per client IP: 6 AI previews/hour
    'preview-global': (120, 60 * 60),   # whole site: protects the CPU if IP detection is wrong
}
PREVIEW_RETENTION_DAYS = int(os.environ.get('PREVIEW_RETENTION_DAYS', '7'))   # customer house photos are deleted after this
PREVIEW_BUSY_WAIT_SECONDS = 8           # how long a request waits for the single preview slot

# ── Email notifications (optional) ───────────────────────
# Without EMAIL_HOST no email is sent (the inquiry is still saved). We do not
# use the console backend in production because it would write customers'
# phone numbers into the logs.
EMAIL_BACKEND = os.environ.get('EMAIL_BACKEND', 'django.core.mail.backends.smtp.EmailBackend')
EMAIL_TIMEOUT = 10
EMAIL_HOST = os.environ.get('EMAIL_HOST', '')
EMAIL_PORT = int(os.environ.get('EMAIL_PORT', '587'))
EMAIL_HOST_USER = os.environ.get('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.environ.get('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = os.environ.get('EMAIL_USE_TLS', 'True').lower() == 'true'
DEFAULT_FROM_EMAIL = os.environ.get('DEFAULT_FROM_EMAIL', EMAIL_HOST_USER or 'noreply@localhost')
INQUIRY_NOTIFY_EMAIL = os.environ.get('INQUIRY_NOTIFY_EMAIL', '')

# ── Content-Security-Policy ───────────────────────────────
CSP_ENFORCE = os.environ.get('CSP_ENFORCE', 'False').lower() == 'true'

# ── Admin URL ────────────────────────────────────────────
# Change ADMIN_URL (e.g. 'manage-9f3k/') to move Django admin off the default path.
ADMIN_URL = os.environ.get('ADMIN_URL', 'admin/').strip('/') + '/'


# ── Logging ──────────────────────────────────────────────
# Send application errors to stdout so Render captures them.

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,

    'formatters': {
        'simple': {
            'format': (
                '%(asctime)s %(levelname)s '
                '%(name)s: %(message)s'
            ),
        },
    },

    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'simple',
        },
    },

    'root': {
        'handlers': ['console'],
        'level': os.environ.get('LOG_LEVEL', 'INFO'),
    },

    'loggers': {
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
