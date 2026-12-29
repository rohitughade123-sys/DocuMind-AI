# DocuMind AI — Zero-Cost Public Deployment Guide (₹0 / $0 per month)

> **No paid services have been activated, no credit cards were added, and no automatic upgrades are enabled.**

## Why Railway Free & Render Free Cannot Run This Stack
We measured the **actual resident memory (RAM)** of the DocuMind AI backend locally:
- Python process startup: **11.3 MB**
- FastAPI + SQLAlchemy + PyMuPDF + scikit-learn imported: **171.8 MB**
- After loading `sentence-transformers/all-MiniLM-L6-v2` (CPU PyTorch): **544.7 MB** *(and spikes higher during PDF extraction & batch embedding)*

Because **Railway Free** and **Render Free** hard-cap containers at **512 MB RAM**, the backend would crash with Out-Of-Memory (OOM) errors on those tiers.
Similarly, **Cloudflare R2** requires a **credit card on file** even for its free allowance.

## Verified Zero-Cost Architecture (₹0 / $0 per month, No Card Required)

| Component | Provider | Free Allowance & Limits | Cost | Card Required? |
| :--- | :--- | :--- | :---: | :---: |
| **Frontend** | **Vercel Hobby Free** | Static React/Vite build, HTTPS, 100 GB bandwidth | **₹0 / $0** | No |
| **Backend + MiniLM** | **Hugging Face Spaces (CPU Basic, Docker)** | **2 vCPU, 16 GB RAM**, 50 GB disk (sleeps after 48h idle) | **₹0 / $0** | No |
| **Database** | **Supabase Free** (PostgreSQL) | 500 MB Postgres (pauses after 7d idle) | **₹0 / $0** | No |
| **File Storage** | **Supabase Storage Free** | 1 GB persistent object storage | **₹0 / $0** | No |
| **AI Generation** | **Gemini API Free Tier** | `gemini-2.5-flash` (RPM/RPD free quota) | **₹0 / $0** | No |
| **Embeddings** | Local `all-MiniLM-L6-v2` | Runs inside HF Spaces 16 GB RAM | **₹0 / $0** | No |

## Required Production Environment Variables

### Backend (Hugging Face Space Secrets / Variables)
- `PUBLIC_SESSION_MODE=true`
- `SESSION_TIMEOUT_MINUTES=30`
- `MAX_DOCS_PER_SESSION=10`
- `MAX_SESSION_STORAGE_MB=50`
- `MAX_AI_CALLS_PER_SESSION=25`
- `LLM_PROVIDER=gemini`
- `GEMINI_API_KEY=<your-gemini-key-secret>`
- `GEMINI_MODEL=gemini-2.5-flash`
- `DATABASE_URL=<supabase-postgresql-url>`
- `CORS_ORIGINS=https://<your-vercel-domain>.vercel.app`
- `EMBEDDING_MODEL=all-MiniLM-L6-v2`
- `USE_SENTENCE_TRANSFORMERS=true`

### Frontend (Vercel Environment Variables)
- `VITE_API_BASE_URL=https://<your-hf-space-subdomain>.hf.space`

## Manual Dashboard Steps to Go Live
1. **Supabase**: Create a free project → copy the PostgreSQL `DATABASE_URL` (Session Pooler recommended).
2. **Hugging Face Spaces**: Create a new **Docker** Space on **CPU Basic (Free)** → connect your GitHub repo or push `backend/` → set the backend secrets above (port `7860` or `8000` configured via Space settings).
3. **Vercel**: Import your GitHub repo → set Root Directory to `frontend` → set `VITE_API_BASE_URL` to your Space URL → deploy.
4. **CORS**: Update `CORS_ORIGINS` on Hugging Face Spaces to your exact Vercel URL.
5. **Verify**: Open your public Vercel URL, confirm no login screen appears, upload a PDF, run Smart Search, and ask a grounded Gemini RAG question.

## Cold-Start & Free-Tier Caveats
- **HF Spaces sleep**: Free CPU Basic Spaces pause after **48 hours of zero traffic** and take ~30–60s to wake on the next visit.
- **Supabase pause**: Free Postgres projects pause after **7 days of inactivity** (easily resumed in one click from the dashboard).
- **Gemini Free Tier**: Subject to Google AI Studio RPM/RPD quotas (per-session `MAX_AI_CALLS_PER_SESSION=25` protects your quota).
