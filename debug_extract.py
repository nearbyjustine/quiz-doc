"""
Debug script — run this to see exactly what is extracted from a PDF
and what the LLM produces at each stage.

Usage:
    python debug_extract.py path/to/your.pdf
"""
import sys
import json

from dotenv import load_dotenv
load_dotenv()

if len(sys.argv) < 2:
    print("Usage: python debug_extract.py <path-to-pdf>")
    sys.exit(1)

pdf_path = sys.argv[1]

# ── Step 1: raw text extraction ───────────────────────────────────────────────
from ingestion.parser import extract_text
print("=" * 60)
print("STEP 1 — RAW TEXT EXTRACTION")
print("=" * 60)
text = extract_text(pdf_path)
print(f"Total characters extracted: {len(text)}")
print("\n--- First 3000 characters ---")
print(text[:3000])
print("\n--- Last 1000 characters ---")
print(text[-1000:])

# ── Step 2: chunking ──────────────────────────────────────────────────────────
from ingestion.chunker import chunk_text
chunks = chunk_text(text)
print("\n" + "=" * 60)
print(f"STEP 2 — CHUNKING ({len(chunks)} chunks)")
print("=" * 60)
for i, c in enumerate(chunks):
    print(f"\n--- Chunk {i+1} ({len(c)} chars) ---")
    print(c[:500])

# ── Step 3: single-pass LLM extraction on first chunk ────────────────────────
from llm_factory import get_llm
from langchain_core.prompts import PromptTemplate

_EXTRACTION_PROMPT = PromptTemplate(
    input_variables=["text"],
    template="""You are a Q&A extraction assistant. Extract question-and-answer pairs.
Return a JSON array. Each object: {{"id":1,"type":"short_answer","question":"...","options":null,"correct_answer":"...","topic":null,"confidence":0.9}}
If none found, return [].
TEXT: {text}
JSON:""",
)

llm = get_llm()
print("\n" + "=" * 60)
print("STEP 3 — LLM SINGLE-PASS (first chunk only)")
print("=" * 60)
chain = _EXTRACTION_PROMPT | llm
result = chain.invoke({"text": chunks[0]})
raw = result.content if hasattr(result, "content") else str(result)
print("LLM raw output:")
print(raw)
try:
    import re
    cleaned = re.sub(r"```(?:json)?\s*", "", raw).strip().rstrip("`").strip()
    parsed = json.loads(cleaned)
    print(f"\nParsed JSON ({len(parsed)} items):")
    print(json.dumps(parsed, indent=2)[:2000])
except Exception as e:
    print(f"\nJSON parse FAILED: {e}")

# ── Step 4: full two-pass extraction ─────────────────────────────────────────
from ingestion.extractor import _extract_questions_two_pass
print("\n" + "=" * 60)
print("STEP 4 — FULL TWO-PASS EXTRACTION")
print("=" * 60)
questions = _extract_questions_two_pass(text)
print(f"Questions found: {len(questions)}")
for q in questions[:10]:
    print(f"  Q{q['id']}: {q['question'][:80]} => {q['correct_answer'][:40]}")
