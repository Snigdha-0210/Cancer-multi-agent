import json
import backend.graph.verification_node as v


def mock_pass(**kwargs):
    return json.dumps({
        "verdict": "PASS",
        "confidence": "HIGH",
        "recommended_action": "NONE",
        "supported_claims": [
            "UV exposure increases melanoma risk."
        ],
        "unsupported_or_problematic_claims": [],
        "missing_information": [],
    })


def run_test(name, citation_flag, mock_response, expected_status):
    v.verify_answer = lambda **kwargs: mock_response
    v.validate_final_answer_citations = lambda **kwargs: {
        "passed": True,
        "failures": [],
    }

    state = {
        "question": "What are melanoma risk factors?",
        "proposed_answer": (
            "Melanoma risk factors include UV exposure."
        ),
        "faculty_evidence": "Faculty PDF evidence.",
        "faculty_retrieved_chunks": [
            {
                "document": "test.pdf",
                "page_start": 1,
                "page_end": 2,
                "text": "UV exposure increases melanoma risk.",
            }
        ],
        "faculty_citation_validation_passed": citation_flag,
        "errors": [],
    }

    result = v.verification_node(state)
    actual_status = result["verification_status"]

    print(f"\nTEST: {name}")
    print(f"EXPECTED: {expected_status}")
    print(f"ACTUAL:   {actual_status}")

    assert actual_status == expected_status, (
        f"{name} failed: expected {expected_status}, "
        f"got {actual_status}"
    )

    print("RESULT: PASSED")


run_test(
    "Reject PASS when faculty citation validation fails",
    False,
    mock_pass(),
    "FAIL",
)

run_test(
    "Accept PASS when faculty citation validation succeeds",
    True,
    mock_pass(),
    "PASS",
)

run_test(
    "Malformed verifier response fails closed",
    True,
    "NOT VALID JSON",
    "UNKNOWN",
)

print("\nALL CITATION GATE TESTS PASSED")