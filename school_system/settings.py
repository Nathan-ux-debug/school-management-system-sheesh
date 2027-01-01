"""
Django settings for school_system project.
Configured for PostgreSQL + Redis in production with hardened SQLite fallback for local dev.
"""

import logging
import os
import sys
from pathlib import Path
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from django.urls import reverse_lazy
from dotenv import load_dotenv
import dj_database_url

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')

# Import DB connection tuning signal
from . import db_signals  # noqa: E402, F401

_PLACEHOLDER_SECRET_KEY = 'change-me-to-a-long-random-secret-key'
_EPHEMERAL_SECRET_COMMANDS = ('test', 'collectstatic', 'check')


def resolve_secret_key(raw_secret_key, debug, argv):
    """Return a validated SECRET_KEY or fail closed in production."""
    secret = (raw_secret_key or '').strip()
    allow_ephemeral = debug or any(cmd in argv for cmd in _EPHEMERAL_SECRET_COMMANDS)
    if not secret and allow_ephemeral:
        return get_random_secret_key()
    if not allow_ephemeral and (
        not secret
        or len(secret) < 50
        or secret.startswith('django-insecure-')
        or secret == _PLACEHOLDER_SECRET_KEY
    ):
        raise ImproperlyConfigured(
            'DJANGO_SECRET_KEY must be set to a random string of at least 50 characters when DEBUG=False.'
        )
    return secret


def resolve_hosts_and_csrf_origins(raw_allowed_hosts, raw_csrf_origins, render_hostname=''):
    """Parse ALLOWED_HOSTS and CSRF_TRUSTED_ORIGINS, adding Render hostname when present."""
    allowed_hosts = [h.strip() for h in raw_allowed_hosts.split(',') if h.strip()]
    csrf_origins = [o.strip() for o in raw_csrf_origins.split(',') if o.strip()]
    hostname = render_hostname.strip()
    if hostname:
        if hostname not in allowed_hosts:
            allowed_hosts.append(hostname)
        render_origin = f'https://{hostname}'
        if render_origin not in csrf_origins:
            csrf_origins.append(render_origin)
    return allowed_hosts, csrf_origins


DEBUG = os.getenv('DJANGO_DEBUG', 'False').lower() in ('1', 'true', 'yes')

SECRET_KEY = resolve_secret_key(os.getenv('DJANGO_SECRET_KEY', ''), DEBUG, sys.argv)

RENDER_EXTERNAL_HOSTNAME = os.getenv('RENDER_EXTERNAL_HOSTNAME', '')
ALLOWED_HOSTS, _csrf_origins = resolve_hosts_and_csrf_origins(
    os.getenv('DJANGO_ALLOWED_HOSTS', 'localhost,127.0.0.1'),
    os.getenv('CSRF_TRUSTED_ORIGINS', ''),
    RENDER_EXTERNAL_HOSTNAME,
)
if _csrf_origins:
    CSRF_TRUSTED_ORIGINS = _csrf_origins

# Application definition
INSTALLED_APPS = [
    'unfold',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'accounts',
    'enrollment',
    'attendance',
    'grading',
    'learninghub',
    'exams',
    'campus',
    'finance',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'school_system.ratelimit.RateLimitMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'school_system.urls'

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
                'campus.context_processors.unread_notifications',
            ],
        },
    },
]

WSGI_APPLICATION = 'school_system.wsgi.application'

# Database configuration: PostgreSQL via DATABASE_URL (production) or tuned SQLite (local dev)
DATABASE_URL = os.getenv('DATABASE_URL', '').strip()
if DATABASE_URL:
    DATABASES = {
        'default': dj_database_url.parse(
            DATABASE_URL,
            conn_max_age=int(os.getenv('DB_CONN_MAX_AGE', '600')),
            conn_health_checks=True,
        )
    }
    DATABASES['default']['ATOMIC_REQUESTS'] = True
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': BASE_DIR / 'db.sqlite3',
            'CONN_MAX_AGE': 60,
            'OPTIONS': {
                'timeout': 20,
            },
        }
    }

# Cache configuration: Redis via REDIS_URL (multi-worker rate limiting) or local memory fallback
REDIS_URL = os.getenv('REDIS_URL', '').strip()
if REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'school-system-cache',
        }
    }

# Rate limiting defaults
RATE_LIMIT_ENABLED = os.getenv('RATE_LIMIT_ENABLED', 'True').lower() in ('1', 'true', 'yes')
USE_X_FORWARDED_FOR = os.getenv('USE_X_FORWARDED_FOR', 'False').lower() in ('1', 'true', 'yes')
RL_LOGIN_LIMIT = int(os.getenv('RL_LOGIN_LIMIT', '10'))
RL_LOGIN_FAIL_LIMIT = int(os.getenv('RL_LOGIN_FAIL_LIMIT', '5'))
RL_REGCODE_LIMIT = int(os.getenv('RL_REGCODE_LIMIT', '10'))
RL_REGFORM_LIMIT = int(os.getenv('RL_REGFORM_LIMIT', '5'))
RL_WRITE_LIMIT = int(os.getenv('RL_WRITE_LIMIT', '60'))
RL_READ_LIMIT = int(os.getenv('RL_READ_LIMIT', '240'))

