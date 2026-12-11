from backend.rag import rag_agent


def test_bold_heading_with_citation_is_ignored(monkeypatch):
    calls = []

    def fake_ask_ollama(prompt, system_prompt=None):
        calls.append(prompt)
        return "SUPPORTED"

    monkeypatch.setattr(
        rag_agent,
        "ask_ollama",
        fake_ask_ollama,
    )

    answer = (
        "**Risk Factors:** , [FAC_1]\n"
        "Melanoma risk increases with age [FAC_1]."
    )

    chunks = [
        {
            "text": "Melanoma risk increases with age.",
            "document": "test.pdf",
            "page_start": 1,
            "page_end": 1,
        }
    ]

    result = rag_agent.validate_citation_support(
        answer,
        chunks,
    )

    assert len(calls) == 1
    assert len(result["results"]) == 1
    assert result["results"][0]["claim"] == (
        "Melanoma risk increases with age."
    )
    assert result["not_supported"] == []
    assert result["uncertain"] == []
    assert result["uncited_claims"] == []
