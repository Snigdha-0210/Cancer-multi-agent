
import json
import sys
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.agents import research_agent


FDA_PAGE = (
    "BREAST_APPROVAL_MARKER\n"
    "Mock breast cancer approval information.\n"
    + (" " * 10000)
    + "\nNSCLC_APPROVAL_MARKER\n"
    "Mock non-small cell lung cancer approval information.\n"
    + (" " * 10000)
    + "\nCOLON_APPROVAL_MARKER\n"
    "Mock colon cancer approval information.\n"
    + (" " * 10000)
    + "\nRECTAL_APPROVAL_MARKER\n"
    "Mock rectal cancer approval information.\n"
    + (" " * 10000)
    + "\nMELANOMA_APPROVAL_MARKER\n"
    "Mock melanoma approval information.\n"
)


def run_case(question, include_fda_search_result=False):
    captured_prompts = []

    def fake_search(query, max_results=5):
        if include_fda_search_result:
            return [
                {
                    "title": "FDA Oncology Approval Notifications",
                    "url": (
                        "https://www.fda.gov/drugs/resources-information-approved-drugs/"
                        "oncology-cancerhematologic-malignancies-approval-notifications"
                    ),
                    "snippet": "FDA oncology approval notifications.",
                }
            ]
        return []

    def fake_extract(url, attempts=3):
        print("\nTEST EXTRACTION CALLED")
        print("URL:", url)
        print("Content length:", len(FDA_PAGE))
        return {
            "success": True,
            "content": FDA_PAGE,
            "html": "<html>Mock FDA notification page</html>",
        }

    def fake_ollama(prompt):
        captured_prompts.append(prompt)

        return json.dumps({
            "summary": "Synthetic test summary.",
            "claims": [],
            "uncertainties": [
                "Synthetic test evidence only."
            ],
            "currentness": "UNKNOWN",
        })

    with (
        patch.object(
            research_agent,
            "search_web",
            side_effect=fake_search,
        ),
        patch.object(
            research_agent,
            "extract_webpage_with_retry",
            side_effect=fake_extract,
        ),
        patch.object(
            research_agent,
            "ask_ollama",
            side_effect=fake_ollama,
        ),
    ):
        research_agent.research_question(question)

    if not captured_prompts:
        raise RuntimeError(
            "Research LLM was not called. "
            "Could not inspect FDA evidence."
        )

    return captured_prompts[0]


def test_individual_fda_announcement_filtering():
    print()
    print("=" * 70)
    print("INDIVIDUAL FDA ANNOUNCEMENT FILTER TESTS")
    print("=" * 70)

    cases = [
        {
            "name": "Relevant Tudriqev melanoma announcement",
            "question": "What FDA approvals exist for melanoma?",
            "result": {
                "title": "FDA grants accelerated approval to Tudriqev",
                "url": (
                    "https://www.fda.gov/drugs/resources-information-approved-drugs/"
                    "fda-grants-accelerated-approval-vusolimogene-oderparepvec-wtpg-combination-nivolumab-melanoma"
                ),
                "snippet": "Approval for eligible patients with melanoma.",
            },
            "expected": True,
        },
        {
            "name": "Unrelated iberdomide myeloma announcement",
            "question": "What FDA approvals exist for melanoma?",
            "result": {
                "title": "FDA approves iberdomide combination for multiple myeloma",
                "url": (
                    "https://www.fda.gov/drugs/resources-information-approved-drugs/"
                    "fda-grants-approval-iberdomide-multiple-myeloma"
                ),
                "snippet": "Multiple myeloma approval.",
            },
            "expected": False,
        },
        {
            "name": "Unrelated dordaviprone glioma announcement",
            "question": "What FDA approvals exist for melanoma?",
            "result": {
                "title": "FDA approves dordaviprone for diffuse midline glioma",
                "url": (
                    "https://www.fda.gov/drugs/resources-information-approved-drugs/"
                    "fda-grants-approval-dordaviprone-diffuse-midline-glioma"
                ),
                "snippet": "Diffuse midline glioma approval.",
            },
            "expected": False,
        },
        {
            "name": "General FDA approval page is preserved",
            "question": "What FDA approvals exist for melanoma?",
            "result": {
                "title": "FDA oncology approval information",
                "url": "https://www.fda.gov/drugs/oncology-approval-information",
                "snippet": "General FDA oncology information.",
            },
            "expected": True,
        },
        {
            "name": "Unknown cancer type is not filtered",
            "question": "What FDA approvals exist for pancreatic cancer?",
            "result": {
                "title": "FDA approval announcement",
                "url": (
                    "https://www.fda.gov/drugs/resources-information-approved-drugs/"
                    "fda-grants-approval-example"
                ),
                "snippet": "Approval announcement.",
            },
            "expected": True,
        },
    ]

    failures = []
    
    for case in cases:
        actual = research_agent.is_relevant_fda_approval_announcement(
            case["result"],
            case["question"],
        )

        if actual == case["expected"]:
            print(f"PASS: {case['name']}")
        else:
            print(
                f"FAIL: {case['name']} "
                f"(expected {case['expected']}, got {actual})"
            )
            failures.append(case["name"])

    if failures:
        raise AssertionError(
            "Individual FDA announcement filtering failed: "
            + ", ".join(failures)
        )

    print("ALL INDIVIDUAL FDA ANNOUNCEMENT TESTS PASSED")
