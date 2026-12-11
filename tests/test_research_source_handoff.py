from types import SimpleNamespace

from backend.graph import research_node as research_node_module


def test_research_node_preserves_bounded_verification_content(monkeypatch):
    sources = [
        SimpleNamespace(
            title="Ordinary source",
            organization="NCI",
            url="https://example.org/ordinary",
            publication_date="2026-01-01",
            updated_date="2026-02-01",
            source_type="external web search",
            excerpt="Ordinary excerpt",
            verification_content="A" * 2400,
        ),
        SimpleNamespace(
            title="FDA source",
            organization="FDA",
            url="https://www.fda.gov/drugs/resources-information-approved-drugs/"
                "oncology-cancerhematologic-malignancies-approval-notifications",
            publication_date="2026-03-01",
            updated_date="2026-04-01",
            source_type="external web search",
            excerpt="FDA excerpt",
            verification_content="B" * 8000,
        ),
    ]

    fake_result = SimpleNamespace(
        summary="Mock summary",
        claims=["Mock claim [SOURCE 1]"],
        sources=sources,
        uncertainties=[],
        currentness="CURRENT",
    )

    monkeypatch.setattr(
        research_node_module,
        "research_question",
        lambda question: fake_result,
    )

    state = {"question": "Test research question"}
    result = research_node_module.research_node(state)

    handed_off = result["research_sources"]

    assert len(handed_off) == 2

    assert handed_off[0]["title"] == "Ordinary source"
    assert handed_off[0]["full_content"] == "A" * 2400

    assert handed_off[1]["title"] == "FDA source"
    assert handed_off[1]["full_content"] == "B" * 8000

    assert handed_off[0]["excerpt"] == "Ordinary excerpt"
    assert handed_off[1]["excerpt"] == "FDA excerpt"

    assert handed_off[0]["url"] == sources[0].url
    assert handed_off[1]["url"] == sources[1].url

    assert "A" * 100 not in result["research_evidence"]
    assert "B" * 100 not in result["research_evidence"]
