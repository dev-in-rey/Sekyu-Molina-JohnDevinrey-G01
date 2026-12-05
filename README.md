# Sekyu: Smart Gate Access and Community Security System — CSIT327

- **Student Name:** John Devinrey A. Molina
- **Section:** G1
- **Course:** CSIT327 (Information Management 2)
- **Live Deployment Link:** https://sekyu.onrender.com/
- **GitHub Repository:** https://github.com/dev-in-rey/Sekyu-Molina-JohnDevinrey-G01
- **Final SRS Document:** [docs/Sekyu-Molina-JohnDevinrey-G1-SRS.pdf](docs/Sekyu-Molina-JohnDevinrey-G1-SRS.pdf)

---

## Live Demo & Test Accounts (PD4 Production Deployment)

Sekyu is deployed publicly over HTTPS on **Render** (`gunicorn` + `WhiteNoise`, `DEBUG=False`, deployed from `main`) backed by a hosted **Supabase PostgreSQL** 3NF database (`ENABLE_SQLITE_FALLBACK=False`, `sslmode=require`).

> **Note:** Test credentials below are strictly for academic evaluation and demo data seeded via `python manage.py seed_demo_data`.

| Role | Username | Email | Test Password | Seeded Demo Data & Suggested Walkthrough |
|---|---|---|---|---|
| **HOA Administrator** | `demo_admin` | `admin.demo@sekyu.ph` | `SekyuAdmin2026!` | Approve pending resident `demo_pending`, manage household HOA standing, publish/filter announcements, export CSV/PDF gate audit logs, or run 24h PII redaction |
| **Security Guard** | `demo_guard` | `guard.demo@sekyu.ph` | `SekyuGuard2026!` | Validate active pass PIN **`8056`** (single-entry) or **`4412`** (multi-entry) at `/passes/validate/`, log a walk-in visitor at `/passes/walk-in/`, look up plate **`ABC1234`** / **`XYZ9087`** at `/vehicles/directory/`, and stamp exit on the active walk-in log at `/passes/logs/` |
| **Subdivision Resident (Verified)** | `demo_resident` | `resident.demo@sekyu.ph` | `SekyuResident2026!` | View verified `GOOD_STANDING` households (`Block 5, Lot 12, Narra Street` & `Block 2, Lot 8, Molave Avenue`), manage vehicles, generate new QR + 4-digit PIN passes, download/share QR passes, and view HOA notices |
| **Subdivision Resident (Pending)** | `demo_pending` | `pending.demo@sekyu.ph` | `SekyuPending2026!` | Demonstrates `BR-13` HOA approval gating (cannot issue visitor passes until approved by `demo_admin`) |

---

## Production Deployment Steps (Supabase + Render)

1. **Provision Hosted PostgreSQL on Supabase:**
   - Created project `sekyu-prod` in **Southeast Asia (Singapore — `ap-southeast-1`)**.
   - Selected **Connect → Connection String → URI → Session pooler (port `5432`)** (`aws-0-ap-southeast-1.pooler.supabase.com:5432`) for IPv4 compatibility with Render and full Django ORM/migration support over TLS (`sslmode=require`).
2. **Prepare Production Settings & Build Pipeline (`deploy/production-settings`):**
   - Added `gunicorn==23.0.0` and `whitenoise==6.9.0` to `requirements.txt`, pinned Python `3.13.7` via `.python-version`, and created `build.sh` (`pip install -r requirements.txt`, `python manage.py collectstatic --noinput`, `python manage.py migrate --noinput`, optional `seed_demo_data`).
   - Updated `sekyu/db_fallback.py` to parse `DATABASE_URL` with `sslmode=require` and disable local SQLite fallback when `ENABLE_SQLITE_FALLBACK=False`.
   - Updated `sekyu/settings.py` with `WhiteNoiseMiddleware`, `CompressedStaticFilesStorage`, `CSRF_TRUSTED_ORIGINS` + `RENDER_EXTERNAL_HOSTNAME` auto-detection, `SECURE_PROXY_SSL_HEADER`, and HTTPS-only session/CSRF cookies (`DJANGO_SECURE_COOKIES=True`).
   - Merged `deploy/production-settings` → `develop` → `main` via Pull Requests.
