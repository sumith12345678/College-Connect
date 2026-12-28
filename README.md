# College Connect — Stage 1 (Django Web Backend)

Stage 1 web portal for **Admin**, **Staff**, and **Principal** built with Python, Django 6.0, Django Templates, Bootstrap 5, AJAX (`fetch` with CSRF protection), SQLite (PostgreSQL/MySQL ready via env vars), and Gmail SMTP.

> **Note:** This project intentionally does **not** use `forms.py`. All form rendering, input parsing, CSRF protection, and server-side validation are handled directly in the views and helper utilities inside `college_admin/`.

## Role Matrix

| Role ID | Role      | Platform      | Stage | Web Login |
|--------:|-----------|---------------|-------|-----------|
| 1       | Admin     | Django Web    | 1     | Allowed   |
| 2       | Staff     | Django Web    | 1     | Allowed   |
| 3       | Principal | Django Web    | 1     | Allowed   |
| 4       | Student   | Flutter (API) | 2     | Blocked ("Please use the mobile app.") |
| 5       | Teacher   | Flutter (API) | 2     | Blocked ("Please use the mobile app.") |
| 6       | Parent    | Flutter (API) | 2     | Blocked ("Please use the mobile app.") |

`college_users` is installed in `INSTALLED_APPS` and intentionally left empty for Stage 2 Flutter REST APIs.

## URL Prefixes

- `/login/`, `/logout/`, `/profile/`, `/change-password/`
- `/admin-panel/` — Admin portal
- `/principal/` — Principal portal
- `/staff/` — Staff portal
- `/django-admin/` — Django built-in admin

## Setup & Run Steps

1. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```
2. **Configure environment (optional for dev):**
   Copy `.env.example` to `.env` and fill in Gmail SMTP credentials or PostgreSQL/MySQL settings when ready.
   In dev mode (`DEBUG=True`), if `EMAIL_HOST_USER` is blank, emails print to the console.
3. **Run migrations:**
   ```bash
   python manage.py makemigrations
   python manage.py migrate
   ```
4. **Seed sample users and demo data:**
   ```bash
   python manage.py seed_data
   ```
5. **Start the development server:**
   ```bash
   python manage.py runserver
   ```
6. Open `http://127.0.0.1:8000/`.

## Demo Accounts

- **Admin:** `admin` / `Admin@123`
- **Principal:** `principal` / `Principal@123`
- **Staff:** `staff1` / `Staff@123` (also `staff2` / `Staff@123`)
- **Student (mobile-only):** `student1` / `Student@123` (`student5` is inactive)
- **Teacher (mobile-only):** `teacher1` / `Teacher@123`
- **Parent (mobile-only):** `parent1` / `Parent@123`

## Switching Database

Set `DB_ENGINE` in `.env`:
- `sqlite` (default)
- `postgresql` (uncomment `psycopg[binary]` in `requirements.txt`)
- `mysql` (uncomment `mysqlclient` in `requirements.txt`)
