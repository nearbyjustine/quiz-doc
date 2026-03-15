import datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, relationship


class Base(DeclarativeBase):
    pass


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, autoincrement=True)
    filename = Column(String(255), nullable=False)
    file_hash = Column(String(64), unique=True, nullable=False)  # SHA-256
    upload_ts = Column(DateTime, default=datetime.datetime.utcnow)
    question_count = Column(Integer, default=0)
    # pending | processing | ready | extraction_failed
    status = Column(String(30), default="pending")

    questions = relationship("Question", back_populates="document", cascade="all, delete-orphan")
    sessions = relationship("QuizSession", back_populates="document", cascade="all, delete-orphan")


class Question(Base):
    __tablename__ = "questions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    # mcq | true_false | fill_in_the_blank | short_answer
    type = Column(String(30), nullable=False)
    question_text = Column(Text, nullable=False)
    options_json = Column(Text, nullable=True)   # JSON array string for MCQ options
    correct_answer = Column(Text, nullable=False)
    topic = Column(String(100), nullable=True)
    confidence = Column(Float, default=1.0)
    flagged_for_review = Column(Boolean, default=False)

    document = relationship("Document", back_populates="questions")


class QuizSession(Base):
    __tablename__ = "quiz_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    document_id = Column(Integer, ForeignKey("documents.id"), nullable=False)
    started_at = Column(DateTime, default=datetime.datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    score_pct = Column(Float, nullable=True)
    answers_json = Column(Text, nullable=True)   # JSON: {question_id: user_answer}
    total_questions = Column(Integer, default=0)

    document = relationship("Document", back_populates="sessions")


def get_engine(db_path: str):
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _set_wal_mode(dbapi_conn, _):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def init_db(db_path: str):
    """Create all tables if they don't exist and return the engine."""
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    return engine
