

import json

from backend.agents import verifier_agent as verifier

# Use Qwen only for this test.
# The production model configuration remains unchanged.
verifier.MODEL_NAME = "qwen3:8b"

question = "What are the risk factors for melanoma?"

answer = """
- People with lighter skin, hair, and eyes have an increased risk of melanoma.
- People who tend to sunburn have an increased risk of melanoma.
- Having many moles is a risk factor for melanoma.
- Exposure to ultraviolet (UV) light increases melanoma risk.
- A history of other skin cancers is a melanoma risk factor.
- A weakened or suppressed immune system is a melanoma risk factor.
- Certain rare inherited conditions can increase melanoma risk.
"""

evidence = """
SOURCE: NCCN Guidelines for Patients - Melanoma
PUBLICATION: 2026
LOCATION: Page 13
SOURCE CATEGORY: FACULTY KNOWLEDGE

The source identifies the following melanoma risk factors:

- Lighter skin, hair, and eyes.
- A tendency to sunburn.
- Having many moles.
- Exposure to ultraviolet (UV) light.
- Previous skin cancers.
- Weakened or suppressed immune systems.
- Rare inherited conditions.

Use only the evidence supplied above.
Do not use outside medical knowledge to classify the claims.
"""

print("=" * 70)
print("QWEN3:8B - MELANOMA RISK FACTOR VERIFICATION")
print("=" * 70)

print("\nMODEL:", verifier.MODEL_NAME)

try:
    result = verifier.verify_answer(
        question=question,
        proposed_answer=answer,
        evidence=evidence,
    )

    if isinstance(result, str):
        try:
            result = json.loads(result)
        except json.JSONDecodeError:
            print("\nRAW RESULT:")
            print(result)
            raise SystemExit

    print("\n========== FINAL VERIFICATION RESULT ==========")
    print(json.dumps(result, indent=2))

    supported = result.get("supported_claims", [])
    unsupported = result.get("unsupported_or_problematic_claims", [])

    print("\n========== TEST SUMMARY ==========")
    print("Supported claims:", len(supported))
    print("Unsupported/problematic claims:", len(unsupported))
    print("Final verdict:", result.get("verdict"))
    print("Confidence:", result.get("confidence"))
    print("Recommended action:", result.get("recommended_action"))

except Exception as error:
    print("\nTEST ERROR:", repr(error))

print("\nMELANOMA RISK FACTOR TEST FINISHED.")

