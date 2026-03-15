import datetime
import json

from sqlalchemy.orm import Session

from db.models import Document, Question, QuizSession


# ── Document ──────────────────────────────────────────────────────────────────

def get_document_by_hash(session: Session, file_hash: str) -> Document | None:
    return session.query(Document).filter(Document.file_hash == file_hash).first()


def create_document(session: Session, filename: str, file_hash: str) -> Document:
    doc = Document(filename=filename, file_hash=file_hash, status="processing")
    session.add(doc)
    session.commit()
    session.refresh(doc)
    return doc


def update_document_status(
    session: Session,
    document_id: int,
    status: str,
    question_count: int | None = None,
):
    doc = session.query(Document).filter(Document.id == document_id).first()
    if doc:
        doc.status = status
        if question_count is not None:
            doc.question_count = question_count
        session.commit()


def list_documents(session: Session) -> list[Document]:
    return session.query(Document).order_by(Document.upload_ts.desc()).all()


def get_document(session: Session, document_id: int) -> Document | None:
    return session.query(Document).filter(Document.id == document_id).first()


def delete_document(session: Session, document_id: int):
    doc = session.query(Document).filter(Document.id == document_id).first()
    if doc:
        session.delete(doc)
        session.commit()


# ── Question ──────────────────────────────────────────────────────────────────

def bulk_insert_questions(session: Session, document_id: int, questions: list[dict]):
    objs = []
    for q in questions:
        options = json.dumps(q["options"]) if q.get("options") else None
        confidence = float(q.get("confidence", 1.0))
        objs.append(
            Question(
                document_id=document_id,
                type=q["type"],
                question_text=q["question"],
                options_json=options,
                correct_answer=str(q["correct_answer"]),
                topic=q.get("topic"),
                confidence=confidence,
                flagged_for_review=confidence < float(
                    __import__("os").getenv("MIN_CONFIDENCE", "0.7")
                ),
            )
        )
    session.bulk_save_objects(objs)
    session.commit()


def get_questions_for_document(session: Session, document_id: int) -> list[Question]:
    return (
        session.query(Question)
        .filter(Question.document_id == document_id)
        .all()
    )


# ── QuizSession ───────────────────────────────────────────────────────────────

def create_quiz_session(session: Session, document_id: int, total_questions: int) -> QuizSession:
    qs = QuizSession(document_id=document_id, total_questions=total_questions)
    session.add(qs)
    session.commit()
    session.refresh(qs)
    return qs


def complete_quiz_session(
    session: Session,
    session_id: int,
    score_pct: float,
    answers: dict,
):
    qs = session.query(QuizSession).filter(QuizSession.id == session_id).first()
    if qs:
        qs.completed_at = datetime.datetime.utcnow()
        qs.score_pct = score_pct
        qs.answers_json = json.dumps(answers)
        session.commit()


def list_quiz_sessions(session: Session) -> list[QuizSession]:
    return (
        session.query(QuizSession)
        .filter(QuizSession.completed_at.isnot(None))
        .order_by(QuizSession.completed_at.desc())
        .all()
    )
