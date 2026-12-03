import json

from backend.agents.verifier_agent import verify_answer

question = (
    "What was the FDA-approved treatment for melanoma "
    "described in the supplied 2026 evidence?"
)

proposed_answer = """
On August 6, 2026, the FDA granted accelerated approval
to vusolimogene oderparepvec-wtpg (Tudriqev) in combination
with nivolumab for adults with unresectable advanced
cutaneous melanoma whose disease progressed on a
PD-1-blocking-antibody-based regimen.

The approval was based on objective response rate and
duration of response. Continued approval may depend on
confirmation of clinical benefit in confirmatory trials.
"""

evidence = """
Source: FDA

Title: FDA grants accelerated approval to
vusolimogene oderparepvec-wtpg in combination with nivolumab
for melanoma

Publication date: August 6, 2026

The FDA granted accelerated approval to
vusolimogene oderparepvec-wtpg (Tudriqev) in combination
with nivolumab for adult patients with unresectable
advanced cutaneous melanoma who experienced disease
progression on a PD-1-blocking-antibody-based regimen.

The approval was based on objective response rate and
duration of response. Continued approval may depend on
verification of clinical benefit in confirmatory trials.
"""

print("=" * 70)
print("POSITIVE VERIFICATION TEST")
print("=" * 70)

raw_result = verify_answer(
    question=question,
    proposed_answer=proposed_answer,
    evidence=evidence,
)

print("\nFINAL VERIFICATION RESULT:")
print(raw_result)

result = json.loads(raw_result)

print("\n========== TEST SUMMARY ==========")
print("Verdict:", result.get("verdict"))
print("Confidence:", result.get("confidence"))
print("Recommended action:", result.get("recommended_action"))
print("Supported claims:", len(result.get("supported_claims", [])))
print(
    "Unsupported claims:",
    len(result.get("unsupported_or_problematic_claims", []))
)
print("Missing information:", len(result.get("missing_information", [])))
