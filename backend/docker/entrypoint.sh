#!/bin/sh
# Prepares the database, then hands over to the container command (gunicorn).
set -eu

echo "[entrypoint] checking the database connection"
python manage.py wait_for_db

echo "[entrypoint] applying migrations"
python manage.py migrate --noinput

echo "[entrypoint] ensuring roles and permissions"
python manage.py setup_roles

if [ "${SEED_DEMO:-false}" = "true" ]; then
  # Trials only: the sample register (55 tasks) and the trial users. Production starts with no tasks.
  echo "[entrypoint] loading the initial data, demo tasks and trial users (tasks skipped if already loaded)"
  if [ "${SEED_DEMO_RESET:-false}" = "true" ]; then python manage.py seed_demo --reset; else python manage.py seed_demo; fi
elif [ "${LOAD_INITIAL_DATA:-true}" = "true" ]; then
  # The organisation's work groups, directions, sub-objectives, members and their accounts.
  # Adds what is missing only, so edits made in Configuration are kept.
  echo "[entrypoint] loading the initial data (missing records only)"
  python manage.py load_initial_data
fi

# The first administrator, from ADMIN_USERNAME / ADMIN_PASSWORD (once; nothing happens when it is empty).
python manage.py create_admin

# The initial password for accounts that have not signed in yet (INITIAL_USER_PASSWORD or
# DEMO_USER_PASSWORD); each person chooses their own strong password at the first sign-in.
python manage.py apply_initial_passwords

exec "$@"
