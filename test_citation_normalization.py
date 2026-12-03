import json
from unittest.mock import patch

from backend.agents import verifier_agent as verifier

original_claim = (
    "Melanoma risk increases with ultraviolet exposure. [FAC_3]"
)

def fake_ollama(system_prompt, user_prompt, output_schema=None):
    if output_schema is None:
        return json.dumps({
            "supported_claims": [
                "Melanoma risk increases with ultraviolet exposure."
            ],
            "unsupported_or_problematic_claims": [],
            "missing_information": [],
            "confidence": "HIGH",
            "recommended_action": "PASS",
        })

    raise AssertionError("Unexpected relevance-check call.")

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
