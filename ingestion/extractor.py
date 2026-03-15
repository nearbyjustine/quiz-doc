import json
import re
from typing import Optional

from langchain_core.prompts import PromptTemplate
from pydantic import BaseModel, field_validator

from llm_factory import get_llm
from .chunker import chunk_text

# ── Prompt ────────────────────────────────────────────────────────────────────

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
    llm = get_llm()
    chain = _EXTRACTION_PROMPT | llm
    last_error: Exception | None = None

    for attempt in range(retries + 1):
        try:
            result = chain.invoke({"text": chunk})
            raw = _raw_to_str(result)
            raw_list = _parse_json(raw)
            if not isinstance(raw_list, list):
                raise ValueError("LLM did not return a JSON array.")
            validated: list[dict] = []
            for item in raw_list:
                try:
                    validated.append(QuestionSchema(**item).model_dump())
                except Exception:
                    pass   # skip individual malformed questions
            return validated
        except Exception as exc:
            last_error = exc
            if attempt < retries:
                continue

    raise RuntimeError(
        f"Extraction failed after {retries + 1} attempt(s): {last_error}"
    )


def extract_questions(text: str) -> list[dict]:
    """Extract all Q&A pairs from a full document by chunking and deduplicating.

    Failed chunks are skipped; the rest are merged and re-indexed.
    """
    chunks = chunk_text(text)
    all_questions: list[dict] = []
    seen: set[str] = set()

    for chunk in chunks:
        try:
            questions = extract_questions_from_chunk(chunk)
        except RuntimeError:
            continue   # skip failed chunks; don't abort the whole document

        for q in questions:
            key = q["question"].strip().lower()
            if key not in seen:
                seen.add(key)
                all_questions.append(q)

    # Re-assign sequential IDs after deduplication
    for idx, q in enumerate(all_questions, start=1):
        q["id"] = idx

    return all_questions