# Security hardening
SESSION_COOKIE_HTTPONLY = True
CSRF_COOKIE_HTTPONLY = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
    SECURE_SSL_REDIRECT = (
        ('test' not in sys.argv)
        and os.getenv('SECURE_SSL_REDIRECT', 'True').lower() in ('1', 'true', 'yes')
    )
    SECURE_REDIRECT_EXEMPT = [r'^healthz/?$']
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SESSION_COOKIE_SAMESITE = 'Lax'
    CSRF_COOKIE_SAMESITE = 'Lax'
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
    SECURE_REFERRER_POLICY = 'same-origin'

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'standard': {
            'format': '[%(asctime)s] %(levelname)s %(name)s: %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'standard',
        },
    },
    'loggers': {
        'school_system.security': {
            'handlers': ['console'],
            'level': 'WARNING',
            'propagate': False,
        },
    },
}

if not DEBUG and not REDIS_URL:
    logging.getLogger('school_system.security').warning(
        'REDIS_URL is not configured with DEBUG=False; falling back to local memory cache.'
    )

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATICFILES_DIRS = [BASE_DIR / 'static']
STATIC_ROOT = BASE_DIR / 'staticfiles'
STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedStaticFilesStorage',
    },
}

MEDIA_URL = '/media/'
MEDIA_ROOT = BASE_DIR / 'media'

