# CrisisSense // India — Deployment Guide

CrisisSense runs as a split **FastAPI Backend (Render / Docker)** + **React/Vite Frontend (Vercel)**, or as a single unified container via `Dockerfile`.

## 1. Backend Deployment (Render · `render.yaml`)

- **Service URL:** `https://crisissense-api.onrender.com`
- **Build Command:** `cd backend && pip install -r requirements.txt`
- **Start Command:** `cd backend && uvicorn app.main:app --host 0.0.0.0 --port $PORT`

### Required / Recommended Environment Variables (Backend)

| Variable | Purpose |
| --- | --- |
| `CRISISSENSE_DEMO` | Set `0` in production (disables demo credentials while `seed_demo_operational()` still seeds operational sample records on ephemeral container restarts) |
| `GEMINI_API_KEY` | Google Gemini API key for extraction and AI Command Copilot |
| `GEMINI_MODEL` | `gemini-3.5-flash-lite` |
| `JWT_SECRET` | Strong random secret for staff session signing |
| `CORS_ORIGINS` | Allowed frontend origin(s), e.g. `https://crisissense-app.vercel.app` |
| `DATABASE_URL` | Optional PostgreSQL URL (defaults to SQLite `crisissense.db`) |
| `MONGODB_URI` | Optional MongoDB Atlas URI for secondary operational mirroring |
| `BOOTSTRAP_ADMIN_*` | Optional bootstrap administrator credentials |

## 2. Frontend Deployment (Vercel · `frontend/`)

- **Root Directory:** `frontend`
- **Build Command:** `npm run build`
- **Output Directory:** `dist`

### Environment Variables (Frontend)

| Variable | Purpose |
| --- | --- |
| `VITE_API_BASE` | Backend API base, e.g. `https://crisissense-api.onrender.com/api/v1` |
| `VITE_FIREBASE_API_KEY`, `VITE_FIREBASE_AUTH_DOMAIN`, `VITE_FIREBASE_PROJECT_ID`, `VITE_FIREBASE_APP_ID` | Optional Firebase Google Sign-In configuration |
| `VITE_MAPTILER_KEY` | Optional MapTiler key for enhanced vector/satellite tiles (falls back cleanly to free Esri / OpenStreetMap tiles) |

## 3. Local / Docker Single-Container Run

```bash
docker compose up --build
```
The backend serves the built frontend static bundle automatically when `frontend/dist` is present.
