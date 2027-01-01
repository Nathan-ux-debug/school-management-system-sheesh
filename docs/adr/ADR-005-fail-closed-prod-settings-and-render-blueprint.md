---
id: ADR-005
title: "Fail-Closed SECRET_KEY and DEBUG=False Defaults with Render Proxy SSL Header and Healthz Probe"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - school_system/settings.py
  - school_system/urls.py
  - school_system/ratelimit.py
  - render.yaml
  - build.sh
  - .gitignore
---

# ADR-005: Fail-Closed SECRET_KEY and DEBUG=False Defaults with Render Proxy SSL Header and Healthz Probe

## Context
The initial repository committed an insecure hardcoded `SECRET_KEY`, `DEBUG = True`, empty `ALLOWED_HOSTS`, and tracked runtime artifacts (`db.sqlite3`, `__pycache__`, `staticfiles/`), which created security exposure and prevented safe deployment behind Render's TLS-terminating reverse proxy. Production builds also needed automated static collection, migrations, and an unthrottled liveness probe.

## Options Considered
1. **Fallback `django-insecure-*` secret with `DEBUG` defaulting to `True`:** Keeps local startup zero-config, but risks silent deployment with a known key, exposed tracebacks, and unencrypted cookies if environment variables are omitted.
2. **Fail-closed production settings + Render Blueprint + runtime artifact cleanup:** Default `DJANGO_DEBUG` to `False`, validate `DJANGO_SECRET_KEY` strictly in production while permitting ephemeral keys for `DEBUG=True` and non-serving management commands, wire Render host/proxy/health-check configuration via `render.yaml` and LF `build.sh`, and untrack generated artifacts.

## Decision
Adopt fail-closed production defaults and Render deployment wiring across settings, middleware, and repository configuration:
- **Secret and debug defaults (`school_system/settings.py`):** Default `DEBUG` from `DJANGO_DEBUG` to `False`. Validate `DJANGO_SECRET_KEY` in `resolve_secret_key`: require at least 50 characters and reject empty, `django-insecure-*`, or placeholder values with `ImproperlyConfigured` when `DEBUG=False`, while allowing ephemeral `get_random_secret_key()` generation only when `DEBUG=True` or running `test`, `collectstatic`, or `check`.
- **Render host, CSRF, and proxy TLS (`school_system/settings.py`):** `resolve_hosts_and_csrf_origins` parses `DJANGO_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` and appends `RENDER_EXTERNAL_HOSTNAME` (and `https://<hostname>`) without duplicates. When `not DEBUG`, set `SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')` alongside `SECURE_SSL_REDIRECT` (skipped under `test`), secure `Lax` cookies, and HSTS headers.
- **Health probe exemption (`school_system/urls.py`, `school_system/ratelimit.py`):** Expose `/healthz/` returning HTTP 200 JSON `{"status": "ok"}`, and exempt `/healthz` and `/healthz/` in `RateLimitMiddleware` so Render liveness checks cannot be throttled.
- **Render Blueprint and build script (`render.yaml`, `build.sh`):** Define the `school-management-system` web service (`./build.sh`, Gunicorn WSGI entrypoint, `healthCheckPath: /healthz/`, external Neon `DATABASE_URL` prompted via `sync: false` with `DB_CONN_MAX_AGE=60`, generated `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `USE_X_FORWARDED_FOR=True`, `SECURE_SSL_REDIRECT=True`, `SEED_DEMO_ON_BUILD=False`). Keep `build.sh` with LF line endings to install dependencies, collect static assets, run migrations, and optionally seed demo data.
- **Tracked artifact cleanup (`.gitignore`, git index):** Update `.gitignore` for `db.sqlite3*`, `__pycache__/`, `staticfiles/`, `media/`, and local env/agent files, and remove previously tracked `db.sqlite3`, `__pycache__/`, and `staticfiles/` from git tracking (`git rm`).

## Consequences
- **Positive:** Misconfigured production boots fail fast rather than running with weak secrets or `DEBUG=True`; Render TLS termination, CSRF origins, and `/healthz/` probes work out of the box without rate-limit false positives; git history no longer carries binary SQLite databases or compiled bytecode.
- **Negative / Risks:** Local developers running `manage.py runserver` without `.env` must explicitly set `DJANGO_DEBUG=True` (or provide a >=50-character `DJANGO_SECRET_KEY`), and deploying behind a proxy that does not set `X-Forwarded-Proto: https` will cause `SECURE_SSL_REDIRECT` redirect loops unless `SECURE_SSL_REDIRECT=False`.

## Verification & Links
- **Code / Contracts:** `school_system/settings.py` (`resolve_secret_key`, `resolve_hosts_and_csrf_origins`, `SECURE_PROXY_SSL_HEADER`), `school_system/urls.py` (`healthz`), `school_system/ratelimit.py` (`RateLimitMiddleware`), `render.yaml`, `build.sh`, `.gitignore`
- **Tests:** `accounts/tests.py` (`DeploymentSecurityTests`)
- **Tracker:** none
