import json
import random
from dataclasses import dataclass, field

from db.models import Question


@dataclass
class QuizState:
    questions: list[Question]
    # question_id → shuffled option list (mcq/true_false only)
    shuffled_options: dict[int, list[str]]
    # question_id → user's answer string
    answers: dict[int, str]
    current_index: int = 0
    session_db_id: int | None = None
    submitted: bool = False

    # ── Read-only helpers ──────────────────────────────────────────────────────

    @property
    def total(self) -> int:
        return len(self.questions)

    @property
    def current_question(self) -> Question | None:
        if 0 <= self.current_index < self.total:
            return self.questions[self.current_index]
        return None

    @property
    def all_answered(self) -> bool:
        return len(self.answers) == self.total

    # ── Mutations ──────────────────────────────────────────────────────────────

    def record_answer(self, question_id: int, answer: str):
        self.answers[question_id] = answer

    def go_next(self):
        if self.current_index < self.total - 1:
            self.current_index += 1

    def go_prev(self):
        if self.current_index > 0:
            self.current_index -= 1


def build_quiz_state(
    questions: list[Question],
    session_db_id: int | None = None,
) -> QuizState:
    """Build a QuizState from ORM Question objects, shuffling MCQ options."""
    shuffled_options: dict[int, list[str]] = {}
    for q in questions:
        if q.type == "mcq" and q.options_json:
            opts: list[str] = json.loads(q.options_json)
            random.shuffle(opts)
            shuffled_options[q.id] = opts
        elif q.type == "true_false":
            shuffled_options[q.id] = ["True", "False"]

    return QuizState(
        questions=questions,
        shuffled_options=shuffled_options,
        answers={},
        current_index=0,
        session_db_id=session_db_id,
    )
