import json
import backend.graph.verification_node as v

v.verify_answer = lambda **kwargs: json.dumps({
    "verdict": "PASS",
    "confidence": "HIGH",
    "recommended_action": "NONE",
    "supported_claims": ["UV exposure increases melanoma risk."],
    "unsupported_or_problematic_claims": [],
    "missing_information": []
})

state = {
    "question": "What are melanoma risk factors?",
    "proposed_answer": "Melanoma risk factors include UV exposure.",
    "faculty_evidence": "Faculty PDF evidence.",
    "faculty_retrieved_chunks": [
        {
            "document": "test.pdf",
            "page_start": 1,
            "page_end": 2,
            "text": "UV exposure increases melanoma risk."
        }
    ],
    "faculty_citation_validation_passed": True,
    "errors": []
}

result = v.verification_node(state)

print("EXPECTED: FAIL")
print("ACTUAL:", result["verification_status"])
print("ACTION:", result["verification_recommended_action"])
print(json.dumps(json.loads(result["verification"]), indent=2))
