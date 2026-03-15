import os
import shutil
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

import gradio as gr
from sqlalchemy.orm import sessionmaker

from db.models import init_db
from db import crud
from ingestion import parser, extractor
from rag import embedder
from quiz.session import build_quiz_state, QuizState
from quiz.scorer import calculate_score
from ui.components import format_feedback_html

# ── Bootstrap ─────────────────────────────────────────────────────────────────

DB_PATH = os.getenv("DB_PATH", "./quizdoc.db")
UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", "./uploads"))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

engine = init_db(DB_PATH)
SessionLocal = sessionmaker(bind=engine)

# ── Helpers ───────────────────────────────────────────────────────────────────


def _db_session():
    return SessionLocal()


def _doc_choices(db) -> list[str]:
    docs = crud.list_documents(db)
    return [
        f"{d.id}: {d.filename} ({d.question_count} questions)"
        for d in docs
        if d.status == "ready"
    ]


def _empty_question_render():
    """Return a consistent 7-tuple of gr.update() for an empty/uninitialised quiz."""
    return (
        "",                                   # question_text Markdown
        "",                                   # question_counter Markdown
        gr.update(visible=False, value=None), # radio_input
        gr.update(visible=False, value=""),   # text_input
        gr.update(interactive=False),         # prev_btn
        gr.update(interactive=False),         # next_btn
        gr.update(interactive=False),         # submit_btn
    )


def _render_question(state: QuizState):
    """Return a 7-tuple of values/gr.update() for the current question."""
    q = state.current_question
    if q is None:
        return _empty_question_render()

    counter = f"**Question {state.current_index + 1} of {state.total}**"

    if q.type in ("mcq", "true_false"):
        opts = state.shuffled_options.get(q.id, [])
        radio_upd = gr.update(
            choices=opts,
            value=state.answers.get(q.id),
            visible=True,
            interactive=not state.submitted,
        )
        text_upd = gr.update(visible=False, value="")
    else:
        placeholder = (
            "Fill in the blank..."
            if q.type == "fill_in_the_blank"
            else "Write your answer here..."
        )
        radio_upd = gr.update(visible=False, value=None)
        text_upd = gr.update(
            value=state.answers.get(q.id, ""),
            placeholder=placeholder,
            visible=True,
            interactive=not state.submitted,
        )

    prev_upd = gr.update(interactive=state.current_index > 0)
    next_upd = gr.update(interactive=state.current_index < state.total - 1)
    submit_upd = gr.update(interactive=state.all_answered and not state.submitted)

    return (q.question_text, counter, radio_upd, text_upd, prev_upd, next_upd, submit_upd)


# ── Tab 1: Upload & Process ───────────────────────────────────────────────────


def process_upload(file):
    """Generator — streams status messages while processing the uploaded file."""
    if file is None:
        yield "No file selected.", gr.update()
        return

    db = _db_session()
    try:
        file_path = file.name
        filename = Path(file_path).name

        file_hash = parser.compute_sha256(file_path)

        # Duplicate check — if previously processed with 0 questions, delete and retry
        existing = crud.get_document_by_hash(db, file_hash)
        if existing:
            if existing.question_count and existing.question_count > 0:
                yield (
                    f"'{existing.filename}' was already processed "
                    f"({existing.question_count} questions found). "
                    "Select it in the Take Quiz tab.",
                    gr.update(choices=_doc_choices(db)),
                )
                return
            # Previously yielded 0 questions — delete stale record and reprocess
            embedder.delete_document_embeddings(existing.id)
            crud.delete_document(db, existing.id)
            yield f"Re-processing '{existing.filename}' (previous attempt found 0 questions)…", gr.update()

        # Persist file
        dest = UPLOAD_DIR / filename
        shutil.copy2(file_path, dest)

        doc = crud.create_document(db, filename=filename, file_hash=file_hash)

        yield f"[1/4] Uploaded '{filename}'. Extracting text…", gr.update()

        try:
            raw_text = parser.extract_text(str(dest))
        except Exception as exc:
            crud.update_document_status(db, doc.id, "extraction_failed")
            yield f"Text extraction failed: {exc}", gr.update()
            return

        yield (
            f"[2/4] Extracted {len(raw_text):,} characters. Running LLM extraction…",
            gr.update(),
        )

        try:
            questions = extractor.extract_questions(raw_text)
        except Exception as exc:
            crud.update_document_status(db, doc.id, "extraction_failed")
            yield f"LLM extraction failed: {exc}", gr.update()
            return

        if not questions:
            crud.update_document_status(db, doc.id, "extraction_failed")
            yield (
                "No questions were found in the document. "
                "Check that the file contains explicit Q&A content.",
                gr.update(),
            )
            return

        yield f"[3/4] Found {len(questions)} questions. Embedding document…", gr.update()

        crud.bulk_insert_questions(db, doc.id, questions)
        crud.update_document_status(db, doc.id, "ready", question_count=len(questions))

        try:
            embedder.embed_document(doc.id, raw_text)
        except Exception:
            pass  # RAG embedding is non-critical; quiz still works without it

        yield (
            f"[4/4] Done! Extracted {len(questions)} questions from '{filename}'. "
            "Go to the Take Quiz tab to start.",
            gr.update(choices=_doc_choices(db)),
        )
    finally:
        db.close()


