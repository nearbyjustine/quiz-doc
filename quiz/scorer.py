from functools import lru_cache

from db.models import Question


def score_answer(question: Question, user_answer: str) -> bool:
    """Return True if user_answer is correct for the given question."""
    if not user_answer:
        return False
    if question.type == "short_answer":
        return _semantic_score(question.question_text, question.correct_answer, user_answer)
    return user_answer.strip().lower() == question.correct_answer.strip().lower()


@lru_cache(maxsize=512)
def _semantic_score(question_text: str, correct_answer: str, user_answer: str) -> bool:
    """Use the LLM to decide if user_answer is semantically equivalent to correct_answer.

    Result is cached to avoid redundant LLM calls during a session.
    """
    from langchain_core.prompts import PromptTemplate
    from llm_factory import get_llm

    prompt = PromptTemplate(
        input_variables=["question", "correct", "user"],
        template="""You are a strict answer evaluator.

Question: {question}
Correct answer: {correct}
Student answer: {user}

Does the student's answer convey the same meaning as the correct answer?
Reply with ONLY the word "true" or "false".""",
    )
    llm = get_llm()
    chain = prompt | llm
    result = chain.invoke(
        {"question": question_text, "correct": correct_answer, "user": user_answer}
    )
    raw = result.content if hasattr(result, "content") else str(result)
    return raw.strip().lower().startswith("true")


def calculate_score(
    questions: list[Question],
    answers: dict[int, str],
    shuffled_options: dict[int, list[str]],
) -> dict:
    """Compute a full scoring report for a completed quiz session."""
    results = []
    correct_count = 0

    for q in questions:
        user_answer = answers.get(q.id, "")
        is_correct = score_answer(q, user_answer)
        if is_correct:
            correct_count += 1
        results.append(
            {
                "question_id": q.id,
                "question_text": q.question_text,
                "user_answer": user_answer,
                "correct_answer": q.correct_answer,
                "is_correct": is_correct,
                "type": q.type,
            }
        )

    score_pct = round(correct_count / len(questions) * 100, 1) if questions else 0.0
    return {
        "score_pct": score_pct,
        "correct_count": correct_count,
        "total": len(questions),
        "results": results,
    }
