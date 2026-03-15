# QuizDoc AI

An interactive, document-driven quiz platform powered by a local or cloud LLM.  
Upload a PDF or DOCX file that contains pre-written questions; QuizDoc AI extracts every Q&A pair and turns them into a live, scored quiz — **without ever inventing or rephrasing a single question**.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Installation](#installation)
3. [Configuration](#configuration)
4. [Running the App](#running-the-app)
5. [Using the Interface](#using-the-interface)
   - [Tab 1 — Upload & Process](#tab-1--upload--process)
   - [Tab 2 — Take Quiz](#tab-2--take-quiz)
   - [Tab 3 — Score History](#tab-3--score-history)
   - [Tab 4 — Document Library](#tab-4--document-library)
6. [Supported Question Types](#supported-question-types)
7. [LLM Provider Options](#llm-provider-options)
8. [Project Structure](#project-structure)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

| Requirement | Version |
|---|---|
| Python | 3.10 or later |
| pip | latest |
| (Optional) Ollama | latest — for local LLM |

> **Windows users:** All commands below work in PowerShell or Command Prompt.  
> **macOS / Linux users:** Use your default shell.

---

## Installation

### 1. Clone or download the project

```bash
git clone <repo-url>
cd quiz_doc
```

Or extract the downloaded ZIP and open a terminal inside the `quiz_doc` folder.

### 2. Create a virtual environment (recommended)

```bash
python -m venv .venv

# Activate — Windows PowerShell
.venv\Scripts\Activate.ps1

# Activate — macOS / Linux
source .venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

> The first run downloads the `all-MiniLM-L6-v2` embedding model (~90 MB). This is a one-time download.

---

## Configuration

### 1. Copy the example environment file

```bash
# Windows
copy .env.example .env

# macOS / Linux
cp .env.example .env
```

### 2. Edit `.env`

Open `.env` in any text editor and fill in the values for your setup:

```env
# ── LLM Provider ─────────────────────────────────────────────────────────────
LLM_PROVIDER=ollama           # ollama | openai | anthropic

# Ollama (local, free — default)
OLLAMA_MODEL=mistral          # or llama3, phi3, etc.

# OpenAI (requires API key)
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4o

# Anthropic (requires API key)
ANTHROPIC_API_KEY=sk-ant-...
ANTHROPIC_MODEL=claude-3-haiku-20240307

# ── Storage ───────────────────────────────────────────────────────────────────
DB_PATH=./quizdoc.db          # SQLite database location
CHROMA_PATH=./chroma_store    # Vector store location
UPLOAD_DIR=./uploads          # Where uploaded files are saved

# ── Extraction ────────────────────────────────────────────────────────────────
EMBEDDING_MODEL=all-MiniLM-L6-v2
MIN_CONFIDENCE=0.7            # Questions below this are flagged for review
```

---

## Running the App

```bash
python app.py
```

Gradio starts a local server. Open your browser and navigate to:

```
http://localhost:7860
```

The app will also print the URL in the terminal. Keep the terminal open while using the app.

---

## Using the Interface

### Tab 1 — Upload & Process

This is your starting point every time you want to quiz from a new document.

1. Click **"Upload Document"** and select a **PDF** or **DOCX** file.  
   The file must contain explicit question-and-answer content (e.g. a question bank, past exam paper, or practice set).
2. Click **"Process Document"**.
3. Watch the status bar as the pipeline runs four stages:
   - `[1/4]` File saved and text extracted
   - `[2/4]` LLM reads the text and identifies Q&A pairs
   - `[3/4]` Questions saved to the database
   - `[4/4]` Document embedded into the vector store
4. When you see **"Done! Extracted N questions"**, the document is ready.

> **Duplicate detection:** If you upload the same file twice, the app recognises it by its SHA-256 hash and skips reprocessing.

---

### Tab 2 — Take Quiz

1. Open the **"Take Quiz"** tab.
2. Select your document from the **dropdown** (e.g. `1: myexam.pdf (25 questions)`).  
   Click **"Refresh"** if the dropdown is empty after a fresh upload.
3. Click **"Load Quiz"** to begin.
4. Answer each question using the displayed input:
   - **Multiple-choice / True-False** — click the correct radio button option.
   - **Fill-in-the-blank / Short answer** — type your answer in the text box.
5. Navigate with **"← Previous"** and **"Next →"** buttons.  
   The question counter (`Question 3 of 20`) tracks your position.
6. The **"Submit Quiz"** button activates once every question has an answer.
7. Click **"Submit Quiz"** and confirm in the dialog.
8. Review per-question feedback:
   - ✓ green — your answer was correct
   - ✗ red — your answer was wrong, plus the correct answer is revealed
9. Your final score percentage is displayed at the top of the results.

---

### Tab 3 — Score History

View a table of all past quiz attempts including:

| Column | Description |
|---|---|
| Date | When the quiz was taken |
| Document | Which file was quizzed |
| Score | Percentage correct |
| Questions | Total number of questions |

---

### Tab 4 — Document Library

Lists every document that has been uploaded, with filename, upload date, question count, and processing status. Documents with status `extraction_failed` can be re-uploaded after fixing the source file.

---

## Supported Question Types

| Type | Input Style | Scoring |
|---|---|---|
| `mcq` | Radio buttons (options shuffled on load) | Exact match |
| `true_false` | Radio buttons (`True` / `False`) | Exact match |
| `fill_in_the_blank` | Short text box | Exact match (case-insensitive) |
| `short_answer` | Multi-line text box | Semantic match via LLM |

---

## LLM Provider Options

### Option A — Ollama (local, no API key needed)

1. [Install Ollama](https://ollama.com/download) for your OS.
2. Pull a model:
   ```bash
   ollama pull mistral
   # or
   ollama pull llama3
   ```
3. In `.env`, set:
   ```env
   LLM_PROVIDER=ollama
   OLLAMA_MODEL=mistral
   ```

### Option B — OpenAI

1. Obtain an API key from [platform.openai.com](https://platform.openai.com).
2. In `.env`, set:
   ```env
   LLM_PROVIDER=openai
   OPENAI_API_KEY=sk-...
   OPENAI_MODEL=gpt-4o
   ```

### Option C — Anthropic

1. Obtain an API key from [console.anthropic.com](https://console.anthropic.com).
2. In `.env`, set:
   ```env
   LLM_PROVIDER=anthropic
   ANTHROPIC_API_KEY=sk-ant-...
   ANTHROPIC_MODEL=claude-3-haiku-20240307
   ```

---

## Project Structure

```
quiz_doc/
├── app.py                  # Gradio entry point
├── llm_factory.py          # Injects the configured LLM provider
├── requirements.txt
├── .env.example            # Template — copy to .env and fill in
├── db/
│   ├── models.py           # SQLAlchemy ORM (Document, Question, QuizSession)
│   └── crud.py             # All database read/write operations
├── ingestion/
│   ├── parser.py           # PDF + DOCX text extraction
│   ├── chunker.py          # Text splitting
│   └── extractor.py        # LLM chain → structured JSON Q&A
├── rag/
│   ├── embedder.py         # ChromaDB ingestion
│   └── retriever.py        # RAG answer verification
├── quiz/
│   ├── session.py          # In-memory quiz state machine
│   └── scorer.py           # Score calculation + LLM semantic scoring
└── ui/
    └── components.py       # Gradio component factories per question type
```

---

## Troubleshooting

| Problem | Solution |
|---|---|
| **"No questions were found"** | The document must contain explicit Q&A content. Check that questions and answers are clearly written out in the file. |
| **"LLM extraction failed"** | Verify your `.env` settings. If using Ollama, confirm it is running (`ollama serve`) and the model is pulled. |
| **Dropdown is empty** | Click **"Refresh"** on the Take Quiz tab, or check that the document status is `ready` in the Document Library tab. |
| **App won't start** | Ensure your virtual environment is activated and all dependencies are installed (`pip install -r requirements.txt`). |
| **Slow first run** | The sentence-transformer embedding model downloads on first use (~90 MB). Subsequent runs are fast. |
| **Port 7860 already in use** | Stop the other process, or run `python app.py` with `server_port=7861` added to the `demo.launch()` call in `app.py`. |
