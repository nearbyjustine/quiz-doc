# QuizDoc AI
## Product Requirements Document
**Document-Driven Assessment Quiz Platform**

| Field | Value |
|---|---|
| Version | 1.0 |
| Status | Draft — For Review |
| Date | March 15, 2026 |
| Author | Justine |
| Classification | Internal |

---

## 1. Executive Summary

QuizDoc AI is a lightweight Python-based application that ingests assessment documents (PDF or DOCX) containing pre-authored questions and answer keys, extracts and classifies those Q&A pairs using an embedded LLM, stores them in a vector database via RAG/LangChain, and serves an interactive quiz interface to users — with per-document scoring and result tracking.

> **Key constraint and value proposition:** The AI does not generate or invent questions. It reads, understands, and faithfully reproduces questions exactly as written in the source document. This makes the tool suitable for formal assessments, licensing exams, certification prep, and church/ministry training modules where question integrity is critical.

---

## 2. Problem Statement

Organizations and educators have existing question banks in PDF or DOCX format. Converting these into interactive quizzes typically requires:

- Manual re-entry of questions into quiz platforms (time-consuming, error-prone)
- Expensive LMS subscriptions with rigid formats
- No scoring or analytics tied back to the original document

QuizDoc AI eliminates this manual conversion step by automating document parsing, Q&A extraction, quiz generation, and scoring — all from a single file upload.

---

## 3. Goals & Non-Goals

### 3.1 Goals

- Accurately extract questions and answers from uploaded PDF/DOCX files
- Support multiple question formats: multiple choice (MCQ), true/false, short answer, fill-in-the-blank
- Classify and structure extracted Q&A pairs using an LLM
- Embed and index document content in a vector database for RAG-based retrieval
- Render a Quizlet-style interactive quiz from extracted content
- Track and display scores per uploaded document
- Provide a clean, minimal Gradio web UI accessible locally or via hosted link

### 3.2 Non-Goals

- AI will **NOT** generate, rephrase, or invent questions — only read from source
- No multi-user authentication system (single-user local tool, v1)
- No cloud deployment infrastructure (local-first, v1)
- No support for image-based questions (diagrams, charts) in v1
- No LMS integration (Google Classroom, Moodle, etc.) in v1

---

## 4. Target Users

Primary users of QuizDoc AI include:

- Church ministry educators preparing members with assessment-based training
- HR and compliance teams administering internal assessment exams
- Teachers and professors digitizing existing printed exam banks
- Certification prep coaches with established question sets

---

## 5. Technical Architecture

### 5.1 Technology Stack

| Layer | Technology | Purpose |
|---|---|---|
| Frontend / UI | Gradio (Python) | Web interface — file upload, quiz renderer, score display |
| Backend | Python 3.11+ | Application logic, orchestration |
| LLM (Embedded) | Ollama + LLaMA 3 or Mistral | Q&A classification, structure extraction |
| LLM (API Alt.) | OpenAI GPT-4o / Claude 3 | Optional — drop-in if local LLM is insufficient |
| Orchestration | LangChain | Document loading, chunking, LLM chains, RAG pipeline |
| Vector DB | ChromaDB (local) | Embedding storage, semantic retrieval |
| Embeddings | sentence-transformers | Text embedding for RAG (`all-MiniLM-L6-v2`) |
| Doc Parsing | PyMuPDF + python-docx | PDF and DOCX text extraction |
| Storage | SQLite (via SQLAlchemy) | Quiz sessions, scores, document metadata |
| Config | .env + python-dotenv | API keys, model settings, paths |

### 5.2 High-Level Data Flow

The processing pipeline runs in two phases:

#### Phase 1 — Ingestion Pipeline *(triggered on file upload)*

1. User uploads PDF or DOCX via Gradio file input
2. Document parser extracts raw text (PyMuPDF for PDF, python-docx for DOCX)
3. LangChain text splitter chunks the document with semantic boundaries
4. LLM Classification Chain reads each chunk and identifies Q&A pairs, returning structured JSON:
   - Question text
   - Answer options (if MCQ)
   - Correct answer
   - Question type
   - Topic tag
5. Extracted Q&A pairs are stored in SQLite with `document_id` reference
6. Document chunks are embedded via sentence-transformers and stored in ChromaDB
7. User sees a confirmation: *"Found X questions from [filename]"*

#### Phase 2 — Quiz Session *(triggered when user starts quiz)*

1. User selects a previously uploaded document from dropdown
2. App loads Q&A pairs from SQLite for that `document_id`
3. Gradio renders questions one-by-one (or all at once — configurable)
4. For MCQ: radio buttons with shuffled options; for T/F: toggle; for short answer: text input
5. On submit: answers compared against stored correct answers
6. Score calculated and displayed with per-question feedback (correct/incorrect + correct answer shown)
7. Session score saved to SQLite with timestamp and document reference

---

## 6. Feature Requirements

| Feature | Description | Priority |
|---|---|---|
| File Upload | Accept PDF or DOCX files up to 50MB via Gradio upload component | P0 |
| Document Parser | Extract full text from PDF (PyMuPDF) and DOCX (python-docx) preserving layout hints | P0 |
| Q&A Extraction | LLM chain identifies and structures Q&A pairs from raw text with no hallucination | P0 |
| Question Types | Classify MCQ, True/False, Fill-in-the-blank, Short Answer | P0 |
| Vector Indexing | Embed document chunks in ChromaDB with `document_id` metadata | P1 |
| RAG Retrieval | Use vector search to verify/ground extracted answers against source text | P1 |
| Quiz UI | Gradio interface renders questions with appropriate input controls per type | P0 |
| Answer Shuffling | MCQ answer options shuffled each quiz session to prevent memorization by position | P1 |
| Quiz Scoring | Calculate % score, show per-question results with correct answer reveal | P0 |
| Score History | Store and display past scores per document with date/time stamp | P1 |
| Document Library | Dropdown list of all previously uploaded documents to re-quiz | P1 |
| Confidence Flag | LLM flags low-confidence extractions for manual review | P2 |
| Export Results | Export quiz session results as CSV or PDF summary report | P2 |
| Retry Mode | Allow user to re-take quiz showing only previously wrong questions | P2 |

