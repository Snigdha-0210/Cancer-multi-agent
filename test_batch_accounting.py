import json
from unittest.mock import patch

from backend.agents import verifier_agent as verifier


CLAIM_A = "Melanoma risk increases with ultraviolet exposure."


def fake_ollama(system_prompt, user_prompt, output_schema=None):
    if not isinstance(output_schema, dict):
        raise AssertionError("Unexpected Ollama call without output schema.")

    properties = output_schema.get("properties", {})

    # Individual claim-classification call
    if "classification" in properties:
        if "TEST 1" in user_prompt:
            classification = "SUPPORTED"
        elif "TEST 2" in user_prompt:
            classification = "UNCERTAIN"
        elif "TEST 3" in user_prompt:
            classification = "INVALID_CLASSIFICATION"
        else:
            raise AssertionError("Unknown classification test case.")

        return json.dumps({
            "classification": classification,
            "reason": "Controlled test classification."
        })

    # Independent missing-information check
    if "missing_information" in properties:
        return json.dumps({
            "missing_information": []
        })

    raise AssertionError("Unexpected verifier schema.")


def run_test(
    name,
    marker,
    expected_supported,
    expected_unsupported,
    expected_action,
):
    with patch.object(verifier, "ask_ollama", side_effect=fake_ollama):
        raw_result = verifier.verify_answer(
            question=marker,
            proposed_answer=CLAIM_A,
            evidence="Controlled test evidence.",
        )

    result = json.loads(raw_result)

    assert result.get("supported_claims", []) == expected_supported, (
        f"{name}: unexpected supported claims: "
        f"{result.get('supported_claims')}"
    )

    assert result.get("unsupported_or_problematic_claims", []) == expected_unsupported, (
        f"{name}: unexpected unsupported claims: "
        f"{result.get('unsupported_or_problematic_claims')}"
    )

    assert result.get("recommended_action") == expected_action, (
        f"{name}: unexpected action: {result.get('recommended_action')}"
    )

    print(f"PASS: {name}")


run_test(
    "Supported claim is accepted",
    "TEST 1",
    [CLAIM_A],
    [],
    "PASS",
)

run_test(
    "Uncertain claim fails closed and requests research",
    "TEST 2",
    [],
    [CLAIM_A],
    "RESEARCH",
)

run_test(
    "Invalid classification fails closed",
    "TEST 3",
    [],
    ["The proposed answer could not be fully verified."],
    "RESEARCH",
)

print("\nAll three batch-accounting tests passed.")
