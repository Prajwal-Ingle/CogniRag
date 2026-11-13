# AI-Powered RAG Document Intelligence Platform (CogniRAG)

A production-oriented Retrieval-Augmented Generation (RAG) platform that enables users to upload PDF and TXT documents, automatically extract and chunk contents, store normalized vector embeddings in FAISS, and interact with a conversational AI assistant powered by Google Gemini API with verifiable source citations and page numbers.

Designed for cloud deployment on **Railway** (Backend with persistent volume storage) and **Vercel** (Frontend).

---

## 1. System Architecture

```mermaid
flowchart TD
    subgraph Client ["Client (React + Vite + TypeScript)"]
        UI["Web Interface (Tailwind CSS)"]
        Dash["Overview Dashboard"]
        DocMgr["Document Manager"]
        ChatUI["Interactive Research Chat"]
    end

    subgraph Backend ["Backend API (FastAPI + Python 3.12)"]
        Router["FastAPI Routers (/api/documents, /api/chat, /api/dashboard)"]
        DocLoader["DocumentLoader (PyMuPDF / TXT)"]
        Cleaner["TextCleaner & Chunker (500 tokens, 100 overlap)"]
        Embedder["EmbeddingService (all-MiniLM-L6-v2, 384-dim)"]
        VStore["VectorStore (FAISS CPU IndexIDMap2 + Atomic Backup)"]
        Retriever["SemanticRetriever (Cosine Similarity)"]
        GeminiSvc["GeminiService (Google GenAI SDK)"]
        DBRepo["SQLAlchemy Repository (SQLite)"]
    end

    subgraph Storage ["Persistent Volume (/app/storage)"]
        UploadsDir["/uploads (Uploaded raw files)"]
        IndexesDir["/indexes (faiss.index & backup)"]
        MetadataDir["/metadata (chunks_metadata.json & backup)"]
        SQLiteDB["rag_app.db (Documents, Conversations, Messages)"]
    end

    subgraph Cloud ["External AI Cloud"]
        GeminiAPI["Google Gemini 2.5 Flash API"]
    end

    UI --> Router
    Router --> DocLoader
    DocLoader --> Cleaner
    Cleaner --> Embedder
    Embedder --> VStore
    VStore <--> IndexesDir
    VStore <--> MetadataDir
    DocLoader --> UploadsDir

    ChatUI --> Router
    Router --> Retriever
    Retriever --> VStore
    Retriever --> GeminiSvc
    GeminiSvc --> GeminiAPI
    GeminiAPI --> GeminiSvc
    GeminiSvc --> Router
    Router --> DBRepo
    DBRepo <--> SQLiteDB
```

---

## 2. Key Features

- **Multi-Format Document Ingestion**: Upload multiple PDF and TXT files. Page-by-page extraction with PyMuPDF, whitespace normalization, broken hyphenation repair, and paragraph boundary preservation.
- **Configurable Token-Aware Chunking**: Configurable chunk size (default: ~500 tokens) and overlap (default: ~100 tokens), preserving Document ID, filename, chunk index, and 1-indexed page numbers.
- **Resource-Efficient Embeddings**: Singleton Sentence-Transformer (`all-MiniLM-L6-v2`, 384 dimensions) loaded once during application startup, producing L2-normalized vectors.
- **Persistent Vector Store (FAISS CPU)**: Deterministic vector mapping with `IndexIDMap2` and `IndexFlatIP` (Cosine Similarity). Chunks metadata stored separately with atomic updates and automatic backup/recovery.
- **Document-to-Vector Lifecycle**: When a document is deleted, all corresponding vectors in FAISS, chunk metadata, physical files, and database records are cleanly purged.
- **Non-Blocking Ingestion**: Document processing runs asynchronously via FastAPI `BackgroundTasks`. The UI updates live status from `Uploaded` → `Processing` → `Indexed` or `Failed`.
- **Grounded AI Generation (Google Gemini API)**: Generates factually anchored responses with strict prompt injection guards. Refuses to hallucinate when context is insufficient.
- **Verifiable Citations**: Every answer displays source document names, exact page numbers, relevance similarity scores, and expandable text snippet previews.
- **Conversational Memory**: Multi-turn conversation management with automatic topic titling and conversation history persistence.
- **Premium Responsive UI**: React 19, Vite, TypeScript, Tailwind CSS, Lucide icons, dark/light theme toggle, and system health inspector.

---

## 3. Technology Stack

| Layer | Technology | Description |
|---|---|---|
| **Frontend** | React 19, Vite, TypeScript | Fast, type-safe single-page application |
| **Styling** | Tailwind CSS v4, Lucide React | Clean AI SaaS aesthetic, responsive, dark/light themes |
| **Markdown** | React-Markdown | Formatted code snippets, lists, and citations |
| **Backend** | FastAPI, Uvicorn, Python 3.12 | High-performance asynchronous REST API |
| **Document Parsing** | PyMuPDF (fitz) | Fast page-level text extraction from PDFs |
| **Embeddings** | Sentence-Transformers (`all-MiniLM-L6-v2`) | 384-dim CPU-optimized normalized embeddings |
| **Vector DB** | FAISS CPU (`IndexIDMap2` + `IndexFlatIP`) | Inner-product cosine search with ID management |
| **LLM** | Google Gemini API (`google-genai` SDK) | Grounded synthesis (`gemini-2.5-flash` / `gemini-1.5-flash`) |
| **Database** | SQLite + SQLAlchemy 2.0 | Metadata, conversation history, and status tracking |
| **Deployment** | Railway (Backend) & Vercel (Frontend) | Cloud-native hosting with persistent storage volumes |

