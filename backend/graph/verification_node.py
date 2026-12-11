import json
import re

from backend.agents.verifier_agent import extract_claims, verify_answer
from backend.agents.research_agent import verify_claim_support
from backend.rag.rag_agent import (
    validate_faculty_citations,
    validate_citation_support,
)
from backend.graph.state import AgentState


def validate_combined_faculty_support(
    faculty_claims: list[str],
    faculty_chunks: list[dict],
) -> dict:
    """
    Validate each final faculty claim against all faculty sources
    cited by that claim together.
    Original FAC citation IDs are resolved before combining evidence.
    The existing RAG citation validator is reused with a temporary
    single-source view, leaving the original RAG workflow unchanged.
    """
    source_map = {
        f"FAC_{index}": chunk
        for index, chunk in enumerate(faculty_chunks, start=1)
    }

    combined_results = []
    uncited_claims = []

    for claim in faculty_claims:
        citation_ids = list(dict.fromkeys(
            re.findall(r"\[(FAC_\d+)\]", claim)
        ))
        if not citation_ids:
            uncited_claims.append(claim)
            continue

        cited_pairs = [
            (cid, source_map[cid])
            for cid in citation_ids
            if cid in source_map
        ]
        if not cited_pairs:
            continue

        clean_claim = re.sub(r"\s*\[FAC_\d+\]", "", claim)
        clean_claim = re.sub(r"\s{2,}", " ", clean_claim).strip()
        if not clean_claim:
            continue

        sub_sentences = [
            s.strip()
            for s in re.split(
                r'(?<!\bU\.S)(?<!\bDr)(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bno)(?<!\bfig)(?<=[.!?])\s+(?=[A-Z0-9*("\'“])',
                clean_claim,
            )
            if s.strip()
        ]
        if len(sub_sentences) <= 1:
            claim_for_validation = f"{clean_claim} [FAC_1]"
        else:
            claim_for_validation = " ".join(
                f"{s} [FAC_1]" for s in sub_sentences
            )

        if len(cited_pairs) == 1:
            validation_chunks = [cited_pairs[0][1]]
        else:
            combined_text = "\n\n".join(
                f"[{cid}] {chunk.get('text', '').strip()}"
                for cid, chunk in cited_pairs
                if chunk.get("text", "").strip()
            )
            first_chunk = cited_pairs[0][1]
            combined_chunk = {
                "text": combined_text,
                "document": ", ".join(
                    dict.fromkeys(
                        chunk.get("document", "Unknown document")
                        for _, chunk in cited_pairs
                    )
                ),
                "page_start": first_chunk.get("page_start", "Unknown"),
                "page_end": first_chunk.get(
                    "page_end",
                    first_chunk.get("page_start", "Unknown"),
                ),
            }
            validation_chunks = [combined_chunk]

        support_result = validate_citation_support(
            claim_for_validation,
            validation_chunks,
        )
        uncited_claims.extend(support_result.get("uncited_claims", []))
        for item in support_result.get("results", []):
            updated_item = dict(item)
            updated_item["citation_id"] = ", ".join(
                cid for cid, _ in cited_pairs
            )
            combined_results.append(updated_item)

    return {
        "results": combined_results,
        "uncited_claims": uncited_claims,
        "supported": [
            item
            for item in combined_results
            if item.get("status") == "SUPPORTED"
        ],
        "not_supported": [
            item
            for item in combined_results
            if item.get("status") == "NOT_SUPPORTED"
        ],
        "uncertain": [
            item
            for item in combined_results
            if item.get("status") == "UNCERTAIN"
        ],
    }


