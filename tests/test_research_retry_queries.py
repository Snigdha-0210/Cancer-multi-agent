
import json
import sys
from pathlib import Path
from unittest.mock import patch

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents import research_agent


NORMAL_QUESTION = (
    "What are the established risk factors for melanoma?"
)

RETRY_QUESTION = """Original question: What are the established risk factors for melanoma?

The previous answer failed verification.

Unsupported claims:
- The answer did not adequately explain age-related differences.

Missing information:
- Clarify the relationship between age and melanoma risk.
"""

FDA_QUESTION = (
    "What is the latest FDA-approved treatment for melanoma in 2026?"
)


def run_test(question):
    search_calls = []
    llm_prompts = []

    # Return one harmless search result for every search.
    # This prevents the broader fallback from being triggered
    # unless we explicitly configure it to do so.
    def fake_search(query, max_results=5):
        search_calls.append({
            "query": query,
            "max_results": max_results,
        })

        return [{
            "title": "Mock authoritative source",
            "url": f"https://example.org/source-{len(search_calls)}",
            "snippet": "Mock research evidence for testing.",
            "full_content": "Mock research evidence for testing.",
        }]

    # Return valid structured JSON from the mocked local model.
    def fake_ollama(prompt):
        llm_prompts.append(prompt)

        return json.dumps({
            "summary": "Mock research summary.",
            "claims": [],
            "uncertainties": [
                "Mock evidence is not clinical evidence."
            ],
            "currentness": "UNKNOWN",
        })

    # Prevent webpage extraction and external requests.
    def fake_extract(url, attempts=3):
        return {
            "success": False,
            "content": "",
            "html": "",
        }

    # Prevent actual claim verification.
    def fake_claim_verification(claim, sources):
        return True, "Mock verification only."

    with (
        patch.object(research_agent, "search_web", side_effect=fake_search),
        patch.object(research_agent, "ask_ollama", side_effect=fake_ollama),
        patch.object(
            research_agent,
            "extract_webpage_with_retry",
            side_effect=fake_extract,
        ),
        patch.object(
            research_agent,
            "verify_claim_support",
            side_effect=fake_claim_verification,
        ),
    ):
        result = research_agent.research_question(question)

    return result, search_calls, llm_prompts


def check(condition, message):
    if not condition:
        raise AssertionError(message)

    print(f"PASS: {message}")


def main():
    print("=" * 65)
    print("RESEARCH RETRY QUERY TESTS")
    print("=" * 65)

    # --------------------------------------------------
    # TEST 1: Normal question
    # --------------------------------------------------

    _, normal_calls, normal_prompts = run_test(NORMAL_QUESTION)

    check(
        len(normal_calls) >= 4,
        "Normal question performs authoritative searches",
    )

    check(
        all(
            NORMAL_QUESTION in call["query"]
            for call in normal_calls
        ),
        "Normal searches use the original question",
    )

    check(
        len(normal_prompts) == 1
        and NORMAL_QUESTION in normal_prompts[0],
        "Normal question reaches the research LLM",
    )

    # --------------------------------------------------
    # TEST 2: Retry question
    # --------------------------------------------------

    _, retry_calls, retry_prompts = run_test(RETRY_QUESTION)

    original_question = (
        "What are the established risk factors for melanoma?"
    )

    check(
        len(retry_calls) >= 4,
        "Retry question performs authoritative searches",
    )

    check(
        all(
            original_question in call["query"]
            for call in retry_calls
        ),
        "Retry searches use the extracted original question",
    )

    check(
        all(
            "Unsupported claims" not in call["query"]
            and "Missing information" not in call["query"]
            for call in retry_calls
        ),
        "Verifier feedback is excluded from search queries",
    )

    check(
        len(retry_prompts) == 1
        and RETRY_QUESTION in retry_prompts[0],
        "Complete retry feedback reaches the research LLM",
    )

    # --------------------------------------------------
    # TEST 3: FDA approval question
    # --------------------------------------------------

    _, fda_calls, fda_prompts = run_test(FDA_QUESTION)

    check(
        any(
            "site:fda.gov/drugs/resources-information-approved-drugs"
            in call["query"]
            for call in fda_calls
        ),
        "Dedicated FDA approval search remains enabled",
    )

    check(
        any(
            "site:cancer.gov" in call["query"]
            for call in fda_calls
        ),
        "NCI authoritative search remains enabled",
    )

    check(
        len(fda_prompts) == 1
        and FDA_QUESTION in fda_prompts[0],
        "FDA question reaches the research LLM",
    )

    print()
    print("=" * 65)
    print("ALL RESEARCH QUERY TESTS PASSED")
    print("=" * 65)


if __name__ == "__main__":
    main()