3. **Deploy Web Service on Render (from `main`):**
   - Connected GitHub repository `dev-in-rey/Sekyu-Molina-JohnDevinrey-G01` on branch **`main`** (Singapore region, Free instance).
   - Configured **Build Command:** `./build.sh` and **Start Command:** `gunicorn sekyu.wsgi:application`.
   - Set environment variables on Render: `PYTHON_VERSION=3.13.7`, `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=False`, `DJANGO_ALLOWED_HOSTS=sekyu.onrender.com`, `DJANGO_CSRF_TRUSTED_ORIGINS=https://sekyu.onrender.com`, `DATABASE_URL` (Supabase Session Pooler URI), `DB_SSLMODE=require`, `ENABLE_SQLITE_FALLBACK=False`, `DJANGO_SECURE_COOKIES=True`, and `RUN_DEMO_SEED=True` (first deploy only to seed test accounts, then switched to `False`).
4. **Verify Production Readiness:**
   - Confirmed HTTPS public landing page at https://sekyu.onrender.com/ with static CSS/JS/images served via WhiteNoise.
   - Confirmed custom Sekyu HTTP 404 page renders on invalid routes (no Django debug traceback).
   - Verified all 3 role workflows and confirmed migrated tables and seeded records directly in Supabase Table Editor.

---

## Overview

**Sekyu** is a Full-Stack Django web application designed to digitize subdivision guardhouse entry workflows and community security management in accordance with the Software Design Document and the Philippine Data Privacy Act of 2012 (Republic Act No. 10173).

It is powered by **Django Templates + Bootstrap 5 (via CDN)** on the frontend and **PostgreSQL** on the backend.

### Implemented Remaining SDD Features (Project Development 4)
1. **Resident Vehicle Registration & Guard Plate Lookup (`vehicles` app — `/vehicles/`, `/vehicles/directory/` — F-03, BR-07, BR-08)**
   - Verified residents in `GOOD_STANDING` register, edit, and delete household vehicles (`plate_number`, `vehicle_type`, `make_model`, `color`) with automatic uppercase alphanumeric plate normalization and case-insensitive uniqueness (`BR-07`), category checks (`BR-08`), and `ON DELETE CASCADE` on household deletion.
   - Security Guards and HOA Administrators use `/vehicles/directory/` to search and verify authorized resident license plates.
2. **Manual Walk-In Visitor Fallback Logging (`/passes/walk-in/` — F-06, BR-16, BR-17, BR-18)**
   - On-duty Security Guards record unannounced guests, couriers, or utility personnel without digital passes (`visitor_pass=NULL`, `visitor_type=WALK_IN`, `verification_status=MANUAL_OVERRIDE`/`GRANTED`/`DENIED`) using Post-Redirect-Get (PRG), and record departure exit timestamps on `/passes/logs/`.
3. **QR Code Pass Rendering & Optical Guard Scanner (`/passes/<pk>/qr/`, `/passes/validate/` — F-04, F-05, BR-11)**
   - Each digital visitor pass renders a private PNG QR code (`qrcode` + `Pillow`, zero `|safe` template usage) with download and Web Share API sharing support.
   - The Guardhouse Kiosk supports both the 4-digit PIN keypad and a camera-based QR scanner (`html5-qrcode`) / token validation mode inside an atomic `select_for_update()` transaction.
4. **HOA Community Announcements Feed (`announcements` app — `/announcements/` — F-10)**
   - HOA Administrators publish, edit, and delete priority-tagged community advisories (`LOW`, `NORMAL`, `HIGH`, `URGENT`) displayed on Resident and Guard dashboards and the filterable `/announcements/` bulletin board.
5. **Audit Log CSV/PDF Export & 24-Hour Visitor PII Redaction (`/passes/logs/export/csv/`, `/passes/logs/export/pdf/`, `/passes/logs/redact-pii/` — F-09, BR-20)**
   - HOA Administrators filter gate access logs by date range, status, or keyword and export formula-injection-safe CSV or formatted ReportLab PDF audit reports.
   - Automated RA 10173 PII redaction (`python manage.py redact_expired_pii [--dry-run]` and the Admin POST trigger) masks `visitor_name` to `[REDACTED - RA 10173]` and clears `visitor_phone` 24 hours after pass expiration while preserving immutable gate audit logs.
6. **Automatic SQLite Fallback Database & Offline Sync (`sekyu/db_fallback.py`, `sync_sqlite_fallback` — F-08 resilience)**
   - Uses PostgreSQL (`sekyu_db`) as the primary database and automatically falls back to `sekyu_fallback.sqlite3` if PostgreSQL becomes unreachable (`ENABLE_SQLITE_FALLBACK=True`), tagging outage gate logs as `PENDING_SYNC`.
   - Run `python manage.py sync_sqlite_fallback` to mirror PostgreSQL data into the fallback cache, and `python manage.py sync_sqlite_fallback --push-logs` after PostgreSQL recovery to push offline logs back to PostgreSQL.

