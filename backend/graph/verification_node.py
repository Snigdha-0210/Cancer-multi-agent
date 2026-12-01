import json

from backend.agents.verifier_agent import verify_answer
from backend.graph.state import AgentState


def build_verification_evidence(state: AgentState) -> str:
    """
    Build verification evidence using original retrieved PDF chunks
    as the primary faculty evidence.

    The generated RAG answer is used only when raw chunks are absent.
    """

    evidence_parts = []

    faculty_evidence = state.get("faculty_evidence", "")
    faculty_retrieved_chunks = state.get("faculty_retrieved_chunks", [])
    research_evidence = state.get("research_evidence", "")
    emergency_response = state.get("emergency_response", "")

    if faculty_retrieved_chunks:
        chunks_text = []

        for i, chunk in enumerate(faculty_retrieved_chunks, 1):
            doc = chunk.get("document", "Unknown")
            page_start = chunk.get("page_start", "?")
            page_end = chunk.get("page_end", "?")
            text = chunk.get("text", "").strip()

            chunks_text.append(
                f"[Source {i}: {doc} (Pages {page_start}-{page_end})]\n{text}"
            )

        evidence_parts.append(
            "=== ORIGINAL FACULTY PDF EVIDENCE ===\n"
            + "\n\n".join(chunks_text)
        )

    elif faculty_evidence:
        evidence_parts.append(
            "=== FACULTY RAG EVIDENCE (FALLBACK) ===\n"
            + faculty_evidence
        )

    if research_evidence:
        evidence_parts.append(
            "=== CURRENT RESEARCH EVIDENCE ===\n"
            + research_evidence
        )

    if emergency_response:
        evidence_parts.append(
            "=== EMERGENCY/SAFETY EVIDENCE ===\n"
            + emergency_response
        )

    return "\n\n".join(evidence_parts)


def verification_node(state: AgentState) -> AgentState:
    """
    LangGraph node that runs the Verification Agent.

    It checks the proposed answer against the evidence available
    in the shared state.
    """

    question = state["question"]
    proposed_answer = state.get("proposed_answer", "")

    if not question.strip():
        raise ValueError("Question cannot be empty.")

    if not proposed_answer.strip():
        raise ValueError("Proposed answer cannot be empty.")

    evidence = build_verification_evidence(state)

    if not evidence.strip():
        state["verification"] = json.dumps({
            "verdict": "FAIL",
            "confidence": "LOW",
            "supported_claims": [],
            "unsupported_or_problematic_claims": [
                "The proposed answer could not be verified because no evidence was available."
            ],
            "missing_information": [
                "Faculty PDF evidence or current research evidence."
            ],
            "recommended_action": "RESEARCH",
        }, indent=2)
        state["verification_status"] = "FAIL"
        state["verification_recommended_action"] = "RESEARCH"
        state["verification_confidence"] = "LOW"
        return state

    citation_support_validation = state.get(
        "faculty_citation_support_validation",
        {},
    )
    citation_validation = state.get(
        "faculty_citation_validation",
        {},
    )
    verification_result = verify_answer(
        question=question,
        proposed_answer=proposed_answer,
        evidence=evidence,
        citation_support_validation=citation_support_validation,
        citation_validation=citation_validation,
    )

    print()
    print("=== RAW VERIFIER RESULT ===")
    print(verification_result)
    print("=== END RAW VERIFIER RESULT ===")

    state["verification"] = verification_result

    # Extract the verdict conservatively.
    # Only a valid JSON verdict of PASS or FAIL is accepted.
    # Malformed, ambiguous, or unavailable results fail closed.

    try:
        verification_data = json.loads(verification_result)

        if not isinstance(verification_data, dict):
            state["verification_status"] = "UNKNOWN"
            state["verification_recommended_action"] = "RESEARCH"
            state["verification_confidence"] = "LOW"
            return state

        state["verification_recommended_action"] = str(
            verification_data.get("recommended_action", "RESEARCH")
        ).strip().upper()
        state["verification_confidence"] = str(
            verification_data.get("confidence", "LOW")
        ).strip().upper()

        verdict = str(
            verification_data.get("verdict", "")
        ).strip().upper()

        if verdict == "PASS":
            faculty_evidence = state.get("faculty_evidence", "")
            faculty_citations_passed = state.get(
                "faculty_citation_validation_passed",
                False,
            )

            # Reject PASS when faculty evidence was used
            # but its citation validation failed.
            if faculty_evidence.strip() and not faculty_citations_passed:
                verification_data["verdict"] = "FAIL"
                verification_data["confidence"] = "LOW"
                verification_data["recommended_action"] = "REVISE"

                unsupported = verification_data.get(
                    "unsupported_or_problematic_claims",
                    [],
                )
                if not isinstance(unsupported, list):
                    unsupported = []

                unsupported.append(
                    "Faculty citation validation failed. "
                    "The answer cannot be accepted until its citations "
                    "are corrected and verified."
                )

                verification_data[
                    "unsupported_or_problematic_claims"
                ] = unsupported

                state["verification"] = json.dumps(
                    verification_data,
                    indent=2,
                )
                state["verification_status"] = "FAIL"
                state["verification_recommended_action"] = "REVISE"
                state["verification_confidence"] = "LOW"
                return state

            state["verification_status"] = "PASS"
            return state

        if verdict == "FAIL":
            state["verification_status"] = "FAIL"
            return state

    except (json.JSONDecodeError, TypeError, AttributeError):
        state["verification_status"] = "UNKNOWN"
        state["verification_recommended_action"] = "RESEARCH"
        state["verification_confidence"] = "LOW"
        return state

    state["verification_status"] = "UNKNOWN"
    state["verification_recommended_action"] = "RESEARCH"
    state["verification_confidence"] = "LOW"
    return state


def main():
    """
    Standalone structural test for the Verification Node.

    No OpenAI request is made here because the API is currently
    rate-limited.
    """

    state: AgentState = {
        "question": (
            "What does the faculty material say about melanoma "
            "risk factors, and is that information still current?"
        ),

        "faculty_evidence": (
            "The faculty material discusses established melanoma "
            "risk factors. The source was published in 2018."
        ),

        "faculty_sources": [
            {
                "document": "a-practical-guide-to-skin-cancer-2018.pdf",
                "page_start": 10,
                "page_end": 12,
                "source_year": 2018,
            }
        ],

        "research_evidence": (
            "Current external evidence should be consulted to "
            "determine whether older faculty information remains "
            "current medical guidance."
        ),

        "research_sources": [
            {
                "title": "Current authoritative medical sources",
                "organization": "Example medical organization",
                "publication_date": "2026",
            }
        ],

        "proposed_answer": (
            "The faculty material discusses melanoma risk factors. "
            "Because the faculty source is from 2018, it should not "
            "automatically be treated as current medical guidance."
        ),

        "errors": [],
    }

    evidence = build_verification_evidence(state)

    print("=" * 70)
    print("LANGGRAPH VERIFICATION NODE TEST")
    print("=" * 70)

    print()
    print("Question:")
    print(state["question"])

    print()
    print("Proposed answer:")
    print(state["proposed_answer"])

    print()
    print("Evidence supplied to verifier:")
    print(evidence)

    print()
    print("Verification node structure is ready.")
    print("Live verifier call is intentionally not executed.")


if __name__ == "__main__":
    main()