---

## 7. LLM Extraction Strategy

### 7.1 Classification Prompt Design

The extraction LLM chain uses a strict structured output prompt to prevent hallucination. The prompt instructs the model to:

- Only extract content that is **explicitly present** in the provided text
- Return a JSON array of question objects — no preamble, no commentary
- Mark a confidence score per question (0.0 to 1.0)
- Flag any question where the answer cannot be definitively determined from the text

### 7.2 Output Schema *(per question)*

```json
{
  "id": 1,
  "type": "mcq",
  "question": "What is the capital of the Philippines?",
  "options": ["Cebu", "Manila", "Davao", "Quezon City"],
  "correct_answer": "Manila",
  "topic": "Geography",
  "confidence": 0.97
}
```

Supported `type` values: `mcq` | `true_false` | `fill_in_the_blank` | `short_answer`

### 7.3 RAG Grounding

After extraction, a secondary RAG step retrieves the most semantically similar chunks from ChromaDB and uses them to verify that extracted answers are grounded in the document. Questions where the retrieved context contradicts the extracted answer are flagged for review.

---

## 8. User Interface Flow

### 8.1 Gradio Tabs

| Tab | Purpose |
|---|---|
| Upload & Process | File upload, processing status log, question count confirmation |
| Take Quiz | Document selector, quiz interface, submit button, score results panel |
| Score History | Table of past sessions (document, score %, date, time taken) |
| Document Library | List of uploaded documents with question count and re-process option |

### 8.2 Quiz Rendering Rules

| Question Type | Gradio Component | Notes |
|---|---|---|
| MCQ | `gr.Radio` | Options A/B/C/D shuffled on load |
| True/False | `gr.Radio` | Fixed options: `["True", "False"]` |
| Fill-in-the-blank | `gr.Textbox` | Placeholder hint shown |
| Short Answer | `gr.Textbox` (multiline) | LLM used for semantic scoring |

**Navigation:** Previous / Next buttons + question counter (e.g., `3 of 20`)

**Submit:** Disabled until all questions answered; confirm dialog before final submit

---

## 9. Project Structure

```
quizdoc-ai/
├── app.py                  # Gradio app entrypoint
├── ingestion/
│   ├── parser.py           # PDF + DOCX text extraction
│   ├── chunker.py          # LangChain text splitter
│   └── extractor.py        # LLM Q&A classification chain
├── rag/
│   ├── embedder.py         # sentence-transformers + ChromaDB
│   └── retriever.py        # RAG grounding verification
├── quiz/
│   ├── session.py          # Quiz state management
│   └── scorer.py           # Score calculation + short answer eval
├── db/
│   ├── models.py           # SQLAlchemy models
│   └── crud.py             # DB read/write operations
├── ui/
│   └── components.py       # Gradio UI components
├── .env.example
├── requirements.txt
└── README.md
```

---

## 10. Feasibility Assessment

| Item | Detail |
|---|---|
| Overall Verdict | ✅ Fully Doable — all components are mature, open-source, and well-documented |
| Biggest Risk | Q&A extraction accuracy from poorly formatted PDFs (scanned/image-based PDFs will fail) |
| Mitigation | Add OCR fallback via `pytesseract` for scanned documents (v1.1 scope) |
| LLM Choice | Local (Ollama + Mistral 7B) is sufficient for extraction; OpenAI GPT-4o improves accuracy on ambiguous formats |
| Estimated LoC | ~800–1,200 lines of Python across all modules |
| Dev Estimate | Solo developer: 2–3 weeks for full v1 MVP |

---

## 11. Milestones & Phases

| Phase | Scope |
|---|---|
| Phase 0 — Setup | Project scaffold, dependencies, .env config, SQLite schema, Gradio skeleton |
| Phase 1 — Ingestion | PDF/DOCX parser, LangChain chunker, LLM extraction chain with JSON output |
| Phase 2 — RAG | ChromaDB embedding, retriever, grounding verification step |
| Phase 3 — Quiz UI | Gradio quiz renderer per question type, session state management |
| Phase 4 — Scoring | Score engine, results display, SQLite session logging, score history tab |
| Phase 5 — Polish | Error handling, progress bars, confidence flags, export CSV, README, demo |

---

## 12. Open Questions

- Should short answer scoring be keyword-match (deterministic) or LLM-based (semantic)? LLM is better for quality but slower.
- Should the app support multiple documents in a single quiz session (combined exam mode)?
- What is the maximum number of questions expected per document? (Affects chunking strategy)
- Should Gradio be run locally only, or should it support Hugging Face Spaces deployment?
- Is there a need for an admin review step to validate extracted Q&A pairs before quizzes go live?

---

## 13. Key Python Dependencies

```
gradio>=4.0
langchain>=0.2
langchain-community
chromadb
sentence-transformers
PyMuPDF
python-docx
sqlalchemy
ollama
openai
python-dotenv
pydantic>=2.0
```

---

*— End of Document —*
