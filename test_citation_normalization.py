import json
from unittest.mock import patch

from backend.agents import verifier_agent as verifier

original_claim = (
    "Melanoma risk increases with ultraviolet exposure. [FAC_3]"
)


def fake_ollama(system_prompt, user_prompt, output_schema=None):
    if not isinstance(output_schema, dict):
        raise AssertionError("Unexpected Ollama call without output schema.")

    properties = output_schema.get("properties", {})

    if "classification" in properties:
        return json.dumps({
            "classification": "SUPPORTED",
            "reason": "Controlled evidence supports the claim."
        })

    if "missing_information" in properties:
        return json.dumps({
            "missing_information": []
        })

    raise AssertionError("Unexpected verifier schema.")


with patch.object(verifier, "ask_ollama", side_effect=fake_ollama):
    raw_result = verifier.verify_answer(
        question="Test citation normalization",
        proposed_answer=original_claim,
        evidence="Controlled test evidence.",
    )

result = json.loads(raw_result)

supported = result.get("supported_claims", [])
unsupported = result.get("unsupported_or_problematic_claims", [])

assert supported == [original_claim], (
    f"Expected original cited claim to be supported, got: {supported}"
)

assert unsupported == [], (
    f"Expected no unsupported claims, got: {unsupported}"
)

print("\nPASS: Citation marker was ignored during matching.")
print("PASS: Original citation was preserved.")
print("PASS: No unsupported claim was created.")
