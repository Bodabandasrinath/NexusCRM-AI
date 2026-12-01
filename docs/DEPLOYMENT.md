# NexusCRM AI — Production Deployment Guide

## 1. Managed PostgreSQL Setup (Neon / Supabase / Render PostgreSQL / RDS)

1. Provision a PostgreSQL 16 database and copy its connection URI:
   ```text
   postgresql+psycopg://<USER>:<PASSWORD>@<HOST>:5432/<DB>?sslmode=require
   ```
2. Set `DATABASE_URL` in your backend environment.
3. Run Alembic schema migrations and create analytical SQL views:
   ```bash
   cd backend
   alembic upgrade head
   python -c "from app.database.session import engine; from app.database.views import create_views; create_views(engine)"
   ```
4. Seed RBAC roles and (optionally) synthetic demonstration data + ML models:
   ```bash
   python ../scripts/generate_data.py --scale 1.0
   python ../scripts/clean_data.py
   python ../scripts/train_models.py
   ```

## 2. Backend Deployment (Render / Railway / Docker)

- **Build command**: `pip install -r backend/requirements.txt`
- **Start command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT` (run from `backend/`)
- **Persistent Disk**: Mount a persistent volume at `/app/data/chromadb` and `/app/models` so ChromaDB embeddings and `.joblib` model artifacts survive restarts.
- **Required Environment Variables**:
  - `ENVIRONMENT=production`
  - `DEBUG=false`
  - `DATABASE_URL`
  - `JWT_SECRET_KEY` (64+ random hex chars)
  - `JWT_REFRESH_SECRET_KEY` (64+ random hex chars)
  - `CORS_ORIGINS=https://your-vercel-app.vercel.app`
  - `CHROMA_PERSIST_DIR=/app/data/chromadb`
  - `MODELS_DIR=/app/models`
  - `OPENAI_API_KEY` (optional; falls back to grounded SQL+ChromaDB synthesis if unset)

## 3. Frontend Deployment (Vercel)

1. Set Root Directory in Vercel to `frontend`.
2. Build Command: `npm run build` | Output Directory: `dist`.
3. Add Environment Variable:
   - `VITE_API_BASE_URL=https://your-backend-service.onrender.com/api`
4. `frontend/vercel.json` handles React Router SPA rewrites automatically.

## 4. Docker Compose (Self-Hosted Full Stack)

```bash
cp .env.example .env
# Edit .env with strong JWT secrets and PostgreSQL credentials
docker compose up --build -d
docker compose exec backend alembic upgrade head
docker compose exec backend python /app/scripts/generate_data.py --scale 1.0
docker compose exec backend python /app/scripts/train_models.py
```
