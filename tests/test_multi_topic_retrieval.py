from backend.rag.rag_agent import build_retrieval_queries


def test_combined_melanoma_question_creates_focused_queries():
    question = (
        "What are the established risk factors and early warning "
        "signs for melanoma skin cancer?"
    )

    queries = build_retrieval_queries(question)

    assert queries == [
        "What are the established risk factors for melanoma skin cancer?",
        (
            "Melanoma early detection ABCDE rule asymmetry "
            "irregular border uneven color diameter evolving "
            "changes in mole or spot"
        ),
    ]


def test_single_topic_question_keeps_original_query():
    question = "What are the risk factors for melanoma?"

    queries = build_retrieval_queries(question)

    assert queries == [question]

def test_multi_topic_retrieval_merges_both_topic_results(monkeypatch):
    from backend.rag import rag_agent

    calls = []

    risk_results = [
        {
            "rank": 1,
            "score": 0.71,
            "chunk_id": "risk-1",
            "document": "risk.pdf",
            "page_start": 10,
            "page_end": 10,
            "text": "Risk factor evidence.",
        },
        {
            "rank": 2,
            "score": 0.69,
            "chunk_id": "shared-1",
            "document": "shared.pdf",
            "page_start": 5,
            "page_end": 5,
            "text": "Shared evidence.",
        },
    ]

    warning_results = [
        {
            "rank": 1,
            "score": 0.65,
            "chunk_id": "warning-1",
            "document": "warning.pdf",
            "page_start": 16,
            "page_end": 16,
            "text": "ABCDE warning-sign evidence.",
        },
        {
            "rank": 2,
            "score": 0.63,
            "chunk_id": "shared-1",
            "document": "shared.pdf",
            "page_start": 5,
            "page_end": 5,
            "text": "Shared evidence.",
        },
    ]

    def fake_search(query, top_k):
        calls.append((query, top_k))

        if "risk factors" in query.lower():
            return risk_results

        if "abcde" in query.lower():
            return warning_results

        raise AssertionError(f"Unexpected query: {query}")

    monkeypatch.setattr(rag_agent.retriever, "search", fake_search)

    question = (
        "What are the established risk factors and early warning "
        "signs for melanoma skin cancer?"
    )

    results = rag_agent.retrieve_evidence(question, top_k=2)

    assert len(calls) == 2
    assert len(results) == 3

    result_ids = [item["chunk_id"] for item in results]

    assert "risk-1" in result_ids
    assert "warning-1" in result_ids
    assert result_ids.count("shared-1") == 1

    assert [item["rank"] for item in results] == [1, 2, 3]


def test_single_topic_retrieval_still_uses_one_search(monkeypatch):
    from backend.rag import rag_agent

    calls = []

    expected_results = [
        {
            "rank": 1,
            "score": 0.7,
            "chunk_id": "single-1",
            "document": "risk.pdf",
            "page_start": 10,
            "page_end": 10,
            "text": "Risk factor evidence.",
        }
    ]

    def fake_search(query, top_k):
        calls.append((query, top_k))
        return expected_results

    monkeypatch.setattr(rag_agent.retriever, "search", fake_search)

    question = "What are the risk factors for melanoma?"

    results = rag_agent.retrieve_evidence(question, top_k=5)

    assert calls == [(question, 5)]
    assert results == expected_results


def test_combined_question_without_early_uses_focused_melanoma_warning_query():
    question = (
        "What are the established risk factors and warning "
        "signs of melanoma?"
    )
    queries = build_retrieval_queries(question)
    assert queries == [
        "What are the established risk factors for melanoma?",
        (
            "Melanoma early detection ABCDE rule asymmetry "
            "irregular border uneven color diameter evolving "
            "changes in mole or spot"
        ),
    ]


def test_comparison_question_creates_focused_queries():
    question = (
        "What are the differences between CT, MRI, PET, and "
        "ultrasound in cancer diagnosis?"
    )
    queries = build_retrieval_queries(question)
    assert queries == [
        "CT in cancer diagnosis",
        "MRI in cancer diagnosis",
        "PET in cancer diagnosis",
        "ultrasound in cancer diagnosis",
        question,
    ]


def test_how_concepts_differ_creates_focused_queries():
    question = (
        "Explain how cancer stage, tumor grade, and molecular subtype "
        "differ, using breast cancer as an example."
    )
    queries = build_retrieval_queries(question)
    assert queries == [
        "cancer stage breast cancer",
        "tumor grade breast cancer",
        "molecular subtype breast cancer",
        question,
    ]
