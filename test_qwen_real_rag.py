
import json

from backend.rag.rag_agent import retrieve_evidence
from backend.agents import verifier_agent as verifier


# ------------------------------------------------------------
# TEST CONFIGURATION
# ------------------------------------------------------------

# Change the model only inside this test process.
# Production verifier_agent.py remains unchanged.
verifier.MODEL_NAME = "qwen3:8b"

QUESTION = "What are the risk factors for melanoma?"

PROPOSED_ANSWER = """
People with lighter skin, hair, and eyes have an increased risk of melanoma.

Exposure to ultraviolet (UV) light increases melanoma risk.

Eating sugar is a proven major risk factor for melanoma.
"""


# ------------------------------------------------------------
# STEP 1: RETRIEVE REAL FACULTY EVIDENCE
# ------------------------------------------------------------

print("\n" + "=" * 70)
print("RETRIEVING REAL FACULTY RAG EVIDENCE")
print("=" * 70)

chunks = retrieve_evidence(
    QUESTION,
    top_k=10,
)

if not chunks:
    raise RuntimeError("No evidence was retrieved from the knowledge base.")

print(f"\nRetrieved passages: {len(chunks)}")

for chunk in chunks:
    print("\n" + "-" * 60)
    print("Rank:", chunk.get("rank"))
    print("Score:", round(chunk.get("score", 0), 4))
    print("Document:", chunk.get("document"))
    print("Pages:", chunk.get("page_start"), "-", chunk.get("page_end"))
    print("Title:", chunk.get("title"))
    print("Section:", chunk.get("section"))
    print("Text:")
    print(chunk.get("text", "")[:1200])


# ------------------------------------------------------------
# STEP 2: BUILD EVIDENCE LIKE THE PRODUCTION WORKFLOW
# ------------------------------------------------------------

chunks_text = []

for i, chunk in enumerate(chunks, 1):

    doc = chunk.get("document", "Unknown")
    page_start = chunk.get("page_start", "?")
    page_end = chunk.get("page_end", "?")
    text = chunk.get("text", "").strip()

    chunks_text.append(
        f"[Source {i}: {doc} "
        f"(Pages {page_start}-{page_end})]\n{text}"
    )

evidence = (
    "=== ORIGINAL FACULTY PDF EVIDENCE ===\n"
    + "\n\n".join(chunks_text)
)

print("\n" + "=" * 70)
print("EVIDENCE PREPARED FOR VERIFICATION")
print("=" * 70)
print("Evidence characters:", len(evidence))


# ------------------------------------------------------------
# STEP 3: VERIFY USING QWEN 3:8B
# ------------------------------------------------------------

print("\n" + "=" * 70)
print("VERIFYING ANSWER USING QWEN 3:8B")
print("=" * 70)

result = verifier.verify_answer(
    question=QUESTION,
    proposed_answer=PROPOSED_ANSWER,
    evidence=evidence,
)

# ------------------------------------------------------------
# STEP 4: DISPLAY FINAL RESULT
# ------------------------------------------------------------

try:
    parsed = json.loads(result)
except (json.JSONDecodeError, TypeError):
    print("\nVerifier returned an invalid JSON result:")
    print(result)
    raise

print("\n" + "=" * 70)
print("FINAL REAL-RAG VERIFICATION RESULT")
print("=" * 70)

print(json.dumps(parsed, indent=2))

print("\n" + "=" * 70)
print("TEST SUMMARY")
print("=" * 70)

print("Model:", verifier.MODEL_NAME)
print("Retrieved passages:", len(chunks))
print("Verdict:", parsed.get("verdict"))
print("Confidence:", parsed.get("confidence"))
print("Supported:", len(parsed.get("supported_claims", [])))
print(
    "Unsupported:",
    len(parsed.get("unsupported_or_problematic_claims", []))
)
print("Missing:", len(parsed.get("missing_information", [])))
print("Recommended action:", parsed.get("recommended_action"))