# Custom user model
AUTH_USER_MODEL = 'accounts.User'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'dashboard_redirect'
LOGOUT_REDIRECT_URL = 'login'

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# UNFOLD CONFIGURATION WITH COLORS
UNFOLD = {
    "SITE_TITLE": "School Management",
    "SITE_HEADER": "🎓 School Management System",
    "SITE_URL": "/",

    "COLORS": {
        "primary": {
            "50": "239 246 255",
            "100": "219 234 254",
            "200": "191 219 254",
            "300": "147 197 253",
            "400": "96 165 250",
            "500": "59 130 246",
            "600": "37 99 235",
            "700": "29 78 216",
            "800": "30 64 175",
            "900": "30 58 138",
            "950": "23 37 84",
        },
    },

    "STYLES": [
        lambda request: "css/admin-custom.css",
    ],

    "SIDEBAR": {
        "show_search": True,
        "show_all_applications": False,
        "navigation": [
            {
                "title": "Academic Users",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Students",
                        "icon": "school",
                        "link": reverse_lazy("admin:accounts_studentprofile_changelist"),
                        "badge": "student",
                    },
                    {
                        "title": "Teachers",
                        "icon": "person",
                        "link": reverse_lazy("admin:accounts_teacherprofile_changelist"),
                        "badge": "teacher",
                    },
                    {
                        "title": "Guardian Profiles",
                        "icon": "family_restroom",
                        "link": reverse_lazy("admin:accounts_guardianprofile_changelist"),
                    },
                ],
            },
            {
                "title": "Administrative",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Pending Registrations",
                        "icon": "person_add",
                        "link": reverse_lazy("admin:accounts_pendingregistration_changelist"),
                    },
                    {
                        "title": "Registration Codes",
                        "icon": "confirmation_number",
                        "link": reverse_lazy("admin:accounts_registrationcode_changelist"),
                    },
                    {
                        "title": "Registrar Staff",
                        "icon": "assignment",
                        "link": reverse_lazy("admin:accounts_registrarprofile_changelist"),
                    },
                    {
                        "title": "Department Heads",
                        "icon": "badge",
                        "link": reverse_lazy("admin:accounts_departmentheadprofile_changelist"),
                    },
                    {
                        "title": "System Admins",
                        "icon": "admin_panel_settings",
                        "link": reverse_lazy("admin:accounts_systemadminprofile_changelist"),
                    },
                ],
            },
            {
                "title": "Support Staff",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Security",
                        "icon": "security",
                        "link": reverse_lazy("admin:accounts_securityprofile_changelist"),
                    },
                    {
                        "title": "Maintenance",
                        "icon": "build",
                        "link": reverse_lazy("admin:accounts_maintenanceprofile_changelist"),
                    },
                    {
                        "title": "Clinic Staff",
                        "icon": "medical_services",
                        "link": reverse_lazy("admin:accounts_clinicprofile_changelist"),
                    },
                ],
            },
            {
                "title": "Enrollment & Courses",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Academic Terms",
                        "icon": "calendar_month",
                        "link": reverse_lazy("admin:enrollment_academicterm_changelist"),
                    },
                    {
                        "title": "Rooms",
                        "icon": "meeting_room",
                        "link": reverse_lazy("admin:enrollment_room_changelist"),
                    },
                    {
                        "title": "Courses",
                        "icon": "book",
                        "link": reverse_lazy("admin:enrollment_course_changelist"),
                    },
                    {
                        "title": "Sections",
                        "icon": "class",
                        "link": reverse_lazy("admin:enrollment_section_changelist"),
                    },
                    {
                        "title": "Schedule Slots",
                        "icon": "schedule",
                        "link": reverse_lazy("admin:enrollment_sectionscheduleslot_changelist"),
                    },
                    {
                        "title": "Enrollments",
                        "icon": "how_to_reg",
                        "link": reverse_lazy("admin:enrollment_enrollment_changelist"),
                    },
                ],
            },
            {
                "title": "Finance & Billing",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Fee Schedules",
                        "icon": "receipt_long",
                        "link": reverse_lazy("admin:finance_feeschedule_changelist"),
                    },
                    {
                        "title": "Invoices",
                        "icon": "request_quote",
                        "link": reverse_lazy("admin:finance_studentinvoice_changelist"),
                    },
                    {
                        "title": "Payments",
                        "icon": "payments",
                        "link": reverse_lazy("admin:finance_payment_changelist"),
                    },
                    {
                        "title": "Account Holds",
                        "icon": "block",
                        "link": reverse_lazy("admin:finance_accounthold_changelist"),
                    },
                ],
            },
            {
                "title": "Attendance",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Sessions",
                        "icon": "event",
                        "link": reverse_lazy("admin:attendance_attendancesession_changelist"),
                    },
                    {
                        "title": "Records",
                        "icon": "check_circle",
                        "link": reverse_lazy("admin:attendance_attendancerecord_changelist"),
                    },
                    {
                        "title": "Biometric Devices",
                        "icon": "fingerprint",
                        "link": reverse_lazy("admin:attendance_biometricdevice_changelist"),
                    },
                ],
            },
            {
                "title": "Grading",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Grading Systems",
                        "icon": "settings",
                        "link": reverse_lazy("admin:grading_gradingsystem_changelist"),
                    },
                    {
                        "title": "Assessment Categories",
                        "icon": "category",
                        "link": reverse_lazy("admin:grading_assessmentcategory_changelist"),
                    },
                    {
                        "title": "Assessments",
                        "icon": "assignment",
                        "link": reverse_lazy("admin:grading_assessment_changelist"),
                    },
                    {
                        "title": "Grades",
                        "icon": "grade",
                        "link": reverse_lazy("admin:grading_grade_changelist"),
                    },
                ],
            },
            {
                "title": "Learning Hub",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Materials",
                        "icon": "folder",
                        "link": reverse_lazy("admin:learninghub_material_changelist"),
                    },
                    {
                        "title": "Assignments",
                        "icon": "assignment_turned_in",
                        "link": reverse_lazy("admin:learninghub_assignment_changelist"),
                    },
                    {
                        "title": "Submissions",
                        "icon": "upload_file",
                        "link": reverse_lazy("admin:learninghub_submission_changelist"),
                    },
                    {
                        "title": "Discussions",
                        "icon": "forum",
                        "link": reverse_lazy("admin:learninghub_discussion_changelist"),
                    },
                ],
            },
            {
                "title": "Exams",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Exams",
                        "icon": "quiz",
                        "link": reverse_lazy("admin:exams_exam_changelist"),
                    },
                    {
                        "title": "Questions",
                        "icon": "help",
                        "link": reverse_lazy("admin:exams_question_changelist"),
                    },
                    {
                        "title": "Exam Attempts",
                        "icon": "assessment",
                        "link": reverse_lazy("admin:exams_examattempt_changelist"),
                    },
                ],
            },
            {
                "title": "Campus Operations",
                "separator": True,
                "collapsible": True,
                "items": [
                    {
                        "title": "Announcements",
                        "icon": "campaign",
                        "link": reverse_lazy("admin:campus_announcement_changelist"),
                    },
                    {
                        "title": "Clinic Visits",
                        "icon": "local_hospital",
                        "link": reverse_lazy("admin:campus_clinicvisit_changelist"),
                    },
                    {
                        "title": "Security Logs",
                        "icon": "shield",
                        "link": reverse_lazy("admin:campus_securitylog_changelist"),
                    },
                    {
                        "title": "Maintenance Tickets",
                        "icon": "engineering",
                        "link": reverse_lazy("admin:campus_maintenanceticket_changelist"),
                    },
                    {
                        "title": "Notifications",
                        "icon": "notifications",
                        "link": reverse_lazy("admin:campus_notification_changelist"),
                    },
                ],
            },
        ],
    },
}
