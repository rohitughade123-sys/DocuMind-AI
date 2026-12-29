# DocuMind AI

**Advanced Document Intelligence, Research & Learning Platform**

**Live Demo (No Login Required):** [https://documind-ai-opal.vercel.app](https://documind-ai-opal.vercel.app)  
**GitHub Repository:** [https://github.com/rohitughade123-sys/DocuMind-AI](https://github.com/rohitughade123-sys/DocuMind-AI)  
**Backend API Health:** [https://documind-ai-backend-4rws.onrender.com/api/health](https://documind-ai-backend-4rws.onrender.com/api/health)  
**Monthly Cost:** **₹0 / $0** (Vercel Hobby Free + Render Free + Supabase Free + Gemini Free Tier)

> *Note:* Render Free spins down after 15 minutes of inactivity — the first request after idle may take ~50 seconds to wake up. All visitor workspaces are temporary and automatically deleted on close or after 30 minutes of inactivity.

DocuMind AI is a full-stack NLP, LLM, and Hybrid RAG workspace built for students, researchers, and professionals. Upload PDFs, DOCX, PPTX, XLSX, and TXT files to search by meaning or exact keyword, chat with verified inline page citations, render mathematical equations cleanly with KaTeX, generate grounded quizzes and study notes, analyze research papers, extract structured JSON, and explore an evidence-backed knowledge graph.

---

## Core Features

- **Document Library & Ingestion** — Drag-and-drop multi-file upload (`PDF`, `DOCX`, `PPTX`, `XLSX`, `TXT`), table extraction, SHA-256 duplicate detection, scanned PDF detection + Tesseract OCR hook, collections/folders, and explicit page-level error reporting.
- **Smart Search (Hybrid RRF)** — Combines stopword-filtered **BM25** lexical search with **dense semantic embeddings**, weighted Reciprocal Rank Fusion (RRF), reference/TOC demotion, Jaccard deduplication, model-calibrated relevance thresholds, highlighted snippets, jump-to-page Document Viewer, and an optional expandable **Search Diagnostics** panel.
- **AI Chat with Verified Citations** — Multi-document RAG conversations powered by **Gemini API** (`gemini-2.5-flash`), response style controls, inline `[Source N]` citation verification, expandable evidence passages, retrieval debug view, persistent history, and prompt-injection protection.
- **KaTeX Math Rendering** — Consistent inline & display equation rendering across AI Chat, Study Notes, Research Workspace, and Document Viewer with graceful fallback for malformed LaTeX.
- **Study Assistant** — Grounded chapter/topic/revision notes, interactive AI Quiz Generator with grading and source citations, flip flashcards with CSV export, revision plans, and concept explainer.
- **Research Workspace & Document Analysis** — Research paper extraction, multi-paper comparison matrix (CSV/XLSX export), literature review drafts, side-by-side document comparison, and validated JSON/CSV/XLSX structured extraction.
- **Knowledge Graph** — Interactive SVG concept graph built strictly from evidence-backed page co-occurrences.
- **Analytics & RAG Evaluation** — Live Recharts dashboard, API usage estimates, and retrieval benchmark suite (`Precision@5`, `Recall@5`, `MRR`, `NDCG@5`, latency).
- **Loginless Anonymous Workspaces** — Optional `PUBLIC_SESSION_MODE=true` gives every visitor a cryptographically isolated temporary workspace with 30-minute inactivity expiry, best-effort `pagehide` beacon cleanup, and scheduled backend deletion of DB rows, embeddings, files, and vector caches.

### Screenshots

#### Overview Dashboard
![DocuMind AI Overview Dashboard](docs/screenshots/overview.png)
*Main workspace overview displaying real indexed document counts, pages/chunks processed, conversations, and quick actions.*

#### Document Library (`My Documents`)
![DocuMind AI Document Library](docs/screenshots/document-library.png)
*Drag-and-drop multi-format upload interface (`PDF`, `DOCX`, `PPTX`, `XLSX`, `TXT`) with real processing status, collections, and filters.*

#### Integrated Document Viewer
![DocuMind AI Document Viewer](docs/screenshots/document-viewer.png)
*Slide-over document viewer displaying extracted page content, thumbnails, zoom, in-page highlight search, and quick explain-selection.*

#### Smart Search (Hybrid RRF)
![DocuMind AI Smart Search](docs/screenshots/smart-search.png)
*Hybrid semantic + BM25 search with relevance indicators, highlighted snippets, jump-to-page navigation, and expandable Search Diagnostics.*

#### AI Chat with Verified Citations
![DocuMind AI Chat with Citations](docs/screenshots/ai-chat.png)
*Document-grounded Gemini RAG chat with KaTeX formula rendering, inline `[Source N]` citations, and expandable verified evidence cards.*

#### Study Assistant
![DocuMind AI Study Assistant](docs/screenshots/study-assistant.png)
*Source-grounded quiz generator, intelligent notes, flip flashcards, revision plans, and concept explainer.*

#### Research Workspace
![DocuMind AI Research Workspace](docs/screenshots/research-workspace.png)
*Structured paper analysis, multi-paper comparison matrices (CSV/Excel export), and literature review drafts.*

#### Analytics & RAG Evaluation
![DocuMind AI Analytics and RAG Evaluation](docs/screenshots/analytics-eval.png)
*Live workspace analytics paired with a real retrieval benchmark runner measuring `Precision@5`, `Recall@5`, `MRR`, latency, and context relevance.*

---

## Architecture

```mermaid
flowchart LR
    U["User Browser\n(No Login Required)"] --> FE["Vercel Free\nReact + TypeScript + Vite + KaTeX"]
    FE -->|HTTPS + X-Session-Token| BE["Render Free (512 MB RAM)\nFastAPI Lightweight Docker"]
    BE --> DB[("Supabase Free\nPostgreSQL + embedding_blob")]
    BE --> ST[("Supabase Storage Free\nPrivate Bucket (1 GB)")]
    BE --> LLM["Gemini API Free Tier\ngemini-2.5-flash"]
    BE --> EMB["Gemini Embeddings Free Tier\ngemini-embedding-001 (768-dim)"]
```

### Local vs. Production Embedding Configuration

| Mode | `EMBEDDING_PROVIDER` | Model | Dimension | RAM Usage | Use Case |
| :--- | :---: | :--- | :---: | :---: | :--- |
| **Local Dev (default)** | `local` | `sentence-transformers/all-MiniLM-L6-v2` | 384 | ~605 MB | Offline laptop development (CPU PyTorch) |
| **Production (Render Free)** | `gemini` | `gemini-embedding-001` | 768 | **~185 MB** | Fits comfortably inside Render Free 512 MB RAM |

Vectors store both `model_name` and `dimension` metadata inside PostgreSQL (`chunks.embedding_blob`) and local cache files, so embeddings from different models are **never silently mixed** and active sessions survive ephemeral container restarts.

### Measured 20-Query Search Benchmark

| Provider & Mode | Precision@5 | Recall@5 | MRR | NDCG@5 | Avg Latency |
| :--- | :---: | :---: | :---: | :---: | :---: |
| MiniLM (local) — BM25 Keyword | 0.221 | 0.895 | 0.860 | 0.856 | 2.92 ms |
| MiniLM (local) — Semantic | 0.232 | 0.895 | 0.860 | 0.864 | 28.52 ms |
| MiniLM (local) — Hybrid RRF | 0.242 | 0.895 | 0.860 | 0.862 | 10.75 ms |
| Gemini 768-d — Semantic | **0.284** | **1.000** | **0.912** | **0.931** | 533 ms *(uncached)* |
| Gemini 768-d — Hybrid RRF | **0.284** | **1.000** | **0.899** | **0.917** | 7.22 ms *(cached)* |

---

## Tech Stack

- **Backend**: Python 3.10, FastAPI, SQLAlchemy 2.0, Pydantic v2, HTTPX, PyMuPDF, python-docx, python-pptx, openpyxl, rank-bm25, scikit-learn, NumPy.
- **Embeddings**: `sentence-transformers/all-MiniLM-L6-v2` (local) / `gemini-embedding-001` 768-d (production).
- **LLM**: Provider-independent integration layer with **Google Gemini API** (`gemini-2.5-flash`).
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS, KaTeX (`remark-math`, `rehype-katex`), Recharts, Lucide Icons.
- **Database & Storage**: SQLite (local) / Supabase PostgreSQL + Supabase Storage (production).

---

## Local Installation

### 1. Environment Setup
Copy `.env.example` to `.env` in the project root and add your Gemini API key:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
EMBEDDING_PROVIDER=local
```

### 2. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Optional for local offline semantic embeddings (CPU):
.\.venv\Scripts\python.exe -m pip install --index-url https://download.pytorch.org/whl/cpu torch
.\.venv\Scripts\python.exe -m pip install sentence-transformers
# Generate sample docs and start API:
.\.venv\Scripts\python.exe scripts\create_sample_docs.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Interactive API docs: `http://localhost:8000/docs`

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Application URL: `http://localhost:5173`

### 4. Run Automated Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests -v
```

Latest verified test run: **19/19 passed** (ingestion, chunking, hybrid search, RAG citations, anonymous session isolation, DB vector restart recovery, expired-session cleanup, security & prompt-injection guards, quiz grading, knowledge graph).

---

## Zero-Cost Production Deployment Architecture (₹0/month)

See [DEPLOY.md](DEPLOY.md) and [render.yaml](render.yaml) for the complete blueprint:
- **Frontend**: Vercel Hobby Free (`VITE_API_BASE_URL` → Render URL)
- **Backend**: Render Free Docker Web Service (512 MB RAM, `EMBEDDING_PROVIDER=gemini`)
- **Database**: Supabase Free PostgreSQL (500 MB)
- **File Storage**: Supabase Storage Free (1 GB private bucket)
- **AI & Embeddings**: Gemini API Free Tier (`gemini-2.5-flash` + `gemini-embedding-001`)

---

## Free-Tier Limitations & Disclosures

- **Render Free Sleep**: Spins down after 15 minutes of inactivity (~50s cold start on the next request).
- **Supabase Pause**: Free projects pause after 7 days of inactivity.
- **Gemini Free Tier Quotas**: Subject to Google AI Studio RPM/TPM/RPD limits (per-session limits protect your quota).
- **Tesseract OCR**: Scanned image-only PDFs require Tesseract installed on the host OS; otherwise DocuMind explicitly reports page warnings.
- **Temporary Workspaces**: In `PUBLIC_SESSION_MODE=true`, all uploaded documents, embeddings, and chat history are temporary and automatically deleted after session close or 30 minutes of inactivity.
