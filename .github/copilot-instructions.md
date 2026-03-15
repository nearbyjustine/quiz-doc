# QuizDoc AI — Agent Instructions

## Project Overview

QuizDoc AI is a Python-based document-driven quiz platform. It ingests PDF/DOCX files containing pre-authored questions, extracts Q&A pairs via an LLM, stores them in a vector database, and serves an interactive Gradio quiz interface with scoring.

**Critical constraint:** The LLM must NEVER generate, rephrase, or invent questions. It only reads and classifies content that is explicitly present in the source document.

## Architecture

```
quizdoc-ai/
├── app.py                  # Gradio entrypoint — wires all tabs/components
├── ingestion/
│   ├── parser.py           # PDF (PyMuPDF) + DOCX (python-docx) text extraction
│   ├── chunker.py          # LangChain RecursiveCharacterTextSplitter
│   └── extractor.py        # LLM chain → structured JSON Q&A output
├── rag/
│   ├── embedder.py         # sentence-transformers + ChromaDB ingestion
│   └── retriever.py        # RAG grounding — verifies extracted answers vs source
├── quiz/
│   ├── session.py          # In-memory quiz state (current question, answers)
│   └── scorer.py           # Score calculation; LLM semantic scoring for short_answer
├── db/
│   ├── models.py           # SQLAlchemy ORM models (Document, Question, QuizSession)
│   └── crud.py             # All DB read/write operations — no raw SQL elsewhere
├── ui/
│   └── components.py       # Gradio component factories per question type
├── .env.example
├── requirements.txt
└── README.md
```

### Component Boundaries

- `ingestion/` → pure text-in / structured-JSON-out; no UI, no DB imports
- `rag/` → only imports from `ingestion/` and ChromaDB; no quiz logic
- `quiz/` → depends on `db/crud.py` for questions; no LLM calls except `scorer.py` for short answers
- `db/` → SQLAlchemy only; no business logic
- `ui/` → Gradio only; delegates all logic to other modules
- `app.py` → orchestration only; wires modules together, no business logic inline

## Technology Stack

| Layer | Library | Notes |
|---|---|---|
| UI | `gradio>=4.0` | 4 tabs: Upload, Take Quiz, Score History, Document Library |
| LLM (local) | `ollama` + LLaMA 3 / Mistral 7B | Default; set via `LLM_PROVIDER=ollama` in `.env` |
| LLM (API) | `openai` / anthropic | Drop-in via `LLM_PROVIDER=openai` or `LLM_PROVIDER=anthropic` |
| Orchestration | `langchain>=0.2`, `langchain-community` | Document loaders, text splitter, LLM chains |
| Vector DB | `chromadb` (local persistent) | Collection keyed by `document_id` |
| Embeddings | `sentence-transformers` (`all-MiniLM-L6-v2`) | Local, no API key required |
| Doc parsing | `PyMuPDF` (PDF), `python-docx` (DOCX) | Preserve reading order; skip image-only pages |
| Storage | `sqlalchemy` + SQLite | File: `quizdoc.db`; managed via Alembic migrations |
| Config | `python-dotenv` + `.env` | Never hardcode keys; always read from env |
| Validation | `pydantic>=2.0` | All LLM JSON output validated before DB insert |

## Build & Setup

```bash
# Install dependencies
pip install -r requirements.txt

# Copy and configure environment
cp .env.example .env
# Edit .env: set LLM_PROVIDER, OPENAI_API_KEY (if needed), DB_PATH, CHROMA_PATH

# Run the app
python app.py
# Gradio launches at http://localhost:7860
```

## Database Schema

Three SQLAlchemy models in `db/models.py`:

```python
# Document — one row per uploaded file
Document(id, filename, file_hash, upload_ts, question_count, status)

# Question — extracted Q&A pairs
Question(id, document_id, type, question_text, options_json, correct_answer,
         topic, confidence, flagged_for_review)

# QuizSession — completed attempt records
QuizSession(id, document_id, started_at, completed_at, score_pct,
            answers_json, total_questions)
```

- `file_hash` (SHA-256) prevents duplicate document processing
- `options_json` stores MCQ options as a JSON array string
- `answers_json` in `QuizSession` stores `{question_id: user_answer}` mapping

## LLM Extraction Contract

`ingestion/extractor.py` must use a strict structured-output prompt. The LLM returns a JSON array only — no prose, no preamble.

### Required output schema per question:

