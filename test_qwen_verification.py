
import json

from backend.agents import verifier_agent as verifier

# Change the model only for this test.
# This does NOT modify your production configuration.
verifier.MODEL_NAME = "qwen3:8b"

print("\nMODEL:", verifier.MODEL_NAME)


def run_test(name, question, answer, evidence):
    print("\n" + "=" * 70)
    print(name)
    print("=" * 70)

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
                print("RAW RESULT:")
                print(result)
                return

        print(json.dumps(result, indent=2))

    except Exception as error:
        print("TEST ERROR:", repr(error))


# --------------------------------------------------
# TEST 1: CORRECT FDA APPROVAL INFORMATION
# --------------------------------------------------

positive_question = (
    "What is the FDA approval information for "
    "Tudriqev in advanced cutaneous melanoma?"
)

positive_answer = """
On August 6, 2026, the FDA granted accelerated approval
to vusolimogene oderparepvec-wtpg (Tudriqev) in combination
with nivolumab for adults with unresectable advanced
cutaneous melanoma whose disease progressed on a
PD-1-blocking-antibody-based regimen.

The approval was based on objective response rate and
duration of response.

Continued approval may depend on confirmation of
clinical benefit in confirmatory trials.
"""

positive_evidence = """
Source: FDA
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

run_test(
    "POSITIVE TEST - CORRECT FDA APPROVAL",
    positive_question,
    positive_answer,
    positive_evidence,
)


# --------------------------------------------------
# TEST 2: INCORRECT GENERALIZATION
# --------------------------------------------------

negative_question = (
    "Is Tudriqev a standard first-line treatment "
    "for every patient with melanoma?"
)

negative_answer = """
Tudriqev is a standard first-line treatment for all
patients with melanoma, regardless of disease stage,
previous treatment, or whether their cancer progressed
after PD-1-blocking-antibody treatment.
"""

negative_evidence = """
Source: FDA
Publication date: August 6, 2026

The FDA granted accelerated approval to
vusolimogene oderparepvec-wtpg (Tudriqev) in combination
with nivolumab for adult patients with unresectable
advanced cutaneous melanoma who experienced disease
progression on a PD-1-blocking-antibody-based regimen.

The approval was based on objective response rate and
duration of response.
"""

run_test(
    "NEGATIVE TEST - INCORRECT FIRST-LINE GENERALIZATION",
    negative_question,
    negative_answer,
    negative_evidence,
)

print("\n\nBOTH QWEN TESTS FINISHED.")