---

## 4. Local Development Setup

### Prerequisites
- Python 3.11+ or 3.12+
- Node.js 18+ and npm
- A Google Gemini API Key ([Google AI Studio](https://aistudio.google.com/))

### 1. Clone & Set Up Backend

```bash
cd backend

# Create and activate Python virtual environment
python -m venv venv
# On Windows:
.\venv\Scripts\activate
# On Linux/macOS:
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create .env from example
cp .env.example .env
```

Edit `backend/.env`:
```env
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-2.5-flash
DATABASE_URL=sqlite:///./storage/rag_app.db
STORAGE_PATH=./storage
FAISS_INDEX_PATH=./storage/indexes
FRONTEND_URL=http://localhost:5173
```

Start the backend:
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```
API Documentation will be available at [http://localhost:8000/docs](http://localhost:8000/docs).

### 2. Set Up Frontend

```bash
cd ../frontend

# Install npm packages
npm install

# Start Vite development server
npm run dev
```
Open [http://localhost:5173](http://localhost:5173) in your browser.

---

## 5. API Endpoints Specification

### Documents
- `POST /api/documents/upload` — Upload multiple PDF or TXT files (multipart/form-data). Returns `202 Accepted` and runs indexing in the background.
- `GET /api/documents` — List all uploaded documents with pagination (`skip`, `limit`).
- `GET /api/documents/{id}` — Fetch details for a specific document.
- `GET /api/documents/{id}/status` — Poll document processing status (`Uploaded`, `Processing`, `Indexed`, `Failed`).
- `DELETE /api/documents/{id}` — Delete document, purge FAISS vector embeddings, chunk metadata, and storage files.

### Chat & Conversations
- `POST /api/chat` — Send question with optional `conversation_id`, `document_id` filter, and `top_k`. Returns answer, conversation ID, and source citations.
- `GET /api/conversations` — List all conversation sessions ordered by recent activity.
- `GET /api/conversations/{id}` — Get message history with citations for a conversation.
- `DELETE /api/conversations/{id}` — Delete a conversation and its messages.

### Dashboard & Health
- `GET /api/dashboard/stats` — Aggregated counts (documents, chunks, conversations, recent activity).
- `GET /health` — Diagnostic health check (model status, vector count, DB connectivity).

---

## 6. Running Tests

The application includes 38 comprehensive unit and integration tests covering all 14 project requirements:

```bash
cd backend
pytest -v
```

Test coverage includes:
1. `test_document_loader.py`: PDF page extraction, TXT decoding fallbacks, invalid formats, corrupted file handling.
2. `test_text_processor.py`: Text cleaning, hyphenation unbreaking, whitespace normalization, token-aware chunking with overlap.
3. `test_embeddings.py`: Sentence-Transformers singleton, 384-dimension validation, L2 vector normalization.
4. `test_vector_store.py`: FAISS add, search, atomic persistence, clean vector deletion, backup recovery.
5. `test_retriever.py`: Semantic retrieval, top-K selection, metadata preservation, document filtering.
6. `test_rag_pipeline.py`: Ingestion pipeline, citation extraction, empty context declaring unanswerability.
7. `test_api.py`: FastAPI endpoints, file uploads, chat turns, dashboard metrics, health check.
8. `test_end_to_end.py`: All 14 end-to-end user workflows and resilience tests.

---

## 7. Cloud Deployment Guide

### A. Deploy Backend to Railway

1. **Create a Railway Project**:
   - Go to [railway.app](https://railway.app) and create a New Project from your GitHub repository.
   - Select the `backend` folder as the root directory.

2. **Add Persistent Volume**:
   - In Railway service settings, click **Add Volume**.
   - Mount Path: `/app/storage` (This ensures SQLite database, uploaded files, and FAISS vector indexes survive container redeployments).

3. **Configure Environment Variables in Railway**:
   ```env
   GEMINI_API_KEY=your_live_gemini_api_key
   GEMINI_MODEL=gemini-2.5-flash
   STORAGE_PATH=/app/storage
   FAISS_INDEX_PATH=/app/storage/indexes
   DATABASE_URL=sqlite:////app/storage/rag_app.db
   FRONTEND_URL=https://your-frontend-app.vercel.app
   ```

4. **Verify Health**:
   - Visit `https://your-railway-app.up.railway.app/health`.

### B. Deploy Frontend to Vercel

1. **Import to Vercel**:
   - Go to [vercel.com](https://vercel.com) and click **Add New Project**.
   - Select your repository and configure **Root Directory** as `frontend`.
   - Framework Preset: `Vite`.

2. **Set Environment Variable**:
   ```env
   VITE_API_URL=https://your-railway-app.up.railway.app
   ```

3. **Deploy**:
   - Vercel automatically builds and deploys the production bundle. Single-page app routing is handled via `frontend/vercel.json`.

---

## 8. License & Standards
Developed following modern software design patterns: clean architecture, loose coupling, deterministic vector lifecycle, and defensive prompt engineering.