# ── Tab 2: Take Quiz ──────────────────────────────────────────────────────────


def refresh_doc_dropdown():
    db = _db_session()
    try:
        return gr.update(choices=_doc_choices(db))
    finally:
        db.close()


def load_quiz(doc_choice: str):
    """Load questions for the selected document and initialise quiz state."""
    no_state = (None,) + _empty_question_render()
    if not doc_choice:
        return no_state

    doc_id = int(doc_choice.split(":")[0])
    db = _db_session()
    try:
        questions = crud.get_questions_for_document(db, doc_id)
        if not questions:
            return no_state

        db_session = crud.create_quiz_session(db, doc_id, len(questions))
        state = build_quiz_state(questions, session_db_id=db_session.id)
        return (state,) + _render_question(state)
    finally:
        db.close()


def navigate(state: QuizState | None, direction: str):
    if state is None:
        return (None,) + _empty_question_render()
    if direction == "next":
        state.go_next()
    else:
        state.go_prev()
    return (state,) + _render_question(state)


def record_radio_answer(value: str | None, state: QuizState | None):
    if state and state.current_question and value is not None:
        state.record_answer(state.current_question.id, value)
    can_submit = bool(state and state.all_answered and not state.submitted)
    return state, gr.update(interactive=can_submit)


def record_text_answer(value: str, state: QuizState | None):
    if state and state.current_question and value:
        state.record_answer(state.current_question.id, value)
    can_submit = bool(state and state.all_answered and not state.submitted)
    return state, gr.update(interactive=can_submit)


def submit_quiz(state: QuizState | None):
    if state is None or not state.all_answered:
        return state, "Please answer all questions before submitting.", ""

    state.submitted = True
    report = calculate_score(state.questions, state.answers, state.shuffled_options)

    db = _db_session()
    try:
        crud.complete_quiz_session(
            db,
            state.session_db_id,
            score_pct=report["score_pct"],
            answers={str(k): v for k, v in state.answers.items()},
        )
    finally:
        db.close()

    summary = (
        f"Score: {report['score_pct']}%  "
        f"({report['correct_count']} / {report['total']} correct)"
    )
    return state, summary, format_feedback_html(report["results"])


# ── Tab 3: Score History ──────────────────────────────────────────────────────


def load_score_history():
    db = _db_session()
    try:
        sessions = crud.list_quiz_sessions(db)
        rows = []
        for s in sessions:
            doc = crud.get_document(db, s.document_id)
            doc_name = doc.filename if doc else "Unknown"
            started = s.started_at.strftime("%Y-%m-%d %H:%M") if s.started_at else ""
            completed = s.completed_at.strftime("%Y-%m-%d %H:%M") if s.completed_at else ""
            rows.append(
                [doc_name, f"{s.score_pct:.1f}%", str(s.total_questions), started, completed]
            )
        return rows
    finally:
        db.close()


# ── Tab 4: Document Library ───────────────────────────────────────────────────


def load_document_library():
    db = _db_session()
    try:
        docs = crud.list_documents(db)
        rows = []
        for d in docs:
            ts = d.upload_ts.strftime("%Y-%m-%d %H:%M") if d.upload_ts else ""
            rows.append([str(d.id), d.filename, str(d.question_count), d.status, ts])
        return rows
    finally:
        db.close()


def delete_document_action(doc_id_str: str):
    if not doc_id_str or not doc_id_str.strip().isdigit():
        return "Please enter a valid numeric document ID.", load_document_library(), gr.update()
    doc_id = int(doc_id_str.strip())
    db = _db_session()
    try:
        doc = crud.get_document(db, doc_id)
        if not doc:
            return (
                f"Document ID {doc_id} not found.",
                load_document_library(),
                gr.update(),
            )
        name = doc.filename
        crud.delete_document(db, doc_id)
        embedder.delete_document_embeddings(doc_id)
        return (
            f"Deleted '{name}'.",
            load_document_library(),
            gr.update(choices=_doc_choices(db)),
        )
    finally:
        db.close()


# ── Gradio UI ─────────────────────────────────────────────────────────────────

