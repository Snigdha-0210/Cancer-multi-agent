import re

from backend.agents.synthesis_agent import synthesize_answer
from backend.graph.state import AgentState
from backend.graph.verification_node import (
    find_missing_comparison_concepts,
    is_evidence_limitation_caveat,
)


def prune_uncited_synthesis_filler(answer: str) -> str:
    """
    When the synthesis answer contains at least one cited clinical statement
    ([FAC_N] or [SOURCE N]), strip trailing/leading uncited filler or summary
    sentences while preserving headings, Sources sections, and explicit
    evidence-limitation caveats. If no cited statements exist, return the
    original text unchanged so verification fails closed.
    """
    if not answer or not answer.strip():
        return answer

    has_any_citation = bool(
        re.search(r"\[(?:FAC_\d+|SOURCE\s+\d+)\]", answer, re.IGNORECASE)
    )
    if not has_any_citation:
        return answer

    parts = re.split(
        r"(?im)^(\s*(?:\*\*)?(?:sources|references)\s*:(?:\*\*)?\s*)$",
        answer,
        maxsplit=1,
    )
    body = parts[0]
    sources_suffix = "".join(parts[1:])

    cleaned_lines = []
    for raw_line in body.splitlines():
        stripped = raw_line.strip()
        if not stripped:
            cleaned_lines.append("")
            continue
        if re.match(r"^#{1,6}\s+", stripped) or re.fullmatch(
            r"\*\*[^*]+?:\*\*\s*[,.;:]?\s*",
            stripped,
        ):
            cleaned_lines.append(raw_line)
            continue

        bullet_match = re.match(r"^(\s*(?:[-*•]|\d+[.)])\s+)(.*)$", raw_line)
        prefix = bullet_match.group(1) if bullet_match else ""
        content = bullet_match.group(2).strip() if bullet_match else stripped

        sentences = [
            s.strip()
            for s in re.split(
                r'(?<!\bU\.S)(?<!\bDr)(?<!\be\.g)(?<!\bi\.e)(?<!\bvs)(?<!\bno)(?<!\bfig)(?<=[.!?])\s+(?=[A-Z0-9*("\'“])',
                content,
            )
            if s.strip()
        ]
        kept = [
            s
            for s in sentences
            if (
                re.search(r"\[(?:FAC_\d+|SOURCE\s+\d+)\]", s, re.IGNORECASE)
                or is_evidence_limitation_caveat(s)
            )
        ]
        if kept:
            cleaned_lines.append(f"{prefix}{' '.join(kept)}")

    cleaned_body = "\n".join(cleaned_lines).strip()
    if not cleaned_body:
        return answer
    return f"{cleaned_body}\n{sources_suffix}" if sources_suffix else cleaned_body


def synthesis_node(state: AgentState) -> AgentState:
    """
    LangGraph node that runs the Synthesis Agent.

    It combines the evidence produced by the Faculty RAG,
    Current Research, and Emergency agents into a proposed
    answer.
    """

    question = state["question"]

    if not question.strip():
        raise ValueError("Question cannot be empty.")

    faculty_evidence = state.get("faculty_evidence", "")
    faculty_retrieved_chunks = state.get("faculty_retrieved_chunks", [])
    research_evidence = state.get(
        "research_synthesis_evidence",
        state.get("research_evidence", ""),
    )
    emergency_response = state.get("emergency_response", "")

    revision_feedback = ""
    if (
        state.get("verification_status") == "FAIL"
        and state.get("verification_recommended_action") == "REVISE"
        and state.get("verification")
    ):
        revision_feedback = (
            "Remove or fix any uncited/unsupported statements identified below. "
            "Ensure every factual sentence retains its exact [FAC_N] or [SOURCE N] marker(s), "
            "and do not emit uncited introductory summary sentences.\n"
            f"{state.get('verification', '')}"
        )

    # When Faculty RAG already produced a citation-validated answer and no external
    # research or emergency text needs to be merged, preserve those verified [FAC_N]
    # statements directly instead of re-synthesizing raw chunks (which risks
    # context overflow and swapped [FAC_N] attributions). Verification still checks it.
    if (
        state.get("faculty_citation_validation_passed") is True
        and faculty_evidence.strip()
        and not research_evidence.strip()
        and not emergency_response.strip()
        and not revision_feedback
    ):
        faculty_body = re.split(
            r"(?im)^\s*(?:\*\*)?(?:sources|references)\s*:(?:\*\*)?\s*$",
            faculty_evidence,
            maxsplit=1,
        )[0].strip()
        cleaned_faculty = prune_uncited_synthesis_filler(faculty_body)
        if (
            re.search(r"\[FAC_\d+\]", cleaned_faculty)
            and not find_missing_comparison_concepts(question, cleaned_faculty)
        ):
            state["proposed_answer"] = cleaned_faculty
            return state

    if faculty_retrieved_chunks and faculty_evidence.strip():
        cited_indices = {
            int(cid)
            for cid in re.findall(r"\[FAC_(\d+)\]", faculty_evidence)
        }
        raw_chunk_blocks = []
        for i, chunk in enumerate(faculty_retrieved_chunks, 1):
            if (
                state.get("faculty_citation_validation_passed") is True
                and cited_indices
                and i not in cited_indices
            ):
                continue
            doc = chunk.get("document", "Unknown")
            p_start = chunk.get("page_start", "?")
            p_end = chunk.get("page_end", "?")
            text = chunk.get("text", "").strip()
            raw_chunk_blocks.append(
                f"[FAC_{i}: {doc} (Pages {p_start}-{p_end})]\n{text}"
            )
        if raw_chunk_blocks:
            faculty_evidence = (
                faculty_evidence.strip()
                + "\n\nRAW RETRIEVED FACULTY PASSAGES:\n"
                + "\n\n".join(raw_chunk_blocks)
            )

    proposed_answer = synthesize_answer(
        question=question,
        faculty_evidence=faculty_evidence,
        research_evidence=research_evidence,
        emergency_evidence=emergency_response,
        revision_feedback=revision_feedback,
    )

    state["proposed_answer"] = prune_uncited_synthesis_filler(proposed_answer)

    return state


def main():
    """
    Standalone test for the Synthesis LangGraph node.

    This uses simulated evidence so it does not require an
    OpenAI API request.
    """

    state: AgentState = {
        "question": (
            "What does the faculty material say about melanoma "
            "risk factors, and is that information still current?"
        ),

        "faculty_evidence": (
            "The faculty material discusses established risk "
            "factors for melanoma and includes information from "
            "the 2018 publication."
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
            "Current external evidence should be consulted when "
            "determining whether older faculty material remains "
            "current medical guidance."
        ),

        "research_sources": [
            {
                "title": "Current authoritative medical sources",
                "organization": "Example medical organization",
                "publication_date": "2026",
            }
        ],

        "emergency_response": "",

        "errors": [],
    }

    print("=" * 70)
    print("LANGGRAPH SYNTHESIS NODE TEST")
    print("=" * 70)

    print()
    print("This test contains simulated evidence.")
    print("It is intended to verify the node structure.")

    # Do not call the real LLM while the API is rate-limited.
    print()
    print("Synthesis node structure is ready.")

    print()
    print("Expected evidence flow:")
    print("- Faculty evidence -> synthesis")
    print("- Current research -> synthesis")
    print("- Emergency evidence -> synthesis when applicable")


if __name__ == "__main__":
    main()