def run_announcement_integration_case(
    question,
    initial_results,
    broader_results=None,
):
    captured_prompts = []
    search_queries = []

    def fake_search(query, max_results=5):
        search_queries.append(query)

        if query.strip() == question.strip():
            return broader_results or []

        if "site:fda.gov" in query:
            return initial_results

        return []

    def fake_extract(url, attempts=3):
        return {
            "success": True,
            "content": f"Synthetic readable content for {url}",
            "html": "",
        }

    def fake_ollama(prompt):
        captured_prompts.append(prompt)

        return json.dumps({
            "summary": "Synthetic integration test.",
            "claims": [],
            "uncertainties": [
                "Synthetic test evidence only."
            ],
            "currentness": "UNKNOWN",
        })

    with (
        patch.object(
            research_agent,
            "search_web",
            side_effect=fake_search,
        ),
        patch.object(
            research_agent,
            "extract_webpage_with_retry",
            side_effect=fake_extract,
        ),
        patch.object(
            research_agent,
            "ask_ollama",
            side_effect=fake_ollama,
        ),
    ):
        research_agent.research_question(question)

    if not captured_prompts:
        raise RuntimeError(
            "Research LLM was not called during integration test."
        )

    return captured_prompts[0], search_queries
def test_fda_announcement_integration():
    question = (
        "What FDA approvals exist for melanoma?"
    )

    relevant = {
        "title": "FDA grants accelerated approval for Tudriqev in melanoma",
        "url": (
            "https://www.fda.gov/drugs/resources-information-approved-drugs/"
            "fda-grants-accelerated-approval-tudriqev-melanoma"
        ),
        "snippet": "Tudriqev approval for melanoma.",
        "full_content": "RELEVANT_TUDRIQEV_EVIDENCE",
    }

    unrelated_myeloma = {
        "title": "FDA grants approval for iberdomide in multiple myeloma",
        "url": (
            "https://www.fda.gov/drugs/resources-information-approved-drugs/"
            "fda-grants-approval-iberdomide-myeloma-multiple-myeloma"
        ),
        "snippet": "UNRELATED_MYeloma_SEARCH_RESULT",
        "full_content": "UNRELATED_MYeloma_EVIDENCE",
    }

    unrelated_glioma = {
        "title": "FDA grants approval for dordaviprone in glioma",
        "url": (
            "https://www.fda.gov/drugs/resources-information-approved-drugs/"
            "fda-grants-approval-dordaviprone-glioma"
        ),
        "snippet": "UNRELATED_GLIOMA_SEARCH_RESULT",
        "full_content": "UNRELATED_GLIOMA_EVIDENCE",
    }

    general_result_1 = {
        "title": "General cancer research information",
        "url": "https://example.org/cancer-research",
        "snippet": "General cancer research information.",
        "full_content": "GENERAL_RESEARCH_EVIDENCE_1",
    }

    general_result_2 = {
        "title": "General oncology information",
        "url": "https://example.org/oncology",
        "snippet": "General oncology information.",
        "full_content": "GENERAL_RESEARCH_EVIDENCE_2",
    }

    print()
    print("=" * 70)
    print("FDA ANNOUNCEMENT INTEGRATION TESTS")
    print("=" * 70)

    # Test 1: Individual announcements returned by initial searches.
    initial_results = [
        relevant,
        unrelated_myeloma,
        unrelated_glioma,
        general_result_1,
        general_result_2,
    ]

    initial_prompt, initial_queries = (
        run_announcement_integration_case(
            question,
            initial_results,
        )
    )

    if "RELEVANT_TUDRIQEV_EVIDENCE" in initial_prompt:
        print("PASS: Initial search retained relevant FDA evidence.")
    else:
        raise AssertionError(
            "Initial search omitted relevant FDA evidence."
        )

    if "UNRELATED_MYeloma_EVIDENCE" not in initial_prompt:
        print("PASS: Initial search excluded unrelated myeloma evidence.")
    else:
        raise AssertionError(
            "Initial search included unrelated myeloma evidence."
        )

    if "UNRELATED_GLIOMA_EVIDENCE" not in initial_prompt:
        print("PASS: Initial search excluded unrelated glioma evidence.")
    else:
        raise AssertionError(
            "Initial search included unrelated glioma evidence."
        )

    if question.strip() not in initial_queries:
        print("PASS: Initial search did not need broader fallback.")
    else:
        raise AssertionError(
            "Broader fallback unexpectedly ran in initial-search test."
        )

    # Test 2: Individual announcements returned by broader fallback.
    broader_results = [
        relevant,
        unrelated_myeloma,
        unrelated_glioma,
        general_result_1,
        general_result_2,
    ]

    fallback_prompt, fallback_queries = (
        run_announcement_integration_case(
            question,
            initial_results=[],
            broader_results=broader_results,
        )
    )

    if question.strip() in fallback_queries:
        print("PASS: Broader fallback search was exercised.")
    else:
        raise AssertionError(
            "Broader fallback search was not exercised."
        )

    if "RELEVANT_TUDRIQEV_EVIDENCE" in fallback_prompt:
        print("PASS: Broader fallback retained relevant FDA evidence.")
    else:
        raise AssertionError(
            "Broader fallback omitted relevant FDA evidence."
        )

    if "UNRELATED_MYeloma_EVIDENCE" not in fallback_prompt:
        print("PASS: Broader fallback excluded unrelated myeloma evidence.")
    else:
        raise AssertionError(
            "Broader fallback included unrelated myeloma evidence."
        )

    if "UNRELATED_GLIOMA_EVIDENCE" not in fallback_prompt:
        print("PASS: Broader fallback excluded unrelated glioma evidence.")
    else:
        raise AssertionError(
            "Broader fallback included unrelated glioma evidence."
        )

    print("ALL FDA ANNOUNCEMENT INTEGRATION TESTS PASSED")
