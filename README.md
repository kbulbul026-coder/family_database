# Family Digilocker (`family_database`)

A full-stack **Family Document & Identity Vault** built with **Django**, **Django REST Framework + JWT**, **Neon PostgreSQL** (deployed on **Render**), and an offline-capable **Flutter Android App** with **Biometric Lock** and **Document Expiry Notifications**.

📺 **Video Guide (Hindi — What It Is, Why Use It & How to Use):** https://youtu.be/ws_rcdSIyjA

---

## Key Features

### Web App & Backend (`people/`)
- **Account & Managed Family Profiles:** Register/login, edit your own profile, and manage family members who don't have separate logins (`managed_by`).
- **Identity Vault (`Identy`):** Store Aadhaar (with automatic 12-digit validation & masked `XXXX XXXX 1234` display), PAN (`AAAAA9999A`), Voter ID, Passport, Driving Licence, Ration Card, Bank Passbook, Birth Certificate, and COVID-19 certificates with duplicate prevention.
- **State & Academic Records:** Track **Jharsewa** certificates (Residential, Caste, Income), **School Education** (10th, 12th, ITI, Diploma), and **Higher Education / Semesters** (`Special`) with admit cards, marksheets, and passing certificates.
- **Protected Media & File Reclassification:** All uploaded PDFs and images are served behind strict ownership/IDOR checks (`protected_document` / `/api/documents/<kind>/<pk>/<field>/`), and uploaded files/records can be moved between accessible family members or reclassified across categories and file slots.
- **Dashboard & Utilities:** Document completion checklist, 30-day expiry alerts, interactive **Family Tree**, printable summary, one-click **ZIP bundle export**, and **Activity Log**.

### Flutter Mobile App (`flutter_app/`)
- **Offline-First Cache:** Caches member dashboards, family lists, dropdown choices, and downloaded PDFs/images locally so saved documents open without internet.
- **Biometric Security:** Encrypted JWT storage (`flutter_secure_storage`) + optional Fingerprint / Face ID app lock (`local_auth`) + tap-to-reveal masked Aadhaar numbers.
- **Expiry Notifications:** Schedules local reminders (`flutter_local_notifications`) 30 days, 7 days, 1 day, and on the day an ID or Jharsewa certificate expires.
- **Camera, Smart Scanner & Manual Crop:** Scan documents with automatic edge detection, perspective auto-crop, shadow/lighting enhancement, and multi-page PDF export, or capture/pick images and manually crop, rotate (90°), and frame (`Free`, `1:1`, `ID Card`, `A4 Doc`) before uploading—alongside PDF picking, moving/reclassifying files between family members, and 1-tap share for documents and ZIP exports.

---

## Project Structure

```text
family_database/
├── .env.example                       # Environment variable template
├── render.yaml                        # Render Blueprint config (Neon PostgreSQL ready)
├── .github/workflows/
│   └── flutter-build.yml              # GitHub Actions workflow to test & build Android APK
├── people/                            # Django web + REST API project
│   ├── build.sh                       # Render build script (pip install, collectstatic, migrate)
│   ├── manage.py
│   ├── requirements.txt
│   ├── people/                        # Settings & root URLs (/api/ + web routes)
│   └── person/
│       ├── api/                       # DRF serializers, views, and URLs
│       ├── models.py                  # Person, Parent, Identy, Jharsewa, Education, Special, ActivityLog
│       ├── services.py                # Shared business logic for Web & API
│       ├── views.py                   # Web views
│       ├── tests.py                   # Web & security test suite
│       └── test_api.py                # DRF JWT API test suite
└── flutter_app/                       # Native Flutter mobile client
    ├── pubspec.yaml
    ├── lib/
    │   ├── config/app_config.dart     # Configurable Render API base URL
    │   ├── models/family_models.dart
    │   ├── services/                  # ApiClient, FamilyService, OfflineCache, Biometric, Notifications
    │   ├── screens/                   # Login, BiometricGate, Locker, Members, FamilyTree, Settings
    │   └── widgets/                   # Forms, manual crop & rotate editor, and offline document viewer
    └── test/widget_test.dart
```

---

## Local Development (Django)

1. **Create & activate virtual environment:**
   ```bash
   python -m venv myvenv
   source myvenv/bin/activate
   pip install -r people/requirements.txt
   ```
2. **Environment variables:**
   Copy `.env.example` to `.env` if needed. Leave `DATABASE_URL` empty to use local `db.sqlite3`, or set it to your Neon PostgreSQL URL.
3. **Run migrations & start server:**
   ```bash
   python people/manage.py migrate
   python people/manage.py createsuperuser
   python people/manage.py runserver
   ```
4. **Run automated tests (Web + API):**
   ```bash
   python people/manage.py test person
   ```

---

## REST API Endpoints (`/api/`)

| Area | Endpoints |
| :--- | :--- |
| **Auth (JWT)** | `POST /api/auth/register/`, `POST /api/auth/login/`, `POST /api/auth/refresh/`, `GET/PATCH /api/auth/me/` |
| **Metadata** | `GET /api/choices/` |
| **People & Tree** | `GET/POST /api/people/`, `GET/PATCH/DELETE /api/people/<id>/`, `GET /api/dashboard/`, `GET /api/people/<id>/dashboard/`, `GET /api/family-tree/`, `GET /api/people/<id>/export-zip/` |
| **Records** | `GET/POST /api/identies/`, `GET/POST /api/jharsewa/`, `GET/POST /api/educations/`, `GET/POST /api/specials/` (+ `/<id>/` detail, patch, delete) |
| **Docs & Alerts** | `GET /api/documents/<kind>/<id>/<field>/`, `POST /api/documents/<kind>/<id>/<field>/move/`, `GET /api/alerts/expiring/`, `GET /api/activity/` |

---

## Deployment: Render + Neon PostgreSQL

1. Create a PostgreSQL database on **[Neon](https://neon.tech)** and copy the connection string (`postgresql://...?sslmode=require`).
2. Deploy on **[Render](https://dashboard.render.com)** using `render.yaml` (or a Web Service with `Root Directory: people`, `Build Command: ./build.sh`, and `Start Command: python -m gunicorn people.asgi:application -k uvicorn.workers.UvicornWorker`).
3. Set Environment Variables on Render:
   - `DATABASE_URL`: Your Neon PostgreSQL connection string
   - `DEBUG`: `False`
   - `SECRET_KEY`: Random secure key
   - `MEDIA_STORAGE_BACKEND` *(recommended for production)*: External storage backend (e.g. `storages.backends.s3boto3.S3Boto3Storage` for Cloudflare R2 / AWS S3) so uploaded PDFs/images persist across redeploys.

---

## Building the Android APK

Push changes to `master`/`main` or manually trigger **Actions → Build Flutter Android APK** (`.github/workflows/flutter-build.yml`) on GitHub:
- Runs `flutter pub get`, `flutter analyze`, `flutter test`, and `flutter build apk --release`.
- Downloads the built APK from **Artifacts → `family-digilocker-apk`** (or publishes to GitHub Releases if `release_tag` is provided).
- On first launch, tap the **Server URL** icon on the Sign In screen if you want to point the app to a custom Render URL.