def is_evidence_limitation_caveat(claim: str) -> bool:
    """
    Return True only for meta-statements that explicitly state the limits,
    currentness uncertainty, or insufficiency of the supplied evidence without
    asserting new clinical facts.
    """
    normalized = re.sub(r"\s+", " ", claim).strip().lower()
    if not normalized:
        return False
    return bool(
        re.search(
            r"\b(?:the\s+)?(?:available|provided|supplied|retrieved|faculty|current)\s+"
            r"(?:evidence|sources?|material|information)\s+"
            r"(?:does not|do not|cannot|did not|may not|is not|are not|"
            r"is|are|may be|remain(?:s)?)\s+"
            r"(?:establish|confirm|prove|determine|guarantee|cover|"
            r"contain|include|specify|provide|sufficient|insufficient|"
            r"incomplete|outdated|limited|unknown|conflicting)\b",
            normalized,
        )
    )


def validate_final_answer_citations(
    answer: str,
    faculty_chunks: list[dict],
    research_sources: list[dict],
) -> dict:
    """
    Independently validate citations in the final synthesized answer.
    Faculty and research citations are checked separately.
    Every extracted factual claim must contain at least one
    recognized citation namespace.
    """
    try:
        extracted = json.loads(extract_claims(answer))
    except (json.JSONDecodeError, TypeError, ValueError):
        return {
            "passed": False,
            "reason": "Claim extraction returned invalid JSON.",
            "failures": ["Claim extraction returned invalid JSON."],
            "uncited_claims": [],
            "faculty_validation": {"valid_ids": [], "invalid_ids": []},
            "faculty_support": {"uncited_claims": [], "not_supported": [], "uncertain": []},
            "research_results": [],
        }

    claims = extracted.get("claims", [])
    if not isinstance(claims, list):
        return {
            "passed": False,
            "reason": "Claim extraction returned an invalid structure.",
            "failures": ["Claim extraction returned an invalid structure."],
            "uncited_claims": [],
            "faculty_validation": {"valid_ids": [], "invalid_ids": []},
            "faculty_support": {"uncited_claims": [], "not_supported": [], "uncertain": []},
            "research_results": [],
        }

    faculty_claims = []
    research_claims = []
    uncited_claims = []
    caveat_claims = []

    for claim in claims:
        if not isinstance(claim, str):
            continue
        # Normalize grouped faculty citations into individual citations.
        # Example: [FAC_1, FAC_5] becomes [FAC_1] [FAC_5].
        # Each citation will still be validated independently.
        claim = re.sub(
            r"\[\s*(FAC_\d+(?:\s*,\s*FAC_\d+)*)\s*\]",
            lambda match: " ".join(
                f"[{citation}]"
                for citation in re.findall(
                    r"FAC_\d+",
                    match.group(1),
                )
            ),
            claim,
        )
        has_faculty = bool(
            re.search(r"\[FAC_\d+\]", claim)
        )
        has_research = bool(
            re.search(r"\[SOURCE\s+\d+\]", claim, re.IGNORECASE)
        )
        if not has_faculty and not has_research:
            if is_evidence_limitation_caveat(claim):
                caveat_claims.append(claim)
            else:
                uncited_claims.append(claim)
            continue
        if has_faculty:
            # Strip research tags so validate_citation_support does not treat them as uncited sentences.
            faculty_only = re.sub(
                r"\s*\[SOURCE\s+\d+\]",
                "",
                claim,
                flags=re.IGNORECASE,
            ).strip()
            faculty_claims.append(faculty_only)
        if has_research:
            research_claims.append(claim)

    faculty_answer = "\n".join(faculty_claims)
    faculty_validation = (
        validate_faculty_citations(faculty_answer, faculty_chunks)
        if faculty_claims
        else {"valid_ids": [], "invalid_ids": [], "cited_sources": []}
    )
    faculty_invalid_ids = faculty_validation.get("invalid_ids", [])
    faculty_support = (
        validate_combined_faculty_support(
            faculty_claims,
            faculty_chunks,
        )
        if faculty_claims and not faculty_invalid_ids
        else {
            "results": [],
            "uncited_claims": [],
            "supported": [],
            "not_supported": [],
            "uncertain": [],
        }
    )

    research_results = []
    for claim in research_claims:
        supported, reason = verify_claim_support(claim, research_sources)
        research_results.append({
            "claim": claim,
            "supported": bool(supported),
            "reason": reason,
        })

    faculty_uncited = faculty_support.get("uncited_claims", [])
    faculty_not_supported = faculty_support.get("not_supported", [])
    faculty_uncertain = faculty_support.get("uncertain", [])
    research_failed = [item for item in research_results if not item["supported"]]

    passed = (
        bool(claims)
        and (bool(faculty_claims) or bool(research_claims))
        and not uncited_claims
        and not faculty_invalid_ids
        and not faculty_uncited
        and not faculty_not_supported
        and not faculty_uncertain
        and not research_failed
        and (not faculty_claims or bool(faculty_validation.get("valid_ids")))
    )

    failure_reasons = []
    if not claims:
        failure_reasons.append("No factual claims were extracted from the answer.")
    elif not faculty_claims and not research_claims and not uncited_claims:
        failure_reasons.append("Answer contains no cited clinical claims.")
    if uncited_claims:
        failure_reasons.append("One or more claims have no recognized citation.")
    if faculty_invalid_ids:
        failure_reasons.append(f"Invalid faculty citation IDs: {faculty_invalid_ids}")
    if faculty_uncited or faculty_not_supported or faculty_uncertain:
        failure_reasons.append("Faculty citation support validation failed.")
    if research_failed:
        failure_reasons.append("One or more research claims failed source support verification.")

    return {
        "passed": passed,
        "reason": "All cited claims are supported." if passed else " ".join(failure_reasons),
        "failures": failure_reasons,
        "uncited_claims": uncited_claims,
        "faculty_validation": faculty_validation,
        "faculty_support": faculty_support,
        "research_results": research_results,
    }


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

    citation_support_validation = (
        state.get("faculty_citation_support_validation") or None
    )
    citation_validation = (
        state.get("faculty_citation_validation") or None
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
            # Validate citations in the final synthesized answer.
            # Emergency responses retain their existing safety handling.
            if not state.get("emergency_response"):
                final_citation_validation = validate_final_answer_citations(
                    answer=proposed_answer,
                    faculty_chunks=state.get("faculty_retrieved_chunks", []),
                    research_sources=state.get("research_sources", []),
                )
                print("\n=== FINAL CITATION VALIDATION DEBUG ===")
                print(json.dumps(
                    final_citation_validation,
                    indent=2,
                    default=str,
                ))
                print("=== END FINAL CITATION VALIDATION DEBUG ===\n")
                if not final_citation_validation.get("passed", False):
                    verification_data["verdict"] = "FAIL"
                    verification_data["confidence"] = "LOW"
                    verification_data["recommended_action"] = "REVISE"

                    unsupported = verification_data.get(
                        "unsupported_or_problematic_claims",
                        [],
                    )
                    if not isinstance(unsupported, list):
                        unsupported = []

                    failures = final_citation_validation.get(
                        "failures",
                        ["Final answer citation validation failed."],
                    )
                    unsupported.extend(
                        f"Final citation validation: {failure}"
                        for failure in failures
                    )
                    for uc in final_citation_validation.get("uncited_claims", []):
                        unsupported.append(f"Uncited claim to remove or cite: {uc}")
                    for item in final_citation_validation.get("faculty_support", {}).get("not_supported", []):
                        unsupported.append(
                            f"Unsupported cited claim ({item.get('citation_id', '')}): {item.get('claim', '')}"
                        )
                    for item in final_citation_validation.get("faculty_support", {}).get("uncertain", []):
                        unsupported.append(
                            f"Uncertain cited claim ({item.get('citation_id', '')}): {item.get('claim', '')}"
                        )
                    for item in final_citation_validation.get("research_results", []):
                        if not item.get("supported", True):
                            unsupported.append(
                                f"Unsupported research claim: {item.get('claim', '')}"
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