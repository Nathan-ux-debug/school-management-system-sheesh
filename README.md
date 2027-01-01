# School Management System

A full-stack Django 6.0 school management platform covering academic administration, enrollment, attendance, grading, exams, learning hub, campus operations, parent/guardian access, and student finance.

## Key Features

- **Accounts & Role Portals:** Custom `User` model supporting Students, Teachers, Registrars, Department Heads, System Admins, Security, Maintenance, Clinic Staff, and Parent/Guardian accounts (`GuardianProfile`), plus 2-step registration code onboarding and an idempotent `seed_demo_school` management command.
- **Enrollment & Scheduling:** Academic terms, courses, sections, schedule slots, conflict detection, and student self-enrollment gated by prerequisite and financial hold checks.
- **Attendance & Grading:** Roll-call attendance sessions with low-attendance alerts, weighted assessment categories, gradebook entry, and transcript CSV export (gated by account holds unless overridden by the Registrar).
- **Learning Hub & Exams:** Course materials, assignments, submissions, discussions, online exams, and exam attempt scoring.
- **Campus Operations & Finance:** Notifications, announcements, clinic/security/maintenance logs, fee schedules, term invoices, payment recording, and enrollment/grade account holds.
- **Admin UI:** Customized Django Admin powered by `django-unfold` and `django-admin-interface`.

## Security Checklist

- **Fail-closed `SECRET_KEY`:** No hardcoded fallback secret in source. When `DJANGO_DEBUG=False` outside management helper commands (`test`, `collectstatic`, `check`), startup raises `ImproperlyConfigured` if `DJANGO_SECRET_KEY` is missing, shorter than 50 characters, starts with `django-insecure-`, or matches the `.env.example` placeholder.
- **Secure defaults (`DJANGO_DEBUG=False`):** Production HTTPS/proxy hardening enables `SECURE_PROXY_SSL_HEADER`, `SECURE_SSL_REDIRECT`, `SESSION_COOKIE_SECURE`, `CSRF_COOKIE_SECURE`, `SESSION_COOKIE_SAMESITE='Lax'`, `CSRF_COOKIE_SAMESITE='Lax'`, `SECURE_REFERRER_POLICY='same-origin'`, and 1-year HSTS with subdomains and preload.
- **Reverse-proxy & Render host support:** `RENDER_EXTERNAL_HOSTNAME` automatically appends the host to `ALLOWED_HOSTS` and `https://<hostname>` to `CSRF_TRUSTED_ORIGINS`.
- **Rate limiting & login lockout:** `RateLimitMiddleware` throttles login attempts, registration endpoints, writes, and reads while exempting static/media assets and `/healthz/`.
- **Git hygiene:** `.env`, `db.sqlite3*`, `staticfiles/`, `media/`, and `__pycache__/` are excluded via `.gitignore`.

## Local Development Setup

1. **Create and activate a virtual environment:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   ```
2. **Create `.env` for local development (gitignored):**
   Copy `.env.example` to `.env`, set `DJANGO_DEBUG=True`, and generate a random 64-character `DJANGO_SECRET_KEY`:
   ```powershell
   python -c "import secrets; print('DJANGO_DEBUG=True\nDJANGO_SECRET_KEY=' + secrets.token_urlsafe(48)[:64])" | Out-File -Encoding utf8 .env
   ```
3. **Run migrations, optional demo seed, and dev server:**
   ```powershell
   python manage.py migrate
   python manage.py seed_demo_school
   python manage.py runserver
   ```
4. **Run checks and tests:**
   ```powershell
   python manage.py check
   python manage.py test -v 2
   ```

## Production & Render Deployment

### 1-Click Render Blueprint (`render.yaml` + Neon PostgreSQL)

1. Create a PostgreSQL database in [Neon](https://neon.tech) and copy its **pooled** connection string (`postgresql://...sslmode=require`).
2. Push this repository to GitHub/GitLab.
3. In the Render Dashboard, choose **New + -> Blueprint** and select your repository.
4. Render reads `render.yaml` and provisions:
   - Python 3.13.1 web service (`school-management-system`) building with `./build.sh` (which runs `collectstatic` and `migrate --no-input` against Neon) and starting with:
     `gunicorn school_system.wsgi:application --bind 0.0.0.0:$PORT --workers ${WEB_CONCURRENCY:-2}`
   - Prompts you for `DATABASE_URL` (`sync: false`) — paste your Neon pooled connection string.
   - Health check probe on `/healthz/` returning HTTP 200 `{"status": "ok"}`.
   - Auto-generated `DJANGO_SECRET_KEY` and secure defaults (`DJANGO_DEBUG=False`, `USE_X_FORWARDED_FOR=True`, `SECURE_SSL_REDIRECT=True`, `DB_CONN_MAX_AGE=60`).
5. Optional: set `SEED_DEMO_ON_BUILD=true` in the Render service environment for an initial demo environment, then reset to `False`.

### Manual Render / Linux Deployment

- **Build command:** `./build.sh` (enforced LF line endings via `.gitattributes`)
- **Start command:** `gunicorn school_system.wsgi:application --bind 0.0.0.0:$PORT --workers ${WEB_CONCURRENCY:-2}`
- **Health check path:** `/healthz/`
- **Required env vars:** `DJANGO_SECRET_KEY` (50+ random chars), `DJANGO_DEBUG=False`, `DATABASE_URL`, and either `RENDER_EXTERNAL_HOSTNAME` or `DJANGO_ALLOWED_HOSTS` + `CSRF_TRUSTED_ORIGINS`. Optional `REDIS_URL` enables shared multi-worker rate-limit caching.
