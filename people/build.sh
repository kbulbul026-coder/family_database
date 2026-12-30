#!/usr/bin/env bash
set -o errexit

pip install -r requirements.txt

python manage.py collectstatic --no-input

python manage.py migrate

python manage.py seed_hasda_land

python manage.py seed_karma_roll

python manage.py seed_karma_2026_roll

python manage.py seed_jawabak_roll

python manage.py seed_bhalpahari_2026_roll
