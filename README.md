# Shiv Shankar Door

Django website for a luxury door showroom: a customer storefront, an AI door preview built on OpenCV, an inquiry system, and a staff dashboard for managing doors and inquiries.

Live site: https://shiv-shankar-door.onrender.com/

## Stack

- Python 3.12 (production uses 3.12.11) and Django 4.2
- Gunicorn and WhiteNoise
- Pillow, OpenCV (headless) and NumPy for image handling and the AI preview
- SQLite locally, PostgreSQL in production (via `DATABASE_URL`)
- Optional Cloudinary media storage

Django 4.2 and Python 3.14 are not compatible. Use Python 3.12 for local development.

## Local setup

```powershell
py -3.12 -m venv venv312
.\venv312\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Set the required environment variable for your shell session. Generate a key with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
$env:SECRET_KEY = "<paste the generated key>"
$env:DEBUG = "true"
```

Then:

```powershell
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Site: http://127.0.0.1:8000/ - Admin: http://127.0.0.1:8000/admin/

The app refuses to start without `SECRET_KEY`. Never commit it.

## Tests and checks

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
python -m pip check
```

## Environment variables

| Variable | Purpose | Default |
| --- | --- | --- |
| `SECRET_KEY` | Django secret key (required) | none |
| `DEBUG` | Debug mode | `False` |
| `ALLOWED_HOSTS` | Comma-separated hosts | `127.0.0.1,localhost` |
| `DATABASE_URL` | Database connection (PostgreSQL in production) | SQLite locally |
| `RENDER`, `RENDER_EXTERNAL_HOSTNAME` | Set by Render; enable production HTTPS settings | unset |
| `PRODUCTION_SECURITY` | Force production HTTPS settings on or off | on when running on Render |
| `SECURE_SSL_REDIRECT` | Redirect HTTP to HTTPS in production | `True` |
| `SECURE_HSTS_SECONDS` | HSTS duration in production | `3600` |
| `USE_CLOUDINARY` | Store media on Cloudinary | `False` |
| `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY`, `CLOUDINARY_API_SECRET` | Required when `USE_CLOUDINARY=true` | none |
| `LOG_LEVEL` | Logging level | `INFO` |
| `WHATSAPP_NUMBER`, `BUSINESS_PHONE_1`, `BUSINESS_PHONE_2`, `BUSINESS_EMAIL`, `MAPS_URL` | Business contact details shown on the site | see `settings.py` |

## Deployment (Render)

Render deploys the `main` branch.

- Build command: `pip install -r requirements.txt && python manage.py collectstatic --noinput`
- Start command: `python -m gunicorn shiv_shankar_door.wsgi:application`
- `PYTHON_VERSION=3.12.11` is set in the Render dashboard
- Environment variables are set in the Render dashboard, not in Git

Dependencies are pinned in `requirements.txt` for reproducible builds.

## Security notes

- Staff-only dashboard views, POST-only logout, and a safe redirect after login
- Login throttle: 5 failed attempts per username locks that username for 15 minutes (per worker process)
- AI preview uploads accept JPG, PNG and WebP up to 10 MB and 40 megapixels
- Production HTTPS: redirect, secure cookies, proxy header and HSTS

## Pages

| URL | Page |
| --- | --- |
| `/` | Home |
| `/gallery/` | Door collection with filters |
| `/door/<id>/` | Door detail |
| `/ai-preview/` | AI door preview |
| `/about/` | About |
| `/contact/` | Contact |
| `/dashboard/` | Staff dashboard |
| `/admin/` | Django admin |