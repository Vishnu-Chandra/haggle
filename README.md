# Haggle

Automated multi-merchant bargaining and commerce platform with deterministic policy enforcement, bundle optimization, and PostgreSQL persistence.

---

## Database Architecture (Phase 14A)

Haggle utilizes **PostgreSQL** with the modern `psycopg` (v3) driver and **Alembic** schema migrations as its authoritative database engine, while maintaining full backward compatibility with SQLite for lightweight local development.

- **Primary Driver:** `postgresql+psycopg://`
- **Migration Framework:** Alembic (`backend/alembic/`)
- **Concurrency & Locking:** Row-level locking via `with_for_update()` during order reservation
- **Financial Precision:** Exact `Numeric(12, 2)` / Python `Decimal` across all transactions and allocations
- **Test Isolation:** Dedicated `haggle_test` database guarantees development != test != production

---

## Prerequisites

- **Python 3.11+**
- **Docker & Docker Compose** (or local PostgreSQL 16+)
- **Node.js 18+ & npm** (for frontend)

---

## Getting Started

### 1. Start PostgreSQL with Docker Compose

To launch the local development PostgreSQL container:

```bash
docker compose up -d postgres
```

The database container exposes port `5432` with credentials:
- **Database:** `haggle`
- **User:** `haggle`
- **Password:** `haggle`

### 2. Configure Environment Variables

Copy the example environment file in `backend/`:

```bash
cp backend/.env.example backend/.env
```

Set your database connection URL in `backend/.env`:

```env
# PostgreSQL (Default / Recommended)
DATABASE_URL=postgresql+psycopg://haggle:haggle@localhost:5432/haggle

# Test Database (Isolated)
TEST_DATABASE_URL=postgresql+psycopg://haggle:haggle@localhost:5432/haggle_test
```

*(Optional fallback for SQLite without PostgreSQL):*
```env
DATABASE_URL=sqlite:///./sql_app.db
```

### 3. Install Backend Dependencies

```bash
cd backend
python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

pip install -r requirements.txt
```

### 4. Apply Alembic Migrations

Run database migrations to generate all 14 application tables and indexes:

```bash
alembic upgrade head
```

To roll back:
```bash
alembic downgrade -1
```

### 5. Seed Demo Data

Seed the primary demo commerce, merchants, products, inventory, policies, and bundles idempotently:

```bash
python seed.py
```

*Note: Running `python seed.py` multiple times is safe and will not produce duplicate records.*

### 6. Migrate Existing SQLite Data to PostgreSQL (Optional)

If you have existing data in `backend/sql_app.db` and wish to transfer it to PostgreSQL:

```bash
python scripts/migrate_sqlite_to_postgres.py
```

This migration preserves exact Decimal precision, foreign key relationships, timestamps, and JSON payloads.

---

## Running the Application

### Backend Dev Server

```bash
cd backend
uvicorn app.main:app --reload --port 8000
```
- API Docs: `http://localhost:8000/docs`
- Healthcheck: `http://localhost:8000/`

### Frontend Dev Server

```bash
cd frontend
npm install
npm run dev
```
- Dashboard: `http://localhost:5173`

---

## Running Automated Tests

Haggle includes a full regression suite of 340 tests covering transactions, inventory concurrency, bundles, and analytics.

### Run on PostgreSQL (Authoritative)

```bash
cd backend
pytest
```

### Run on Isolated Test DB URL

```bash
# Windows PowerShell
$env:TEST_DATABASE_URL="postgresql+psycopg://haggle:haggle@localhost:5432/haggle_test"; pytest

# Linux / macOS
TEST_DATABASE_URL="postgresql+psycopg://haggle:haggle@localhost:5432/haggle_test" pytest
```

### Run on SQLite (Backward Compatibility Verification)

```bash
# Windows PowerShell
$env:TEST_DATABASE_URL="sqlite:///:memory:"; pytest

# Linux / macOS
TEST_DATABASE_URL="sqlite:///:memory:" pytest
```

---

## Security & Secrets Policy

- Never commit real passwords, API keys, or `.env` files to git.
- `.env` and `*.db` files are tracked in `.gitignore`.
- All example configurations use placeholder values (`your_api_key_here`).
