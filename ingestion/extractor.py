import json
import re
from typing import Optional

from langchain_core.prompts import PromptTemplate
from pydantic import BaseModel, field_validator

from llm_factory import get_llm, reset_llm_cache
from .chunker import chunk_text

# Errors that indicate the model itself is unavailable (not a parsing problem).
_MODEL_ERRORS = (404, 402, 429, 500, 503)

# ── Prompts ───────────────────────────────────────────────────────────────────

_EXTRACTION_PROMPT = PromptTemplate(
    input_variables=["text"],
    template="""You are a strict Q&A extraction assistant. Your ONLY job is to find and \
extract question-and-answer pairs that are EXPLICITLY present in the provided text.

RULES (enforce strictly):
- ONLY extract Q&A pairs that are explicitly written in the text.
- Do NOT invent, rephrase, or infer questions.
- Return a JSON array of question objects. No preamble, no commentary, no markdown fences.
- If no questions are found, return an empty JSON array: []
- Each object must follow this exact schema:
  {{
    "id": <integer starting from 1>,
    "type": "<mcq|true_false|fill_in_the_blank|short_answer>",
    "question": "<exact question text from document>",
    "options": ["<option 1>", "<option 2>", ...] or null,
    "correct_answer": "<exact correct answer>",
    "topic": "<topic tag or null>",
    "confidence": <float 0.0 to 1.0>
  }}
- "options" must be a list for mcq, null for all other types.
- "confidence" reflects how certain you are the extraction is accurate. Use < 0.7 for ambiguous cases.

TEXT TO EXTRACT FROM:
{text}

JSON ARRAY OUTPUT:""",
)

# Used in two-pass extraction when questions and answers are in separate sections.

_QUESTION_ONLY_PROMPT = PromptTemplate(
    input_variables=["text"],
    template="""Extract all exam/quiz questions from this text. Answers may be in a separate section — do NOT guess them.

Return a JSON array. Each object:
{{
  "number": <question number as integer, e.g. 1, 2, 3>,
  "type": "<mcq|true_false|fill_in_the_blank|short_answer>",
  "question": "<exact question text>",
  "options": ["<option A>", "<option B>", ...] or null,
  "topic": "<topic tag or null>"
}}

If no questions are found, return [].

TEXT:
{text}

JSON ARRAY:""",
)

_ANSWER_SHEET_PROMPT = PromptTemplate(
    input_variables=["text"],
    template="""This text may contain an answer key or answer sheet.

Extract every answer and map it to its question number. Return a JSON array. Each object:
{{
  "number": <question number as integer>,
  "answer": "<answer text>"
}}

If no answer key or answer sheet is present, return [].

TEXT:
{text}

JSON ARRAY:""",
)


# ── Pydantic schema ───────────────────────────────────────────────────────────

class QuestionSchema(BaseModel):
    id: int
    type: str
    question: str
    options: Optional[list[str]] = None
    correct_answer: str
    topic: Optional[str] = None
    confidence: float = 1.0

    @field_validator("type")
    @classmethod
    def validate_type(cls, v: str) -> str:
        allowed = {"mcq", "true_false", "fill_in_the_blank", "short_answer"}
        if v not in allowed:
            raise ValueError(f"Invalid question type {v!r}. Must be one of {allowed}.")
        return v

    @field_validator("confidence")
    @classmethod
    def clamp_confidence(cls, v: float) -> float:
        return max(0.0, min(1.0, float(v)))


# ── Internal helpers ──────────────────────────────────────────────────────────

def _raw_to_str(result) -> str:
    """Normalise LLM output to a plain string."""
    return result.content if hasattr(result, "content") else str(result)