def main():
    print("=" * 70)
    print("FDA DISEASE-SPECIFIC FILTERING TESTS")
    print("=" * 70)

    failures = []
    test_individual_fda_announcement_filtering()
    test_fda_announcement_integration()
    cases = [
        {
            "name": "NSCLC question",
            "question": "What FDA approvals exist for NSCLC?",
            "expected": "NSCLC_APPROVAL_MARKER",
            "unrelated": "BREAST_APPROVAL_MARKER",
        },
        {
            "name": "Colon cancer question",
            "question": "What FDA approvals exist for colon cancer?",
            "expected": "COLON_APPROVAL_MARKER",
            "unrelated": "BREAST_APPROVAL_MARKER",
        },
        {
            "name": "Rectal cancer question",
            "question": "What FDA approvals exist for rectal cancer?",
            "expected": "RECTAL_APPROVAL_MARKER",
            "unrelated": "BREAST_APPROVAL_MARKER",
        },
        {
            "name": "Melanoma question",
            "question": "What FDA approvals exist for melanoma?",
            "expected": "MELANOMA_APPROVAL_MARKER",
            "unrelated": "BREAST_APPROVAL_MARKER",
        },
    ]

    for case in cases:
        print()
        print("-" * 70)
        print(case["name"])
        print("-" * 70)

        prompt = run_case(case["question"])

        relevant_found = case["expected"] in prompt
        unrelated_excluded = case["unrelated"] not in prompt

        if relevant_found:
            print("PASS: Relevant disease section was included.")
        else:
            print("FAIL: Relevant disease section was missing.")
            failures.append(
                f"{case['name']}: relevant section missing"
            )

        if unrelated_excluded:
            print("PASS: Unrelated breast section was excluded.")
        else:
            print("FAIL: Unrelated breast section was included.")
            failures.append(
                f"{case['name']}: unrelated section included"
            )

    # ---------------------------------------------------------
    # Path 3A regression: FDA URL already exists in search results
    # ---------------------------------------------------------
    print()
    print("-" * 70)
    print("Path 3A bypass regression test")
    print("-" * 70)

    prompt = run_case(
        "What FDA approvals exist for NSCLC?",
        include_fda_search_result=True,
    )

    if "NSCLC_APPROVAL_MARKER" in prompt:
        print("PASS: Path 3A included the relevant NSCLC section.")
    else:
        print("FAIL: Path 3A missed the NSCLC section.")
        failures.append("Path 3A: relevant NSCLC section missing")

    if "BREAST_APPROVAL_MARKER" not in prompt:
        print("PASS: Path 3A excluded unrelated breast content.")
    else:
        print("FAIL: Path 3A included unrelated breast content.")
        failures.append("Path 3A: unrelated breast section included")

    print()
    print("=" * 70)

    if failures:
        print(f"FAILED CHECKS: {len(failures)}")

        for failure in failures:
            print(f"- {failure}")

        raise SystemExit(1)

    print("ALL FDA DISEASE FILTERING TESTS PASSED")


if __name__ == "__main__":
    main()
