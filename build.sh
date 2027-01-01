#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input

if [ "$(printf '%s' "${SEED_DEMO_ON_BUILD:-false}" | tr '[:upper:]' '[:lower:]')" = "true" ]; then
  python manage.py seed_demo_school
fi
