# expense-tracker-backend

Django REST Framework backend for **VaultLedger** — a JWT-secured personal expense tracker with PostgreSQL and Excel/PDF/CSV export.

## Tech Stack
- Django 5 & Django REST Framework
- SimpleJWT (`djangorestframework-simplejwt`)
- PostgreSQL (`psycopg2-binary`)
- `django-cors-headers`, `django-filter`, `python-dotenv`
- `openpyxl` & `reportlab` for exports

## Setup

1. Create and activate a virtual environment:
   ```powershell
   python -m venv venv
   .\venv\Scripts\Activate.ps1
   ```

2. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```

3. Configure environment variables:
   ```powershell
   Copy-Item .env.example .env
   ```
   Update `.env` with your PostgreSQL credentials and `DJANGO_SECRET_KEY`.

4. Run migrations and start the server:
   ```powershell
   python manage.py migrate
   python manage.py runserver 8000
   ```
