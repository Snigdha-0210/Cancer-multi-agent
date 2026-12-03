import json
from unittest.mock import patch

from backend.agents import verifier_agent as verifier


CLAIM_A = "Melanoma risk increases with ultraviolet exposure."
CLAIM_B = "People with lighter skin have a higher risk of melanoma."
CLAIM_C = "A history of melanoma increases future risk."


def fake_ollama(system_prompt, user_prompt, output_schema=None):
    # Main claim-verification call
    if output_schema is None:
        if "CLAIMS TO VERIFY:" in user_prompt:
            if "TEST 1" in user_prompt:
                response = {
                    "supported_claims": [
                        CLAIM_A,
                        "An unrelated model-generated claim."
                    ],
                    "unsupported_or_problematic_claims": [],
                    "missing_information": [],
                    "confidence": "HIGH",
                    "recommended_action": "PASS",
                }

            elif "TEST 2" in user_prompt:
                response = {
                    "supported_claims": [],
                    "unsupported_or_problematic_claims": [],
                    "missing_information": [],
                    "confidence": "HIGH",
                    "recommended_action": "PASS",
                }

            elif "TEST 3" in user_prompt:
                response = {
                    "supported_claims": [CLAIM_A],
                    "unsupported_or_problematic_claims": [CLAIM_A],
                    "missing_information": [],
                    "confidence": "HIGH",
                    "recommended_action": "PASS",
                }

            else:
                raise AssertionError("Unknown test case.")

            return json.dumps(response)

    # No omissions should reach the relevance stage.
    raise AssertionError("Unexpected Ollama relevance call.")


def run_test(name, marker, answer, expected_supported, expected_unsupported):
    with patch.object(verifier, "ask_ollama", side_effect=fake_ollama):
        raw_result = verifier.verify_answer(
            question=marker,
            proposed_answer=answer,
            evidence="Controlled test evidence.",
        )

    result = json.loads(raw_result)

    actual_supported = result.get("supported_claims", [])
    actual_unsupported = result.get("unsupported_or_problematic_claims", [])

    assert actual_supported == expected_supported, (
        f"{name}: supported mismatch: {actual_supported}"
    )
    assert actual_unsupported == expected_unsupported, (
        f"{name}: unsupported mismatch: {actual_unsupported}"
    )

    print(f"PASS: {name}")


run_test(
    "Exact supported claim; unrelated output ignored",
    "TEST 1",
    CLAIM_A,
    [CLAIM_A],
    [],
)

run_test(
    "Omitted claim fails closed",
    "TEST 2",
    CLAIM_A,
    [],
    [CLAIM_A],
)

run_test(
    "Conflicting classification fails closed",
    "TEST 3",
    CLAIM_A,
    [],
    [CLAIM_A],
)

print("\nAll three batch-accounting tests passed.")
