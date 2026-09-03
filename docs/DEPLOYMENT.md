# Haggle Cloud Production Deployment Guide

This document is the authoritative guide for deploying Haggle to the production cloud architecture.

---

## 1. Production Architecture Overview

```
User Browser
    │
    ▼ HTTPS
Vercel (React + Vite Frontend)
    │
    ▼ HTTPS REST API
Render (FastAPI Production Backend)
    │
    ├──► Neon Managed PostgreSQL (Database & Row-Level Locking)
    │
    ├──► Groq API / Google Gemini API (Natural Language Explanations & Intent)
    │
    └──► Razorpay API (Authoritative Payment Gateway & Webhooks)
```

### Key Architectural Principles
- **Authoritative Backend**: Price calculations, margin checks, inventory reservations, discount policies, and bundle totals are calculated and verified strictly by the FastAPI backend and Neon PostgreSQL.
- **AI Role Separation**: Groq / Gemini handles intent extraction, explanations, and customer advice. It **never** dictates final pricing, discounts, or inventory deductions.
- **Zero Committed Secrets**: Secrets (`DATABASE_URL`, `JWT_SECRET`, `RAZORPAY_KEY_SECRET`, `GROQ_API_KEY`, `GEMINI_API_KEY`) are injected only at runtime via Render environment variables.
- **Strict Network Isolation**: The managed PostgreSQL database requires SSL (`sslmode=require`) and is accessed solely by the backend.

---

## 2. Environment Variables Matrix

| Variable Name | Required By | Target Platform | Description & Constraints |
| :--- | :--- | :--- | :--- |
| `ENVIRONMENT` | Backend | **Render** | Must be set to `production`. |
| `DEBUG` | Backend | **Render** | Must be set to `false`. Masks stack traces and internal errors. |
| `DATABASE_URL` | Backend | **Render** | Managed Neon PostgreSQL URI with `?sslmode=require`. |
| `JWT_SECRET` | Backend | **Render** | Random secret string $\ge 32$ characters. |
| `JWT_ALGORITHM` | Backend | **Render** | `HS256`. |
| `JWT_EXPIRATION_MINUTES` | Backend | **Render** | Token validity period in minutes (e.g. `60`). |
| `CORS_ORIGINS` | Backend | **Render** | Comma-separated allowed frontend origins (e.g. `https://haggle.vercel.app`). No wildcards (`*`). |
| `RAZORPAY_KEY_ID` | Backend | **Render** | Live/Test Razorpay Key ID (`rzp_live_...` or `rzp_test_...`). |
| `RAZORPAY_KEY_SECRET` | Backend | **Render** | Razorpay Key Secret. **Never expose to frontend!** |
| `GROQ_API_KEY` | Backend | **Render** | Groq Cloud API key (Recommended: fast, high rate limits). **Never expose to frontend!** |
| `GEMINI_API_KEY` | Backend | **Render** | Google Gemini API key (Alternative / Fallback). **Never expose to frontend!** |
| `DB_POOL_SIZE` | Backend | **Render** | SQLAlchemy connection pool size (recommended: `10`). |
| `DB_MAX_OVERFLOW` | Backend | **Render** | Connection overflow limit (recommended: `20`). |
| `REQUIRE_AUTH` | Backend | **Render** | Set to `true` in production. |
| `VITE_API_BASE_URL` | Frontend | **Vercel** | Backend public URL (e.g. `https://haggle-backend.onrender.com/api/v1`). |
| `VITE_RAZORPAY_KEY_ID` | Frontend | **Vercel** | Razorpay public Key ID for checkout popup. |

> [!CAUTION]
> **NEVER** expose backend secrets (`DATABASE_URL`, `JWT_SECRET`, `RAZORPAY_KEY_SECRET`, `GROQ_API_KEY`, `GEMINI_API_KEY`) as `VITE_*` variables on Vercel. Anything prefixed with `VITE_` is compiled into public client-side JavaScript bundles and readable by anyone.

---

## 3. Step-by-Step Deployment Procedure

