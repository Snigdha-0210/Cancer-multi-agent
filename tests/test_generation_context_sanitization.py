from backend.rag.rag_agent import (
    build_context,
    sanitize_generation_chunks,
)


def test_generation_sanitization_preserves_original_chunks_and_citations():
    original_chunks = [
        {
            "chunk_id": "Oxford-p523",
            "document": "Oxford-Handbook-of-Oncology-4th-Ed.pdf",
            "page_start": 523,
            "page_end": 523,
            "section": "Genetic risk",
            "score": 0.74,
            "text": (
                "Genetic risk:\n"
                "710% of cases will have a strong family history of melanoma.\n"
                "Familial atypical multiple mole and melanoma syndrome."
            ),
        },
        {
            "chunk_id": "other-source",
            "document": "other.pdf",
            "page_start": 12,
            "page_end": 12,
            "section": "Melanoma",
            "score": 0.70,
            "text": "Other melanoma evidence.",
        },
    ]

    original_text = original_chunks[0]["text"]

    generation_chunks = sanitize_generation_chunks(original_chunks)
    context = build_context(generation_chunks)

    # The malformed statistic must not reach the generation context.
    assert "710%" not in context
    assert (
        "710% of cases will have a strong family history of melanoma."
        not in context
    )

    # The original evidence must remain unchanged.
    assert original_chunks[0]["text"] == original_text
    assert "710%" in original_chunks[0]["text"]

    # Citation numbering and chunk order must remain stable.
    assert "FAC_1" in context
    assert "FAC_2" in context
    assert context.index("Oxford-Handbook") < context.index("other.pdf")

    # Unrelated evidence must remain intact.
    assert "Other melanoma evidence." in context
