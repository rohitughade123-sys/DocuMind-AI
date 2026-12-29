# DocuMind AI

**Advanced Document Intelligence, Research & Learning Platform**

DocuMind AI is a full-stack NLP, LLM, and Hybrid RAG workspace built for serious document research, semantic search, grounded question answering, AI-powered studying, and structured extraction — engineered to run comfortably on an **8 GB RAM laptop** (with optional GPU/SentenceTransformer acceleration).

---

## Architecture

```mermaid
flowchart LR
    U[React + TypeScript + Tailwind UI] -->|REST API| API[FastAPI Backend]
    API --> ING[Ingestion Pipeline\nPyMuPDF / DOCX / PPTX / XLSX / TXT / OCR]
    ING --> DB[(SQLite / PostgreSQL-ready\nSQLAlchemy)]
    ING --> CHK[Sentence-Aware Chunker\nPage Provenance + Overlap]
    CHK --> EMB[Local Embeddings\nSentenceTransformers or Hashing-384]
    EMB --> VS[(Incremental Vector Store\nFAISS / NumPy per workspace)]
    API --> RET[Hybrid Retriever\nSemantic + BM25 + RRF Fusion]
    VS --> RET
    DB --> RET
    RET --> RAG[RAG Engine\nPrompt-Injection Guard + Citation Mapping]
    RAG --> LLM[Provider-Independent LLM Layer\nGemini API / OpenAI-Compatible]
    API --> EVAL[RAG Evaluation Suite\nP@K, R@K, MRR, Latency]
```

### Hybrid Local + External API Design
- **Local Processing (Works 100% Offline, No API Key Required)**:
  - Multi-format document parsing (`PDF`, `DOCX`, `PPTX`, `XLSX`, `TXT`)
  - Scanned PDF detection + Tesseract OCR hook with explicit page error reporting
  - Table extraction & document classification
  - Duplicate detection (SHA-256) & incremental per-document vector indexing
  - Semantic, BM25 keyword, and Hybrid Reciprocal Rank Fusion (RRF) search
  - Offline heuristic entity/figure extraction & evidence-grounded Knowledge Graph
  - Retrieval evaluation suite (`Precision@K`, `Recall@K`, `MRR`, latency, context relevance)
- **External LLM Processing (Provider-Independent)**:
  - Google Gemini API (`gemini-2.5-flash` default) or any OpenAI-compatible endpoint
  - Multi-document RAG Chat with verified inline citations & follow-ups
  - AI Study Assistant: Notes, Quiz Generator & Grader, Flip Flashcards, Revision Plans, Concept Explainer
  - Research Workspace: Paper Analysis, Multi-Paper Comparison Matrix (CSV/Excel export), Literature Review Draft
  - Document Comparison & LLM Structured JSON/Key-Value/Table Extraction

---

## Key Features

1. **Overview Dashboard** — Real workspace stats, recent activity log, quick actions, and live LLM status banner.
2. **Document Library** — Drag-and-drop multi-file upload, collections/folders, duplicate detection, file/category filters, reprocess & delete, failed-page warning reporting.
3. **AI Chat** — Persistent multi-conversation history, document scope selector, response style selector (`balanced`, `simple`, `technical`, `step_by_step`, `concise`, `bullets`, `table`), retrieval mode toggle, verified expandable citation cards, retrieval debug inspector, save/copy answers, follow-up suggestions.
4. **Smart Search** — Semantic, BM25 keyword, and Hybrid RRF search with document/type/category/page filters, highlighted snippets, score breakdown, jump-to-page viewer, saved searches.
5. **Study Assistant** — Intelligent notes (8 modes), AI Quiz Generator (MCQ, True/False, Fill-in-Blank, Short Answer, Conceptual, Application) with grading & source explanations, Flashcards with flip cards & CSV export, Study Plans, Concept Explainer.
6. **Research Workspace** — Structured research paper extraction, multi-paper comparison matrix (CSV/XLSX export), literature review draft.
7. **Document Analysis** — Side-by-side document comparison and validated JSON/CSV/XLSX structured extraction (offline NER + LLM modes).
8. **Knowledge Graph** — Interactive SVG concept graph built strictly from evidence-backed co-occurrences with clickable node passages.
9. **Analytics & RAG Evaluation** — Live Recharts visualizations, real API usage/cost tracking, and benchmark runner computing Precision@5, Recall@5, MRR, latency, and context relevance.
10. **Integrated Document Viewer** — Page navigation, thumbnails, zoom, in-page highlight search, original PDF preview, extracted tables, and quick explain-selection panel.

---

## Security & Reliability

- File type and size validation (`MAX_UPLOAD_SIZE_MB`)
- Filename sanitization and resolved path traversal protection
- Workspace-level isolation in both SQL queries and per-document vector index directories
- Prompt-injection pattern detection and XML delimiter neutralization for untrusted document text
- Sliding-window rate limiter on chat endpoints
- Honest API error handling: missing keys never produce fake/simulated AI responses

---

## Quick Start

### 1. Environment Configuration
Copy `.env.example` to `.env` in the project root and add your API key:

```env
LLM_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
```

*(Never commit `.env` or API keys to Git. Local parsing, indexing, search, offline NER, knowledge graph, and evaluation work without an API key.)*

### 2. Backend Setup (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe scripts\create_sample_docs.py
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

API interactive docs: `http://localhost:8000/docs`

### 3. Frontend Setup (React + Vite + Tailwind)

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

Latest test run: **13/13 passed** (mocked external LLM calls, no paid API calls required).

---

## Optional Enhancements (8 GB RAM Friendly)

- **Dense Neural Embeddings**: `pip install sentence-transformers faiss-cpu` enables `all-MiniLM-L6-v2` embeddings and FAISS indexing (falls back cleanly to lightweight local 384-dim HashingVectorizer + NumPy cosine search when not installed).
- **Scanned PDF OCR**: Install [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) and set `TESSERACT_CMD` in `.env` if not on `PATH`.

---

## Honest Disclosures & Known Limitations

- **External API Dependency**: Generative features (RAG answer synthesis, quizzes, notes, flashcards, research reports, document comparison, LLM extraction) require a valid `GEMINI_API_KEY` or `OPENAI_API_KEY`. Without a key, DocuMind AI honestly displays the missing-key notice and still returns real locally retrieved evidence passages.
- **Tesseract Binary**: Scanned image-only PDFs require Tesseract OCR installed on the host OS; otherwise DocuMind flags those pages explicitly in the document status.
- **Single-User Local Mode**: Built as a local-first portfolio platform using SQLite (easily migrated to PostgreSQL via `DATABASE_URL`). Multi-user authentication is not enabled by default.
- **API Cost Estimates**: Cost tracking in Analytics uses approximate per-token rates and is labeled as an estimate.
