"""
Django settings for school_system project.
"""

from pathlib import Path
from django.urls import reverse_lazy

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = 'django-insecure-vm&it$vx&epug96y7$=7y)f1jh*tr@5_gt0mo+j^=-8iucet4!'

DEBUG = True

ALLOWED_HOSTS = []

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
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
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
            ],
        },
    },
]

WSGI_APPLICATION = 'school_system.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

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

# Custom user model
AUTH_USER_MODEL = 'accounts.User'

LOGIN_URL = 'login'
LOGIN_REDIRECT_URL = 'student_dashboard'

# Default primary key field type
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# UNFOLD CONFIGURATION WITH COLORS
UNFOLD = {
    "SITE_TITLE": "School Management",
    "SITE_HEADER": "🎓 School Management System",
    "SITE_URL": "/",
    
    # Custom Color Theme
    "COLORS": {
        "primary": {
            "50": "239 246 255",
            "100": "219 234 254",
            "200": "191 219 254",
            "300": "147 197 253",
            "400": "96 165 250",
            "500": "59 130 246",  # Main brand color
            "600": "37 99 235",
            "700": "29 78 216",
            "800": "30 64 175",
            "900": "30 58 138",
            "950": "23 37 84",
        },
    },
    
    # Custom CSS (optional - for input border colors)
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
                ],
            },
            {
                "title": "Administrative",
                "separator": True,
                "collapsible": True,
                "items": [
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
                        "title": "Enrollments",
                        "icon": "how_to_reg",
                        "link": reverse_lazy("admin:enrollment_enrollment_changelist"),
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
        ],
    },
}