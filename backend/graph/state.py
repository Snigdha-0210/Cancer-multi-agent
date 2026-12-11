from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # ---------------------------------------------------------
    # USER INPUT
    # ---------------------------------------------------------

    question: str

    # ---------------------------------------------------------
    # ROUTER
    # ---------------------------------------------------------

    route: dict[str, Any]

    # ---------------------------------------------------------
    # FACULTY RAG
    # ---------------------------------------------------------

    faculty_evidence: str
    faculty_sources: list[dict[str, Any]]
    faculty_retrieved_chunks: list[dict[str, Any]]
    faculty_citation_support_validation: dict[str, Any]
    faculty_citation_validation: dict[str, Any]
    faculty_citation_validation_passed: bool

    # ---------------------------------------------------------
    # CURRENT EXTERNAL RESEARCH
    # ---------------------------------------------------------

    research_evidence: str
    research_sources: list[dict[str, Any]]
    research_synthesis_evidence: str
    research_currentness: str
    research_uncertainties: list[str]

    # ---------------------------------------------------------
    # EMERGENCY / SAFETY
    # ---------------------------------------------------------

    emergency_response: str
    emergency_type: str

    # ---------------------------------------------------------
    # SYNTHESIS
    # ---------------------------------------------------------

    proposed_answer: str

    # ---------------------------------------------------------
    # VERIFICATION
    # ---------------------------------------------------------

    verification: str
    verification_status: str
    verification_recommended_action: str
    verification_confidence: str

    # Number of verification/revision cycles.
    verification_attempts: int

    # ---------------------------------------------------------
    # FINAL RESPONSE
    # ---------------------------------------------------------

    final_answer: str

    # ---------------------------------------------------------
    # ERROR HANDLING
    # ---------------------------------------------------------

    errors: list[str]