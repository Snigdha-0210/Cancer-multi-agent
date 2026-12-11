import json

from backend.graph import verification_node as verification_module


def test_uncited_claim_fails():
    result = verification_module.validate_final_answer_citations(
        answer="Melanoma risk increases with age.",
        faculty_chunks=[],
        research_sources=[],
    )

    assert result["passed"] is False
    assert len(result["uncited_claims"]) == 1


def test_invalid_faculty_citation_fails():
    result = verification_module.validate_final_answer_citations(
        answer="Melanoma risk increases with age [FAC_9].",
        faculty_chunks=[
            {
                "text": "Melanoma risk increases with age.",
                "document": "test.pdf",
                "page_start": 1,
                "page_end": 1,
            }
        ],
        research_sources=[],
    )

    assert result["passed"] is False
    assert result["faculty_validation"]["invalid_ids"]


def test_research_claim_uses_research_validator(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "verify_claim_support",
        lambda claim, sources: (True, "Supported by test evidence."),
    )

    result = verification_module.validate_final_answer_citations(
        answer="Melanoma risk increases with age [SOURCE 1].",
        faculty_chunks=[],
        research_sources=[
            {
                "title": "Test source",
                "url": "https://example.org",
                "full_content": "Evidence about melanoma risk and age.",
            }
        ],
    )

    assert result["passed"] is True
    assert result["research_results"][0]["supported"] is True


def test_invalid_research_citation_fails(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "verify_claim_support",
        lambda claim, sources: (False, "Invalid source reference."),
    )

    result = verification_module.validate_final_answer_citations(
        answer="Melanoma risk increases with age [SOURCE 8].",
        faculty_chunks=[],
        research_sources=[],
    )

    assert result["passed"] is False
    assert result["research_results"][0]["supported"] is False


def test_mixed_citations_use_separate_validators(monkeypatch):
    faculty_calls = []
    research_calls = []

    def fake_faculty_support(answer, chunks):
        faculty_calls.append(answer)
        return {
            "uncited_claims": [],
            "not_supported": [],
            "uncertain": [],
        }

    def fake_research_support(claim, sources):
        research_calls.append(claim)
        return True, "Supported."

    monkeypatch.setattr(
        verification_module,
        "validate_faculty_citations",
        lambda answer, chunks: {
            "valid_ids": ["FAC_1"],
            "invalid_ids": [],
        },
    )
    monkeypatch.setattr(
        verification_module,
        "validate_citation_support",
        fake_faculty_support,
    )
    monkeypatch.setattr(
        verification_module,
        "verify_claim_support",
        fake_research_support,
    )

    result = verification_module.validate_final_answer_citations(
        answer=(
            "Faculty evidence supports this statement [FAC_1].\n"
            "Research evidence supports another statement [SOURCE 1]."
        ),
        faculty_chunks=[
            {"text": "Faculty evidence."}
        ],
        research_sources=[
            {
                "title": "Research source",
                "full_content": "Research evidence.",
            }
        ],
    )

    assert result["passed"] is True
    assert len(faculty_calls) == 1
    assert len(research_calls) == 1


def test_verification_node_rejects_failed_final_citations(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "build_verification_evidence",
        lambda state: "Test evidence.",
    )
    monkeypatch.setattr(
        verification_module,
        "verify_answer",
        lambda **kwargs: json.dumps({
            "verdict": "PASS",
            "confidence": "HIGH",
            "recommended_action": "ACCEPT",
            "unsupported_or_problematic_claims": [],
        }),
    )
    monkeypatch.setattr(
        verification_module,
        "validate_final_answer_citations",
        lambda **kwargs: {
            "passed": False,
            "failures": ["One or more factual claims have no inline citation."],
        },
    )

    state = {
        "question": "What are melanoma risk factors?",
        "proposed_answer": "Melanoma risk increases with age.",
        "faculty_evidence": "",
        "faculty_citation_validation_passed": True,
    }

    result = verification_module.verification_node(state)

    assert result["verification_status"] == "FAIL"
    assert result["verification_recommended_action"] == "REVISE"
    assert result["verification_confidence"] == "LOW"


def test_verification_node_accepts_passed_final_citations(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "build_verification_evidence",
        lambda state: "Test evidence.",
    )
    monkeypatch.setattr(
        verification_module,
        "verify_answer",
        lambda **kwargs: json.dumps({
            "verdict": "PASS",
            "confidence": "HIGH",
            "recommended_action": "ACCEPT",
            "unsupported_or_problematic_claims": [],
        }),
    )
    monkeypatch.setattr(
        verification_module,
        "validate_final_answer_citations",
        lambda **kwargs: {
            "passed": True,
            "failures": [],
        },
    )

    state = {
        "question": "What are melanoma risk factors?",
        "proposed_answer": "Melanoma risk increases with age [SOURCE 1].",
        "faculty_evidence": "",
        "faculty_citation_validation_passed": True,
        "research_sources": [
            {"title": "Test source", "full_content": "Evidence."}
        ],
    }

    result = verification_module.verification_node(state)

    assert result["verification_status"] == "PASS"