with gr.Blocks(title="QuizDoc AI", theme=gr.themes.Soft()) as demo:
    gr.Markdown(
        "# QuizDoc AI\n"
        "Upload a PDF or DOCX containing pre-authored questions and take an interactive quiz."
    )

    with gr.Tabs():

        # ── Tab 1: Upload & Process ───────────────────────────────────────────
        with gr.TabItem("Upload & Process"):
            gr.Markdown("### Step 1 — Upload your document")
            file_input = gr.File(
                label="Select a PDF or DOCX file",
                file_types=[".pdf", ".docx"],
            )
            upload_btn = gr.Button("Process Document", variant="primary")
            upload_status = gr.Textbox(
                label="Processing log",
                interactive=False,
                lines=4,
                placeholder="Status messages will appear here…",
            )

        # ── Tab 2: Take Quiz ──────────────────────────────────────────────────
        with gr.TabItem("Take Quiz"):
            quiz_state = gr.State(None)
            doc_dropdown = gr.Dropdown(
                label="Select a document",
                choices=[],
                interactive=True,
            )
            start_btn = gr.Button("Start Quiz", variant="primary")

            question_counter = gr.Markdown("")
            question_text = gr.Markdown("")

            # MCQ / True-False input
            radio_input = gr.Radio(
                choices=[],
                label="Select your answer:",
                visible=False,
                interactive=True,
            )
            # Fill-in-the-blank / Short answer input
            text_input = gr.Textbox(
                label="Your answer:",
                visible=False,
                interactive=True,
                lines=3,
            )

            with gr.Row():
                prev_btn = gr.Button("← Previous", interactive=False)
                next_btn = gr.Button("Next →", interactive=False)

            submit_btn = gr.Button("Submit Quiz", variant="primary", interactive=False)
            score_summary = gr.Textbox(
                label="Result",
                interactive=False,
                placeholder="Your score will appear here after submission.",
            )
            feedback_output = gr.HTML("")

        # ── Tab 3: Score History ──────────────────────────────────────────────
        with gr.TabItem("Score History"):
            refresh_history_btn = gr.Button("Refresh")
            history_table = gr.Dataframe(
                headers=["Document", "Score %", "Questions", "Started", "Completed"],
                datatype=["str", "str", "str", "str", "str"],
                interactive=False,
            )

        # ── Tab 4: Document Library ───────────────────────────────────────────
        with gr.TabItem("Document Library"):
            refresh_lib_btn = gr.Button("Refresh")
            lib_table = gr.Dataframe(
                headers=["ID", "Filename", "Questions", "Status", "Uploaded"],
                datatype=["str", "str", "str", "str", "str"],
                interactive=False,
            )
            with gr.Row():
                delete_id_input = gr.Textbox(
                    label="Document ID to delete",
                    placeholder="e.g. 3",
                    scale=1,
                )
                delete_btn = gr.Button("Delete Document", variant="stop", scale=1)
            delete_status = gr.Textbox(label="Status", interactive=False)

    # ── Shared output list for quiz navigation ────────────────────────────────
    _QUIZ_OUTPUTS = [
        quiz_state,
        question_text,
        question_counter,
        radio_input,
        text_input,
        prev_btn,
        next_btn,
        submit_btn,
    ]

    # ── Event wiring ──────────────────────────────────────────────────────────

    # Upload
    upload_btn.click(
        fn=process_upload,
        inputs=[file_input],
        outputs=[upload_status, doc_dropdown],
    )

    # Populate dropdown on app load
    demo.load(fn=refresh_doc_dropdown, outputs=[doc_dropdown])

    # Start quiz
    start_btn.click(
        fn=load_quiz,
        inputs=[doc_dropdown],
        outputs=_QUIZ_OUTPUTS,
    )

    # Navigation
    prev_btn.click(
        fn=lambda s: navigate(s, "prev"),
        inputs=[quiz_state],
        outputs=_QUIZ_OUTPUTS,
    )
    next_btn.click(
        fn=lambda s: navigate(s, "next"),
        inputs=[quiz_state],
        outputs=_QUIZ_OUTPUTS,
    )

    # Answer recording
    radio_input.change(
        fn=record_radio_answer,
        inputs=[radio_input, quiz_state],
        outputs=[quiz_state, submit_btn],
    )
    text_input.change(
        fn=record_text_answer,
        inputs=[text_input, quiz_state],
        outputs=[quiz_state, submit_btn],
    )

    # Submit
    submit_btn.click(
        fn=submit_quiz,
        inputs=[quiz_state],
        outputs=[quiz_state, score_summary, feedback_output],
    )

    # Score history
    refresh_history_btn.click(fn=load_score_history, outputs=[history_table])
    demo.load(fn=load_score_history, outputs=[history_table])

    # Document library
    refresh_lib_btn.click(fn=load_document_library, outputs=[lib_table])
    demo.load(fn=load_document_library, outputs=[lib_table])
    delete_btn.click(
        fn=delete_document_action,
        inputs=[delete_id_input],
        outputs=[delete_status, lib_table, doc_dropdown],
    )


if __name__ == "__main__":
    demo.launch(server_name="0.0.0.0", server_port=7860, share=False)