### Implemented Core Features (Project Development 2 — Vertical Slice)
1. **Household Profile Registration & HOA Standing (`households` app — `/households/`)**
   - **Resident CRUD (`/households/`, `/households/create/`, `/households/<pk>/edit/`, `/households/<pk>/delete/`):** Logged-in residents register and manage their subdivision property units (`block_number`, `lot_number`, `street_name`) linked via `ForeignKey` (`PROTECT`) to `CustomUser` (BR-05).
   - **Database & Business Rule Constraints:** Enforces positive integer block and lot numbers (`block_number > 0 AND lot_number > 0`, BR-06), unique `(block_number, lot_number, street_name)` across the subdivision (BR-04), and prevents deletion if visitor passes or gate logs reference the unit (`ProtectedError`).
   - **HOA Standing Management (`/households/manage/`, `/households/<pk>/status/`):** HOA Administrators view all subdivision households and update `hoa_status` (`GOOD_STANDING`, `DELINQUENT`, `INACTIVE`) to control visitor pass eligibility (BR-13).
   - **Ownership & Role Isolation:** Residents can only view, edit, or delete their own households (HTTP 403 Forbidden otherwise).
2. **Digital Visitor Pass Generation & 4-Digit PIN Guardhouse Validation (`passes` app — `/passes/`)**
   - **Resident Pass CRUD (`/passes/`, `/passes/create/`, `/passes/<pk>/`, `/passes/<pk>/edit/`, `/passes/<pk>/revoke/`, `/passes/<pk>/delete/`):**
     - Verified residents with a household in `GOOD_STANDING` (BR-13) generate time-bound digital visitor passes (`GUEST`, `DELIVERY`, `SERVICE`, `CONTRACTOR`) with an automatically generated 4-digit security PIN (`access_pin`, BR-10) and unique cryptographic token (`qr_token`, BR-11).
     - Enforces `valid_until > valid_from` (BR-09) and valid lifecycle statuses (`PENDING`, `ACTIVE`, `USED`, `EXPIRED`, `REVOKED`, BR-12).
     - Residents can view the high-contrast 4-Digit PIN credential card, edit active/pending passes, revoke passes, or delete unused passes (passes referenced by a `GateAccessLog` are protected against deletion per BR-19).
   - **Guardhouse 4-Digit PIN Validation Kiosk (`/passes/validate/`):**
     - On-duty Security Guards validate incoming visitors by entering the 4-digit PIN via the on-screen keypad or keyboard.
     - Automatically marks passes past `valid_until` as `EXPIRED` (BR-14), transitions single-entry passes to `USED` upon granted clearance (BR-15), and records an immutable `GateAccessLog` (`GRANTED` or `DENIED`, BR-17) linked to the processing guard (`guard_user`, BR-16), `VisitorPass` (BR-19), and destination `Household`.
   - **Gate Access Logs & Exit Tracking (`/passes/logs/`, `/passes/logs/<pk>/exit/`):**
     - Security Guards and HOA Administrators inspect and filter gate entry/exit transactions (`GRANTED`, `DENIED`, `MANUAL_OVERRIDE`).
     - Guards record visitor departure timestamps (`exit_timestamp >= entry_timestamp`, BR-18).

### Implemented Standard Account Features (Project Development 1)
1. **Account Registration (`/accounts/signup/`)**
   - Homeowners/residents can register with `username`, `email`, `first_name`, `last_name`, `phone_number`, and confirmed passwords.
   - Validates required fields, email format, unique username and email (BR-01), and matching passwords.
   - Uses Django's built-in password hashing (`PBKDF2`) — plain-text passwords are never stored.
   - Self-registered users are strictly assigned the `RESIDENT` role (BR-02) with `is_approved=False` pending HOA verification (F-02, BR-13).
   - Displays a dismissible Bootstrap 5 `alert-success` notification upon registration (`SuccessMessageMixin`).
2. **Login & Logout (`/accounts/login/`, `/accounts/logout/`)**
   - Supports signing in using **either Username or Email Address** (`EmailOrUsernameModelBackend`).
   - Displays clear Bootstrap error messages when credentials are invalid.
   - Secure POST logout terminates the user session and redirects to the login page.
   - All internal pages require authentication (`LoginRequiredMixin`). Unauthenticated visitors are redirected to `/accounts/login/`.