def test_verification_node_skips_final_citations_for_emergency(monkeypatch):
    validator_calls = []

    monkeypatch.setattr(
        verification_module,
        "build_verification_evidence",
        lambda state: "Emergency safety evidence.",
    )
    monkeypatch.setattr(
        verification_module,
        "verify_answer",
        lambda **kwargs: json.dumps({
            "verdict": "PASS",
            "confidence": "HIGH",
            "recommended_action": "ACCEPT",
            "unsupported_or_problematic_claims": [],
        }),
    )

    def fail_if_called(**kwargs):
        validator_calls.append(kwargs)
        raise AssertionError("Final citation validator should not run for emergencies.")

    monkeypatch.setattr(
        verification_module,
        "validate_final_answer_citations",
        fail_if_called,
    )

    state = {
        "question": "I have chest pain and trouble breathing.",
        "proposed_answer": "Call emergency services immediately.",
        "emergency_response": "Call emergency services immediately.",
        "faculty_evidence": "",
        "faculty_citation_validation_passed": False,
    }

    result = verification_module.verification_node(state)

    assert result["verification_status"] == "PASS"
    assert validator_calls == []


def test_combined_faculty_support_uses_all_cited_passages(monkeypatch):
    captured = {}

    def fake_validate_citation_support(answer, chunks):
        captured["answer"] = answer
        captured["chunks"] = chunks

        return {
            "results": [
                {
                    "claim": answer,
                    "citation_id": "FAC_1",
                    "status": "SUPPORTED",
                    "document": "Combined cited faculty evidence",
                    "page_start": "Multiple",
                    "page_end": "Multiple",
                }
            ],
            "uncited_claims": [],
            "supported": [],
            "not_supported": [],
            "uncertain": [],
        }

    monkeypatch.setattr(
        verification_module,
        "validate_citation_support",
        fake_validate_citation_support,
    )

    result = verification_module.validate_combined_faculty_support(
        faculty_claims=[
            "Melanoma risk is associated with lighter skin and a history "
            "of sunburns [FAC_1] [FAC_2]."
        ],
        faculty_chunks=[
            {
                "text": "Lighter skin is associated with increased melanoma risk.",
                "document": "risk_factors.pdf",
                "page_start": 10,
                "page_end": 10,
            },
            {
                "text": "A history of sunburns increases melanoma risk.",
                "document": "sun_exposure.pdf",
                "page_start": 20,
                "page_end": 20,
            },
        ],
    )

    assert "lighter skin" in captured["chunks"][0]["text"].lower()
    assert "history of sunburns" in captured["chunks"][0]["text"].lower()
    assert captured["answer"].count("[FAC_1]") == 1
    assert "[FAC_2]" not in captured["answer"]
    assert len(result["supported"]) == 1


def test_combined_faculty_support_rejects_unsupported_claim(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "validate_citation_support",
        lambda answer, chunks: {
            "results": [
                {
                    "claim": answer,
                    "citation_id": "FAC_1",
                    "status": "NOT_SUPPORTED",
                    "document": "risk_factors.pdf",
                    "page_start": 10,
                    "page_end": 10,
                }
            ],
            "uncited_claims": [],
            "supported": [],
            "not_supported": [],
            "uncertain": [],
        },
    )

    result = verification_module.validate_final_answer_citations(
        answer="Melanoma is cured by vitamin C alone [FAC_1, FAC_2].",
        faculty_chunks=[
            {
                "text": "Lighter skin is associated with increased melanoma risk.",
                "document": "risk_factors.pdf",
                "page_start": 10,
                "page_end": 10,
            },
            {
                "text": "A history of sunburns increases melanoma risk.",
                "document": "sun_exposure.pdf",
                "page_start": 20,
                "page_end": 20,
            },
        ],
        research_sources=[],
    )

    assert result["passed"] is False
    assert len(result["faculty_support"]["not_supported"]) == 1
    assert result["faculty_support"]["supported"] == []


def test_currentness_caveat_allowed_when_cited_claims_pass(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "extract_claims",
        lambda answer: json.dumps({
            "claims": [
                "The FDA approved Rasonque for adults with metastatic pancreatic adenocarcinoma [SOURCE 1].",
                "The available evidence does not establish that no newer relevant approval or development exists.",
            ]
        }),
    )
    monkeypatch.setattr(
        verification_module,
        "verify_claim_support",
        lambda claim, sources: (True, "Supported by FDA source."),
    )

    result = verification_module.validate_final_answer_citations(
        answer=(
            "The FDA approved Rasonque for adults with metastatic pancreatic adenocarcinoma [SOURCE 1]. "
            "The available evidence does not establish that no newer relevant approval or development exists."
        ),
        faculty_chunks=[],
        research_sources=[
            {"title": "FDA", "full_content": "Rasonque approved."}
        ],
    )

    assert result["passed"] is True
    assert result["uncited_claims"] == []


def test_caveat_only_without_any_cited_claim_fails(monkeypatch):
    monkeypatch.setattr(
        verification_module,
        "extract_claims",
        lambda answer: json.dumps({
            "claims": [
                "The available evidence does not establish that no newer relevant approval or development exists."
            ]
        }),
    )

    result = verification_module.validate_final_answer_citations(
        answer="The available evidence does not establish that no newer relevant approval or development exists.",
        faculty_chunks=[],
        research_sources=[],
    )

    assert result["passed"] is False