```json
{
  "id": 1,
  "type": "mcq",
  "question": "Exact question text from document",
  "options": ["A", "B", "C", "D"],
  "correct_answer": "B",
  "topic": "optional topic tag",
  "confidence": 0.97
}
```

- `type` must be one of: `mcq` | `true_false` | `fill_in_the_blank` | `short_answer`
- `options` is null/omitted for non-MCQ types
- Validate with a Pydantic model (`QuestionSchema`) before inserting to DB
- Questions with `confidence < 0.7` are saved with `flagged_for_review = True`

### Prompt guardrails (enforce in system prompt):

- "Only extract Q&A pairs explicitly present in the provided text."
- "Do not invent, rephrase, or infer questions."
- "Return only valid JSON. No explanation or commentary."

## Quiz UI Rules

| Question Type | Gradio Component | Behavior |
|---|---|---|
| `mcq` | `gr.Radio` | Shuffle options on load; disable after submit |
| `true_false` | `gr.Radio` | Fixed options `["True", "False"]` |
| `fill_in_the_blank` | `gr.Textbox` | Show placeholder hint |
| `short_answer` | `gr.Textbox(lines=3)` | Semantic scoring via LLM in `scorer.py` |

- Show question counter: `Question 3 of 20`
- Previous / Next navigation buttons
- Submit button disabled until all questions are answered
- Show confirm dialog before final submission
- After submit: reveal per-question feedback (correct ✓ / incorrect ✗ + correct answer)

## Development Phases

Build in this order:

1. **Phase 0 — Scaffold**: `db/models.py`, `db/crud.py`, `.env.example`, `requirements.txt`, bare `app.py` with 4 empty tabs
2. **Phase 1 — Ingestion**: `parser.py` → `chunker.py` → `extractor.py`; validate with a sample PDF/DOCX
3. **Phase 2 — RAG**: `embedder.py` stores chunks; `retriever.py` flags contradictions
4. **Phase 3 — Quiz UI**: `session.py` state machine; `components.py` per-type renderers; wire into `app.py`
5. **Phase 4 — Scoring**: `scorer.py`; display results; persist `QuizSession` to DB
6. **Phase 5 — Polish**: error handling, progress indicators, CSV export, `README.md`

## Key Conventions

- **LLM provider is injectable**: Use a factory function `get_llm()` in a `llm_factory.py` that reads `LLM_PROVIDER` from env. All chains call `get_llm()` — never instantiate an LLM client directly.
- **No hardcoded paths**: All file paths (`DB_PATH`, `CHROMA_PATH`, `UPLOAD_DIR`) read from `.env`.
- **Pydantic for LLM output**: Every JSON response from the LLM is parsed through a Pydantic model before use. Never trust raw LLM string output.
- **SQLite WAL mode**: Enable via `PRAGMA journal_mode=WAL` on connection for concurrent reads during quiz.
- **ChromaDB collection per document**: Use `document_id` as the collection name to isolate and allow deletion per document.
- **Short answer scoring**: Use LLM only when `type == "short_answer"`. Pass expected answer + user answer and prompt for a `true/false` semantic match. Cache result to avoid re-scoring.
- **Gradio state**: Use `gr.State` for quiz session object — do not use global variables for session data.

## Error Handling

- If the LLM returns malformed JSON: retry up to 2 times, then mark document status as `extraction_failed`
- If ChromaDB collection already exists for a `document_id`: skip re-embedding (idempotent)
- If a file hash already exists in DB: return existing `document_id` without reprocessing
- Display user-friendly error messages in Gradio (use `gr.Warning` and `gr.Error`)

## Environment Variables (`.env`)

```
LLM_PROVIDER=ollama          # ollama | openai | anthropic
OLLAMA_MODEL=mistral          # or llama3
OPENAI_API_KEY=              # required if LLM_PROVIDER=openai
OPENAI_MODEL=gpt-4o
DB_PATH=./quizdoc.db
CHROMA_PATH=./chroma_store
UPLOAD_DIR=./uploads
EMBEDDING_MODEL=all-MiniLM-L6-v2
MIN_CONFIDENCE=0.7            # below this, flag question for review
```

## Non-Goals (Do Not Implement in v1)

- Multi-user authentication or session isolation
- Cloud deployment / Hugging Face Spaces config
- Image-based or diagram questions (OCR is v1.1)
- LMS integration (Google Classroom, Moodle)
- Multiple documents in a single quiz session