3. **Role-Based User Dashboards (`/dashboard/resident/`, `/dashboard/guard/`, `/dashboard/admin/`)**
   - Supports all three SDD roles:
     - `RESIDENT` — Subdivision Resident Portal (view HOA verification standing, community stats, and personal security record).
     - `GUARD` — Guardhouse Security Kiosk (view HOA-verified resident directory for gate clearance).
     - `ADMIN` — HOA Administration Console (approve pending residents, manage active status, and assign `RESIDENT`, `GUARD`, or `ADMIN` roles).
   - Logging in to `/` (`DashboardRedirectView`) automatically routes each user to their role-specific dashboard.
   - Role isolation is strictly enforced via `RoleRequiredMixin`: typing another role's dashboard URL returns **HTTP 403 Forbidden**.
4. **User Profile (`/accounts/profile/` & `/accounts/profile/edit/`)**
   - Logged-in users can view and update their own profile details (`first_name`, `last_name`, `email`, `phone_number`, and `profile_photo` image upload).
   - Locked to `request.user` (`ProfileView` and `ProfileUpdateView`); attempting to view or edit another user's profile ID returns **HTTP 403 Forbidden**.

### Security & Reliability Hardening (Project Development 3)
- **Server-Side Validation & Clean Errors:** All core feature and account forms enforce strict server-side validation (positive integers, minimum lengths, phone formats, 5 MB photo cap, no past expiration dates or backdated pass starts) without leaking duplicate or raw database constraint messages.
- **Custom Error Pages (`403`, `404`, `500`):** Custom Sekyu-branded [403.html](templates/403.html), [404.html](templates/404.html), and standalone zero-dependency [500.html](templates/500.html) templates prevent Django debug/traceback pages when `DJANGO_DEBUG=False`.
- **Access Control & Environment Secrets:** Every core view enforces login, active account status, role checks (`RoleRequiredMixin`), and record ownership checks (`403 Forbidden` on IDOR attempts); state-changing endpoints reject `GET` (`405 Method Not Allowed`) and enforce CSRF tokens; `DJANGO_SECRET_KEY` and `DJANGO_DEBUG` (defaulting to `False`) are loaded exclusively from `.env`; zero `|safe` filters and zero raw SQL queries are used in application code.
- **Data Integrity & Concurrency:** Case-insensitive unique household constraint (`Lower("street_name")`), non-empty DB check constraints, `on_delete=PROTECT` across all foreign keys, `transaction.atomic()` with `select_for_update()` on state transitions, Post-Redirect-Get (PRG) on the guard PIN kiosk to prevent duplicate gate logs on refresh, and `select_related()` / bulk `expire_elapsed()` / `aggregate()` queries on list pages.

---

## Steps to Run the Project

### 1. Navigate to the Project Directory
```powershell
cd sekyu\sekyu_project
```

### 2. Create and Activate a Virtual Environment
**Windows (PowerShell):**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS / Linux:**
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Dependencies
```powershell
pip install -r requirements.txt
```

### 4. Create the PostgreSQL Database & Configure `.env`
Create the `sekyu_db` database in PostgreSQL (e.g. via `psql` or pgAdmin):
```sql
CREATE DATABASE sekyu_db;
```
Copy `.env.example` to `.env` and fill in your PostgreSQL credentials:
```powershell
Copy-Item .env.example .env
```
Edit `.env`:
```env
DJANGO_SECRET_KEY=your-secure-secret-key
DJANGO_DEBUG=True
DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1,testserver
DB_ENGINE=django.db.backends.postgresql
DB_NAME=sekyu_db
DB_USER=postgres
DB_PASSWORD=your_postgres_password
DB_HOST=localhost
DB_PORT=5432
```

### 5. Apply Database Migrations
```powershell
python manage.py migrate
```

### 6. (Optional) Create an HOA Administrator Superuser
```powershell
python manage.py createsuperuser
```

### 7. Run the Development Server
```powershell
python manage.py runserver
```
Open your browser and visit: **http://127.0.0.1:8000/**

---

## Running Automated Tests

Ensure PostgreSQL is running and your `.env` credentials have permission to create and drop Django's temporary test database (`test_sekyu_db`).

### Run the Full Test Suite
```powershell
cd sekyu\sekyu_project
.\.venv\Scripts\Activate.ps1
python manage.py test
```

For detailed per-test output:
```powershell
python manage.py test --verbosity=2
```

### Run Core Feature Tests Only
```powershell
python manage.py test households passes --verbosity=2
```

### Run with Branch & Template Coverage Report
```powershell
coverage erase
coverage run manage.py test
coverage report -m
coverage html
```
Open `htmlcov/index.html` in your browser to inspect line-by-line Python and Django template coverage (minimum threshold: 95%).