def _parse_json(raw: str) -> list[dict]:
    """Strip markdown fences if present, then parse JSON."""
    cleaned = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`").strip()
    return json.loads(cleaned)


# ── Public API ────────────────────────────────────────────────────────────────

def extract_questions_from_chunk(chunk: str, retries: int = 2) -> list[dict]:
    """Run the extraction chain on a single text chunk.

    Returns a list of validated question dicts.
    Raises RuntimeError if all attempts fail.
    """
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        llm = get_llm()
        chain = _EXTRACTION_PROMPT | llm
        print(f"  [extractor] attempt {attempt + 1}/{retries + 1} ({len(chunk)} chars)...", flush=True)
        try:
            result = chain.invoke({"text": chunk})
            raw = _raw_to_str(result)
            print(f"  [extractor] raw response ({len(raw)} chars): {raw[:300]!r}", flush=True)
            raw_list = _parse_json(raw)
            if not isinstance(raw_list, list):
                raise ValueError("LLM did not return a JSON array.")
            validated: list[dict] = []
            for item in raw_list:
                try:
                    validated.append(QuestionSchema(**item).model_dump())
                except Exception as ve:
                    print(f"  [extractor] skipped malformed item: {ve}", flush=True)
            print(f"  [extractor] -> {len(validated)} questions from chunk", flush=True)
            return validated
        except Exception as exc:
            last_error = exc
            print(f"  [extractor] ERROR attempt {attempt + 1}: {exc}", flush=True)
            # If it's a model-level error (not a JSON/parse problem), evict the
            # cached model so get_llm() re-probes the fallback list next call.
            err_str = str(exc)
            if any(f"'{code}'" in err_str or f'"code": {code}' in err_str or f'code: {code}' in err_str
                   for code in _MODEL_ERRORS):
                reset_llm_cache()
            if attempt < retries:
                continue

    raise RuntimeError(
        f"Extraction failed after {retries + 1} attempt(s): {last_error}"
    )


def _extract_questions_two_pass(text: str) -> list[dict]:
    """Fallback extraction for documents where questions and answer sheet are in separate sections.

    Pass 1 — collect numbered questions (without answers).
    Pass 2 — collect answer key entries (question_number -> answer).
    Final   — match by question number and build validated QuestionSchema objects.
    """
    chunks = chunk_text(text)
    llm = get_llm()
    print(f"[extractor] two-pass fallback: {len(chunks)} chunks", flush=True)

    # Pass 1: extract questions
    q_chain = _QUESTION_ONLY_PROMPT | llm
    raw_questions: dict[int, dict] = {}

    for i, chunk in enumerate(chunks):
        print(f"[extractor] pass-1 chunk {i + 1}/{len(chunks)}...", flush=True)
        try:
            result = q_chain.invoke({"text": chunk})
            raw = _raw_to_str(result)
            print(f"[extractor] pass-1 response: {raw[:200]!r}", flush=True)
            items = _parse_json(raw)
            if not isinstance(items, list):
                continue
            for item in items:
                num = item.get("number")
                if isinstance(num, int) and num not in raw_questions:
                    raw_questions[num] = item
            print(f"[extractor] pass-1 total so far: {len(raw_questions)} questions", flush=True)
        except Exception as exc:
            print(f"[extractor] pass-1 chunk {i + 1} ERROR: {exc}", flush=True)
            continue

    print(f"[extractor] pass-1 done: {len(raw_questions)} questions collected", flush=True)
    if not raw_questions:
        return []

    # Pass 2: extract answers
    a_chain = _ANSWER_SHEET_PROMPT | llm
    answers: dict[int, str] = {}

    for i, chunk in enumerate(chunks):
        print(f"[extractor] pass-2 chunk {i + 1}/{len(chunks)}...", flush=True)
        try:
            result = a_chain.invoke({"text": chunk})
            raw = _raw_to_str(result)
            print(f"[extractor] pass-2 response: {raw[:200]!r}", flush=True)
            items = _parse_json(raw)
            if not isinstance(items, list):
                continue
            for item in items:
                num = item.get("number")
                ans = str(item.get("answer", "")).strip()
                if isinstance(num, int) and ans and num not in answers:
                    answers[num] = ans
            print(f"[extractor] pass-2 total so far: {len(answers)} answers", flush=True)
        except Exception as exc:
            print(f"[extractor] pass-2 chunk {i + 1} ERROR: {exc}", flush=True)
            continue

    print(f"[extractor] pass-2 done: {len(answers)} answers collected", flush=True)

    # Merge: only keep questions that have a matched answer
    all_questions: list[dict] = []
    for num in sorted(raw_questions.keys()):
        q = raw_questions[num]
        correct_answer = answers.get(num, "")
        if not correct_answer:
            continue
        try:
            validated = QuestionSchema(
                id=num,
                type=q.get("type", "short_answer"),
                question=q.get("question", ""),
                options=q.get("options"),
                correct_answer=correct_answer,
                topic=q.get("topic"),
                confidence=0.9,
            ).model_dump()
            all_questions.append(validated)
        except Exception:
            continue

    for idx, q in enumerate(all_questions, start=1):
        q["id"] = idx

    return all_questions


def extract_questions(text: str) -> list[dict]:
    """Extract all Q&A pairs from a full document by chunking and deduplicating.

    Falls back to two-pass extraction when questions and the answer sheet are
    in separate sections of the document (0 results from the first pass).

    Failed chunks are skipped; the rest are merged and re-indexed.
    """
    chunks = chunk_text(text)
    print(f"[extractor] single-pass: {len(chunks)} chunks", flush=True)
    all_questions: list[dict] = []
    seen: set[str] = set()

    for i, chunk in enumerate(chunks):
        print(f"[extractor] single-pass chunk {i + 1}/{len(chunks)}...", flush=True)
        try:
            questions = extract_questions_from_chunk(chunk)
        except RuntimeError as exc:
            print(f"[extractor] chunk {i + 1} failed, skipping: {exc}", flush=True)
            continue

        for q in questions:
            key = q["question"].strip().lower()
            if key not in seen:
                seen.add(key)
                all_questions.append(q)

    print(f"[extractor] single-pass done: {len(all_questions)} unique questions", flush=True)

    # Re-assign sequential IDs after deduplication
    for idx, q in enumerate(all_questions, start=1):
        q["id"] = idx

    # Fallback: document has questions in one section and answers in another
    if not all_questions:
        print("[extractor] 0 from single-pass — trying two-pass fallback...", flush=True)
        all_questions = _extract_questions_two_pass(text)

    print(f"[extractor] final question count: {len(all_questions)}", flush=True)
    return all_questions