### Phase A: Neon PostgreSQL Setup
1. Log in to [Neon Console](https://console.neon.tech) and create a new project (e.g. `haggle-production`).
2. Select PostgreSQL version 16 and your preferred cloud region.
3. In the project dashboard, copy the connection string. Ensure it includes SSL mode:
   ```text
   postgresql://haggle_owner:******@ep-xyz-pooler.us-east-2.aws.neon.tech/neondb?sslmode=require
   ```
4. Keep this connection string ready for Render configuration.

---

### Phase B: Render Backend Deployment
Haggle provides both a native Python deployment and a containerized Docker deployment.

#### Option 1: Native Web Service (Recommended for standard Render)
1. In the [Render Dashboard](https://dashboard.render.com), click **New +** → **Web Service**.
2. Connect your GitHub repository.
3. Configure service settings:
   - **Name**: `haggle-backend`
   - **Root Directory**: `backend`
   - **Runtime**: `Python`
   - **Build Command**: `pip install -r requirements.txt`
   - **Pre-Deploy Command**: `alembic upgrade head`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check Path**: `/health`
4. Add all environment variables listed in the **Render** column of the Environment Variables Matrix above.
5. Deploy the service. Render will execute migrations before starting the service.

#### Option 2: Docker Web Service
1. In Render, select **Docker** as runtime.
2. Set Dockerfile Path to `backend/Dockerfile`.
3. Set Docker Context to `backend`.
4. Configure environment variables and health check path (`/health`).

---

### Phase C: Alembic Database Migrations & Initial Schema
Production schema is **exclusively** managed through Alembic. In production mode, `Base.metadata.create_all()` is strictly disabled.
- Render automatically executes `alembic upgrade head` via the `preDeployCommand`.
- If running migrations manually from a deployment machine:
  ```bash
  cd backend
  DATABASE_URL="postgresql://user:pass@ep-xyz.neon.tech/neondb?sslmode=require" alembic upgrade head
  ```
- To verify current migration revision:
  ```bash
  alembic current
  ```

---

### Phase D: Initial Commerce Admin Bootstrapping
After the schema has been migrated to `head`, provision the initial Commerce Administrator account using the secure CLI tool:

```bash
cd backend
python scripts/create_admin.py \
  --email "admin@yourcompany.com" \
  --password "YourStrongInitialPassword123!" \
  --commerce-id "comm-primary-01"
```

This account will hold the `COMMERCE_ADMIN` role and can subsequently create `MERCHANT_USER` accounts via the authenticated API or Commerce Command Center.

---

### Phase E: Vercel Frontend Deployment
1. Log in to [Vercel Dashboard](https://vercel.com) and click **Add New...** → **Project**.
2. Import the Haggle GitHub repository.
3. In project settings:
   - **Framework Preset**: `Vite`
   - **Root Directory**: `frontend`
   - **Build Command**: `npm run build`
   - **Output Directory**: `dist`
4. In **Environment Variables**, add:
   - `VITE_API_BASE_URL`: `https://haggle-backend.onrender.com/api/v1`
   - `VITE_RAZORPAY_KEY_ID`: `rzp_live_...` (or test key)
5. Click **Deploy**.
6. Note the generated Vercel production domain (e.g. `https://haggle.vercel.app`).
7. Update `CORS_ORIGINS` on Render to include this exact Vercel domain.

---

## 4. SPA Routing & Client-Side Navigation
React Router uses HTML5 pushState for client-side routing. The [`frontend/vercel.json`](file:///c:/Users/vishn/OneDrive/Desktop/project/Haggle/frontend/vercel.json) file contains rewrite rules that prevent 404 errors when users refresh deep URLs:

```json
{
  "rewrites": [
    {
      "source": "/(.*)",
      "destination": "/index.html"
    }
  ]
}
```

This guarantees seamless direct navigation for:
- `/products/:productId`
- `/negotiate/:id`
- `/bundles/:bundleId`
- `/cart`
- `/order/:id`
- `/merchant`
- `/savings`

---

## 5. Verification & Smoke Testing

### Liveness & Readiness Probes
- **Liveness (`GET /health`)**: Returns `200 OK` (`{"status": "ok"}`). Used by Render to detect process health.
- **Readiness (`GET /ready`)**: Queries Neon database (`SELECT 1`). Returns `200 OK` (`{"status": "ready"}`) when the database connection is healthy, or `503 Service Unavailable` if the database is unreachable.

### Running the Non-Destructive Smoke Test Script
Haggle includes an automated smoke test utility that verifies deployment without modifying inventory, placing test orders, or charging credit cards:

```bash
cd backend
python scripts/smoke_test.py --url https://haggle-backend.onrender.com
```

Checks performed:
1. `GET /health` → HTTP 200
2. `GET /ready` → HTTP 200 (database connectivity verified)
3. CORS Preflight & Security Headers (`nosniff`, `DENY`)
4. Public Product Catalog read check

---

## 6. Rollback & Disaster Recovery Strategy

### Application Rollback
If a newly deployed backend version has a regression:
1. In Render Dashboard, navigate to **Deploys**.
2. Locate the previous stable build and click **Rollback to this deploy**.
3. Render instantly repoints web traffic to the previous container/build.
4. On Vercel, navigate to **Deployments** and click **Promote to Production** on the previous stable build.

### Database Migration Safety
- **Never blindly run `alembic downgrade` in production**: Downgrades can permanently drop columns or truncate tables.
- **Zero-Downtime Rule**: Always write forward-compatible migrations (e.g. adding nullable columns or creating new tables).
- **Rollback via Fix-Forward**: If a schema error occurs, push a forward migration fixing the issue rather than rolling back historical migrations.
- **Neon Point-in-Time Recovery**: In the rare event of data corruption, utilize Neon's branch/PITR restore feature to restore the database state to a timestamp before the deployment.
